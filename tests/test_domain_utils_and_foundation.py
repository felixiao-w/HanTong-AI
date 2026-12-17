"""Unit & integration tests untuk fondasi Studio-First (`domain_utils.py`) dan fix bug laten `studio_assistant.py`."""

from __future__ import annotations

import csv
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.api import studio
from backend.core import auth, config, db, llm_gateway, studio_assistant, user_db
from backend.core.domain_utils import (
    StudioQueryResult,
    as_bool,
    clean_pipe_tokens,
    format_relaxed_notice,
    has_explicit_bool,
    load_table_rows,
    normalize_plain,
    normalize_punctuation_stripped,
    parse_float,
    parse_int,
    strip_internal_fields,
    to_pinyin,
)
from backend.core.studio_assistant import (
    STUDIO_ASSISTANT_LIMITER,
    StudioAssistantChatRequest,
    extract_session_context,
    run_studio_assistant,
)


class _Always429LLM:
    """Mock LLM yang melempar 429 untuk memastikan jalur deterministik & fallback berjalan aman."""

    def bind_tools(self, _tools):
        return self

    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        err = RuntimeError("429 Rate Limit")
        err.status_code = 429  # type: ignore[attr-defined]
        raise err


class DomainUtilsAndFoundationTests(unittest.TestCase):
    """Menguji helper bersama `domain_utils.py`, proyeksi eksplisit anti-`store_rating_5`, dan fix 2 bug laten."""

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
        config.JWT_SECRET_KEY = "test-foundation-secret-key-hantong-ai-32chars"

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

    def test_1_text_pinyin_and_parsers(self) -> None:
        """Test 1: Verifikasi helper teks, Pinyin, normalisasi tanda baca, parser tipe, dan relaxed_notice."""
        py = to_pinyin("麻婆豆腐")
        self.assertTrue(py)
        self.assertIn("m", py.lower())
        self.assertEqual(to_pinyin(""), "")
        self.assertEqual(to_pinyin("hello world"), "")

        self.assertEqual(normalize_plain("  Lányá   Ěrjī  "), "lanya erji")
        self.assertEqual(normalize_plain(None), "")
        self.assertEqual(normalize_plain(float("nan")), "")

        self.assertEqual(
            normalize_punctuation_stripped("一切都好！"),
            normalize_punctuation_stripped("一切都好。"),
        )
        self.assertEqual(normalize_punctuation_stripped("一切都好！"), "一切都好")
        self.assertEqual(normalize_punctuation_stripped("  你好，世界！(Test) "), "你好世界test")

        self.assertEqual(clean_pipe_tokens("土豆 | 芹菜 | | 土豆"), ["土豆", "芹菜"])
        self.assertEqual(clean_pipe_tokens("Food; Time; Food", sep=";"), ["Food", "Time"])
        self.assertEqual(clean_pipe_tokens(None), [])

        self.assertEqual(strip_internal_fields({"a": 1, "_blob": "x", "_rank": 0}), {"a": 1})

        self.assertIsNone(parse_float(None))
        self.assertIsNone(parse_float(""))
        self.assertIsNone(parse_float(float("nan")))
        self.assertIsNone(parse_float(True))
        self.assertEqual(parse_float("30.5"), 30.5)
        self.assertEqual(parse_float("¥50"), 50.0)
        self.assertEqual(parse_float("88%"), 88.0)
        self.assertEqual(parse_float("abc", default=-1.0), -1.0)

        self.assertEqual(parse_int("30.0"), 30)
        self.assertEqual(parse_int("1,234 reviews"), 1234)
        self.assertIsNone(parse_int(None))
        self.assertIsNone(parse_int(float("nan")))
        self.assertEqual(parse_int(True, default=0), 0)

        for truthy in (True, 1, "1", "true", "yes", "ya", "YA"):
            self.assertIs(has_explicit_bool(truthy), True)
            self.assertIs(as_bool(truthy, default=False), True)
        for falsy in (False, 0, "0", "false", "no", "tidak", "TIDAK"):
            self.assertIs(has_explicit_bool(falsy), False)
            self.assertIs(as_bool(falsy, default=True), False)
        for unknown in (None, "", "unknown", float("nan")):
            self.assertIsNone(has_explicit_bool(unknown))
            self.assertIs(as_bool(unknown, default=True), True)
            self.assertIs(as_bool(unknown, default=False), False)

        self.assertIsNone(format_relaxed_notice([]))
        plain_notice = format_relaxed_notice(["genre='Sci-Fi'"])
        self.assertIsNotNone(plain_notice)
        self.assertIn("genre='Sci-Fi'", plain_notice or "")

        hard_notice = format_relaxed_notice(
            ["taste='pedas'", "taste='pedas'"],
            hard_constraints_kept=["no_pork", "no_alcohol"],
        )
        self.assertIsNotNone(hard_notice)
        self.assertIn("taste='pedas'", hard_notice or "")
        self.assertIn("no_pork", hard_notice or "")
        self.assertIn("no_alcohol", hard_notice or "")

        sample_contract: StudioQueryResult = {
            "records": [],
            "total_matches": 0,
            "relaxed_steps": [],
            "relaxed_notice": None,
            "meta": {},
        }
        self.assertEqual(sample_contract["total_matches"], 0)

    def test_2_load_table_rows_projection_and_security(self) -> None:
        """Test 2: load_table_rows menolak nama tabel ilegal, mendukung exclude_columns, & limit=5000."""
        prod_rows, avail_cols = load_table_rows(
            "products",
            exclude_columns=("store_rating_5",),
            db_path=self.test_db_path,
        )
        self.assertEqual(len(prod_rows), 1000)
        self.assertIn("store_rating_5", avail_cols)
        self.assertIn("rating_5", prod_rows[0])
        self.assertTrue(all("store_rating_5" not in row for row in prod_rows))

        proj_rows, _ = load_table_rows(
            "products",
            columns=("product_id", "product_name_zh"),
            limit=10,
            db_path=self.test_db_path,
        )
        self.assertEqual(len(proj_rows), 10)
        self.assertEqual(set(proj_rows[0].keys()), {"product_id", "product_name_zh"})

        cul_rows, _ = load_table_rows("culinary", limit=5000, db_path=self.test_db_path)
        self.assertEqual(len(cul_rows), 3000)

        with self.assertRaises(ValueError):
            load_table_rows("users; DROP TABLE culinary", db_path=self.test_db_path)

    def test_3_assistant_culinary_lookup_beyond_row_1000(self) -> None:
        """Test 3: _lookup_dish_by_cjk & working memory dapat menemukan hidangan pada baris > 2000."""
        csv_path = config.get_data_path("05_chinese_culinary_menu.csv")
        self.assertTrue(csv_path.exists())

        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            csv_rows = list(csv.DictReader(handle))

        self.assertEqual(len(csv_rows), 3000)
        first_1000_names = {str(r.get("dish_name_zh") or "").strip() for r in csv_rows[:1000]}
        target_dish_zh = next(
            (
                str(r.get("dish_name_zh") or "").strip()
                for r in csv_rows[2000:]
                if str(r.get("dish_name_zh") or "").strip()
                and str(r.get("dish_name_zh") or "").strip() not in first_1000_names
            ),
            "",
        )
        self.assertTrue(target_dish_zh)

        found = studio_assistant._lookup_dish_by_cjk([target_dish_zh])
        self.assertIsNotNone(found)
        assert found is not None
        self.assertTrue(found[0])
        self.assertEqual(found[1], target_dish_zh)

        ctx = extract_session_context(
            [{"role": "assistant", "content": f"Rekomendasi hari ini: {target_dish_zh}"}]
        )
        self.assertEqual(ctx.last_dish_zh, target_dish_zh)
        self.assertTrue(ctx.last_dish_name)

    def test_4_assistant_shopping_to_translator_chain(self) -> None:
        """Test 4: Pipeline ['shopping_assistant', 'sentence_translator'] mengeksekusi kedua modul & propagasi error."""
        with (
            patch.object(llm_gateway, "get_llm", side_effect=lambda **_kw: _Always429LLM()),
            patch.object(studio, "advise_shopping", wraps=studio.advise_shopping) as advise_spy,
            patch.object(
                studio,
                "translate_sentence_studio",
                wraps=studio.translate_sentence_studio,
            ) as translate_spy,
        ):
            resp = run_studio_assistant(
                StudioAssistantChatRequest(
                    message=(
                        "Carikan produk termos di bawah 150 lalu siapkan kalimat Mandarin "
                        "untuk menanyakan stok ke penjual"
                    ),
                    active_module="shopping_assistant",
                    show_pinyin=True,
                ),
                current_user={"id": 901},
            )
            self.assertEqual(resp.status, "ok")
            self.assertEqual(resp.modules_used, ["shopping_assistant", "sentence_translator"])
            self.assertEqual(advise_spy.call_count, 1)
            self.assertEqual(translate_spy.call_count, 1)
            self.assertIsNotNone(resp.action_handoff)
            assert resp.action_handoff is not None
            self.assertEqual(resp.action_handoff.type, "open_sentence_studio")
            self.assertEqual(resp.action_handoff.target_tab, "sentence")

            winner = resp.action_handoff.payload.get("shopping_recommendation")
            self.assertIsNotNone(winner)
            self.assertLessEqual(float(winner["price_cny"]), 150.0)
            self.assertIn(str(winner["name"]), resp.reply)
            self.assertRegex(resp.reply, r"[\u4e00-\u9fff]")

            resp_bargain = run_studio_assistant(
                StudioAssistantChatRequest(
                    message="Carikan produk earbud di bawah 150 lalu ajarkan cara menawar harga dalam Mandarin",
                    active_module="shopping_assistant",
                    show_pinyin=True,
                ),
                current_user={"id": 902},
            )
            self.assertEqual(resp_bargain.status, "ok")
            self.assertEqual(resp_bargain.modules_used, ["shopping_assistant", "sentence_translator"])
            self.assertEqual(advise_spy.call_count, 2)
            self.assertEqual(translate_spy.call_count, 2)

        with (
            patch.object(llm_gateway, "get_llm", side_effect=lambda **_kw: _Always429LLM()),
            patch.object(
                studio,
                "translate_sentence_studio",
                side_effect=llm_gateway.LLMRateLimitError("429 simulated"),
            ),
        ):
            with self.assertRaises(llm_gateway.LLMRateLimitError):
                run_studio_assistant(
                    StudioAssistantChatRequest(
                        message=(
                            "Carikan produk termos di bawah 150 lalu siapkan kalimat Mandarin "
                            "untuk menanyakan stok ke penjual"
                        ),
                        active_module="shopping_assistant",
                        show_pinyin=True,
                    ),
                    current_user={"id": 903},
                )


if __name__ == "__main__":
    unittest.main()
