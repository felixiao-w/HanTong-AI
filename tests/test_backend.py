"""Pengujian terintegrasi HanTong AI: DB Precision Retrieval, FTS5 BM25, Estafet Multi-Agent, dan HTTP Error Handling."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from backend.agents.culinary_menu.tools import search_culinary
from backend.agents.drama_recommender.tools import search_dramas
from backend.agents.hanzi_stroke.tools import get_hanzi_strokes
from backend.agents.hsk_quiz import run as run_hsk_quiz
from backend.agents.hsk_quiz.tools import get_hsk_stats, get_hsk_vocab
from backend.agents.sentence_translator.tools import search_sentences
from backend.core import auth, config, db, graph, llm_gateway, user_db
from backend.core.schemas import RouteDecision
from backend.main import app


class _MockLLM:
    """Mock LLM model-agnostic yang mencatat semua pemanggilan tanpa panggilan jaringan."""

    def __init__(self, mode: str = "normal"):
        self.mode = mode
        self.prompts_seen = []
        self.router_calls = 0
        self.agent_calls = 0
        self.finish_calls = 0

    def bind_tools(self, _tools):
        return _MockBoundLLM(self)

    def with_structured_output(self, _schema):
        return _MockStructuredRouter(self)

    def invoke(self, messages):
        joined = "\n".join(str(getattr(m, "content", "")) for m in messages)
        self.prompts_seen.append(joined)

        if self.mode == "429":
            err = RuntimeError("Rate limit exceeded")
            err.status_code = 429
            raise err
        if self.mode == "503":
            err = RuntimeError("Service unavailable")
            err.status_code = 503
            raise err

        if "Koordinator Akhir (Finish Node)" in joined:
            self.finish_calls += 1
            return AIMessage(content="Ringkasan Terpadu HanTong AI:\n" + joined[-400:])

        self.agent_calls += 1
        if "culinary" in joined and "麻婆豆腐" in joined:
            return AIMessage(
                content=(
                    "Rekomendasi kuliner pedas khas Sichuan dari database: "
                    "**麻婆豆腐** (Mápó Dòufu / Tahu Mapo Sichuan)."
                )
            )
        if "hanzi_strokes" in joined and "麻" in joined:
            return AIMessage(
                content=(
                    "Bedah goresan Hanzi dari konteks rekomendasi sebelumnya: "
                    "麻 (má, 11 goresan, radikal 广), 豆 (dòu, 7 goresan), 腐 (fǔ, 14 goresan)."
                )
            )
        return AIMessage(content="Jawaban tergrounded berdasarkan hasil query SQLite.")


class _MockBoundLLM:
    """Memicu fallback deterministik atau tool call sesuai kebutuhan uji."""

    def __init__(self, parent: _MockLLM):
        self.parent = parent

    def invoke(self, messages):
        if self.parent.mode in ("429", "503"):
            return self.parent.invoke(messages)
        # Kembalikan AIMessage tanpa tool_calls agar fallback lookup deterministik berjalan penuh
        return AIMessage(content="")


class _MockStructuredRouter:
    def __init__(self, parent: _MockLLM):
        self.parent = parent

    def invoke(self, messages):
        self.parent.router_calls += 1
        if self.parent.mode == "429":
            err = RuntimeError("429 Too Many Requests")
            err.status_code = 429
            raise err
        if self.parent.mode == "503":
            err = RuntimeError("503 Service Unavailable")
            err.status_code = 503
            raise err

        joined = "\n".join(str(getattr(m, "content", "")) for m in messages)
        if "makanan pedas" in joined.lower() and "goresan" in joined.lower():
            return RouteDecision(
                agents=["culinary_menu", "hanzi_stroke"],
                reasoning="Pertanyaan meminta kuliner pedas lalu bedah Hanzi-nya.",
            )
        return RouteDecision(agents=["sentence_translator"], reasoning="Default mock route.")


class HanTongBackendTests(unittest.TestCase):
    """Enam skenario uji wajib HanTong AI (Precision Retrieval + Context Relay)."""

    def setUp(self):
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp_dir.name)
        self.test_db_path = self.tmp_path / "test_mandarin.db"
        self.test_user_db_path = self.tmp_path / "test_app_users.db"
        self.test_data_dir = self.tmp_path / "data"
        self.test_data_dir.mkdir(parents=True, exist_ok=True)

        self._orig_db_path = config.DB_PATH
        self._orig_db_mod_path = db.DB_PATH
        self._orig_user_db_path = config.USER_DB_PATH
        self._orig_data_dir = config.DATA_DIR

        config.DB_PATH = self.test_db_path
        db.DB_PATH = self.test_db_path
        config.USER_DB_PATH = self.test_user_db_path
        config.DATA_DIR = self.test_data_dir

        auth.reset_auth_rate_limiter()
        db.init_db(self.test_db_path)
        user_db.init_user_db(self.test_user_db_path)

    def tearDown(self):
        auth.reset_auth_rate_limiter()
        config.DB_PATH = self._orig_db_path
        db.DB_PATH = self._orig_db_mod_path
        config.USER_DB_PATH = self._orig_user_db_path
        config.DATA_DIR = self._orig_data_dir
        self._tmp_dir.cleanup()

    def _auth_headers(self, client: TestClient, email: str = "qa@hantong.ai") -> dict:
        res = client.post(
            "/api/v1/auth/register",
            json={"name": "QA Tester", "email": email, "password": "Password123!"},
        )
        self.assertEqual(res.status_code, 201)
        token = res.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    def test_1_db_startup_health_and_column_inspector(self):
        """Test 1: /api/v1/health & /api/v1/db/stats mengembalikan 7 tabel, row_count, source, dan columns."""
        with TestClient(app) as client:
            health_res = client.get("/api/v1/health")
            self.assertEqual(health_res.status_code, 200)
            health_data = health_res.json()
            self.assertEqual(health_data["service"], "HanTong AI")
            self.assertEqual(health_data["subtitle"], "Smart Multi-Agent Mandarin Assistant")
            self.assertEqual(health_data["database"]["status"], "connected")
            self.assertEqual(health_data["user_database"]["status"], "connected")
            self.assertEqual(len(health_data["agents"]), 6)

            stats_res = client.get("/api/v1/db/stats")
            self.assertEqual(stats_res.status_code, 200)
            stats_data = stats_res.json()
            self.assertEqual(stats_data["status"], "ok")

            expected_tables = {
                "hsk_vocab",
                "sentences",
                "hanzi_strokes",
                "dramas",
                "culinary",
                "culinary_ingredients",
                "products",
            }
            self.assertEqual(set(stats_data["tables"].keys()), expected_tables)
            for table_name, meta in stats_data["tables"].items():
                min_rows = 2 if table_name == "culinary_ingredients" else 7
                self.assertGreaterEqual(meta["row_count"], min_rows, f"Tabel {table_name} terlalu sedikit")
                self.assertIn(meta["source"], ("csv", "dummy_fallback"))
                self.assertIsInstance(meta["columns"], list)
                self.assertGreater(len(meta["columns"]), 0)

    def test_2_fts5_bm25_ranking_and_anti_syntax_error(self):
        """Test 2: FTS5 BM25 memeringkat kecocokan terbaik di atas dan kebal karakter spesial FTS5."""
        culinary_rows = db.search_table_ranked(
            table_name="culinary",
            query="tahu pedas sichuan",
            selected_columns=["dish_zh", "dish_id", "region", "flavor_profile"],
            limit=3,
            db_path=self.test_db_path,
        )
        self.assertGreaterEqual(len(culinary_rows), 1)
        self.assertEqual(culinary_rows[0]["dish_zh"], "麻婆豆腐")

        drama_rows = db.search_table_ranked(
            table_name="dramas",
            query="romantis kampus",
            selected_columns=["title_zh", "title_en", "genre", "year"],
            limit=3,
            db_path=self.test_db_path,
        )
        self.assertGreaterEqual(len(drama_rows), 1)
        self.assertEqual(drama_rows[0]["title_en"], "Hidden Love")

        # Input karakter spesial FTS5 tidak boleh memicu sqlite3.OperationalError
        special_rows = db.search_table_ranked(
            table_name="culinary",
            query='pedas -asin (test):*"',
            selected_columns=["dish_zh", "dish_id", "flavor_profile"],
            limit=5,
            db_path=self.test_db_path,
        )
        self.assertIsInstance(special_rows, list)
        self.assertGreaterEqual(len(special_rows), 1)

        pure_symbols = db.search_table_ranked(
            table_name="culinary",
            query='---***():""',
            limit=5,
            db_path=self.test_db_path,
        )
        self.assertEqual(pure_symbols, [])

    def test_3_column_whitelist_kaggle_csv_resilience_and_no_truncation(self):
        """Test 3: Whitelist kolom CSV Kaggle, teks > 300 karakter utuh, dan fallback aman kolom usang."""
        long_desc = (
            "Headphone Bluetooth ANC generasi terbaru dengan driver dinamis 40mm, "
            "baterai tahan hingga 36 jam pemakaian nonstop, latensi rendah untuk belajar "
            "mendengarkan audio HSK, peredam bising aktif adaptif, serta bantalan telinga "
            "memory foam yang nyaman dipakai seharian penuh di perpustakaan maupun perjalanan. "
            "MARKER_AKHIR_UTUH_TANPA_TERPOTONG."
        )
        self.assertGreater(len(long_desc), 300)

        kaggle_df = pd.DataFrame(
            [
                {
                    "Unnamed: 0": 0,
                    "Product Name": "Wireless ANC Headphones Pro",
                    "Main Category": "Audio",
                    "Price (CNY)": 189.0,
                    "Rating Score": 4.9,
                    "Long Description": long_desc,
                    "img_url": "https://cdn.example.com/img/headphone.jpg",
                    "product_link": "https://shop.example.com/item/12345",
                    "Rank": 1,
                    "UUID": "abc-123-xyz-999",
                },
                {
                    "Unnamed: 0": 1,
                    "Product Name": "Standard Wired Earbuds",
                    "Main Category": "Audio",
                    "Price (CNY)": 29.0,
                    "Rating Score": 4.2,
                    "Long Description": "Earphone kabel standar dengan mikrofon jernih untuk kelas online.",
                    "img_url": "https://cdn.example.com/img/wired.jpg",
                    "product_link": "https://shop.example.com/item/67890",
                    "Rank": 2,
                    "UUID": "def-456-uvw-888",
                },
            ]
        )

        kaggle_csv_path = self.test_data_dir / "06_ecommerce_products.csv"
        kaggle_df.to_csv(kaggle_csv_path, index=False, encoding="utf-8-sig")

        with patch.object(db, "get_data_path", side_effect=lambda name: self.test_data_dir / name):
            init_summary = db.init_db(self.test_db_path)

        self.assertEqual(init_summary["tables"]["products"]["source"], "csv")
        normalized_cols = init_summary["tables"]["products"]["columns"]
        self.assertIn("product_name", normalized_cols)
        self.assertIn("price_cny", normalized_cols)
        self.assertIn("long_description", normalized_cols)
        self.assertIn("rank", normalized_cols)

        # (a) Whitelist 4 kolom -> hanya 4 kolom dikembalikan & deskripsi > 300 char utuh
        selected = ["product_name", "main_category", "price_cny", "long_description"]
        rows_whitelist = db.search_table_ranked(
            table_name="products",
            query="Headphones ANC",
            selected_columns=selected,
            limit=3,
            db_path=self.test_db_path,
        )
        self.assertEqual(len(rows_whitelist), 1)
        self.assertEqual(set(rows_whitelist[0].keys()), set(selected))
        self.assertEqual(rows_whitelist[0]["long_description"], long_desc)
        self.assertIn("MARKER_AKHIR_UTUH_TANPA_TERPOTONG.", rows_whitelist[0]["long_description"])

        # (b) Selected columns usang -> fallback aman <= 6 kolom tanpa kolom sampah URL/UUID/Unnamed
        rows_fallback = db.search_table_ranked(
            table_name="products",
            query="Headphones",
            selected_columns=["kolom_lama_tidak_ada_1", "kolom_lama_tidak_ada_2"],
            limit=3,
            db_path=self.test_db_path,
        )
        self.assertEqual(len(rows_fallback), 1)
        returned_keys = set(rows_fallback[0].keys())
        self.assertLessEqual(len(returned_keys), 6)
        self.assertNotIn("img_url", returned_keys)
        self.assertNotIn("product_link", returned_keys)
        self.assertNotIn("unnamed_0", returned_keys)
        self.assertNotIn("uuid", returned_keys)

    def test_4_sql_deterministic_aggregation(self):
        """Test 4: get_table_aggregate menghitung COUNT, MIN, MAX, AVG & GROUP BY secara deterministik."""
        hsk_all = db.get_table_aggregate(
            table_name="hsk_vocab",
            group_by_col="hsk_level",
            db_path=self.test_db_path,
        )
        self.assertEqual(hsk_all["total_count"], 8)
        group_counts = {g["value"]: g["count"] for g in hsk_all["groups"]}
        self.assertEqual(group_counts.get("HSK 1"), 4)
        self.assertEqual(group_counts.get("HSK 2"), 2)

        hsk_lvl1 = db.get_table_aggregate(
            table_name="hsk_vocab",
            filters={"level": 1},
            db_path=self.test_db_path,
        )
        self.assertEqual(hsk_lvl1["total_count"], 4)

        prod_agg = db.get_table_aggregate(
            table_name="products",
            group_by_col="category",
            numeric_col="price",
            filters={"kolom_asing": "abaikan"},
            db_path=self.test_db_path,
        )
        self.assertEqual(prod_agg["total_count"], 7)
        self.assertIsNotNone(prod_agg["numeric_stats"])
        self.assertEqual(prod_agg["numeric_stats"]["min"], 39.0)
        self.assertEqual(prod_agg["numeric_stats"]["max"], 249.0)
        self.assertEqual(prod_agg["numeric_stats"]["avg"], 111.86)

    def test_5_hybrid_routing_and_multi_agent_context_relay(self):
        """Test 5: Single-agent via python_rule (0 router/finish LLM calls) & estafet culinary -> hanzi_stroke."""
        mock_llm = _MockLLM(mode="normal")

        with (
            patch.object(graph, "get_llm", return_value=mock_llm),
            patch.object(llm_gateway, "get_llm", return_value=mock_llm),
            TestClient(app) as client,
        ):
            headers = self._auth_headers(client, email="test5@hantong.ai")

            # 5a. Pertanyaan tunggal -> python_rule (0 panggilan LLM router & 0 finish synthesis)
            single_res = client.post(
                "/api/v1/agent/chat",
                headers=headers,
                json={"message": "Buatkan kuis kosakata HSK 1"},
            )
            self.assertEqual(single_res.status_code, 200)
            single_data = single_res.json()
            self.assertEqual(single_data["routing_mode"], "python_rule")
            self.assertEqual(single_data["agents_used"], ["hsk_quiz"])
            self.assertEqual(mock_llm.router_calls, 0)
            self.assertEqual(mock_llm.finish_calls, 0)
            self.assertGreater(len(single_data["data_references"]), 0)

            # 5b. Pertanyaan estafet tanpa Hanzi di input -> culinary_menu -> hanzi_stroke
            relay_res = client.post(
                "/api/v1/agent/chat",
                headers=headers,
                json={
                    "message": "Rekomendasikan makanan pedas lalu bedah goresan Hanzi-nya",
                },
            )
            self.assertEqual(relay_res.status_code, 200)
            relay_data = relay_res.json()
            self.assertEqual(relay_data["routing_mode"], "llm_router")
            self.assertEqual(relay_data["agents_used"], ["culinary_menu", "hanzi_stroke"])

            # Pastikan prompt hanzi_stroke menerima konteks & Hanzi 麻婆豆腐 dari culinary_menu
            hanzi_prompts = [
                p for p in mock_llm.prompts_seen if "Hanzi Stroke & Character Agent" in p
            ]
            self.assertGreaterEqual(len(hanzi_prompts), 1)
            self.assertIn("Konteks dari sub-agent sebelumnya:", hanzi_prompts[-1])
            self.assertIn("麻婆豆腐", hanzi_prompts[-1])

            # Pastikan data_references terakumulasi dari kedua sub-agent tanpa duplikat
            refs = relay_data["data_references"]
            culinary_dishes = [
                (r.get("dish_name_zh") or r.get("dish_zh"))
                for r in refs
                if r.get("_agent") == "culinary_menu"
            ]
            hanzi_chars = [
                r.get("character") for r in refs if r.get("_agent") == "hanzi_stroke"
            ]
            self.assertIn("麻婆豆腐", culinary_dishes)
            self.assertTrue({"麻", "豆", "腐"}.issubset(set(hanzi_chars)))

    def test_6_error_handling_429_and_503(self):
        """Test 6: Error 429 dan 503 dikembalikan secara bersih sebagai HTTP 429 dan 503."""
        for code in (429, 503):
            mock_llm = _MockLLM(mode=str(code))
            with (
                patch.object(config, "LLM_MAX_RETRIES", 0),
                patch.object(graph, "get_llm", return_value=mock_llm),
                patch.object(llm_gateway, "get_llm", return_value=mock_llm),
                TestClient(app) as client,
            ):
                headers = self._auth_headers(client, email=f"err{code}@hantong.ai")
                res = client.post(
                    "/api/v1/agent/chat",
                    headers=headers,
                    json={"message": "Buatkan kuis HSK 1"},
                )
                self.assertEqual(res.status_code, code)
                self.assertIn("detail", res.json())

    def test_7_flexible_hsk_level_filter(self):
        """Test 7: Filter level HSK menerima 1, '1', 'HSK 1', 'hsk1', 'HSK-1' tanpa bocor ke HSK 2/10."""
        # Sisipkan baris jebakan HSK 10 untuk memastikan '1' tidak pernah cocok ke '10'
        conn = sqlite3.connect(str(self.test_db_path))
        try:
            conn.execute(
                'INSERT INTO "hsk_vocab" ("id", "hsk_level", "hanzi", "pinyin", "meaning_id", "part_of_speech", "example_sentence") '
                "VALUES (99, 'HSK 10', '测试十', 'cè shì shí', 'Uji level 10', 'kata benda', '这是HSK 10。')"
            )
            conn.commit()
        finally:
            conn.close()

        for level_val in (1, "1", "HSK 1", "hsk1", "HSK-1"):
            vocab_res = json.loads(get_hsk_vocab.invoke({"level": level_val, "limit": 10}))
            self.assertEqual(vocab_res["count"], 4, f"Gagal pada level={level_val!r}")
            self.assertTrue(
                all(r["hsk_level"] == "HSK 1" for r in vocab_res["records"]),
                f"Bocor level lain untuk input {level_val!r}: {vocab_res['records']}",
            )

            stats_res = json.loads(get_hsk_stats.invoke({"level": level_val}))
            self.assertEqual(
                stats_res["aggregate"]["total_count"],
                4,
                f"Stats gagal pada level={level_val!r}",
            )

        # Query niat umum + filter level=1 juga wajib mengembalikan 4 baris HSK 1
        intent_vocab = json.loads(
            get_hsk_vocab.invoke({"query": "kuis kosakata", "level": 1, "limit": 10})
        )
        self.assertEqual(intent_vocab["count"], 4)
        self.assertTrue(all(r["hsk_level"] == "HSK 1" for r in intent_vocab["records"]))

    def test_8_substring_filter_culinary_drama_and_quick_prompt_tools(self):
        """Test 8: Filter teks fleksibel substring & kesiapan tool untuk Quick Prompt [Multi-Agent]."""
        culinary_flavor = json.loads(search_culinary.invoke({"flavor": "pedas", "limit": 5}))
        self.assertGreater(culinary_flavor["count"], 0)
        first_dish = culinary_flavor["records"][0].get("dish_name_zh") or culinary_flavor["records"][0].get("dish_zh")
        self.assertEqual(first_dish, "麻婆豆腐")

        culinary_no_pork = json.loads(search_culinary.invoke({"flavor": "pedas", "no_pork": True, "limit": 5}))
        self.assertGreater(culinary_no_pork["count"], 0)
        for rec in culinary_no_pork["records"]:
            self.assertTrue(rec.get("dish_name_zh") or rec.get("dish_zh"))
            self.assertNotIn(str(rec.get("contains_pork", "")).lower(), ("true", "1", "yes"))
            self.assertNotIn("mengandung babi", str(rec.get("halal_note", "")).lower())

        culinary_sichuan = json.loads(search_culinary.invoke({"query": "Sichuan", "limit": 5}))
        self.assertGreater(culinary_sichuan["count"], 0)
        self.assertIn(
            "麻婆豆腐",
            [r.get("dish_name_zh") or r.get("dish_zh") for r in culinary_sichuan["records"]],
        )

        culinary_multi = json.loads(
            search_culinary.invoke({"query": "makanan", "region": "Sichuan", "flavor": "pedas"})
        )
        self.assertGreater(culinary_multi["count"], 0)
        self.assertIn(
            "麻婆豆腐",
            [r.get("dish_name_zh") or r.get("dish_zh") for r in culinary_multi["records"]],
        )

        drama_res = json.loads(search_dramas.invoke({"genre": "romantis", "min_year": 2020}))
        self.assertGreater(drama_res["count"], 0)
        self.assertEqual(drama_res["records"][0]["title_en"], "Hidden Love")

        hanzi_res = json.loads(get_hanzi_strokes.invoke({"query": "麻婆豆腐", "max_strokes": 12}))
        chars = {r["character"] for r in hanzi_res["records"]}
        self.assertTrue({"麻", "豆"}.issubset(chars))
        self.assertNotIn("腐", chars)

        sentence_res = json.loads(
            search_sentences.invoke({"keyword": "memesan", "category": "memesan makanan"})
        )
        self.assertGreater(sentence_res["count"], 0)
        self.assertTrue(any("麻婆豆腐" in r["mandarin"] for r in sentence_res["records"]))

    def test_9_fallback_to_llm_sync_when_tool_returns_empty(self):
        """Test 9: Jika tool LLM pertama mengembalikan count:0, fallback SQLite disuapkan ulang ke LLM."""

        class _EmptyToolThenGroundedLLM:
            def __init__(self):
                self.bound_calls = 0
                self.resynth_calls = 0
                self.resynth_prompts = []

            def bind_tools(self, _tools):
                return _EmptyToolBound(self)

            def invoke(self, messages):
                self.resynth_calls += 1
                joined = "\n".join(str(getattr(m, "content", "")) for m in messages)
                self.resynth_prompts.append(joined)
                if "你好" in joined and "Hasil query database SQLite" in joined:
                    return AIMessage(
                        content="Kuis Kosakata HSK 1:\n1. 你好 (nǐ hǎo) = Halo / Apa kabar"
                    )
                return AIMessage(content="Maaf, data tersebut belum tersedia.")

        class _EmptyToolBound:
            def __init__(self, parent: _EmptyToolThenGroundedLLM):
                self.parent = parent

            def invoke(self, _messages):
                self.parent.bound_calls += 1
                if self.parent.bound_calls == 1:
                    return AIMessage(
                        content="",
                        tool_calls=[
                            {
                                "id": "call_empty_1",
                                "name": "get_hsk_vocab",
                                "args": {"query": "kata_tidak_ada_xyz_999"},
                            }
                        ],
                    )
                return AIMessage(
                    content="Maaf, berdasarkan data di database lokal kami, saat ini data kosakata untuk HSK 1 belum tersedia (count: 0)."
                )

        mock_llm = _EmptyToolThenGroundedLLM()
        with patch.object(llm_gateway, "get_llm", return_value=mock_llm):
            result = run_hsk_quiz("Beri kuis kosakata HSK 1")

        self.assertEqual(mock_llm.bound_calls, 2)
        self.assertEqual(mock_llm.resynth_calls, 1)
        self.assertEqual(len(result["data_references"]), 4)
        self.assertIn("你好", result["content"])
        self.assertNotIn("belum tersedia", result["content"].lower())
        self.assertIn("你好", mock_llm.resynth_prompts[0])

    def test_10_filter_relaxation_descriptive_query_with_level(self):
        """Test 10: Query deskriptif ('mudah saya hafal') + filter level=1 tetap mengembalikan HSK 1 via filter-relaxation."""
        relaxed_rows = db.search_table_ranked(
            table_name="hsk_vocab",
            query="mudah saya hafal",
            selected_columns=["hsk_level", "hanzi", "pinyin", "meaning_id"],
            filters={"level": 1},
            limit=5,
            db_path=self.test_db_path,
        )
        self.assertEqual(len(relaxed_rows), 4)
        self.assertTrue(all(r["hsk_level"] == "HSK 1" for r in relaxed_rows))

        tool_res = json.loads(
            get_hsk_vocab.invoke(
                {
                    "query": "coba buatkan saya quiz hsk 1 yang mudah saya hafal katanya",
                    "level": 1,
                    "limit": 5,
                }
            )
        )
        self.assertEqual(tool_res["count"], 4)
        self.assertTrue(all(r["hsk_level"] == "HSK 1" for r in tool_res["records"]))

        # Jika tanpa filter dan query benar-benar tidak ada, tetap jujur mengembalikan []
        no_filter_empty = db.search_table_ranked(
            table_name="hsk_vocab",
            query="istilah_asing_tidak_ada_sama_sekali_xyz",
            filters=None,
            limit=5,
            db_path=self.test_db_path,
        )
        self.assertEqual(no_filter_empty, [])

    def test_11_run_tool_augmented_agent_external_fallback_fn_sync(self):
        """Test 11: run_tool_augmented_agent dengan fallback_fn menyinkronkan jawaban akhir LLM saat tool kosong."""

        class _ExternalFallbackLLM:
            def __init__(self):
                self.bound_calls = 0
                self.resynth_calls = 0

            def bind_tools(self, _tools):
                return _BoundStub(self)

            def invoke(self, messages):
                self.resynth_calls += 1
                joined = "\n".join(str(getattr(m, "content", "")) for m in messages)
                if "麻婆豆腐" in joined:
                    return AIMessage(
                        content="Rekomendasi kuliner: 麻婆豆腐 (Mápó Dòufu - Tahu Mapo Sichuan)."
                    )
                return AIMessage(content="Maaf, data belum tersedia.")

        class _BoundStub:
            def __init__(self, parent: _ExternalFallbackLLM):
                self.parent = parent

            def invoke(self, _messages):
                self.parent.bound_calls += 1
                if self.parent.bound_calls == 1:
                    return AIMessage(
                        content="",
                        tool_calls=[
                            {
                                "id": "call_empty_culinary",
                                "name": "search_culinary",
                                "args": {"query": "menu_fiktif_xyz"},
                            }
                        ],
                    )
                return AIMessage(content="Maaf, data kuliner belum tersedia di database lokal.")

        fallback_calls = 0

        def _external_fallback_fn():
            nonlocal fallback_calls
            fallback_calls += 1
            return [
                {
                    "dish_zh": "麻婆豆腐",
                    "pinyin": "Mápó Dòufu",
                    "dish_id": "Tahu Mapo Sichuan",
                    "_table": "culinary",
                }
            ]

        mock_llm = _ExternalFallbackLLM()
        with patch.object(llm_gateway, "get_llm", return_value=mock_llm):
            out = llm_gateway.run_tool_augmented_agent(
                agent_name="culinary_menu",
                system_prompt="Gunakan hanya data SQLite.",
                user_message="Rekomendasikan makanan pedas",
                tools=[search_culinary],
                fallback_fn=_external_fallback_fn,
            )

        self.assertEqual(fallback_calls, 1)
        self.assertEqual(mock_llm.resynth_calls, 1)
        self.assertEqual(len(out["data_references"]), 1)
        self.assertEqual(out["data_references"][0]["dish_zh"], "麻婆豆腐")
        self.assertIn("麻婆豆腐", out["content"])
        self.assertNotIn("belum tersedia", out["content"].lower())


if __name__ == "__main__":
    unittest.main()
