"""Regression tests PART 1 — Audit relevansi korpus translator, slot extractor 6 modul, & brand sanitizer."""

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
from backend.agents.sentence_translator import tools as translator_tools
from backend.api import studio
from backend.core import auth, config, db, llm_gateway, user_db
from backend.core.studio_assistant import STUDIO_ASSISTANT_LIMITER


class _Always429LLM:
    """Mock LLM deterministik yang selalu melempar HTTP 429."""

    def bind_tools(self, _tools):
        return self

    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        err = RuntimeError("429 Rate Limit")
        err.status_code = 429  # type: ignore[attr-defined]
        raise err


class _FixedTextLLM:
    """Mock LLM yang mengembalikan teks tetap untuk menguji sanitizer nama brand."""

    def __init__(self, text: str) -> None:
        self._text = text

    def bind_tools(self, _tools):
        return self

    def invoke(self, _messages):
        class _Msg:
            def __init__(self, content: str) -> None:
                self.content = content

        return _Msg(self._text)


class Part1AssistantAndTranslatorAuditTests(unittest.TestCase):
    """Menguji Bug #10 (relevansi korpus), Bug #7 (slot extractor 6 modul), & normalisasi 'HanTong AI'."""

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
        config.JWT_SECRET_KEY = "test-part1-audit-secret-key-hantong-ai-32"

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

    def _register_and_headers(self, client: TestClient, name: str, email: str) -> dict:
        res = client.post(
            "/api/v1/auth/register",
            json={"name": name, "email": email, "password": "Password123!"},
        )
        self.assertEqual(res.status_code, 201, res.text)
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_1_translator_corpus_rejects_unrelated_examples(self) -> None:
        """Test 1: Korpus menolak kalimat acak untuk query langka/absen & tetap relevan untuk query umum."""
        pianxin_res = translator_tools.query_sentences(
            "偏心",
            limit=4,
            db_path=self.test_db_path,
        )
        pianxin_rows = pianxin_res["records"]
        for row in pianxin_rows:
            self.assertIn("偏心", row["mandarin"])
            self.assertNotIn("麻婆豆腐", row["mandarin"])

        pianxin_search = translator_tools.search_corpus_sentences(
            "偏心",
            limit=4,
            db_path=self.test_db_path,
        )
        for row in pianxin_search:
            self.assertIn("偏心", row["mandarin"])

        # Kata CJK pendek yang benar-benar tidak ada di korpus wajib mengembalikan []
        absent_cjk = translator_tools.query_sentences(
            "偏心鬼",
            limit=4,
            db_path=self.test_db_path,
        )
        self.assertEqual(absent_cjk["records"], [])
        self.assertEqual(absent_cjk["total_matches"], 0)

        # Kata Indonesia tidak dikenal wajib mengembalikan [] (0 fallback baris pertama)
        absent_id = translator_tools.query_sentences(
            "zzzzqwertynonexistent",
            limit=4,
            db_path=self.test_db_path,
        )
        self.assertEqual(absent_id["records"], [])
        self.assertEqual(absent_id["total_matches"], 0)

        # Kata umum yang ada di korpus tetap mengembalikan contoh relevan
        nihao = translator_tools.query_sentences("你好", limit=4, db_path=self.test_db_path)
        self.assertGreater(len(nihao["records"]), 0)
        for row in nihao["records"]:
            self.assertIn("你好", row["mandarin"])

        makan = translator_tools.query_sentences("makan", limit=4, db_path=self.test_db_path)
        self.assertGreater(len(makan["records"]), 0)
        for row in makan["records"]:
            self.assertIn("makan", row["indonesian"].lower())

    def test_2_assistant_culinary_snack_quiz_matches_snack_topic(self) -> None:
        """Test 2: Quiz HSK makanan cemilan tidak boleh mengembalikan tim kambing, nasi goreng, atau sup sapi."""
        forbidden_non_snacks = {"清炖羊肉", "酱油炒饭", "西湖牛肉羹"}
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", return_value=_Always429LLM()),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "SnackLearner", "snack@hantong.ai")
            resp = client.post(
                "/api/v1/studio/assistant/chat",
                headers=headers,
                json={
                    "message": "buatkan saya quiz hsk berdasarkan makanan cemilan di china",
                    "active_module": "hsk_quiz",
                    "show_pinyin": True,
                },
            )
            self.assertEqual(resp.status_code, 200, resp.text)
            body = resp.json()
            self.assertEqual(body["status"], "ok")
            self.assertEqual(body["modules_used"], ["culinary_menu", "hsk_quiz"])
            handoff = body["action_handoff"]
            self.assertIsNotNone(handoff)
            self.assertEqual(handoff["type"], "launch_hsk_quiz")
            questions = handoff["payload"]["questions"]
            self.assertGreaterEqual(len(questions), 5)

            for q in questions:
                self.assertNotIn(q["hanzi"], forbidden_non_snacks)
                self.assertIn("cemilan", str(q.get("part_of_speech") or "").lower())
            for bad in forbidden_non_snacks:
                self.assertNotIn(bad, body["reply"])
            self.assertIn("cemilan", body["reply"].lower())

    def test_3_assistant_slot_extraction_across_other_modules(self) -> None:
        """Test 3: Slot extraction akurat pada Drama, Shopping, Hanzi filter, dan HSK."""
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", return_value=_Always429LLM()),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "SlotTester", "slots@hantong.ai")

            # Drama: avoid_genres + min_votes >= 1000 + genre Romance
            d_resp = client.post(
                "/api/v1/studio/assistant/chat",
                headers=headers,
                json={
                    "message": "carikan drama romantis rating tinggi tanpa horor",
                    "active_module": "hsk_quiz",
                    "show_pinyin": True,
                },
            )
            self.assertEqual(d_resp.status_code, 200, d_resp.text)
            d_body = d_resp.json()
            self.assertEqual(d_body["modules_used"], ["drama_recommender"])
            d_payload = d_body["action_handoff"]["payload"]
            self.assertIn("Horror", d_payload["avoid_genres"])
            self.assertGreaterEqual(d_payload["min_votes"], 1000)
            self.assertEqual(d_payload["genre"], "Romance")

            # Shopping: produk di luar katalog ('backpack') terdeteksi jujur
            s_resp = client.post(
                "/api/v1/studio/assistant/chat",
                headers=headers,
                json={
                    "message": "carikan backpack di bawah 200 yuan",
                    "active_module": "hsk_quiz",
                    "show_pinyin": True,
                },
            )
            self.assertEqual(s_resp.status_code, 200, s_resp.text)
            s_body = s_resp.json()
            self.assertEqual(s_body["modules_used"], ["shopping_assistant"])
            s_payload = s_body["action_handoff"]["payload"]
            self.assertEqual(s_payload["keyword"], "backpack")
            self.assertEqual(s_payload["max_budget"], 200.0)
            self.assertTrue(s_payload["not_in_catalog"])
            self.assertIn("katalog", s_body["reply"].lower())

            # Hanzi: filter radikal bahasa Indonesia & batas goresan
            h_resp = client.post(
                "/api/v1/studio/assistant/chat",
                headers=headers,
                json={
                    "message": "cari huruf radikal air goresan di bawah 6",
                    "active_module": "hsk_quiz",
                    "show_pinyin": True,
                },
            )
            self.assertEqual(h_resp.status_code, 200, h_resp.text)
            h_body = h_resp.json()
            self.assertEqual(h_body["modules_used"], ["hanzi_stroke"])
            h_handoff = h_body["action_handoff"]
            self.assertEqual(h_handoff["type"], "open_hanzi_lab")
            h_payload = h_handoff["payload"]
            self.assertEqual(h_payload["radical"], "氵")
            self.assertEqual(h_payload["max_strokes"], 6)
            self.assertTrue(h_payload["characters"])
            self.assertNotEqual(h_payload["characters"], "麻婆豆腐")

            conn = sqlite3.connect(str(self.test_db_path))
            try:
                for ch in h_payload["characters"]:
                    row = conn.execute(
                        "SELECT radical, stroke_count FROM hanzi_strokes WHERE character = ?",
                        (ch,),
                    ).fetchone()
                    self.assertIsNotNone(row, f"Karakter {ch} tidak ditemukan di DB")
                    self.assertEqual(row[0], "氵")
                    self.assertLessEqual(int(row[1]), 6)
            finally:
                conn.close()

            # HSK: level, mode ujian (pinyin terkunci False), POS verb, jumlah soal
            q_resp = client.post(
                "/api/v1/studio/assistant/chat",
                headers=headers,
                json={
                    "message": "buatkan ujian hsk 3 kata kerja 7 soal",
                    "active_module": "drama_recommender",
                    "show_pinyin": True,
                },
            )
            self.assertEqual(q_resp.status_code, 200, q_resp.text)
            q_body = q_resp.json()
            self.assertEqual(q_body["modules_used"], ["hsk_quiz"])
            q_meta = q_body["action_handoff"]["payload"]["session_meta"]
            self.assertEqual(q_meta["level"], "3")
            self.assertEqual(q_meta["mode"], "ujian")
            self.assertFalse(q_meta["show_pinyin"])
            self.assertEqual(len(q_body["action_handoff"]["payload"]["questions"]), 7)

    def test_4_brand_typo_sanitizer(self) -> None:
        """Test 4: Salah eja brand seperti 'Hanjong AI' / 'Hantong Ai' / 'HanJong' dinormalisasi ke 'HanTong AI'."""
        self.assertEqual(studio.normalize_brand_typos("Hanjong AI"), "HanTong AI")
        self.assertEqual(studio.normalize_brand_typos("Hantong Ai"), "HanTong AI")
        self.assertEqual(studio.normalize_brand_typos("han tong ai"), "HanTong AI")
        self.assertEqual(studio.normalize_brand_typos("HanJong"), "HanTong")
        self.assertEqual(studio.normalize_brand_typos("HanTong AI"), "HanTong AI")

        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "BrandTester", "brand@hantong.ai")

            with patch.object(
                llm_gateway,
                "get_llm",
                return_value=_FixedTextLLM("Analisis dari Hanjong AI untuk evaluasi HSK Anda."),
            ):
                eval_resp = client.post(
                    "/api/v1/studio/hsk/evaluate",
                    headers=headers,
                    json={
                        "level": "1",
                        "mode": "latihan",
                        "show_pinyin": True,
                        "duration_seconds": 30,
                        "answers": [
                            {
                                "hanzi": "你好",
                                "pinyin": "nǐ hǎo",
                                "level": "1",
                                "part_of_speech": "ungkapan",
                                "definition": "halo",
                                "user_answer": "halo",
                                "correct_answer": "halo",
                                "is_correct": True,
                            }
                        ],
                    },
                )
                self.assertEqual(eval_resp.status_code, 200, eval_resp.text)
                feedback = eval_resp.json()["ai_feedback"]
                self.assertIn("HanTong AI", feedback)
                self.assertNotIn("hanjong", feedback.lower())

            json_reply = json.dumps(
                {
                    "translated_text": "你好",
                    "pinyin": "nǐ hǎo",
                    "politeness_note": "Saran kesopanan dari Hanjong AI untuk sapaan umum.",
                    "grammar_breakdown": [{"segment": "你好", "role": "Sapaan", "note": "Halo"}],
                },
                ensure_ascii=False,
            )
            with patch.object(llm_gateway, "get_llm", return_value=_FixedTextLLM(json_reply)):
                tr_resp = client.post(
                    "/api/v1/studio/sentence/translate",
                    headers=headers,
                    json={
                        "text": "halo semuanya",
                        "direction": "id_to_zh",
                        "audience": "umum",
                        "show_pinyin": True,
                    },
                )
                self.assertEqual(tr_resp.status_code, 200, tr_resp.text)
                note = tr_resp.json()["politeness_note"]
                self.assertIn("HanTong AI", note)
                self.assertNotIn("hanjong", note.lower())


if __name__ == "__main__":
    unittest.main()
