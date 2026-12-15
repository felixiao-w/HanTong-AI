"""Pengujian keamanan Autentikasi (JWT + PBKDF2 + Rate Limit) dan Persistent Chat Log HanTong AI."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from backend.core import auth, config, db, graph, llm_gateway, user_db
from backend.core.schemas import RouteDecision
from backend.main import app


class _MockGatewayLLM:
    """Mock LLM untuk menguji orkestrasi terproteksi, sliding window history, dan atomicity."""

    def __init__(self, fail_mode: str = ""):
        self.fail_mode = fail_mode

    def bind_tools(self, _tools):
        return _MockBound(self)

    def with_structured_output(self, _schema):
        return _MockRouter(self)

    def invoke(self, _messages):
        if self.fail_mode == "429":
            err = RuntimeError("429 Rate Limit")
            err.status_code = 429
            raise err
        if self.fail_mode == "503":
            err = RuntimeError("503 Service Unavailable")
            err.status_code = 503
            raise err
        return AIMessage(content="Jawaban asisten HanTong AI berbasis data SQLite.")


class _MockBound:
    def __init__(self, parent: _MockGatewayLLM):
        self.parent = parent

    def invoke(self, _messages):
        if self.parent.fail_mode:
            return self.parent.invoke([])
        return AIMessage(content="")


class _MockRouter:
    def __init__(self, parent: _MockGatewayLLM):
        self.parent = parent

    def invoke(self, _messages):
        if self.parent.fail_mode:
            return self.parent.invoke([])
        return RouteDecision(agents=["hsk_quiz"], reasoning="Mock route")


class HanTongAuthAndLogsTests(unittest.TestCase):
    """9 skenario wajib Autentikasi JWT & Persistent Chat Log (app_users.db)."""

    def setUp(self):
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp_dir.name)
        self.test_db_path = self.tmp_path / "test_mandarin.db"
        self.test_user_db_path = self.tmp_path / "test_app_users.db"

        self._orig_db_path = config.DB_PATH
        self._orig_db_mod_path = db.DB_PATH
        self._orig_user_db_path = config.USER_DB_PATH
        self._orig_jwt_secret = config.JWT_SECRET_KEY

        config.DB_PATH = self.test_db_path
        db.DB_PATH = self.test_db_path
        config.USER_DB_PATH = self.test_user_db_path
        config.JWT_SECRET_KEY = "test-secret-key-hantong-ai-minimum-32-chars-ok"

        auth.reset_auth_rate_limiter()
        db.init_db(self.test_db_path)
        user_db.init_user_db(self.test_user_db_path)

    def tearDown(self):
        auth.reset_auth_rate_limiter()
        config.DB_PATH = self._orig_db_path
        db.DB_PATH = self._orig_db_mod_path
        config.USER_DB_PATH = self._orig_user_db_path
        config.JWT_SECRET_KEY = self._orig_jwt_secret
        self._tmp_dir.cleanup()

    def _register_user(
        self,
        client: TestClient,
        name: str,
        email: str,
        password: str = "RahasiaKu123!",
    ) -> dict:
        res = client.post(
            "/api/v1/auth/register",
            json={"name": name, "email": email, "password": password},
        )
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()

    def _assert_auth_cookie_headers(self, response) -> None:
        """Memastikan HttpOnly, SameSite=lax, Path=/ untuk access & Path=/api/v1/auth untuk refresh."""
        set_cookies = response.headers.get_list("set-cookie")
        access_header = next(
            (c for c in set_cookies if c.startswith(f"{config.ACCESS_COOKIE_NAME}=")),
            "",
        )
        refresh_header = next(
            (c for c in set_cookies if c.startswith(f"{config.REFRESH_COOKIE_NAME}=")),
            "",
        )
        self.assertTrue(access_header, f"Access cookie hilang: {set_cookies}")
        self.assertTrue(refresh_header, f"Refresh cookie hilang: {set_cookies}")

        def _attrs(header_val: str) -> set[str]:
            return {part.strip().lower() for part in header_val.split(";")[1:] if part.strip()}

        access_attrs = _attrs(access_header)
        refresh_attrs = _attrs(refresh_header)
        self.assertIn("httponly", access_attrs)
        self.assertIn("samesite=lax", access_attrs)
        self.assertIn("path=/", access_attrs)
        self.assertNotIn("path=/api/v1/auth", access_attrs)

        self.assertIn("httponly", refresh_attrs)
        self.assertIn("samesite=lax", refresh_attrs)
        self.assertIn("path=/api/v1/auth", refresh_attrs)

    def test_1_register_password_hash_and_duplicate_email(self):
        """Test 1: Register sukses 201, PBKDF2 hash di SQLite, duplikat case-insensitive 409, pw pendek 422."""
        with TestClient(app) as client:
            reg = client.post(
                "/api/v1/auth/register",
                json={"name": "Budi Santoso", "email": "Test@Mail.com", "password": "Password123!"},
            )
            self.assertEqual(reg.status_code, 201)
            self._assert_auth_cookie_headers(reg)
            body = reg.json()
            self.assertIn("access_token", body)
            self.assertEqual(body["token_type"], "bearer")
            self.assertEqual(body["user"]["email"], "test@mail.com")
            self.assertNotIn("password_hash", body["user"])

            # Cek langsung di app_users.db bahwa password tersimpan sebagai pbkdf2_sha256$...
            conn = sqlite3.connect(str(self.test_user_db_path))
            try:
                row = conn.execute(
                    "SELECT email, password_hash FROM users WHERE email = ?",
                    ("test@mail.com",),
                ).fetchone()
                self.assertIsNotNone(row)
                self.assertTrue(row[1].startswith("pbkdf2_sha256$600000$"))
                self.assertNotIn("Password123!", row[1])
            finally:
                conn.close()

            # Email sama dengan huruf kapital berbeda -> 409 Conflict
            dup = client.post(
                "/api/v1/auth/register",
                json={"name": "Budi 2", "email": "test@mail.com", "password": "Password123!"},
            )
            self.assertEqual(dup.status_code, 409)

            # Password < 8 char -> 422
            short_pw = client.post(
                "/api/v1/auth/register",
                json={"name": "Pendek", "email": "short@mail.com", "password": "1234567"},
            )
            self.assertEqual(short_pw.status_code, 422)

    def test_2_login_success_and_generic_401_error(self):
        """Test 2: Login benar 200; password salah dan email tidak ada menghasilkan 401 generik identik."""
        with TestClient(app) as client:
            self._register_user(client, "Andi", "andi@hantong.ai", "SecretPass123")

            ok_res = client.post(
                "/api/v1/auth/login",
                json={"email": "ANDI@hantong.ai", "password": "SecretPass123"},
            )
            self.assertEqual(ok_res.status_code, 200)
            self.assertIn("access_token", ok_res.json())

            wrong_pw = client.post(
                "/api/v1/auth/login",
                json={"email": "andi@hantong.ai", "password": "SalahPassword"},
            )
            unknown_email = client.post(
                "/api/v1/auth/login",
                json={"email": "tidakada@hantong.ai", "password": "SecretPass123"},
            )
            self.assertEqual(wrong_pw.status_code, 401)
            self.assertEqual(unknown_email.status_code, 401)
            self.assertEqual(wrong_pw.json()["detail"], unknown_email.json()["detail"])

    def test_3_auth_me_and_token_revocation_on_logout(self):
        """Test 3: /auth/me sukses lalu setelah /auth/logout token sama ditolak 401 di /me & /agent/chat."""
        with TestClient(app) as client:
            reg = self._register_user(client, "Siti", "siti@hantong.ai")
            headers = {"Authorization": f"Bearer {reg['access_token']}"}

            me_ok = client.get("/api/v1/auth/me", headers=headers)
            self.assertEqual(me_ok.status_code, 200)
            self.assertEqual(me_ok.json()["email"], "siti@hantong.ai")

            logout_res = client.post("/api/v1/auth/logout", headers=headers)
            self.assertEqual(logout_res.status_code, 200)

            me_revoked = client.get("/api/v1/auth/me", headers=headers)
            self.assertEqual(me_revoked.status_code, 401)

            chat_revoked = client.post(
                "/api/v1/agent/chat",
                headers=headers,
                json={"message": "Buatkan kuis HSK 1"},
            )
            self.assertEqual(chat_revoked.status_code, 401)

    def test_4_protected_chat_and_public_health_db_stats(self):
        """Test 4: /agent/chat tanpa/invalid token -> 401; /health dan /db/stats tetap publik 200."""
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/v1/health").status_code, 200)
            self.assertEqual(client.get("/api/v1/db/stats").status_code, 200)

            no_auth = client.post("/api/v1/agent/chat", json={"message": "Buatkan kuis HSK 1"})
            self.assertEqual(no_auth.status_code, 401)

            bad_auth = client.post(
                "/api/v1/agent/chat",
                headers={"Authorization": "Bearer token.tidak.valid"},
                json={"message": "Buatkan kuis HSK 1"},
            )
            self.assertEqual(bad_auth.status_code, 401)

    def test_5_auto_create_session_auto_title_and_persistence(self):
        """Test 5: session_id=None membuat sesi otomatis dengan auto-title & menyimpan pesan lengkap."""
        mock_llm = _MockGatewayLLM()
        with (
            patch.object(graph, "get_llm", return_value=mock_llm),
            patch.object(llm_gateway, "get_llm", return_value=mock_llm),
            TestClient(app) as client,
        ):
            reg = self._register_user(client, "Dewi", "dewi@hantong.ai")
            headers = {"Authorization": f"Bearer {reg['access_token']}"}

            long_msg = "Buatkan kuis kosakata HSK 1 lengkap dengan pinyin dan artinya untuk belajar"
            chat_res = client.post(
                "/api/v1/agent/chat",
                headers=headers,
                json={"session_id": None, "message": long_msg},
            )
            self.assertEqual(chat_res.status_code, 200)
            data = chat_res.json()
            session_id = data["session_id"]
            self.assertTrue(session_id)
            self.assertLessEqual(len(data["session_title"]), 50)
            self.assertTrue(data["session_title"].endswith("..."))
            self.assertEqual(data["agents_used"], ["hsk_quiz"])
            self.assertEqual(data["routing_mode"], "python_rule")
            self.assertGreater(len(data["data_references"]), 0)

            sessions_res = client.get("/api/v1/sessions", headers=headers)
            self.assertEqual(sessions_res.status_code, 200)
            self.assertEqual(sessions_res.json()["total"], 1)
            self.assertEqual(sessions_res.json()["sessions"][0]["message_count"], 2)

            msgs_res = client.get(f"/api/v1/sessions/{session_id}/messages", headers=headers)
            self.assertEqual(msgs_res.status_code, 200)
            msgs = msgs_res.json()["messages"]
            self.assertEqual(len(msgs), 2)
            self.assertEqual(msgs[0]["role"], "user")
            self.assertEqual(msgs[0]["content"], long_msg)
            self.assertEqual(msgs[1]["role"], "assistant")
            self.assertEqual(msgs[1]["agents_used"], ["hsk_quiz"])
            self.assertEqual(msgs[1]["routing_mode"], "python_rule")
            self.assertGreater(len(msgs[1]["data_references"]), 0)

    def test_6_server_side_sliding_window_history(self):
        """Test 6: 7 pasang pesan -> giliran ke-8 menyuapkan tepat 10 pesan terakhir secara kronologis ASC."""
        mock_llm = _MockGatewayLLM()
        captured_histories = []

        def _fake_graph_invoke(state):
            captured_histories.append(list(state.get("history", [])))
            return {
                "response": f"Balasan untuk: {state['message']}",
                "agents_used": ["hsk_quiz"],
                "routing_mode": "python_rule",
                "data_references": [{"hanzi": "你好", "_agent": "hsk_quiz", "_table": "hsk_vocab"}],
            }

        with (
            patch.object(graph, "get_llm", return_value=mock_llm),
            patch.object(llm_gateway, "get_llm", return_value=mock_llm),
            patch("backend.main.mandarin_graph.invoke", side_effect=_fake_graph_invoke),
            TestClient(app) as client,
        ):
            reg = self._register_user(client, "Raka", "raka@hantong.ai")
            headers = {"Authorization": f"Bearer {reg['access_token']}"}

            session_id = None
            for idx in range(1, 8):
                res = client.post(
                    "/api/v1/agent/chat",
                    headers=headers,
                    json={
                        "session_id": session_id,
                        "message": f"Pesan giliran {idx}",
                        "history": [{"role": "user", "content": "HISTORY_PALSU_CLIENT"}],
                    },
                )
                self.assertEqual(res.status_code, 200)
                session_id = res.json()["session_id"]

            # Giliran ke-8: harus menerima tepat 10 pesan (giliran 3..7 user+assistant) urutan ASC
            turn8 = client.post(
                "/api/v1/agent/chat",
                headers=headers,
                json={"session_id": session_id, "message": "Pesan giliran 8"},
            )
            self.assertEqual(turn8.status_code, 200)
            history_turn8 = captured_histories[-1]
            self.assertEqual(len(history_turn8), 10)
            expected_contents = []
            for idx in range(3, 8):
                expected_contents.append(f"Pesan giliran {idx}")
                expected_contents.append(f"Balasan untuk: Pesan giliran {idx}")
            self.assertEqual([h["content"] for h in history_turn8], expected_contents)

    def test_7_anti_idor_cross_user_isolation(self):
        """Test 7: User B ditolak 404 pada GET messages, PATCH, DELETE, dan POST /agent/chat milik User A."""
        mock_llm = _MockGatewayLLM()
        with (
            patch.object(graph, "get_llm", return_value=mock_llm),
            patch.object(llm_gateway, "get_llm", return_value=mock_llm),
            TestClient(app) as client,
        ):
            user_a = self._register_user(client, "User A", "usera@hantong.ai")
            user_b = self._register_user(client, "User B", "userb@hantong.ai")
            headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
            headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

            chat_a = client.post(
                "/api/v1/agent/chat",
                headers=headers_a,
                json={"message": "Buatkan kuis kosakata HSK 1"},
            )
            self.assertEqual(chat_a.status_code, 200)
            sid_a = chat_a.json()["session_id"]

            self.assertEqual(
                client.get(f"/api/v1/sessions/{sid_a}/messages", headers=headers_b).status_code,
                404,
            )
            self.assertEqual(
                client.patch(
                    f"/api/v1/sessions/{sid_a}",
                    headers=headers_b,
                    json={"title": "Dibajak B"},
                ).status_code,
                404,
            )
            self.assertEqual(
                client.delete(f"/api/v1/sessions/{sid_a}", headers=headers_b).status_code,
                404,
            )
            self.assertEqual(
                client.post(
                    "/api/v1/agent/chat",
                    headers=headers_b,
                    json={"session_id": sid_a, "message": "Buatkan kuis HSK 1"},
                ).status_code,
                404,
            )

            # Data User A tetap utuh tidak berubah
            check_a = client.get(f"/api/v1/sessions/{sid_a}/messages", headers=headers_a)
            self.assertEqual(check_a.status_code, 200)
            self.assertEqual(len(check_a.json()["messages"]), 2)

    def test_8_atomicity_and_anti_zombie_on_llm_429_and_503(self):
        """Test 8: Saat LLM gagal 429/503, tidak ada sesi kosong atau pesan user yatim tersimpan."""
        with TestClient(app) as client:
            reg = self._register_user(client, "Atom", "atom@hantong.ai")
            headers = {"Authorization": f"Bearer {reg['access_token']}"}

            # 8a. Chat baru (session_id=None) kena 429 -> jumlah sesi di DB tetap 0
            mock_429 = _MockGatewayLLM(fail_mode="429")
            with (
                patch.object(config, "LLM_MAX_RETRIES", 0),
                patch.object(graph, "get_llm", return_value=mock_429),
                patch.object(llm_gateway, "get_llm", return_value=mock_429),
            ):
                res_429 = client.post(
                    "/api/v1/agent/chat",
                    headers=headers,
                    json={"session_id": None, "message": "Buatkan kuis HSK 1"},
                )
            self.assertEqual(res_429.status_code, 429)
            self.assertEqual(client.get("/api/v1/sessions", headers=headers).json()["total"], 0)

            # 8b. Buat sesi valid, lalu kirim chat lanjutan saat LLM kena 503 -> 0 pesan yatim
            created_sess = client.post(
                "/api/v1/sessions",
                headers=headers,
                json={"title": "Sesi Uji 503"},
            )
            self.assertEqual(created_sess.status_code, 201)
            sid = created_sess.json()["id"]

            mock_503 = _MockGatewayLLM(fail_mode="503")
            with (
                patch.object(config, "LLM_MAX_RETRIES", 0),
                patch.object(graph, "get_llm", return_value=mock_503),
                patch.object(llm_gateway, "get_llm", return_value=mock_503),
            ):
                res_503 = client.post(
                    "/api/v1/agent/chat",
                    headers=headers,
                    json={"session_id": sid, "message": "Pesan yang gagal 503"},
                )
            self.assertEqual(res_503.status_code, 503)

            msgs_after = client.get(f"/api/v1/sessions/{sid}/messages", headers=headers).json()["messages"]
            self.assertEqual(msgs_after, [])

    def test_9_session_rename_cascade_delete_and_rate_limiter(self):
        """Test 9: Rename sesi, DELETE cascade ke chat_messages, & AuthRateLimiter (>15 -> 429)."""
        mock_llm = _MockGatewayLLM()
        with (
            patch.object(graph, "get_llm", return_value=mock_llm),
            patch.object(llm_gateway, "get_llm", return_value=mock_llm),
            TestClient(app) as client,
        ):
            reg = self._register_user(client, "Cascade", "cascade@hantong.ai")
            headers = {"Authorization": f"Bearer {reg['access_token']}"}

            chat_res = client.post(
                "/api/v1/agent/chat",
                headers=headers,
                json={"message": "Buatkan kuis HSK 1"},
            )
            self.assertEqual(chat_res.status_code, 200)
            sid = chat_res.json()["session_id"]

            renamed = client.patch(
                f"/api/v1/sessions/{sid}",
                headers=headers,
                json={"title": "Judul Sesi Diperbarui"},
            )
            self.assertEqual(renamed.status_code, 200)
            self.assertEqual(renamed.json()["title"], "Judul Sesi Diperbarui")

            deleted = client.delete(f"/api/v1/sessions/{sid}", headers=headers)
            self.assertEqual(deleted.status_code, 200)

            # Pastikan seluruh pesan ikut terhapus di SQLite (ON DELETE CASCADE)
            conn = sqlite3.connect(str(self.test_user_db_path))
            try:
                cnt = conn.execute(
                    "SELECT COUNT(*) FROM chat_messages WHERE session_id = ?",
                    (sid,),
                ).fetchone()[0]
                self.assertEqual(cnt, 0)
            finally:
                conn.close()

            # Uji Rate Limiter: reset dulu, lalu tembak > 15 percobaan login berurutan
            auth.reset_auth_rate_limiter()
            for _ in range(15):
                r = client.post(
                    "/api/v1/auth/login",
                    json={"email": "cascade@hantong.ai", "password": "SalahPassword"},
                )
                self.assertEqual(r.status_code, 401)

            blocked = client.post(
                "/api/v1/auth/login",
                json={"email": "cascade@hantong.ai", "password": "SalahPassword"},
            )
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("Retry-After", blocked.headers)

    def test_10_auto_seed_demo_account_and_login(self):
        """Test 10: init_user_db() idempotent auto-seed demo@hantong.ai dan login HTTP 200 + JWT valid."""
        # Panggil init_user_db() kedua kali untuk memastikan idempotent tanpa duplikasi
        user_db.init_user_db(self.test_user_db_path)

        conn = sqlite3.connect(str(self.test_user_db_path))
        try:
            count = conn.execute(
                "SELECT COUNT(*) FROM users WHERE email = ?",
                ("demo@hantong.ai",),
            ).fetchone()[0]
            self.assertEqual(count, 1)
        finally:
            conn.close()

        with TestClient(app) as client:
            login_res = client.post(
                "/api/v1/auth/login",
                json={"email": "demo@hantong.ai", "password": "hantong123"},
            )
            self.assertEqual(login_res.status_code, 200, login_res.text)
            payload = login_res.json()
            self.assertIn("access_token", payload)
            self.assertEqual(payload["user"]["email"], "demo@hantong.ai")
            self.assertEqual(payload["user"]["name"], "Demo HanTong")

            me_res = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {payload['access_token']}"},
            )
            self.assertEqual(me_res.status_code, 200)
            self.assertEqual(me_res.json()["email"], "demo@hantong.ai")

    def test_11_httponly_cookie_login_and_auth_without_bearer(self):
        """Test 11: Login menyetel HttpOnly SameSite=lax cookies & /auth/me berhasil 200 tanpa header Bearer."""
        with TestClient(app) as client:
            self._register_user(client, "Cookie User", "cookie@hantong.ai", "Password123!")

            with TestClient(app) as browser_client:
                login_res = browser_client.post(
                    "/api/v1/auth/login",
                    json={"email": "cookie@hantong.ai", "password": "Password123!"},
                )
                self.assertEqual(login_res.status_code, 200, login_res.text)
                self._assert_auth_cookie_headers(login_res)

                raw_refresh = browser_client.cookies.get(config.REFRESH_COOKIE_NAME)
                self.assertTrue(raw_refresh)

                # Pastikan database hanya menyimpan SHA-256 hash, bukan raw token
                conn = sqlite3.connect(str(self.test_user_db_path))
                try:
                    row = conn.execute(
                        "SELECT token_hash FROM refresh_tokens LIMIT 1"
                    ).fetchone()
                    self.assertIsNotNone(row)
                    self.assertNotEqual(row[0], raw_refresh)
                    self.assertEqual(len(row[0]), 64)
                finally:
                    conn.close()

                # Akses /auth/me hanya memakai cookie tanpa Authorization header
                me_res = browser_client.get("/api/v1/auth/me")
                self.assertEqual(me_res.status_code, 200, me_res.text)
                self.assertEqual(me_res.json()["email"], "cookie@hantong.ai")

    def test_12_refresh_token_rotation(self):
        """Test 12: POST /auth/refresh merotasi refresh token & menerbitkan access cookie baru yang valid."""
        with TestClient(app) as client:
            reg = self._register_user(client, "Rotator", "rotate@hantong.ai")
            old_refresh = client.cookies.get(config.REFRESH_COOKIE_NAME)
            old_access = client.cookies.get(config.ACCESS_COOKIE_NAME)
            self.assertTrue(old_refresh)
            self.assertTrue(old_access)

            refresh_res = client.post("/api/v1/auth/refresh")
            self.assertEqual(refresh_res.status_code, 200, refresh_res.text)
            self._assert_auth_cookie_headers(refresh_res)

            body = refresh_res.json()
            self.assertIn("access_token", body)
            self.assertNotEqual(body["access_token"], reg["access_token"])

            new_refresh = client.cookies.get(config.REFRESH_COOKIE_NAME)
            self.assertTrue(new_refresh)
            self.assertNotEqual(new_refresh, old_refresh)

            me_res = client.get("/api/v1/auth/me")
            self.assertEqual(me_res.status_code, 200)
            self.assertEqual(me_res.json()["email"], "rotate@hantong.ai")

    def test_13_refresh_reuse_attack_revokes_entire_family(self):
        """Test 13: Pemakaian ulang refresh token lama (reuse attack) memblokir seluruh family_id."""
        with TestClient(app) as legit_client:
            self._register_user(legit_client, "FamilyGuard", "family@hantong.ai")
            r1 = legit_client.cookies.get(config.REFRESH_COOKIE_NAME)
            self.assertTrue(r1)

            rot = legit_client.post("/api/v1/auth/refresh")
            self.assertEqual(rot.status_code, 200, rot.text)
            r2 = legit_client.cookies.get(config.REFRESH_COOKIE_NAME)
            self.assertTrue(r2)
            self.assertNotEqual(r1, r2)

            # Simulasi pencuri mencoba memakai ulang r1 yang sudah pernah dirotasi
            with TestClient(app) as attacker_client:
                attacker_client.cookies.set(
                    config.REFRESH_COOKIE_NAME,
                    r1,
                    path="/api/v1/auth",
                )
                replay_res = attacker_client.post("/api/v1/auth/refresh")
                self.assertEqual(replay_res.status_code, 401, replay_res.text)
                self.assertIn("dicabut", replay_res.json()["detail"].lower())
                cleared_headers = " ".join(replay_res.headers.get_list("set-cookie")).lower()
                self.assertIn(config.REFRESH_COOKIE_NAME, cleared_headers)

            # Token terbaru milik user sah (r2) dalam family yang sama ikut tercabut
            legit_after = legit_client.post("/api/v1/auth/refresh")
            self.assertEqual(legit_after.status_code, 401, legit_after.text)

    def test_14_logout_clears_cookies_and_revokes_access_and_refresh(self):
        """Test 14: /auth/logout menghapus HttpOnly cookies serta mencabut access & refresh token."""
        with TestClient(app) as client:
            reg = self._register_user(client, "LogoutUser", "logout@hantong.ai")
            access_tok = reg["access_token"]
            refresh_tok = client.cookies.get(config.REFRESH_COOKIE_NAME)
            self.assertTrue(refresh_tok)

            logout_res = client.post("/api/v1/auth/logout")
            self.assertEqual(logout_res.status_code, 200, logout_res.text)

            set_cookies_lower = " ".join(logout_res.headers.get_list("set-cookie")).lower()
            self.assertIn(config.ACCESS_COOKIE_NAME, set_cookies_lower)
            self.assertIn(config.REFRESH_COOKIE_NAME, set_cookies_lower)
            self.assertIn("max-age=0", set_cookies_lower)

            # Cookie session dan Bearer access token lama sama-sama ditolak 401
            self.assertEqual(client.get("/api/v1/auth/me").status_code, 401)
            self.assertEqual(
                client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {access_tok}"},
                ).status_code,
                401,
            )

            # Refresh token lama yang disimpan pencuri sebelum logout juga ditolak 401
            with TestClient(app) as replay_client:
                replay_client.cookies.set(
                    config.REFRESH_COOKIE_NAME,
                    refresh_tok,
                    path="/api/v1/auth",
                )
                self.assertEqual(replay_client.post("/api/v1/auth/refresh").status_code, 401)


if __name__ == "__main__":
    unittest.main()
