"""Tests unifikasi Studio-First Agent 05 (`culinary_menu`) + join `culinary_ingredients` — Fase C2."""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main
from backend.agents.culinary_menu import agent as culinary_agent
from backend.agents.culinary_menu import prompts as culinary_prompts
from backend.agents.culinary_menu import tools as culinary_tools
from backend.api import studio
from backend.core import auth, config, db, llm_gateway, user_db
from backend.core.domain_utils import as_bool, load_table_rows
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


class CulinaryUnificationTests(unittest.TestCase):
    """Memverifikasi Single Source of Truth `culinary_menu/tools.py`, 0-leak diet, & join kesehatan."""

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
        config.JWT_SECRET_KEY = "test-culinary-c2-secret-key-hantong-ai-32chars"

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
        """Test 1: Alias studio menunjuk ke tools.py, prompt terbarukan, & error LLM dipropagasi."""
        self.assertIs(studio._normalize_culinary_row, culinary_tools.normalize_culinary_row)
        self.assertIs(studio._passes_hard_culinary_restrictions, culinary_tools.passes_hard_restrictions)

        prompt_low = culinary_prompts.SYSTEM_PROMPT.lower()
        self.assertIn("culinary_ingredients", prompt_low)
        self.assertIn("not_suitable_for", prompt_low)
        self.assertIn("no_alcohol", prompt_low)
        self.assertIn("no_seafood", prompt_low)
        self.assertIn("price_cny_sim", prompt_low)

        for exc_cls, msg in (
            (LLMRateLimitError, "429 Rate Limit"),
            (LLMServiceUnavailableError, "503 Unavailable"),
            (LLMConfigurationError, "Missing API Key"),
        ):
            with patch.object(llm_gateway, "get_llm", return_value=_RaiseDirectLLMError(exc_cls(msg))):
                with self.assertRaises(exc_cls):
                    culinary_agent.run("Carikan menu halal tanpa babi yang pedas")

    def test_2_zero_leak_all_5_restrictions_including_fase_a_edge_cases(self) -> None:
        """Test 2: Seluruh 3.000 resep lolos audit 0-kebocoran + seluruh celah Fase A tertutup."""
        raw_rows, available_cols = load_table_rows(
            "culinary",
            columns=culinary_tools.CULINARY_COLUMNS,
            limit=5000,
            db_path=self.test_db_path,
        )
        self.assertEqual(len(raw_rows), 3000)
        actual_cols = sorted(available_cols)
        by_id = {str(r.get("recipe_id") or "").strip(): r for r in raw_rows}

        # 1) 28/30+ kasus Pork FN Fase A wajib tertolak oleh no_pork & halal_note menyebut babi
        pork_fn_ids = (
            "CN1482", "CN1509", "CN1589", "CN1544", "CN1845", "CN1405", "CN1710",
            "CN1825", "CN1887", "CN1769", "CN1205", "CN1329", "CN1434", "CN1936",
            "CN2218", "CN2648", "CN1263", "CN1633", "CN1785", "CN2365", "CN2392",
            "CN2521", "CN2603", "CN2675", "CN2852", "CN2885", "CN2895", "CN2913",
        )
        for rid in pork_fn_ids:
            row = by_id[rid]
            norm = culinary_tools.normalize_culinary_row(row, actual_cols)
            self.assertFalse(culinary_tools.passes_hard_restrictions(row, ["no_pork"]), rid)
            self.assertFalse(culinary_tools.passes_hard_restrictions(norm, ["no_pork"]), rid)
            self.assertTrue(norm["contains_pork"], rid)
            self.assertIn("mengandung babi", norm["halal_note"].lower(), rid)
            self.assertNotIn("bebas babi", norm["halal_note"].lower(), rid)

        # Olahan sapi/kambing seperti CN0367 (豆鼓蒸排骨 / 牛排) tidak salah ditandai babi
        for non_pork_id in ("CN0367", "CN0583", "CN1997", "CN2228"):
            self.assertTrue(
                culinary_tools.passes_hard_restrictions(by_id[non_pork_id], ["no_pork"]),
                non_pork_id,
            )

        # 2) Seluruh 10 kasus Alcohol FN Fase A wajib tertolak oleh no_alcohol, sedangkan 下酒菜 aman
        alcohol_fn_ids = (
            "CN0769", "CN0935", "CN1079", "CN1142", "CN1271",
            "CN1456", "CN1839", "CN2096", "CN2341", "CN2523",
        )
        for rid in alcohol_fn_ids:
            row = by_id[rid]
            norm = culinary_tools.normalize_culinary_row(row, actual_cols)
            self.assertFalse(culinary_tools.passes_hard_restrictions(row, ["no_alcohol"]), rid)
            self.assertFalse(culinary_tools.passes_hard_restrictions(norm, ["no_alcohol"]), rid)
            self.assertTrue(norm["contains_alcohol"], rid)

        self.assertTrue(culinary_tools.passes_hard_restrictions(by_id["CN0917"], ["no_alcohol"]))
        self.assertTrue(culinary_tools.passes_hard_restrictions(by_id["CN0621"], ["no_alcohol"]))

        # 3) Kasus Vegetarian FP Fase A (termasuk CN1079 红酒鹅肝) wajib ditolak, NOT_MEAT (杏鲍菇) aman
        veg_fp_ids = ("CN1079", "CN1361", "CN1393", "CN1482", "CN1544", "CN0923", "CN1324", "CN1376", "CN1413")
        for rid in veg_fp_ids:
            row = by_id[rid]
            norm = culinary_tools.normalize_culinary_row(row, actual_cols)
            self.assertFalse(culinary_tools.passes_hard_restrictions(row, ["vegetarian"]), rid)
            self.assertFalse(culinary_tools.passes_hard_restrictions(norm, ["vegetarian"]), rid)

        for safe_veg_id in ("CN2274", "CN2657", "CN2666", "CN2298"):
            row = by_id[safe_veg_id]
            self.assertTrue(culinary_tools.passes_hard_restrictions(row, ["vegetarian"]), safe_veg_id)
            self.assertTrue(culinary_tools.passes_hard_restrictions(row, ["no_seafood"]), safe_veg_id)

        # 4) Verifikasi 0 kebocoran terhadap seluruh 3.000 baris vs kolom boolean CSV
        for row in raw_rows:
            norm = culinary_tools.normalize_culinary_row(row, actual_cols)
            if culinary_tools.passes_hard_restrictions(norm, ["no_pork"]):
                self.assertFalse(as_bool(row.get("contains_pork")))
                self.assertNotEqual(str(row.get("protein_category") or "").strip().lower(), "babi")
            if culinary_tools.passes_hard_restrictions(norm, ["no_alcohol"]):
                self.assertFalse(as_bool(row.get("contains_alcohol")))
            if culinary_tools.passes_hard_restrictions(norm, ["not_spicy"]):
                self.assertFalse(as_bool(row.get("is_spicy")))
            if culinary_tools.passes_hard_restrictions(norm, ["no_seafood"]):
                self.assertNotEqual(str(row.get("protein_category") or "").strip().lower(), "seafood")
            if culinary_tools.passes_hard_restrictions(norm, ["vegetarian"]):
                self.assertNotEqual(str(row.get("is_vegetarian") or "").strip().lower(), "false")

    def test_3_culinary_ingredients_join_coverage_and_health_info(self) -> None:
        """Test 3: Join runtime `culinary_ingredients` >= 80% (~83.67%) & @tool menyertakan info kesehatan."""
        raw_rows, available_cols = load_table_rows(
            "culinary",
            columns=culinary_tools.CULINARY_COLUMNS,
            limit=5000,
            db_path=self.test_db_path,
        )
        actual_cols = sorted(available_cols)
        matched_count = 0
        for r in raw_rows:
            dish = culinary_tools.normalize_culinary_row(r, actual_cols, compute_pinyin=False, attach_health=False)
            culinary_tools.attach_ingredient_health_info(dish, raw_row=r, db_path=self.test_db_path)
            if dish["matched_ingredients_info"]:
                matched_count += 1
                self.assertTrue(dish["not_suitable_for"])
                self.assertTrue(dish["suitable_for"])

        match_rate = matched_count / len(raw_rows)
        self.assertGreaterEqual(match_rate, 0.80, f"Match rate join terlalu rendah: {match_rate:.2%}")
        self.assertEqual(matched_count, 2510)

        tool_res = json.loads(
            culinary_tools.search_culinary.invoke(
                {
                    "flavor": "pedas",
                    "no_pork": True,
                    "no_alcohol": True,
                    "limit": 5,
                }
            )
        )
        self.assertEqual(tool_res["count"], 5)
        self.assertTrue(any(rec.get("not_suitable_for") for rec in tool_res["records"]))
        for rec in tool_res["records"]:
            self.assertTrue(rec.get("pinyin"))
            self.assertFalse(rec.get("contains_pork"))
            self.assertFalse(rec.get("contains_alcohol"))
            self.assertNotIn("mengandung babi", str(rec.get("halal_note", "")).lower())
            self.assertNotIn("料酒", str(rec.get("halal_note", "")))

    def test_4_soft_relaxation_locks_hard_restrictions(self) -> None:
        """Test 4: Filter lunak dilonggarkan dengan notice transparan sementara pantangan keras terkunci 100%."""
        res = culinary_tools.query_culinary_menus(
            taste="pedas",
            ingredient="bahan_fiktif_tidak_ada_xyz",
            restrictions=["no_pork", "no_alcohol", "not_spicy"],
            situation="makan_cepat",
            relax_soft_filters=True,
            limit=5,
            db_path=self.test_db_path,
        )
        self.assertIsNotNone(res["relaxed_notice"])
        self.assertGreaterEqual(len(res["relaxed_steps"]), 2)
        self.assertGreater(len(res["records"]), 0)

        conn = sqlite3.connect(str(self.test_db_path))
        conn.row_factory = sqlite3.Row
        try:
            for item in res["records"]:
                self.assertFalse(item["contains_pork"])
                self.assertFalse(item["contains_alcohol"])
                self.assertTrue(item["pinyin"])
                self.assertNotIn("mengandung babi", item["halal_note"].lower())
                self.assertNotIn("料酒", item["halal_note"])
                db_rows = conn.execute(
                    'SELECT * FROM "culinary" WHERE "dish_name_zh" = ?',
                    (item["dish_zh"],),
                ).fetchall()
                self.assertGreater(len(db_rows), 0)
                self.assertTrue(
                    any(
                        culinary_tools.passes_hard_restrictions(dict(r), ["no_pork", "no_alcohol", "not_spicy"])
                        for r in db_rows
                    )
                )
        finally:
            conn.close()

    def test_5_studio_culinary_endpoint_e2e_with_no_alcohol_and_health(self) -> None:
        """Test 5: POST /api/v1/studio/culinary/decide mendukung `no_alcohol`, kontrak JSON utuh, & info kesehatan."""
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", side_effect=lambda **_kw: _Always429LLM()),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Culinary QA", "culinary_c2@hantong.ai")

            res = client.post(
                "/api/v1/studio/culinary/decide",
                headers=headers,
                json={
                    "situation": "bingung_pilihkan",
                    "taste": "gurih",
                    "restrictions": ["no_pork", "no_alcohol"],
                    "main_ingredient": "tahu",
                },
            )
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()

            required_top = {
                "situation", "taste", "restrictions", "relaxed_notice",
                "safety_note", "primary_dish", "companion_dish",
                "items", "hanzi_extract", "ai_decision_reason",
            }
            self.assertTrue(required_top.issubset(data.keys()))
            self.assertEqual(data["restrictions"], ["no_pork", "no_alcohol"])
            self.assertIsNotNone(data["primary_dish"])
            self.assertGreater(len(data["items"]), 0)

            required_item_keys = {
                "dish_zh", "pinyin", "dish_id", "region",
                "flavor_profile", "main_ingredients", "spicy_level",
                "halal_note", "description_id",
            }
            additive_health_keys = {
                "not_suitable_for", "suitable_for", "nutrition_highlights",
                "prep_time_min", "cooking_method", "contains_pork", "contains_alcohol",
            }

            for dish in data["items"]:
                self.assertTrue(required_item_keys.issubset(dish.keys()))
                self.assertTrue(additive_health_keys.issubset(dish.keys()))
                self.assertTrue(dish["dish_zh"])
                self.assertTrue(dish["pinyin"])
                self.assertFalse(dish["contains_pork"])
                self.assertFalse(dish["contains_alcohol"])
                self.assertNotIn("mengandung babi", dish["halal_note"].lower())
                self.assertNotIn("料酒", dish["halal_note"])

            self.assertTrue(any(d.get("not_suitable_for") for d in data["items"]))
            self.assertTrue(any(d.get("suitable_for") for d in data["items"]))


if __name__ == "__main__":
    unittest.main()
