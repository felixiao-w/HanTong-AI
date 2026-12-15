"""Automated tests untuk Smart Deterministic Shared Cache, Anti-PII, Invalidasi, & Private Module History."""

from __future__ import annotations

import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from backend import main
from backend.core import auth, config, db, llm_gateway, studio_cache, user_db


class _CountingMockLLM:
    """Mock LLM yang menghitung setiap panggilan keluar agar cache HIT (0 LLM) terverifikasi."""

    def __init__(self) -> None:
        self.calls = 0

    def bind_tools(self, _tools):
        return self

    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        self.calls += 1
        return AIMessage(content="Ringkasan deterministik terverifikasi dari mock LLM.")


class StudioCacheAndHistoryTests(unittest.TestCase):
    """6 skenario wajib Shared Deterministic Cache + Private Module History (Batch 3B)."""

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
        config.JWT_SECRET_KEY = "test-cache-history-secret-hantong-32chars"

        auth.reset_auth_rate_limiter()
        user_db.init_user_db(self.test_user_db_path)

    def tearDown(self) -> None:
        auth.reset_auth_rate_limiter()
        config.DB_PATH = self._orig_db_path
        db.DB_PATH = self._orig_db_mod_path
        config.USER_DB_PATH = self._orig_user_db_path
        config.JWT_SECRET_KEY = self._orig_jwt_secret
        self._tmp_dir.cleanup()

    def _register_headers(
        self, client: TestClient, name: str, email: str
    ) -> dict[str, str]:
        res = client.post(
            "/api/v1/auth/register",
            json={"name": name, "email": email, "password": "Password123!"},
        )
        self.assertEqual(res.status_code, 201, res.text)
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_1_shared_cache_hit_cross_user_zero_llm_calls(self) -> None:
        """Test 1: Parameter ternormalisasi identik lintas user menghasilkan HIT & 0 panggilan LLM baru."""
        mock_llm = _CountingMockLLM()
        with (
            patch.object(
                main,
                "init_db",
                side_effect=lambda: db.ensure_db_initialized(self.test_db_path),
            ),
            patch.object(llm_gateway, "get_llm", return_value=mock_llm),
            TestClient(main.app) as client,
        ):
            headers_a = self._register_headers(client, "User A", "cache_a@hantong.ai")
            headers_b = self._register_headers(client, "User B", "cache_b@hantong.ai")

            # 1a. Hanzi inspect
            res_hanzi_a = client.post(
                "/api/v1/studio/hanzi/analyze",
                headers=headers_a,
                json={"mode": "inspect", "characters": "麻婆", "show_pinyin": True},
            )
            self.assertEqual(res_hanzi_a.status_code, 200, res_hanzi_a.text)
            self.assertEqual(res_hanzi_a.headers.get("X-Studio-Cache"), "MISS")
            calls_after_hanzi_a = mock_llm.calls
            self.assertEqual(calls_after_hanzi_a, 1)

            res_hanzi_b = client.post(
                "/api/v1/studio/hanzi/analyze",
                headers=headers_b,
                json={"mode": "inspect", "characters": "  麻婆  ", "show_pinyin": True},
            )
            self.assertEqual(res_hanzi_b.status_code, 200, res_hanzi_b.text)
            self.assertEqual(res_hanzi_b.headers.get("X-Studio-Cache"), "HIT")
            self.assertEqual(mock_llm.calls, calls_after_hanzi_a)
            self.assertEqual(res_hanzi_b.json(), res_hanzi_a.json())

            # 1b. Culinary dengan urutan list pantangan berbeda & spasi/kapital berbeda
            res_cul_a = client.post(
                "/api/v1/studio/culinary/decide",
                headers=headers_a,
                json={
                    "situation": "bingung_pilihkan",
                    "taste": "any",
                    "restrictions": ["no_pork", "not_spicy"],
                    "main_ingredient": "  Telur  ",
                },
            )
            self.assertEqual(res_cul_a.status_code, 200, res_cul_a.text)
            self.assertEqual(res_cul_a.headers.get("X-Studio-Cache"), "MISS")
            calls_after_cul_a = mock_llm.calls
            self.assertEqual(calls_after_cul_a, 2)

            res_cul_b = client.post(
                "/api/v1/studio/culinary/decide",
                headers=headers_b,
                json={
                    "situation": "bingung_pilihkan",
                    "taste": "any",
                    "restrictions": ["not_spicy", "no_pork"],
                    "main_ingredient": "telur",
                },
            )
            self.assertEqual(res_cul_b.status_code, 200, res_cul_b.text)
            self.assertEqual(res_cul_b.headers.get("X-Studio-Cache"), "HIT")
            self.assertEqual(mock_llm.calls, calls_after_cul_a)
            self.assertEqual(res_cul_b.json(), res_cul_a.json())

            # Kedua user punya entri riwayat privat masing-masing di modul hanzi & culinary
            hist_a = client.get(
                "/api/v1/studio/history?module=hanzi", headers=headers_a
            )
            hist_b = client.get(
                "/api/v1/studio/history?module=hanzi", headers=headers_b
            )
            self.assertEqual(hist_a.status_code, 200)
            self.assertEqual(hist_b.status_code, 200)
            self.assertEqual(len(hist_a.json()["items"]), 1)
            self.assertEqual(len(hist_b.json()["items"]), 1)
            self.assertNotEqual(
                hist_a.json()["items"][0]["id"], hist_b.json()["items"][0]["id"]
            )

    def test_2_anti_pii_guard_translator_private_only(self) -> None:
        """Test 2: Input ber-PII/panjang di Translator disimpan privat saja & dilarang masuk shared cache."""
        mock_llm = _CountingMockLLM()
        with (
            patch.object(
                main,
                "init_db",
                side_effect=lambda: db.ensure_db_initialized(self.test_db_path),
            ),
            patch.object(llm_gateway, "get_llm", return_value=mock_llm),
            TestClient(main.app) as client,
        ):
            headers_a = self._register_headers(client, "PII User A", "pii_a@hantong.ai")
            headers_b = self._register_headers(client, "PII User B", "pii_b@hantong.ai")

            pii_payload = {
                "text": "Tolong terjemahkan: hubungi saya di budi.rahmat@contoh.id atau 081234567890 ya.",
                "direction": "id_to_zh",
                "audience": "umum",
                "show_pinyin": True,
            }
            long_payload = {
                "text": "Tolong terjemahkan kalimat Mandarin ini untuk latihan percakapan: "
                + ("Saya belajar bahasa Mandarin setiap pagi. " * 5),
                "direction": "id_to_zh",
                "audience": "umum",
                "show_pinyin": True,
            }
            self.assertGreater(len(long_payload["text"]), 180)

            res_a1 = client.post(
                "/api/v1/studio/sentence/translate", headers=headers_a, json=pii_payload
            )
            res_a2 = client.post(
                "/api/v1/studio/sentence/translate", headers=headers_a, json=long_payload
            )
            self.assertEqual(res_a1.status_code, 200, res_a1.text)
            self.assertEqual(res_a2.status_code, 200, res_a2.text)
            self.assertEqual(res_a1.headers.get("X-Studio-Cache"), "MISS")
            self.assertEqual(res_a2.headers.get("X-Studio-Cache"), "MISS")
            self.assertEqual(mock_llm.calls, 2)

            # Pastikan 0 baris masuk ke studio_shared_cache
            conn = sqlite3.connect(str(self.test_user_db_path))
            try:
                cnt = conn.execute(
                    "SELECT COUNT(*) FROM studio_shared_cache"
                ).fetchone()[0]
                self.assertEqual(cnt, 0)
            finally:
                conn.close()

            # Tetap tersimpan di riwayat privat User A
            hist_a = client.get(
                "/api/v1/studio/history?module=translator", headers=headers_a
            )
            self.assertEqual(hist_a.status_code, 200)
            self.assertEqual(len(hist_a.json()["items"]), 2)

            # User B mengirim kalimat identik ber-PII -> tetap MISS & memanggil LLM
            res_b1 = client.post(
                "/api/v1/studio/sentence/translate", headers=headers_b, json=pii_payload
            )
            self.assertEqual(res_b1.status_code, 200, res_b1.text)
            self.assertEqual(res_b1.headers.get("X-Studio-Cache"), "MISS")
            self.assertEqual(mock_llm.calls, 3)

    def test_3_auto_invalidation_on_db_fingerprint_change(self) -> None:
        """Test 3: Perubahan sidik jari mandarin.db otomatis memicu MISS & regenerasi."""
        mock_llm = _CountingMockLLM()
        with (
            patch.object(
                main,
                "init_db",
                side_effect=lambda: db.ensure_db_initialized(self.test_db_path),
            ),
            patch.object(llm_gateway, "get_llm", return_value=mock_llm),
            TestClient(main.app) as client,
        ):
            headers = self._register_headers(client, "FP User", "fp@hantong.ai")
            payload = {"mode": "inspect", "characters": "好", "show_pinyin": True}

            with patch.object(
                studio_cache, "get_knowledge_db_fingerprint", return_value="1000:111111"
            ):
                r1 = client.post(
                    "/api/v1/studio/hanzi/analyze", headers=headers, json=payload
                )
                self.assertEqual(r1.status_code, 200)
                self.assertEqual(r1.headers.get("X-Studio-Cache"), "MISS")
                self.assertEqual(mock_llm.calls, 1)

                r2 = client.post(
                    "/api/v1/studio/hanzi/analyze", headers=headers, json=payload
                )
                self.assertEqual(r2.status_code, 200)
                self.assertEqual(r2.headers.get("X-Studio-Cache"), "HIT")
                self.assertEqual(mock_llm.calls, 1)

            # Simulasikan mandarin.db berubah ukuran/mtime_ns setelah rebuild CSV
            with patch.object(
                studio_cache, "get_knowledge_db_fingerprint", return_value="2048:999999"
            ):
                r3 = client.post(
                    "/api/v1/studio/hanzi/analyze", headers=headers, json=payload
                )
                self.assertEqual(r3.status_code, 200)
                self.assertEqual(r3.headers.get("X-Studio-Cache"), "MISS")
                self.assertEqual(mock_llm.calls, 2)

    def test_4_auto_invalidation_on_ttl_expiry(self) -> None:
        """Test 4: Entri cache dengan expires_at lampau otomatis invalidasi (MISS) & diperbarui."""
        mock_llm = _CountingMockLLM()
        with (
            patch.object(
                main,
                "init_db",
                side_effect=lambda: db.ensure_db_initialized(self.test_db_path),
            ),
            patch.object(llm_gateway, "get_llm", return_value=mock_llm),
            TestClient(main.app) as client,
        ):
            headers = self._register_headers(client, "TTL User", "ttl@hantong.ai")
            payload = {
                "time_budget": "any",
                "mood": "Ringan anti-stres",
                "genre": None,
                "region": None,
                "min_rating": None,
            }

            r1 = client.post(
                "/api/v1/studio/drama/recommend", headers=headers, json=payload
            )
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r1.headers.get("X-Studio-Cache"), "MISS")
            self.assertEqual(mock_llm.calls, 1)

            r2 = client.post(
                "/api/v1/studio/drama/recommend", headers=headers, json=payload
            )
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r2.headers.get("X-Studio-Cache"), "HIT")
            self.assertEqual(mock_llm.calls, 1)

            # Paksa expires_at di SQLite ke masa lampau
            past_iso = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat(
                timespec="microseconds"
            )
            conn = sqlite3.connect(str(self.test_user_db_path))
            try:
                with conn:
                    conn.execute("UPDATE studio_shared_cache SET expires_at = ?", (past_iso,))
            finally:
                conn.close()

            r3 = client.post(
                "/api/v1/studio/drama/recommend", headers=headers, json=payload
            )
            self.assertEqual(r3.status_code, 200)
            self.assertEqual(r3.headers.get("X-Studio-Cache"), "MISS")
            self.assertEqual(mock_llm.calls, 2)

            conn = sqlite3.connect(str(self.test_user_db_path))
            try:
                new_exp = conn.execute(
                    "SELECT expires_at FROM studio_shared_cache LIMIT 1"
                ).fetchone()[0]
                self.assertGreater(new_exp, datetime.now(timezone.utc).isoformat())
            finally:
                conn.close()

    def test_5_hsk_quiz_exempt_from_shared_cache(self) -> None:
        """Test 5: Pembuatan sesi HSK tidak pernah menulis ke studio_shared_cache."""
        with (
            patch.object(
                main,
                "init_db",
                side_effect=lambda: db.ensure_db_initialized(self.test_db_path),
            ),
            TestClient(main.app) as client,
        ):
            headers = self._register_headers(client, "HSK User", "hsk@hantong.ai")

            r1 = client.post(
                "/api/v1/studio/hsk/session",
                headers=headers,
                json={
                    "level": "1",
                    "mode": "latihan",
                    "pos_filter": "all",
                    "question_count": 5,
                    "show_pinyin": True,
                    "focus_weak_words": False,
                },
            )
            self.assertEqual(r1.status_code, 200, r1.text)
            self.assertIsNone(r1.headers.get("X-Studio-Cache"))

            conn = sqlite3.connect(str(self.test_user_db_path))
            try:
                shared_cnt = conn.execute(
                    "SELECT COUNT(*) FROM studio_shared_cache"
                ).fetchone()[0]
                hist_cnt = conn.execute(
                    "SELECT COUNT(*) FROM studio_module_history WHERE module = 'hsk'"
                ).fetchone()[0]
                self.assertEqual(shared_cnt, 0)
                self.assertEqual(hist_cnt, 0)
            finally:
                conn.close()

    def test_6_private_module_history_anti_idor_and_delete(self) -> None:
        """Test 6: Anti-IDOR ketat di GET/DELETE /studio/history; pemilik dapat baca & hapus."""
        mock_llm = _CountingMockLLM()
        with (
            patch.object(
                main,
                "init_db",
                side_effect=lambda: db.ensure_db_initialized(self.test_db_path),
            ),
            patch.object(llm_gateway, "get_llm", return_value=mock_llm),
            TestClient(main.app) as client,
        ):
            headers_a = self._register_headers(client, "Owner A", "owner_a@hantong.ai")
            headers_b = self._register_headers(client, "Other B", "other_b@hantong.ai")

            shop_res = client.post(
                "/api/v1/studio/shopping/advise",
                headers=headers_a,
                json={
                    "mode": "budget_bundle",
                    "max_budget": 150,
                    "priority": "safe_trusted",
                },
            )
            self.assertEqual(shop_res.status_code, 200, shop_res.text)

            list_a = client.get("/api/v1/studio/history", headers=headers_a)
            self.assertEqual(list_a.status_code, 200)
            items_a = list_a.json()["items"]
            self.assertEqual(len(items_a), 1)
            history_id = items_a[0]["id"]

            # User B tidak boleh melihat maupun membaca/menghapus riwayat User A
            list_b = client.get("/api/v1/studio/history", headers=headers_b)
            self.assertEqual(list_b.status_code, 200)
            self.assertEqual(list_b.json()["items"], [])

            get_b = client.get(
                f"/api/v1/studio/history/{history_id}", headers=headers_b
            )
            del_b = client.delete(
                f"/api/v1/studio/history/{history_id}", headers=headers_b
            )
            self.assertEqual(get_b.status_code, 404)
            self.assertEqual(del_b.status_code, 404)

            # User A dapat mengambil detail lengkap lalu menghapusnya (kemudian 404)
            get_a = client.get(
                f"/api/v1/studio/history/{history_id}", headers=headers_a
            )
            self.assertEqual(get_a.status_code, 200)
            detail_a = get_a.json()
            self.assertEqual(detail_a["request"]["max_budget"], 150)
            self.assertEqual(detail_a["response"]["mode"], "budget_bundle")

            del_a = client.delete(
                f"/api/v1/studio/history/{history_id}", headers=headers_a
            )
            self.assertEqual(del_a.status_code, 200)
            self.assertEqual(del_a.json(), {"deleted": True, "id": history_id})

            get_a_after = client.get(
                f"/api/v1/studio/history/{history_id}", headers=headers_a
            )
            self.assertEqual(get_a_after.status_code, 404)


if __name__ == "__main__":
    unittest.main()
