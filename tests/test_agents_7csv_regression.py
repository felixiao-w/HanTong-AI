"""Test regresi Batch B1 & B2 terhadap 7 dataset CSV aktual & 3 agen perbaikan."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main
from backend.agents.culinary_menu.tools import search_culinary
from backend.agents.sentence_translator import agent as sentence_agent
from backend.agents.sentence_translator.tools import search_sentences
from backend.agents.shopping_assistant import agent as shopping_agent
from backend.core import auth, config, db, llm_gateway, user_db
from backend.core.llm_gateway import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceUnavailableError,
)


class _Always429LLM:
    """Mock LLM 429 untuk uji jalur deterministik."""

    def bind_tools(self, _tools):
        return self

    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        err = RuntimeError("429 Rate Limit")
        err.status_code = 429  # type: ignore[attr-defined]
        raise err


class _RaiseDirectLLMError:
    """Mock LLM yang langsung melempar error terklasifikasi dari gateway."""

    def __init__(self, exc: Exception):
        self._exc = exc

    def bind_tools(self, _tools):
        return self

    def invoke(self, _messages):
        raise self._exc


class Agents7CsvRegressionTests(unittest.TestCase):
    """Mengunci perbaikan agent error propagation, dedup, full-scan culinary, anti-IndexError shopping, & 7 CSV."""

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
        self.test_user_db_path = self.tmp_path / "test_app_users.db"

        self._orig_db_path = config.DB_PATH
        self._orig_db_mod_path = db.DB_PATH
        self._orig_user_db_path = config.USER_DB_PATH
        self._orig_jwt_secret = config.JWT_SECRET_KEY

        config.DB_PATH = self._base_db
        db.DB_PATH = self._base_db
        config.USER_DB_PATH = self.test_user_db_path
        config.JWT_SECRET_KEY = "test-regression-secret-key-hantong-ai-32chars"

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

    def test_1_sentence_translator_propagates_llm_errors(self) -> None:
        """Test 1: sentence_translator wajib me-raise ulang LLMRateLimitError & LLMServiceUnavailableError."""
        for exc_cls, msg in (
            (LLMRateLimitError, "429 Rate Limit"),
            (LLMServiceUnavailableError, "503 Service Unavailable"),
            (LLMConfigurationError, "API key tidak ditemukan"),
        ):
            mock_err = _RaiseDirectLLMError(exc_cls(msg))
            with patch.object(llm_gateway, "get_llm", return_value=mock_err):
                with self.assertRaises(exc_cls):
                    sentence_agent.run("Bagaimana cara memesan tahu mapo dalam bahasa Mandarin?")

    def test_2_sentence_translator_dedup_and_relay(self) -> None:
        """Test 2: Deduplikasi duplikat mandarin di remove_duplicate_sentences/tools + context relay di _fallback_lookup."""
        dup_input = [
            {"mandarin": "你好。", "indonesian": "Halo!"},
            {"mandarin": "你好。", "indonesian": "Halo! (duplikat)"},
            {"mandarin": "你 好。", "indonesian": "Halo! (spasi berbeda)"},
            {"mandarin": "谢谢。", "indonesian": "Terima kasih."},
        ]
        deduped = sentence_agent.remove_duplicate_sentences(dup_input)
        self.assertEqual(len(deduped), 2)
        self.assertEqual([r["mandarin"] for r in deduped], ["你好。", "谢谢。"])

        tool_res = json.loads(search_sentences.invoke({"keyword": "你好", "query": "你好", "limit": 10}))
        self.assertGreater(tool_res["count"], 0)
        keys = [re.sub(r"\s+", "", str(r.get("mandarin") or "")) for r in tool_res["records"]]
        self.assertEqual(len(keys), len(set(keys)), "Masih ditemukan duplikat mandarin pada hasil search_sentences")

        fb_raw = sentence_agent._fallback_lookup(
            "Tolong beri contoh kalimat untuk menu tadi",
            context={"data_references": [{"dish_name_zh": "麻婆豆腐", "_agent": "culinary_menu"}]},
        )
        fb_payload = json.loads(fb_raw)
        self.assertGreater(fb_payload["count"], 0)
        self.assertTrue(
            any("麻婆豆腐" in str(r.get("mandarin") or "") for r in fb_payload["records"]),
            "Konteks relay 麻婆豆腐 tidak terbawa ke _fallback_lookup",
        )

    def test_3_culinary_tool_full_scan_and_zero_pork_leak(self) -> None:
        """Test 3: search_culinary memindai seluruh 3.000 baris, mengisi pinyin, dan 0 kebocoran babi."""
        res = json.loads(search_culinary.invoke({"flavor": "pedas", "no_pork": True, "limit": 5}))
        self.assertGreater(res["count"], 0)
        records = res["records"]
        self.assertLessEqual(len(records), 5)

        conn = sqlite3.connect(str(self._base_db))
        conn.row_factory = sqlite3.Row
        try:
            cols = {str(r["name"]) for r in conn.execute('PRAGMA table_info("culinary")').fetchall()}
            zh_col = "dish_name_zh" if "dish_name_zh" in cols else "dish_zh"
            for rec in records:
                dish_name = rec.get("dish_name_zh") or rec.get("dish_zh")
                self.assertTrue(dish_name)
                self.assertTrue(rec.get("pinyin"), f"Pinyin kosong untuk {dish_name}")
                self.assertNotIn("mengandung babi", str(rec.get("halal_note", "")).lower())

                rows = conn.execute(f'SELECT * FROM "culinary" WHERE "{zh_col}" = ?', (dish_name,)).fetchall()
                self.assertGreater(len(rows), 0)
                if "contains_pork" in cols:
                    self.assertTrue(
                        any(str(r["contains_pork"]).strip().lower() not in ("true", "1", "yes") for r in rows)
                    )

            strict_res = json.loads(
                search_culinary.invoke(
                    {
                        "flavor": "pedas",
                        "no_pork": True,
                        "no_alcohol": True,
                        "vegetarian": True,
                        "max_time_min": 30,
                        "limit": 5,
                    }
                )
            )
            self.assertGreater(strict_res["count"], 0)
            for rec in strict_res["records"]:
                self.assertNotIn("mengandung babi", str(rec.get("halal_note", "")).lower())
                self.assertNotIn("料酒", str(rec.get("halal_note", "")))
                self.assertTrue(rec.get("pinyin"))

            ing_cnt = conn.execute('SELECT COUNT(*) FROM "culinary_ingredients"').fetchone()[0]
            self.assertEqual(ing_cnt, 349)
        finally:
            conn.close()

    def test_4_shopping_agent_empty_records_no_index_error(self) -> None:
        """Test 4: shopping_assistant tidak pernah melempar IndexError saat stok In Stock kosong (records=[])."""
        empty_res = {"count": 0, "total_matches": 0, "records": []}
        with patch.object(shopping_agent, "query_products", return_value=empty_res):
            rows = shopping_agent.load_rows()
            compare_state = {
                "message": "bandingkan earbud bluetooth dan kabel usb-c",
                "history": [],
                "context": None,
                "rows": rows,
                "intent": "compare",
                "show_pinyin": True,
                "types": ["蓝牙耳机", "USB-C充电线"],
                "category": "Electronics",
                "ids": [],
            }
            comp_out = shopping_agent._compare(compare_state)
            self.assertIn("belum ada produk dengan stok tersedia", comp_out["content"].lower())

            vocab_state = {
                **compare_state,
                "intent": "vocabulary",
                "types": ["蓝牙耳机"],
            }
            vocab_out = shopping_agent._vocabulary(vocab_state)
            self.assertIn("tidak tersedia", vocab_out["content"].lower())

            agent_out = shopping_agent.run("bandingkan earbud bluetooth dan kabel usb-c")
            self.assertEqual(agent_out["agent"], "shopping_assistant")
            self.assertTrue(agent_out["content"])

    def test_5_studio_7csv_smoke_endpoints(self) -> None:
        """Test 5: Smoke test endpoint /shopping/advise, /drama/recommend, dan /culinary/decide pada 7 CSV asli."""
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self._base_db)),
            patch.object(llm_gateway, "get_llm", side_effect=lambda **_kw: _Always429LLM()),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Regression QA", "reg7csv@hantong.ai")

            shop_res = client.post(
                "/api/v1/studio/shopping/advise",
                headers=headers,
                json={"mode": "budget_bundle", "max_budget": 200, "keyword": "casing", "prioritize_trust": True},
            )
            self.assertEqual(shop_res.status_code, 200, shop_res.text)
            shop_data = shop_res.json()
            self.assertGreater(len(shop_data["items"]), 0)
            self.assertLessEqual(shop_data["bundle_total"], 200.0)
            self.assertAlmostEqual(
                shop_data["remaining_budget"],
                round(200.0 - shop_data["bundle_total"], 2),
                places=2,
            )
            for prod in shop_data["items"]:
                self.assertGreater(prod["price"], 0)
                self.assertTrue(prod["audit_badge"])

            drama_res = client.post(
                "/api/v1/studio/drama/recommend",
                headers=headers,
                json={"available_minutes": 60, "genre": "Romance", "region": "all", "min_rating": 7.5},
            )
            self.assertEqual(drama_res.status_code, 200, drama_res.text)
            drama_data = drama_res.json()
            self.assertGreater(len(drama_data["items"]), 0)
            for dr in drama_data["items"]:
                self.assertTrue(dr.get("title_zh"))
                self.assertIsNotNone(dr.get("rating"))
                self.assertTrue(dr.get("duration"))

            cul_res = client.post(
                "/api/v1/studio/culinary/decide",
                headers=headers,
                json={"situation": "makan_cepat", "taste": "pedas", "restrictions": ["no_pork"]},
            )
            self.assertEqual(cul_res.status_code, 200, cul_res.text)
            cul_data = cul_res.json()
            self.assertGreater(len(cul_data["items"]), 0)
            for dish in cul_data["items"]:
                self.assertTrue(dish.get("dish_zh"))
                self.assertTrue(dish.get("pinyin"))
                self.assertTrue(dish.get("halal_note"))
                self.assertNotIn("mengandung babi", str(dish.get("halal_note", "")).lower())


if __name__ == "__main__":
    unittest.main()
