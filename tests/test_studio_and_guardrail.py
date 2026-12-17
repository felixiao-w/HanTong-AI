"""Pengujian terintegrasi 6-Module Interactive Studio, Guardrail Domain, Anti-IDOR, dan Skema Dinamis."""

import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main
from backend.core import auth, config, db, graph, llm_gateway, user_db
from backend.core.guardrail import check_domain_scope
from backend.core.schemas import GraphState


class _Always429LLM:
    """Mock LLM yang selalu melempar HTTP 429 untuk menguji deterministic guardrail & graceful fallback."""

    def __init__(self):
        self.calls = 0

    def bind_tools(self, _tools):
        return self

    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        self.calls += 1
        err = RuntimeError("429 Rate Limit")
        err.status_code = 429
        raise err


class StudioAndGuardrailTests(unittest.TestCase):
    """Suite uji Studio Interactive Endpoints, Guardrail, Progress Tracking, dan Skema Dinamis."""

    @classmethod
    def setUpClass(cls):
        cls._class_tmp = tempfile.TemporaryDirectory()
        cls._base_db = Path(cls._class_tmp.name) / "base_mandarin.db"
        repo_mandarin_db = config.BASE_DIR / "backend" / "mandarin.db"
        if repo_mandarin_db.exists() and repo_mandarin_db.stat().st_size > 100_000:
            shutil.copy2(repo_mandarin_db, cls._base_db)
        else:
            db.init_db(cls._base_db)

    @classmethod
    def tearDownClass(cls):
        cls._class_tmp.cleanup()

    def setUp(self):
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
        config.JWT_SECRET_KEY = "test-studio-secret-key-hantong-ai-min-32-chars"

        auth.reset_auth_rate_limiter()
        user_db.init_user_db(self.test_user_db_path)

    def tearDown(self):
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

    def test_1_guardrail_domain_scope_and_graph_zero_llm(self):
        """Test 1: check_domain_scope menolak Python/kalkulus/politik/resep non-Tiongkok dengan 0 LLM calls."""
        rejected_prompts = [
            "Buatkan kode Python untuk sorting array dengan cepat",
            "Hitung integral dari x^2 + 3x dx menggunakan rumus kalkulus",
            "Jelaskan hukum Newton dalam fisika dan stoikiometri kimia",
            "Bagaimana berita politik pemilu presiden hari ini?",
            "Berikan resep rendang Padang dan pasta carbonara",
        ]
        for prompt in rejected_prompts:
            allowed, msg = check_domain_scope(prompt)
            self.assertFalse(allowed, f"Seharusnya ditolak: {prompt}")
            self.assertIn("HSK", msg)
            self.assertIn("Hanzi", msg)

        allowed_prompts = [
            "Buatkan kuis kosakata HSK 3",
            "Bedah goresan dan radikal dari 麻婆豆腐",
            "Terjemahkan kalimat memesan makanan ke Mandarin",
            "Rekomendasikan drama Tiongkok romantis",
            "Makanan Tiongkok yang tidak pedas dan halal",
            "Cari produk headset di Taobao dengan budget 200 yuan",
            "你好，请问菜单在哪里？",
        ]
        for prompt in allowed_prompts:
            allowed, msg = check_domain_scope(prompt)
            self.assertTrue(allowed, f"Seharusnya diizinkan: {prompt}")
            self.assertEqual(msg, "")

        # Integrasi graph.py: prompt coding ditolak di Supervisor dengan 0 panggilan LLM
        mock_429 = _Always429LLM()
        state: GraphState = {
            "message": "Buatkan kode Python binary search dan jelaskan JavaScript",
            "session_id": "s1",
            "history": [],
            "route": [],
            "routing_mode": "python_rule",
            "agents_used": [],
            "results": {},
            "data_references": [],
            "response": "",
        }
        with (
            patch.object(graph, "get_llm", return_value=mock_429),
            patch.object(llm_gateway, "get_llm", return_value=mock_429),
        ):
            out = graph.mandarin_graph.invoke(state)
        self.assertEqual(mock_429.calls, 0)
        self.assertEqual(out["agents_used"], [])
        self.assertIn("6 modul resmi", out["response"])

    def test_2_studio_requires_jwt_auth(self):
        """Test 2: Seluruh endpoint Studio terproteksi JWT (401 tanpa Authorization header)."""
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            TestClient(main.app) as client,
        ):
            self.assertEqual(client.get("/api/v1/studio/hsk/progress").status_code, 401)
            self.assertEqual(
                client.post("/api/v1/studio/hsk/session", json={"level": "1"}).status_code,
                401,
            )
            self.assertEqual(
                client.post("/api/v1/studio/hanzi/analyze", json={"mode": "inspect", "characters": "好"}).status_code,
                401,
            )

    def test_3_hsk_session_latihan_and_ujian_normalization(self):
        """Test 3: /hsk/session untuk HSK 1 (latihan) & HSK 8 -> '7-9' (ujian paksa show_pinyin=False)."""
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "HSK Learner", "hsk@hantong.ai")

            res1 = client.post(
                "/api/v1/studio/hsk/session",
                headers=headers,
                json={
                    "level": "1",
                    "mode": "latihan",
                    "pos_filter": "all",
                    "question_count": 5,
                    "show_pinyin": True,
                },
            )
            self.assertEqual(res1.status_code, 200, res1.text)
            data1 = res1.json()
            self.assertEqual(data1["session_meta"]["level"], "1")
            self.assertEqual(data1["session_meta"]["mode"], "latihan")
            self.assertTrue(data1["session_meta"]["show_pinyin"])
            self.assertIsNone(data1["session_meta"]["time_limit_seconds"])
            self.assertEqual(len(data1["questions"]), 5)
            for q in data1["questions"]:
                self.assertEqual(len(q["options"]), 4)
                self.assertEqual(len(set(q["options"])), 4)
                self.assertIn(q["correct_answer"], q["options"])

            # Mode ujian untuk level "8" -> "7-9", show_pinyin dipaksa False meski client kirim True
            res8 = client.post(
                "/api/v1/studio/hsk/session",
                headers=headers,
                json={
                    "level": "8",
                    "mode": "ujian",
                    "pos_filter": "verb",
                    "question_count": 6,
                    "show_pinyin": True,
                },
            )
            self.assertEqual(res8.status_code, 200, res8.text)
            data8 = res8.json()
            self.assertEqual(data8["session_meta"]["level"], "7-9")
            self.assertEqual(data8["session_meta"]["mode"], "ujian")
            self.assertFalse(data8["session_meta"]["show_pinyin"])
            self.assertGreater(data8["session_meta"]["time_limit_seconds"], 0)
            self.assertEqual(len(data8["questions"]), 6)
            for q in data8["questions"]:
                self.assertEqual(len(q["options"]), 4)
                self.assertIn(q["correct_answer"], q["options"])
                if q["pinyin"]:
                    self.assertNotIn(q["pinyin"], q["prompt"])
                    self.assertNotIn(q["pinyin"], q["hint"] or "")

    def test_4_hsk_evaluate_progress_weak_words_and_anti_idor(self):
        """Test 4: /hsk/evaluate & /hsk/progress menyimpan skor, kelola kata lemah, dan anti-IDOR."""
        mock_429 = _Always429LLM()
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", return_value=mock_429),
            TestClient(main.app) as client,
        ):
            headers_a = self._register_and_headers(client, "Siswa A", "siswaa@hantong.ai")
            headers_b = self._register_and_headers(client, "Siswa B", "siswab@hantong.ai")

            eval1 = client.post(
                "/api/v1/studio/hsk/evaluate",
                headers=headers_a,
                json={
                    "level": "1",
                    "mode": "kuis",
                    "show_pinyin": True,
                    "duration_seconds": 45,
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
                            "hanzi": "本",
                            "pinyin": "běn",
                            "level": "1",
                            "part_of_speech": "量",
                            "definition": "root; measure word for books",
                            "user_answer": "to eat",
                            "correct_answer": "root; measure word for books",
                            "is_correct": False,
                        },
                        {
                            "hanzi": "点",
                            "pinyin": "diǎn",
                            "level": "1",
                            "part_of_speech": "量",
                            "definition": "to order; dot",
                            "user_answer": "to drink",
                            "correct_answer": "to order; dot",
                            "is_correct": False,
                        },
                    ],
                },
            )
            self.assertEqual(eval1.status_code, 200, eval1.text)
            e1_data = eval1.json()
            self.assertEqual(e1_data["correct_count"], 1)
            self.assertEqual(e1_data["wrong_count"], 2)
            self.assertEqual(e1_data["total_questions"], 3)
            self.assertAlmostEqual(e1_data["score_percent"], 33.33, places=2)
            self.assertTrue(len(e1_data["ai_feedback"]) > 10)

            # Jawab '点' salah sekali lagi dan '本' benar -> '点' wrong_count=2, '本' terhapus
            eval2 = client.post(
                "/api/v1/studio/hsk/evaluate",
                headers=headers_a,
                json={
                    "level": "1",
                    "mode": "latihan",
                    "show_pinyin": True,
                    "duration_seconds": 30,
                    "answers": [
                        {
                            "hanzi": "本",
                            "pinyin": "běn",
                            "level": "1",
                            "part_of_speech": "量",
                            "definition": "root; measure word for books",
                            "user_answer": "root; measure word for books",
                            "correct_answer": "root; measure word for books",
                            "is_correct": True,
                        },
                        {
                            "hanzi": "点",
                            "pinyin": "diǎn",
                            "level": "1",
                            "part_of_speech": "量",
                            "definition": "to order; dot",
                            "user_answer": "wrong",
                            "correct_answer": "to order; dot",
                            "is_correct": False,
                        },
                    ],
                },
            )
            self.assertEqual(eval2.status_code, 200, eval2.text)

            prog_a = client.get("/api/v1/studio/hsk/progress", headers=headers_a)
            self.assertEqual(prog_a.status_code, 200)
            pa = prog_a.json()
            self.assertEqual(pa["stats"]["total_attempts"], 2)
            self.assertEqual(pa["stats"]["best_score"], 50.0)
            weak_map = {w["hanzi"]: w["wrong_count"] for w in pa["weak_words"]}
            self.assertEqual(weak_map.get("点"), 2)
            self.assertNotIn("本", weak_map)

            # Anti-IDOR: User B tidak boleh melihat progress maupun kata lemah milik User A
            prog_b = client.get("/api/v1/studio/hsk/progress", headers=headers_b)
            self.assertEqual(prog_b.status_code, 200)
            pb = prog_b.json()
            self.assertEqual(pb["stats"]["total_attempts"], 0)
            self.assertEqual(pb["recent_attempts"], [])
            self.assertEqual(pb["weak_words"], [])

            # focus_weak_words=True memprioritaskan '点' untuk User A
            focus_res = client.post(
                "/api/v1/studio/hsk/session",
                headers=headers_a,
                json={
                    "level": "1",
                    "mode": "latihan",
                    "question_count": 5,
                    "show_pinyin": True,
                    "focus_weak_words": True,
                },
            )
            self.assertEqual(focus_res.status_code, 200)
            self.assertIn("点", [q["hanzi"] for q in focus_res.json()["questions"]])

    def test_5_hanzi_analyze_compare_inspect_and_filter(self):
        """Test 5: /hanzi/analyze mode 'compare' ('大太犬'), 'inspect', dan 'filter' dari 9.512 data asli."""
        mock_429 = _Always429LLM()
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", return_value=mock_429),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Hanzi User", "hanzi@hantong.ai")

            cmp_res = client.post(
                "/api/v1/studio/hanzi/analyze",
                headers=headers,
                json={"mode": "compare", "characters": "大太犬", "show_pinyin": True},
            )
            self.assertEqual(cmp_res.status_code, 200, cmp_res.text)
            cmp_data = cmp_res.json()
            self.assertEqual([i["character"] for i in cmp_data["items"]], ["大", "太", "犬"])
            matrix = cmp_data["comparison_matrix"]
            self.assertIsNotNone(matrix)
            self.assertEqual(matrix["characters"], ["大", "太", "犬"])
            self.assertTrue(len(matrix["radical_diff"]) == 3)
            self.assertTrue(len(matrix["stroke_count_diff"]) == 3)
            self.assertTrue(len(matrix["structure_ids_diff"]) == 3)
            self.assertTrue(len(matrix["first_stroke_diff"]) == 3)
            self.assertTrue(matrix["ai_memory_tip"])

            insp_res = client.post(
                "/api/v1/studio/hanzi/analyze",
                headers=headers,
                json={"mode": "inspect", "characters": "麻婆豆腐"},
            )
            self.assertEqual(insp_res.status_code, 200, insp_res.text)
            insp_items = insp_res.json()["items"]
            self.assertEqual([i["character"] for i in insp_items], ["麻", "婆", "豆", "腐"])
            self.assertGreater(len(insp_items[0]["stroke_steps"]), 0)
            self.assertEqual(insp_items[0]["stroke_steps"][0]["step"], 1)

            flt_res = client.post(
                "/api/v1/studio/hanzi/analyze",
                headers=headers,
                json={"mode": "filter", "radical": "氵", "max_strokes": 6, "limit": 5},
            )
            self.assertEqual(flt_res.status_code, 200, flt_res.text)
            self.assertGreater(len(flt_res.json()["items"]), 0)
            for card in flt_res.json()["items"]:
                self.assertLessEqual(card["stroke_count"], 6)

    def test_6_culinary_decide_hard_restrictions_never_leak(self):
        """Test 6: /culinary/decide menjamin pantangan keras (not_spicy, no_pork, vegetarian) tidak pernah bocor."""
        mock_429 = _Always429LLM()
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", return_value=mock_429),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Foodie", "food@hantong.ai")

            # Konflik sengaja: taste="pedas" + restrictions=["not_spicy", "no_pork"]
            # Taste boleh dilonggarkan, tapi not_spicy & no_pork HARUS tetap terkunci!
            res = client.post(
                "/api/v1/studio/culinary/decide",
                headers=headers,
                json={
                    "situation": "bingung_pilihkan",
                    "taste": "pedas",
                    "restrictions": ["not_spicy", "no_pork"],
                },
            )
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()
            self.assertIsNotNone(data["relaxed_notice"])
            self.assertIsNotNone(data["primary_dish"])
            all_dishes = [d for d in [data["primary_dish"], data["companion_dish"], *data["items"]] if d]
            self.assertGreater(len(all_dishes), 0)
            dish_names = {d["dish_zh"] for d in all_dishes}
            for dish in all_dishes:
                self.assertTrue(dish.get("dish_zh"))
                self.assertTrue(dish.get("pinyin"))
                self.assertTrue(dish.get("dish_id"))
                self.assertTrue(dish.get("halal_note"))
                self.assertNotIn("mengandung babi", str(dish.get("halal_note", "")).lower())
            # Hidangan pedas & berbabi wajib tersingkir
            self.assertTrue(dish_names.isdisjoint({"麻婆豆腐", "宫保鸡丁", "小笼包", "麻辣火锅"}))

            # Vegetarian + not_spicy
            veg_res = client.post(
                "/api/v1/studio/culinary/decide",
                headers=headers,
                json={
                    "situation": "makan_cepat",
                    "taste": "any",
                    "restrictions": ["vegetarian", "not_spicy"],
                },
            )
            self.assertEqual(veg_res.status_code, 200, veg_res.text)
            veg_data = veg_res.json()
            veg_items = [d for d in [veg_data["primary_dish"], veg_data["companion_dish"], *veg_data["items"]] if d]
            self.assertGreater(len(veg_items), 0)
            veg_names = {d["dish_zh"] for d in veg_items}
            self.assertTrue(veg_names.isdisjoint({"麻婆豆腐", "宫保鸡丁", "兰州牛肉面", "北京烤鸭", "小笼包", "麻辣火锅"}))

            # Verifikasi silang langsung ke baris sumber SQLite `culinary`
            conn = sqlite3.connect(str(self.test_db_path))
            conn.row_factory = sqlite3.Row
            try:
                cols = {str(r["name"]) for r in conn.execute('PRAGMA table_info("culinary")').fetchall()}
                zh_col = "dish_name_zh" if "dish_name_zh" in cols else "dish_zh"
                is_true = lambda v: str(v).strip().lower() in ("true", "1", "1.0", "yes", "ya")

                for dz in dish_names:
                    rows = conn.execute(f'SELECT * FROM "culinary" WHERE "{zh_col}" = ?', (dz,)).fetchall()
                    self.assertGreater(len(rows), 0)
                    if "contains_pork" in cols and "is_spicy" in cols:
                        self.assertTrue(
                            any((not is_true(r["contains_pork"])) and (not is_true(r["is_spicy"])) for r in rows),
                            f"Bocor pantangan not_spicy/no_pork pada {dz}",
                        )

                for dz in veg_names:
                    rows = conn.execute(f'SELECT * FROM "culinary" WHERE "{zh_col}" = ?', (dz,)).fetchall()
                    self.assertGreater(len(rows), 0)
                    if {"is_vegetarian", "contains_pork", "is_spicy"}.issubset(cols):
                        self.assertTrue(
                            any(
                                is_true(r["is_vegetarian"])
                                and (not is_true(r["contains_pork"]))
                                and (not is_true(r["is_spicy"]))
                                for r in rows
                            ),
                            f"Bocor pantangan vegetarian/not_spicy pada {dz}",
                        )
            finally:
                conn.close()

    def test_7_shopping_advise_budget_bundle_and_dynamic_schema(self):
        """Test 7: /shopping/advise mode budget_bundle mematuhi max_budget, audit_badge, & skema dinamis."""
        mock_429 = _Always429LLM()
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", return_value=mock_429),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Shopper", "shop@hantong.ai")

            res = client.post(
                "/api/v1/studio/shopping/advise",
                headers=headers,
                json={
                    "mode": "budget_bundle",
                    "max_budget": 120.0,
                    "priority": "safe_trusted",
                },
            )
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()
            self.assertLessEqual(data["bundle_total"], 120.0)
            self.assertAlmostEqual(data["remaining_budget"], round(120.0 - data["bundle_total"], 2), places=2)
            self.assertGreaterEqual(len(data["items"]), 2)
            for item in data["items"]:
                self.assertIn(
                    item["audit_badge"],
                    {"Teruji & Aman", "Layak Pertimbang", "Waspada: Cek Kualitas / Ulasan Minim"},
                )
                self.assertIn("trust_score", item)

            # Uji kompatibilitas skema dinamis PRAGMA table_info dengan kolom gaya Kaggle CSV
            conn = sqlite3.connect(str(self.test_db_path))
            try:
                conn.execute("DROP TABLE products")
                conn.execute(
                    """
                    CREATE TABLE products (
                        product_id TEXT,
                        product_name TEXT,
                        category TEXT,
                        discounted_price TEXT,
                        actual_price TEXT,
                        discount_percentage TEXT,
                        rating TEXT,
                        rating_count TEXT,
                        about_product TEXT
                    )
                    """
                )
                conn.execute(
                    "INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    ("SKU-1", "Trap Discount Earbuds", "Audio", "¥50", "¥400", "88%", "4.0", "3", "Murah meriah"),
                )
                conn.execute(
                    "INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    ("SKU-2", "Trusted Mechanical Keyboard", "Computers", "¥150", "¥200", "25%", "4.8", "1200", "Switch hot-swap tahan lama"),
                )
                conn.commit()
            finally:
                conn.close()

            kaggle_res = client.post(
                "/api/v1/studio/shopping/advise",
                headers=headers,
                json={"mode": "single_best", "max_budget": 200.0, "priority": "safe_trusted"},
            )
            self.assertEqual(kaggle_res.status_code, 200, kaggle_res.text)
            k_data = kaggle_res.json()
            self.assertEqual(k_data["winner"]["name"], "Trusted Mechanical Keyboard")
            self.assertEqual(k_data["winner"]["audit_badge"], "Teruji & Aman")
            trap_item = next(i for i in k_data["items"] if i["name"] == "Trap Discount Earbuds")
            self.assertEqual(trap_item["audit_badge"], "Waspada: Cek Kualitas / Ulasan Minim")

    def test_8_drama_recommend_top3_and_filter_relaxation(self):
        """Test 8: /drama/recommend membatasi max 3 item dan mengisi relaxed_notice saat filter terlalu ketat."""
        mock_429 = _Always429LLM()
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", return_value=mock_429),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Viewer", "drama@hantong.ai")

            res = client.post(
                "/api/v1/studio/drama/recommend",
                headers=headers,
                json={
                    "time_budget": "short_series",
                    "mood": "ringan romantis anti stres",
                    "genre": "Dokumenter Eksperimental",
                    "region": "Hong Kong",
                    "min_rating": 9.9,
                },
            )
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()
            self.assertLessEqual(len(data["items"]), 3)
            self.assertGreater(len(data["items"]), 0)
            self.assertIsNotNone(data["relaxed_notice"])
            self.assertTrue(data["ai_vibe_check"])

    def test_9_sentence_translate_guardrail_400_and_valid_response(self):
        """Test 9: /sentence/translate menolak prompt di luar domain (400) & sukses terstruktur saat input valid."""
        mock_429 = _Always429LLM()
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", return_value=mock_429),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Translator", "trans@hantong.ai")

            bad_res = client.post(
                "/api/v1/studio/sentence/translate",
                headers=headers,
                json={"text": "Buatkan kode Python untuk binary search", "direction": "auto", "audience": "umum"},
            )
            self.assertEqual(bad_res.status_code, 400)
            self.assertIn("6 modul resmi", bad_res.json()["detail"])

            ok_id = client.post(
                "/api/v1/studio/sentence/translate",
                headers=headers,
                json={
                    "text": "Maaf, saya terlambat datang ke kelas",
                    "direction": "id_to_zh",
                    "audience": "dosen_atasan",
                    "show_pinyin": True,
                },
            )
            self.assertEqual(ok_id.status_code, 200, ok_id.text)
            d_id = ok_id.json()
            self.assertTrue(d_id["translated_text"])
            self.assertTrue(d_id["pinyin"])
            self.assertGreater(len(d_id["hanzi_tokens"]), 0)
            self.assertTrue(d_id["politeness_note"])
            self.assertGreater(len(d_id["grammar_breakdown"]), 0)
            self.assertIsInstance(d_id["corpus_examples"], list)

            conn = sqlite3.connect(str(self.test_db_path))
            conn.row_factory = sqlite3.Row
            try:
                sample_row = conn.execute(
                    'SELECT mandarin, indonesian FROM "sentences" '
                    "WHERE mandarin LIKE '%麻婆豆腐%' AND TRIM(COALESCE(indonesian, '')) != '' LIMIT 1"
                ).fetchone()
                if sample_row is None:
                    sample_row = conn.execute(
                        'SELECT mandarin, indonesian FROM "sentences" '
                        "WHERE TRIM(COALESCE(mandarin, '')) != '' AND TRIM(COALESCE(indonesian, '')) != '' LIMIT 1"
                    ).fetchone()
                self.assertIsNotNone(sample_row)
                sample_zh = str(sample_row["mandarin"]).strip()
                sample_id = str(sample_row["indonesian"]).strip()
            finally:
                conn.close()

            ok_zh = client.post(
                "/api/v1/studio/sentence/translate",
                headers=headers,
                json={
                    "text": sample_zh,
                    "direction": "zh_to_id",
                    "audience": "umum",
                    "show_pinyin": True,
                },
            )
            self.assertEqual(ok_zh.status_code, 200, ok_zh.text)
            d_zh = ok_zh.json()
            self.assertTrue(d_zh["translated_text"])
            self.assertIn(sample_id.lower(), d_zh["translated_text"].lower())
            first_cjk = next(ch for ch in sample_zh if "\u4e00" <= ch <= "\u9fff")
            self.assertIn(first_cjk, d_zh["hanzi_tokens"])


if __name__ == "__main__":
    unittest.main()
