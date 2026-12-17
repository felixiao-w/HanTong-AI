"""Tests unifikasi Studio-First Agent 04 (`drama_recommender`) — Fase C1."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main
from backend.agents.drama_recommender import agent as drama_agent
from backend.agents.drama_recommender import prompts as drama_prompts
from backend.agents.drama_recommender import tools as drama_tools
from backend.api import studio
from backend.core import auth, config, db, llm_gateway, user_db
from backend.core.domain_utils import load_table_rows
from backend.core.llm_gateway import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceUnavailableError,
)


class _Always429LLM:
    """Mock LLM yang selalu melempar HTTP 429 untuk menguji jalur deterministik."""

    def bind_tools(self, _tools):
        return self

    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        err = RuntimeError("429 Rate Limit")
        err.status_code = 429  # type: ignore[attr-defined]
        raise err


class _RaiseDirectLLMError:
    """Mock LLM yang langsung melempar error gateway terklasifikasi."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def bind_tools(self, _tools):
        return self

    def invoke(self, _messages):
        raise self._exc


class DramaUnificationTests(unittest.TestCase):
    """Memverifikasi Single Source of Truth `drama_recommender/tools.py`, prompt, endpoint Studio, & zero-bias."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._class_tmp = tempfile.TemporaryDirectory()
        cls._base_db = Path(cls._class_tmp.name) / "base_mandarin.db"
        repo_mandarin_db = config.BASE_DIR / "backend" / "mandarin.db"
        if repo_mandarin_db.exists() and repo_mandarin_db.stat().st_size > 100_000:
            shutil.copy2(repo_mandarin_db, cls._base_db)
        else:
            db.init_db(cls._base_db)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._class_tmp.cleanup()

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp_dir.name)
        self.test_db_path = self.tmp_path / "test_mandarin.db"
        self.test_user_db_path = self.tmp_path / "test_app_users.db"

        shutil.copy2(self._base_db, self.test_db_path)

        self._orig_db_path = config.DB_PATH
        self._orig_db_mod_path = db.DB_PATH
        self._orig_user_db_path = config.USER_DB_PATH
        self._orig_jwt_secret = config.JWT_SECRET_KEY

        config.DB_PATH = self.test_db_path
        db.DB_PATH = self.test_db_path
        config.USER_DB_PATH = self.test_user_db_path
        config.JWT_SECRET_KEY = "test-drama-c1-secret-key-hantong-ai-32chars"

        auth.reset_auth_rate_limiter()
        user_db.init_user_db(self.test_user_db_path)

    def tearDown(self) -> None:
        auth.reset_auth_rate_limiter()
        config.DB_PATH = self._orig_db_path
        db.DB_PATH = self._orig_db_mod_path
        config.USER_DB_PATH = self._orig_user_db_path
        config.JWT_SECRET_KEY = self._orig_jwt_secret
        self._tmp_dir.cleanup()

    def _register_and_headers(self, client: TestClient, name: str, email: str) -> dict:
        res = client.post(
            "/api/v1/auth/register",
            json={"name": name, "email": email, "password": "Password123!"},
        )
        self.assertEqual(res.status_code, 201, res.text)
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_1_single_source_of_truth_binding(self) -> None:
        """Test 1: studio._normalize_drama_row menunjuk ke drama_tools.normalize_drama_row & 2.216 baris valid."""
        self.assertIs(studio._normalize_drama_row, drama_tools.normalize_drama_row)

        raw_rows, _ = load_table_rows(
            "dramas",
            columns=drama_tools.DRAMA_COLUMNS,
            limit=5000,
            db_path=self.test_db_path,
        )
        self.assertEqual(len(raw_rows), 2216)

        normalized = [drama_tools.normalize_drama_row(r) for r in raw_rows]
        self.assertTrue(all(item is not None for item in normalized))
        valid_items = [item for item in normalized if item is not None]
        self.assertEqual(len(valid_items), 2216)

        for item in valid_items:
            self.assertTrue(item["title_zh"])
            self.assertIsNotNone(item["rating"])
            self.assertGreater(item["mdl_votes"], 0)
            self.assertGreater(item["episodes"], 0)
            self.assertGreater(item["duration_min"], 0)
            self.assertGreater(item["total_runtime_min"], 0)
            self.assertTrue(item["main_cast"])
            self.assertTrue(item["tags"])

        # Verifikasi 2 pasang homonim sah memiliki _uid terpisah (tidak terhapus salah)
        love_actually = [i for i in valid_items if i["title_en"] == "Love Actually" and i["year"] == 2015]
        youth_2018 = [i for i in valid_items if i["title_en"] == "Youth" and i["year"] == 2018]
        self.assertEqual(len(love_actually), 2)
        self.assertEqual(len({i["_uid"] for i in love_actually}), 2)
        self.assertEqual(len(youth_2018), 2)
        self.assertEqual(len({i["_uid"] for i in youth_2018}), 2)

    def test_2_anti_bias_min_votes_and_airing_filter(self) -> None:
        """Test 2: min_votes=1000 anti-bias ranking & 3 judul airing tersaring secara default."""
        res = drama_tools.query_dramas(
            min_votes=1000,
            sort_by="rating",
            limit=5,
            db_path=self.test_db_path,
        )
        records = res["records"]
        self.assertEqual(len(records), 5)
        ratings = [float(r["rating"]) for r in records]
        self.assertEqual(ratings, sorted(ratings, reverse=True))
        for r in records:
            self.assertGreaterEqual(r["mdl_votes"], 1000)
            self.assertNotEqual(r["status"], "airing")

        # 3 judul airing tidak muncul secara default saat relax_filters=False
        for airing_title in ("The Melody of Love", "The Story Untold", "Live in This Moment"):
            hidden = drama_tools.query_dramas(
                query=airing_title,
                include_airing=False,
                relax_filters=False,
                limit=5,
                db_path=self.test_db_path,
            )
            self.assertEqual(
                [x["title_en"] for x in hidden["records"] if x["title_en"] == airing_title],
                [],
            )
            shown = drama_tools.query_dramas(
                query=airing_title,
                include_airing=True,
                relax_filters=False,
                limit=5,
                db_path=self.test_db_path,
            )
            self.assertIn(airing_title, [x["title_en"] for x in shown["records"]])

    def test_3_time_budget_and_avoid_genre_guard(self) -> None:
        """Test 3: Filter time_budget akurat & Filter Relaxation menjaga avoid_genres tetap terkunci."""
        short_res = drama_tools.query_dramas(
            time_budget="short_series",
            limit=10,
            db_path=self.test_db_path,
        )
        self.assertEqual(len(short_res["records"]), 10)
        for item in short_res["records"]:
            self.assertTrue(
                (item["episodes"] is not None and 2 <= item["episodes"] <= 24)
                or (item["total_runtime_min"] is not None and item["total_runtime_min"] <= 1080)
            )

        mar_res = drama_tools.query_dramas(
            time_budget="marathon",
            limit=10,
            db_path=self.test_db_path,
        )
        self.assertEqual(len(mar_res["records"]), 10)
        for item in mar_res["records"]:
            self.assertTrue(
                (item["episodes"] is not None and item["episodes"] >= 25)
                or (item["total_runtime_min"] is not None and item["total_runtime_min"] > 1080)
            )

        movie_res = drama_tools.query_dramas(
            time_budget="movie",
            limit=5,
            db_path=self.test_db_path,
        )
        self.assertGreaterEqual(len(movie_res["records"]), 1)
        for item in movie_res["records"]:
            self.assertTrue(
                (item["episodes"] is not None and item["episodes"] <= 1)
                or "film" in item["type"].lower()
                or "movie" in item["type"].lower()
            )

        relaxed_res = drama_tools.query_dramas(
            min_rating=9.9,
            genre="Dokumenter Eksperimental",
            avoid_genres=["Romance"],
            relax_filters=True,
            limit=5,
            db_path=self.test_db_path,
        )
        self.assertIsNotNone(relaxed_res["relaxed_notice"])
        self.assertGreater(len(relaxed_res["relaxed_steps"]), 0)
        self.assertGreater(len(relaxed_res["records"]), 0)
        for item in relaxed_res["records"]:
            self.assertNotIn("romance", item["genre"].lower())
            self.assertNotIn("romance", item["tags"].lower())

    def test_4_prompts_no_stale_rule5_and_tool_fields(self) -> None:
        """Test 4: Rule 5 usang terhapus dari prompts.py, @tool memuat kolom EDA, & error LLM dipropagasi."""
        prompt_low = drama_prompts.SYSTEM_PROMPT.lower()
        self.assertNotIn("tidak tersedia di hasil tool", prompt_low)
        self.assertIn("mdl_votes", prompt_low)
        self.assertIn("episodes", prompt_low)
        self.assertIn("duration_min", prompt_low)
        self.assertIn("main_cast", prompt_low)
        self.assertIn("time_budget", prompt_low)

        tool_payload = json.loads(
            drama_tools.search_dramas.invoke({"genre": "Romance", "min_votes": 1000, "limit": 3})
        )
        self.assertEqual(tool_payload["count"], 3)
        for rec in tool_payload["records"]:
            for col in ("episodes", "duration_min", "total_runtime_min", "mdl_votes", "main_cast", "tags"):
                self.assertIn(col, rec)
                self.assertIsNotNone(rec[col])
            self.assertGreaterEqual(rec["mdl_votes"], 1000)

        for exc_cls, msg in (
            (LLMRateLimitError, "429 Rate Limit"),
            (LLMServiceUnavailableError, "503 Unavailable"),
            (LLMConfigurationError, "Missing API Key"),
        ):
            with patch.object(llm_gateway, "get_llm", return_value=_RaiseDirectLLMError(exc_cls(msg))):
                with self.assertRaises(exc_cls):
                    drama_agent.run("Rekomendasikan drama romantis terbaik")

    def test_5_studio_drama_endpoint_e2e(self) -> None:
        """Test 5: Endpoint /api/v1/studio/drama/recommend patuh kontrak frontend & bilingual genre."""
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", side_effect=lambda **_kw: _Always429LLM()),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Drama QA", "drama_c1@hantong.ai")

            res = client.post(
                "/api/v1/studio/drama/recommend",
                headers=headers,
                json={
                    "time_budget": "short_series",
                    "mood": "ringan kampus",
                    "genre": "Romantis",
                    "region": "China",
                    "min_rating": 7.5,
                },
            )
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()
            self.assertIsNone(data["relaxed_notice"])
            self.assertTrue(data["ai_vibe_check"])
            self.assertGreaterEqual(len(data["items"]), 1)
            self.assertLessEqual(len(data["items"]), 3)

            required_frontend_keys = {
                "title",
                "title_en",
                "title_zh",
                "type",
                "genre",
                "region",
                "year",
                "rating",
                "episodes",
                "duration",
                "synopsis",
            }
            additive_eda_keys = {
                "mdl_votes",
                "duration_min",
                "total_runtime_min",
                "main_cast",
                "tags",
                "rating_avg",
            }
            for item in data["items"]:
                self.assertTrue(required_frontend_keys.issubset(item.keys()))
                self.assertTrue(additive_eda_keys.issubset(item.keys()))
                self.assertIsInstance(item["genre"], str)
                self.assertIn("romance", item["genre"].lower())
                self.assertLessEqual(item["episodes"], 24)
                self.assertGreater(item["episodes"], 1)

            avoid_res = client.post(
                "/api/v1/studio/drama/recommend",
                headers=headers,
                json={
                    "time_budget": "any",
                    "mood": "misteri sejarah",
                    "genre": "Dokumenter Eksperimental",
                    "min_rating": 9.9,
                    "avoid_genres": ["Romance"],
                },
            )
            self.assertEqual(avoid_res.status_code, 200, avoid_res.text)
            avoid_data = avoid_res.json()
            self.assertIsNotNone(avoid_data["relaxed_notice"])
            self.assertGreater(len(avoid_data["items"]), 0)
            for item in avoid_data["items"]:
                self.assertNotIn("romance", item["genre"].lower())


if __name__ == "__main__":
    unittest.main()
