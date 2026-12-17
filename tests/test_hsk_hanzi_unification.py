"""Uji unifikasi Studio-First Agent 01 (`hsk_quiz`), Agent 03 (`hanzi_stroke`), & Penguncian SSoT 6 Agen (Fase C5)."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main
from backend.agents.culinary_menu import tools as culinary_tools
from backend.agents.drama_recommender import tools as drama_tools
from backend.agents.hanzi_stroke import agent as hanzi_agent
from backend.agents.hanzi_stroke import tools as hanzi_tools
from backend.agents.hsk_quiz import agent as hsk_agent
from backend.agents.hsk_quiz import tools as hsk_tools
from backend.agents.sentence_translator import tools as translator_tools
from backend.agents.shopping_assistant import tools as shopping_tools
from backend.api import studio
from backend.core import auth, config, db, llm_gateway, studio_assistant, user_db
from backend.core.llm_gateway import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceUnavailableError,
)


class _Always429LLM:
    """Mock LLM 429 untuk menguji fallback deterministik Studio tanpa koneksi eksternal."""

    def bind_tools(self, _tools):
        return self

    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        err = RuntimeError("429 Rate Limit")
        err.status_code = 429  # type: ignore[attr-defined]
        raise err


class _RaiseDirectLLMError:
    """Mock LLM yang langsung melempar error terklasifikasi LLMGateway."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def bind_tools(self, _tools):
        return self

    def invoke(self, _messages):
        raise self._exc


class HskHanziUnificationAndAll6SsotTests(unittest.TestCase):
    """Suite uji Fase C5: Unifikasi HSK + Hanzi, kolom EDA penuh, & Lock SSoT 6 Agen."""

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
        config.JWT_SECRET_KEY = "test-c5-hsk-hanzi-secret-key-hantong-ai-32chars"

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

    def test_1_hsk_ssot_binding_and_eda_columns(self) -> None:
        """Test 1: SSoT HSK terikat penuh ke tools.py + kolom EDA (homograph, entry, level_label, Pinyin '/', multi-POS)."""
        self.assertIs(studio._fetch_hsk_pool, hsk_tools.fetch_hsk_pool)
        self.assertIs(studio._find_homograph_notes, hsk_tools.find_homograph_notes)
        self.assertIs(studio._POS_LABEL_MAP, hsk_tools.POS_LABEL_MAP)
        self.assertIs(studio._ALL_POS_LABELS, hsk_tools.ALL_POS_LABELS)
        self.assertIs(studio._short_definition, hsk_tools.short_definition)

        notes = hsk_tools.find_homograph_notes(["会", "为"])
        by_hanzi = {n["hanzi"]: n for n in notes}
        self.assertIn("会", by_hanzi)
        self.assertEqual(by_hanzi["会"]["entries_count"], 2)
        self.assertEqual(by_hanzi["会"]["entries"], ["会1", "会2"])
        self.assertEqual(by_hanzi["会"]["homograph_indices"], ["1", "2"])
        self.assertEqual(by_hanzi["会"]["level_labels"], ["1", "3"])
        self.assertTrue(by_hanzi["会"]["is_homograph"])
        self.assertTrue(by_hanzi["会"]["is_cross_level"])

        self.assertIn("为", by_hanzi)
        self.assertEqual(by_hanzi["为"]["entries_count"], 3)
        self.assertIn("为1", by_hanzi["为"]["entries"])
        self.assertIn("为2", by_hanzi["为"]["entries"])

        cross_only = hsk_tools.find_homograph_notes(["半"])
        self.assertEqual(len(cross_only), 1)
        self.assertIn("1（4）", cross_only[0]["level_labels"])
        self.assertTrue(cross_only[0]["is_cross_level"])
        self.assertFalse(cross_only[0]["is_homograph"])

        self.assertEqual(hsk_tools.find_homograph_notes(["爱"]), [])

        self.assertEqual(hsk_tools.parse_pinyin_variants("shéi/shuí"), ["shéi", "shuí"])
        self.assertEqual(hsk_tools.parse_pinyin_variants("shú/shóu"), ["shú", "shóu"])
        self.assertTrue(hsk_tools.is_multi_pos_tag("数、（副）"))
        self.assertTrue(hsk_tools.is_multi_pos_tag("动、名"))
        self.assertFalse(hsk_tools.is_multi_pos_tag("动"))

        pool, slice_count = hsk_tools.fetch_hsk_pool("1", limit=30)
        self.assertGreater(slice_count, 0)
        self.assertEqual(len(pool), 30)
        for item in pool:
            for key in ("entry", "homograph", "level_label", "source_pdf_page", "is_multi_pos", "pinyin_variants"):
                self.assertIn(key, item)

        vocab_payload = json.loads(hsk_tools.get_hsk_vocab.invoke({"query": "会", "limit": 5}))
        self.assertGreaterEqual(vocab_payload["count"], 2)
        for col in ("homograph", "source_pdf_page", "entry", "level_label"):
            self.assertIn(col, vocab_payload["selected_columns"])
        self.assertEqual(
            [r.get("homograph") for r in vocab_payload["records"][:2]],
            ["1", "2"],
        )

    def test_2_hanzi_ssot_binding_and_all_6_eda_columns(self) -> None:
        """Test 2: SSoT Hanzi terikat penuh di studio & studio_assistant + seluruh 6 kolom EDA ekspos penuh."""
        self.assertIs(studio._split_stroke_steps, hanzi_tools.split_stroke_steps)
        self.assertIs(studio_assistant._split_stroke_steps, hanzi_tools.split_stroke_steps)
        self.assertIs(studio._build_comparison_matrix, hanzi_tools.build_comparison_matrix)
        self.assertIs(studio._normalize_hanzi_card, hanzi_tools.normalize_hanzi_card)

        ma_raw = hanzi_tools.query_hanzi_records("妈", limit=1)
        self.assertEqual(len(ma_raw), 1)
        ma_card = hanzi_tools.normalize_hanzi_card(ma_raw[0], show_pinyin=True)
        self.assertEqual(ma_card["semantic_component"], "女")
        self.assertEqual(ma_card["phonetic_component"], "马")
        self.assertGreater(ma_card["turning_stroke_count"], 0)
        self.assertGreater(ma_card["total_stroke_length"], 0.0)
        self.assertIs(ma_card["is_polyphonic"], False)
        self.assertEqual(ma_card["unicode_block"], "CJK Unified Ideographs")

        ne_tool = json.loads(hanzi_tools.get_hanzi_strokes.invoke({"query": "呢", "limit": 1}))
        for col in (
            "semantic_component",
            "phonetic_component",
            "turning_stroke_count",
            "total_stroke_length",
            "is_polyphonic",
            "unicode_block",
        ):
            self.assertIn(col, ne_tool["selected_columns"])
        ne_card = hanzi_tools.normalize_hanzi_card(ne_tool["records"][0], show_pinyin=True)
        self.assertIs(ne_card["is_polyphonic"], True)
        self.assertEqual(ne_card["semantic_component"], "口")
        self.assertEqual(ne_card["phonetic_component"], "尼")
        self.assertGreater(ne_card["turning_stroke_count"], 0)
        self.assertGreater(ne_card["total_stroke_length"], 0.0)
        self.assertEqual(ne_card["unicode_block"], "CJK Unified Ideographs")

        phono_cards = [
            hanzi_tools.normalize_hanzi_card(r, show_pinyin=True)
            for r in hanzi_tools.query_hanzi_records("请清情", limit=3)
        ]
        matrix_phono = hanzi_tools.build_comparison_matrix(phono_cards)
        self.assertEqual(matrix_phono["characters"], ["请", "清", "情"])
        self.assertEqual(len(matrix_phono["component_diff"]), 3)
        self.assertTrue(
            any("Komponen Makna & Bunyi" in diff for diff in matrix_phono["key_differences"]),
            f"component_diff tidak masuk ke key_differences: {matrix_phono['key_differences']}",
        )

        sim_cards = [
            hanzi_tools.normalize_hanzi_card(r, show_pinyin=True)
            for r in hanzi_tools.query_hanzi_records("大太犬", limit=3)
        ]
        matrix_sim = hanzi_tools.build_comparison_matrix(sim_cards)
        self.assertEqual(matrix_sim["characters"], ["大", "太", "犬"])
        self.assertEqual(len(matrix_sim["radical_diff"]), 3)
        self.assertEqual(len(matrix_sim["first_stroke_diff"]), 3)

    def test_3_studio_hsk_and_hanzi_endpoints_e2e(self) -> None:
        """Test 3: Endpoint /hsk/session, /hsk/evaluate, dan /hanzi/analyze (inspect/compare/filter + structure_type)."""
        mock_429 = _Always429LLM()
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self._base_db)),
            patch.object(llm_gateway, "get_llm", return_value=mock_429),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Phase C5 User", "c5user@hantong.ai")

            sess_res = client.post(
                "/api/v1/studio/hsk/session",
                headers=headers,
                json={"level": "1", "mode": "latihan", "pos_filter": "all", "question_count": 6, "show_pinyin": True},
            )
            self.assertEqual(sess_res.status_code, 200, sess_res.text)
            sess_data = sess_res.json()
            self.assertEqual(len(sess_data["questions"]), 6)
            for q in sess_data["questions"]:
                for base_k in ("id", "question_type", "prompt", "hanzi", "pinyin", "options", "correct_answer"):
                    self.assertIn(base_k, q)
                for eda_k in ("entry", "homograph", "level_label", "is_multi_pos", "pinyin_variants"):
                    self.assertIn(eda_k, q)

            eval_res = client.post(
                "/api/v1/studio/hsk/evaluate",
                headers=headers,
                json={
                    "level": "1",
                    "mode": "latihan",
                    "show_pinyin": True,
                    "duration_seconds": 25,
                    "answers": [
                        {
                            "hanzi": "爱",
                            "pinyin": "ài",
                            "level": "1",
                            "part_of_speech": "动",
                            "definition": "to love",
                            "user_answer": "to love",
                            "correct_answer": "to love",
                            "is_correct": True,
                        },
                        {
                            "hanzi": "会",
                            "pinyin": "huì",
                            "level": "1",
                            "part_of_speech": "动",
                            "definition": "can; to have the skill",
                            "user_answer": "wrong",
                            "correct_answer": "can; to have the skill",
                            "is_correct": False,
                        },
                    ],
                },
            )
            self.assertEqual(eval_res.status_code, 200, eval_res.text)
            eval_data = eval_res.json()
            homo_notes = eval_data["weakness_summary"]["homograph_notes"]
            self.assertEqual(len(homo_notes), 1)
            self.assertEqual(homo_notes[0]["hanzi"], "会")
            self.assertEqual(homo_notes[0]["entries_count"], 2)
            self.assertIn("会1", eval_data["ai_feedback"])

            insp_res = client.post(
                "/api/v1/studio/hanzi/analyze",
                headers=headers,
                json={"mode": "inspect", "characters": "妈呢", "show_pinyin": True},
            )
            self.assertEqual(insp_res.status_code, 200, insp_res.text)
            insp_items = insp_res.json()["items"]
            self.assertEqual([i["character"] for i in insp_items], ["妈", "呢"])
            self.assertEqual(insp_items[0]["semantic_component"], "女")
            self.assertEqual(insp_items[0]["phonetic_component"], "马")
            self.assertIs(insp_items[0]["is_polyphonic"], False)
            self.assertIs(insp_items[1]["is_polyphonic"], True)

            cmp_res = client.post(
                "/api/v1/studio/hanzi/analyze",
                headers=headers,
                json={"mode": "compare", "characters": "请清情", "show_pinyin": True},
            )
            self.assertEqual(cmp_res.status_code, 200, cmp_res.text)
            cmp_matrix = cmp_res.json()["comparison_matrix"]
            self.assertIsNotNone(cmp_matrix)
            self.assertEqual(len(cmp_matrix["component_diff"]), 3)
            self.assertTrue(any("Komponen Makna & Bunyi" in k for k in cmp_matrix["key_differences"]))

            flt_res = client.post(
                "/api/v1/studio/hanzi/analyze",
                headers=headers,
                json={
                    "mode": "filter",
                    "radical": "氵",
                    "structure_type": "Left-Right",
                    "limit": 5,
                    "show_pinyin": True,
                },
            )
            self.assertEqual(flt_res.status_code, 200, flt_res.text)
            flt_items = flt_res.json()["items"]
            self.assertGreater(len(flt_items), 0)
            for card in flt_items:
                self.assertEqual(card["radical"], "氵")
                self.assertIn("Left-Right", card["structure_type"])
                self.assertIn("unicode_block", card)
                self.assertGreater(card["total_stroke_length"], 0.0)

    def test_4_all_6_agents_studio_first_ssot_audit_lock(self) -> None:
        """Test 4: Penguncian Arsitektur 6 Agen — seluruh SSoT studio.py terikat & HSK/Hanzi propagasi error 429/503."""
        # 1. HSK
        self.assertIs(studio._fetch_hsk_pool, hsk_tools.fetch_hsk_pool)
        self.assertIs(studio._find_homograph_notes, hsk_tools.find_homograph_notes)
        self.assertIs(studio._POS_LABEL_MAP, hsk_tools.POS_LABEL_MAP)
        # 2. Translator
        self.assertIs(studio._search_corpus_sentences, translator_tools.search_corpus_sentences)
        # 3. Hanzi
        self.assertIs(studio._build_comparison_matrix, hanzi_tools.build_comparison_matrix)
        self.assertIs(studio._split_stroke_steps, hanzi_tools.split_stroke_steps)
        self.assertIs(studio._normalize_hanzi_card, hanzi_tools.normalize_hanzi_card)
        self.assertIs(studio_assistant._split_stroke_steps, hanzi_tools.split_stroke_steps)
        # 4. Drama
        self.assertIs(studio._normalize_drama_row, drama_tools.normalize_drama_row)
        # 5. Culinary
        self.assertIs(studio._passes_hard_culinary_restrictions, culinary_tools.passes_hard_restrictions)
        self.assertIs(studio._normalize_culinary_row, culinary_tools.normalize_culinary_row)
        # 6. Shopping
        self.assertIs(studio._normalize_product_row, shopping_tools.normalize_product_row)
        self.assertIs(studio._select_budget_bundle, shopping_tools.select_budget_bundle)

        # Error propagation lock pada HSK & Hanzi agents
        for exc_cls, msg in (
            (LLMRateLimitError, "429 Rate Limit"),
            (LLMServiceUnavailableError, "503 Service Unavailable"),
            (LLMConfigurationError, "API key tidak ditemukan"),
        ):
            mock_err = _RaiseDirectLLMError(exc_cls(msg))
            with patch.object(llm_gateway, "get_llm", return_value=mock_err):
                with self.assertRaises(exc_cls):
                    hsk_agent.run("Beri kuis kosakata HSK 1")
                with self.assertRaises(exc_cls):
                    hanzi_agent.run("Bedah goresan karakter 马")


if __name__ == "__main__":
    unittest.main()
