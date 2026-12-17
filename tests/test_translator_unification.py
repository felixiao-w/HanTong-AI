"""Tests unifikasi Studio-First Agent 02 (`sentence_translator`) — Fase C4."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import time
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main
from backend.agents.sentence_translator import agent as translator_agent
from backend.agents.sentence_translator import prompts as translator_prompts
from backend.agents.sentence_translator import tools as translator_tools
from backend.api import studio
from backend.core import auth, config, db, llm_gateway, user_db
from backend.core.domain_utils import normalize_punctuation_stripped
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


class TranslatorUnificationTests(unittest.TestCase):
    """Memverifikasi SSoT `sentence_translator/tools.py`, dedup tanda baca, skrip, kategori, & latensi 72k."""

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
        self.test_user_db_path = self.tmp_path / "test_app_users.db"

        self._orig_db_path = config.DB_PATH
        self._orig_db_mod_path = db.DB_PATH
        self._orig_user_db_path = config.USER_DB_PATH
        self._orig_jwt_secret = config.JWT_SECRET_KEY

        config.DB_PATH = self.test_db_path
        db.DB_PATH = self.test_db_path
        config.USER_DB_PATH = self.test_user_db_path
        config.JWT_SECRET_KEY = "test-translator-c4-secret-key-hantong-ai-32"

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
        """Test 1: Alias studio & agent menunjuk langsung ke sentence_translator/tools.py."""
        self.assertIs(studio._search_corpus_sentences, translator_tools.search_corpus_sentences)
        self.assertIs(translator_agent.remove_duplicate_sentences, translator_tools.dedupe_sentences)

    def test_2_punctuation_dedup_and_grammar_placeholder_filter(self) -> None:
        """Test 2: Dedup tanda baca (一切都好！ vs 一切都好。) & penyaringan placeholder grammar_note."""
        self.assertFalse(
            translator_tools.is_meaningful_grammar_note(translator_tools.PLACEHOLDER_GRAMMAR_NOTE)
        )
        self.assertEqual(
            translator_tools.clean_grammar_note(translator_tools.PLACEHOLDER_GRAMMAR_NOTE),
            "",
        )
        self.assertTrue(
            translator_tools.is_meaningful_grammar_note("【变化：句末“了”】了 menandai perubahan.")
        )

        # Ambil langsung pasangan nyata dari SQLite (一切都好！ dan 一切都好。)
        conn = sqlite3.connect(str(self.test_db_path))
        conn.row_factory = sqlite3.Row
        try:
            real_dups = [
                dict(r)
                for r in conn.execute(
                    'SELECT * FROM "sentences" WHERE TRIM("mandarin") IN (?, ?)',
                    ("一切都好！", "一切都好。"),
                ).fetchall()
            ]
        finally:
            conn.close()

        self.assertEqual(len(real_dups), 2)
        collapsed = translator_tools.dedupe_sentences(real_dups, strip_punctuation=True)
        self.assertEqual(len(collapsed), 1)

        # Uji dedupe memilih baris yang punya grammar_note bermakna dibanding placeholder
        mixed_pair = [
            {
                "mandarin": "我很好！",
                "indonesian": "Saya baik.",
                "grammar_note": translator_tools.PLACEHOLDER_GRAMMAR_NOTE,
            },
            {
                "mandarin": "我很好。",
                "indonesian": "Aku baik-baik saja.",
                "grammar_note": "【“很”＋形容词】很 sering berfungsi sebagai penghubung.",
            },
        ]
        chosen = translator_tools.dedupe_sentences(
            mixed_pair,
            strip_punctuation=True,
            prefer_meaningful_grammar=True,
        )
        self.assertEqual(len(chosen), 1)
        self.assertIn("“很”", chosen[0]["grammar_note"])

    def test_3_multilabel_category_and_script_preference(self) -> None:
        """Test 3: Split multi-label ';' + typo ',', filter kategori + relaxation, & deteksi Simplified vs Traditional."""
        self.assertEqual(
            translator_tools.parse_sentence_categories("Food and Drinks; Time and Date"),
            ["Food and Drinks", "Time and Date"],
        )
        self.assertEqual(
            translator_tools.parse_sentence_categories("Personal Info, Questions"),
            ["Personal Info", "Questions"],
        )

        # Cek statistik kategori memecah multi-label dengan bersih
        stats_payload = json.loads(translator_tools.get_sentences_stats.invoke({"group_by": "category"}))
        cat_names = [g["value"] for g in stats_payload["aggregate"]["groups"]]
        self.assertIn("Daily Conversation", cat_names)
        self.assertIn("Food and Drinks", cat_names)
        self.assertNotIn("Personal Info, Questions", cat_names)

        food_res = translator_tools.query_sentences(
            "makan",
            category="Food and Drinks",
            limit=5,
            db_path=self.test_db_path,
        )
        self.assertIsNone(food_res["relaxed_notice"])
        self.assertGreater(len(food_res["records"]), 0)
        for rec in food_res["records"]:
            self.assertIn("Food and Drinks", rec["categories"])

        relaxed_res = translator_tools.query_sentences(
            "makan",
            category="KategoriEksperimentalTidakAda",
            limit=5,
            relax_filters=True,
            db_path=self.test_db_path,
        )
        self.assertIsNotNone(relaxed_res["relaxed_notice"])
        self.assertGreater(len(relaxed_res["relaxed_steps"]), 0)
        self.assertGreater(len(relaxed_res["records"]), 0)

        self.assertEqual(translator_tools.detect_cjk_script("我该去睡觉了。"), "simplified")
        self.assertEqual(translator_tools.detect_cjk_script("我們試試看！"), "traditional")

        # Uji prefer_script='simplified' menempatkan contoh Simplified di atas Traditional
        pref_res = translator_tools.query_sentences(
            "coba",
            prefer_script="simplified",
            limit=5,
            db_path=self.test_db_path,
        )
        self.assertGreater(len(pref_res["records"]), 0)
        scripts = [r["script_type"] for r in pref_res["records"]]
        if "simplified" in scripts and "traditional" in scripts:
            self.assertLess(scripts.index("simplified"), scripts.index("traditional"))

    def test_4_prompts_social_context_and_error_propagation(self) -> None:
        """Test 4: Prompt memuat panduan Anti-Canggung jujur, relay context terjaga, & error LLM dipropagasi."""
        prompt_low = translator_prompts.SYSTEM_PROMPT.lower()
        self.assertIn("anti-canggung", prompt_low)
        self.assertIn("dosen", prompt_low)
        self.assertIn("teman", prompt_low)
        self.assertIn("tidak", prompt_low)
        self.assertIn("csv", prompt_low)

        for exc_cls, msg in (
            (LLMRateLimitError, "429 Rate Limit"),
            (LLMServiceUnavailableError, "503 Unavailable"),
            (LLMConfigurationError, "Missing API Key"),
        ):
            with patch.object(llm_gateway, "get_llm", return_value=_RaiseDirectLLMError(exc_cls(msg))):
                with self.assertRaises(exc_cls):
                    translator_agent.run("Bagaimana cara memesan makanan dengan sopan?")

        fb_raw = translator_agent._fallback_lookup(
            "Buatkan kalimat untuk hidangan tadi",
            context={"data_references": [{"dish_name_zh": "麻婆豆腐", "_agent": "culinary_menu"}]},
        )
        fb_payload = json.loads(fb_raw)
        self.assertGreater(fb_payload["count"], 0)
        self.assertTrue(any("麻婆豆腐" in str(r.get("mandarin") or "") for r in fb_payload["records"]))

    def test_5_studio_translator_endpoint_e2e_and_latency(self) -> None:
        """Test 5: Latensi retrieval 72k < 0.5s, kontrak JSON utuh, 0 placeholder, & register dosen vs teman."""
        t0 = time.perf_counter()
        examples = translator_tools.search_corpus_sentences(
            "Saya mau makan malam",
            limit=4,
            prefer_script="simplified",
            db_path=self.test_db_path,
        )
        elapsed_s = time.perf_counter() - t0
        self.assertLess(elapsed_s, 0.5, f"Retrieval 72k terlalu lambat: {elapsed_s:.3f}s")
        self.assertGreater(len(examples), 0)

        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", side_effect=lambda **_kw: _Always429LLM()),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Translator QA", "trans_c4@hantong.ai")

            req_keys = {
                "source_text", "direction", "audience", "show_pinyin",
                "translated_text", "pinyin", "hanzi_tokens",
                "politeness_note", "grammar_breakdown", "corpus_examples",
            }
            for audience, expected_marker in (("dosen_atasan", "您"), ("teman", "你")):
                res = client.post(
                    "/api/v1/studio/sentence/translate",
                    headers=headers,
                    json={
                        "text": "Maaf, saya mau tanya jalan ke kampus",
                        "direction": "id_to_zh",
                        "audience": audience,
                        "show_pinyin": True,
                    },
                )
                self.assertEqual(res.status_code, 200, res.text)
                data = res.json()
                self.assertTrue(req_keys.issubset(data.keys()))
                self.assertEqual(data["audience"], audience)
                self.assertIn(expected_marker, data["politeness_note"])
                self.assertTrue(data["translated_text"])
                self.assertTrue(data["pinyin"])
                self.assertGreater(len(data["corpus_examples"]), 0)

                dedup_keys = [
                    normalize_punctuation_stripped(ex["mandarin"])
                    for ex in data["corpus_examples"]
                ]
                self.assertEqual(len(dedup_keys), len(set(dedup_keys)))
                for ex in data["corpus_examples"]:
                    self.assertNotEqual(
                        ex.get("grammar_note", "").strip(),
                        translator_tools.PLACEHOLDER_GRAMMAR_NOTE,
                    )
                    self.assertIn("script_type", ex)


if __name__ == "__main__":
    unittest.main()
