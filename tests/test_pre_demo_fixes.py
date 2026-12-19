"""Unit & integration tests untuk perbaikan backend pra-demo: multi-genre drama, humanized notice, & kuis tematik."""

from __future__ import annotations

import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main
from backend.agents.drama_recommender.tools import query_dramas
from backend.api import studio
from backend.core import auth, config, db, user_db
from backend.core.studio_assistant import (
    STUDIO_ASSISTANT_LIMITER,
    StudioAssistantChatRequest,
    run_studio_assistant,
)

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


class PreDemoBackendFixesTests(unittest.TestCase):
    """Memverifikasi multi-genre drama, format notice ramah manusia, & rantai kuis drama/shopping."""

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
        self.test_db_path = self._base_db
        self.test_user_db_path = self.tmp_path / "test_pre_demo_users.db"

        self._orig_db_path = config.DB_PATH
        self._orig_db_mod_path = db.DB_PATH
        self._orig_user_db_path = config.USER_DB_PATH
        self._orig_jwt_secret = config.JWT_SECRET_KEY

        config.DB_PATH = self.test_db_path
        db.DB_PATH = self.test_db_path
        config.USER_DB_PATH = self.test_user_db_path
        config.JWT_SECRET_KEY = "test-pre-demo-secret-key-hantong-ai-32"

        STUDIO_ASSISTANT_LIMITER.reset()
        auth.reset_auth_rate_limiter()
        user_db.init_user_db(self.test_user_db_path)

    def tearDown(self) -> None:
        STUDIO_ASSISTANT_LIMITER.reset()
        auth.reset_auth_rate_limiter()
        config.DB_PATH = self._orig_db_path
        db.DB_PATH = self._orig_db_mod_path
        config.USER_DB_PATH = self._orig_user_db_path
        config.JWT_SECRET_KEY = self._orig_jwt_secret
        self._tmp_dir.cleanup()

    def _create_test_user(self, client: TestClient, name: str, email: str) -> tuple[dict, dict]:
        res = client.post(
            "/api/v1/auth/register",
            json={"name": name, "email": email, "password": "Password123!"},
        )
        self.assertEqual(res.status_code, 201, res.text)
        data = res.json()
        return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]

    def test_1_drama_multi_genre_filter_and_relaxation(self) -> None:
        """Multi-genre AND filter, relaksasi ALL -> ANY dengan avoid_genres terkunci, & endpoint /drama/recommend."""
        strict_res = query_dramas(
            genres=["Romance", "Comedy"],
            relax_filters=True,
            limit=10,
            db_path=self.test_db_path,
        )
        self.assertIsNone(strict_res["relaxed_notice"])
        self.assertGreater(len(strict_res["records"]), 0)
        for rec in strict_res["records"]:
            hay = f"{rec.get('genre', '')} {rec.get('genres', '')} {rec.get('tags', '')}".lower()
            self.assertIn("romance", hay, rec.get("title"))
            self.assertIn("comedy", hay, rec.get("title"))

        relaxed_res = query_dramas(
            genres=["Romance", "Sci-Fi", "Horror"],
            avoid_genres=["Horror", "Thriller"],
            min_votes=1000,
            min_rating=8.0,
            relax_filters=True,
            limit=10,
            db_path=self.test_db_path,
        )
        notice = relaxed_res["relaxed_notice"] or ""
        self.assertTrue(notice)
        self.assertGreater(len(relaxed_res["records"]), 0)
        self.assertIn("kombinasi semua genre", notice.lower())
        for raw_code in ("min_rating>=", "min_votes>=", "avoid_genres=", "time_budget="):
            self.assertNotIn(raw_code, notice)
        for rec in relaxed_res["records"]:
            genre_low = f"{rec.get('genre', '')} {rec.get('tags', '')}".lower()
            self.assertNotIn("horror", genre_low, rec.get("title"))
            self.assertNotIn("thriller", genre_low, rec.get("title"))

        # Verifikasi endpoint HTTP menerima field `genres`
        with (
            TestClient(main.app) as client,
            patch.object(studio, "_call_llm_text", side_effect=lambda *args, fallback="", **kwargs: fallback),
        ):
            headers, _ = self._create_test_user(client, "Drama Tester", "drama.tester@hantong.test")
            api_res = client.post(
                "/api/v1/studio/drama/recommend",
                headers=headers,
                json={"genres": ["Romance", "Comedy"], "time_budget": "any"},
            )
            self.assertEqual(api_res.status_code, 200, api_res.text)
            payload = api_res.json()
            self.assertGreater(len(payload["items"]), 0)
            self.assertIsNone(payload["relaxed_notice"])
            for item in payload["items"]:
                hay = f"{item.get('genre', '')} {item.get('tags', '')}".lower()
                self.assertIn("romance", hay)
                self.assertIn("comedy", hay)

    def test_2_assistant_drama_quiz_chain_handles_2026_romance_honestly(self) -> None:
        """Asisten merutekan kuis film romantis Desember 2026 ke drama_recommender -> hsk_quiz secara jujur."""
        with TestClient(main.app) as client:
            _, user = self._create_test_user(client, "Quiz Drama User", "quiz.drama@hantong.test")
            res = run_studio_assistant(
                StudioAssistantChatRequest(
                    message="saya ingin quiz mengenai 5 top film romantis yang ada di pasaran sekarang 2026 desember",
                    show_pinyin=True,
                ),
                current_user=user,
            )

        self.assertEqual(res.status, "ok")
        self.assertEqual(res.modules_used, ["drama_recommender", "hsk_quiz"])
        self.assertIsNotNone(res.action_handoff)
        handoff = res.action_handoff
        assert handoff is not None
        self.assertEqual(handoff.type, "launch_hsk_quiz")
        self.assertEqual(handoff.target_tab, "hsk")

        questions = handoff.payload["questions"]
        self.assertEqual(len(questions), 5)
        for q in questions:
            self.assertEqual(len(q["options"]), 4)
            self.assertEqual(len(set(q["options"])), 4)
            self.assertIn(q["correct_answer"], q["options"])
            self.assertTrue(_CJK_RE.search(q["hanzi"]), q["hanzi"])
            self.assertTrue(q["pinyin"].strip())
            self.assertTrue(str(q["part_of_speech"]).startswith("Tontonan"))

        reply_low = res.reply.lower()
        self.assertIn("katalog", reply_low)
        self.assertTrue(
            "tidak mencakup" in reply_low or "real-time" in reply_low or "desember 2026" in reply_low,
            res.reply,
        )

    def test_3_assistant_shopping_quiz_chain(self) -> None:
        """Asisten merutekan kuis kosakata produk elektronik ke shopping_assistant -> hsk_quiz."""
        with TestClient(main.app) as client:
            _, user = self._create_test_user(client, "Quiz Shop User", "quiz.shop@hantong.test")
            res = run_studio_assistant(
                StudioAssistantChatRequest(
                    message="buatkan quiz 5 soal kosakata produk elektronik",
                    show_pinyin=True,
                ),
                current_user=user,
            )

        self.assertEqual(res.status, "ok")
        self.assertEqual(res.modules_used, ["shopping_assistant", "hsk_quiz"])
        self.assertIsNotNone(res.action_handoff)
        handoff = res.action_handoff
        assert handoff is not None
        self.assertEqual(handoff.type, "launch_hsk_quiz")
        self.assertEqual(handoff.target_tab, "hsk")

        questions = handoff.payload["questions"]
        self.assertEqual(len(questions), 5)
        seen_hanzi = set()
        for q in questions:
            self.assertEqual(len(q["options"]), 4)
            self.assertEqual(len(set(q["options"])), 4)
            self.assertIn(q["correct_answer"], q["options"])
            self.assertTrue(_CJK_RE.search(q["hanzi"]), q["hanzi"])
            self.assertNotIn(q["hanzi"], seen_hanzi)
            seen_hanzi.add(q["hanzi"])
            self.assertTrue(q["pinyin"].strip())
            self.assertTrue(str(q["part_of_speech"]).startswith("Belanja"))

    def test_4_stale_recipes_and_active_hsk_module_never_override_drama_quiz_chain(self) -> None:
        """Resep usang ['hsk_quiz'] atau terbalik ['hsk_quiz', 'drama_recommender'] + active_module='hsk_quiz' tidak boleh menimpa rute drama->hsk."""
        user_db.upsert_shared_workflow_recipe(
            intent_tags=["kuis_hsk", "rekomendasi_drama"],
            pipeline=["hsk_quiz"],
            slot_keys=["hsk_level", "question_count", "time_budget", "mood"],
            db_path=self.test_user_db_path,
        )
        user_db.upsert_shared_workflow_recipe(
            intent_tags=["kuis_hsk", "rekomendasi_drama"],
            pipeline=["hsk_quiz", "drama_recommender"],
            slot_keys=["hsk_level", "question_count", "time_budget", "mood"],
            db_path=self.test_user_db_path,
        )

        prompt = "saya ingin quiz mengenai 5 top film romantis yang ada di pasaran sekarang 2026 desember"
        with TestClient(main.app) as client:
            _, user = self._create_test_user(client, "Stale Recipe User", "stale.recipe@hantong.test")
            for active_mod in ("hsk_quiz", None, "drama_recommender"):
                STUDIO_ASSISTANT_LIMITER.reset()
                res = run_studio_assistant(
                    StudioAssistantChatRequest(
                        message=prompt,
                        active_module=active_mod,
                        show_pinyin=True,
                    ),
                    current_user=user,
                )
                self.assertEqual(res.status, "ok")
                self.assertEqual(res.modules_used, ["drama_recommender", "hsk_quiz"], active_mod)
                self.assertIsNotNone(res.action_handoff)
                assert res.action_handoff is not None
                self.assertEqual(res.action_handoff.type, "launch_hsk_quiz")
                self.assertEqual(res.action_handoff.target_tab, "hsk")
                questions = res.action_handoff.payload["questions"]
                self.assertEqual(len(questions), 5)
                for q in questions:
                    self.assertTrue(str(q["part_of_speech"]).startswith("Tontonan"))
                self.assertIn("katalog", res.reply.lower())


if __name__ == "__main__":
    unittest.main()
