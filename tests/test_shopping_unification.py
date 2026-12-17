"""Tests unifikasi Studio-First Agent 06 (`shopping_assistant`) — Fase C3."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from backend import main
from backend.agents.shopping_assistant import agent as shopping_agent
from backend.agents.shopping_assistant import prompts as shopping_prompts
from backend.agents.shopping_assistant import tools as shopping_tools
from backend.api import studio
from backend.core import auth, config, db, llm_gateway, user_db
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


class _HallucinatingLLM:
    """Mock LLM yang mengarang angka harga/rating palsu untuk menguji numbers_are_grounded."""

    def bind_tools(self, _tools):
        return self

    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        return AIMessage(
            content=(
                "Pilih produk ini hanya ¥99999 dengan rating sempurna 5.9 dan 8888 ulasan! "
                "Dijamin lebih murah dari ¥77777."
            )
        )


class _RaiseDirectLLMError:
    """Mock LLM yang langsung melempar error gateway terklasifikasi."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def bind_tools(self, _tools):
        return self

    def invoke(self, _messages):
        raise self._exc


class ShoppingUnificationTests(unittest.TestCase):
    """Memverifikasi SSoT `shopping_assistant/tools.py`, blokir `store_rating_5`, NOT_IN_CATALOG, & grounding."""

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
        config.JWT_SECRET_KEY = "test-shopping-c3-secret-key-hantong-ai-32chars"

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

    def test_1_single_source_of_truth_and_zero_store_rating_leak(self) -> None:
        """Test 1: Alias studio menunjuk ke tools.py, 1.000 baris valid, & 0 kebocoran store_rating_5."""
        self.assertIs(studio._normalize_product_row, shopping_tools.normalize_product_row)
        self.assertIs(studio._audit_product, shopping_tools.audit_product_trust)
        self.assertIs(studio._select_budget_bundle, shopping_tools.select_budget_bundle)
        self.assertIs(shopping_agent._numbers_are_grounded, shopping_tools.numbers_are_grounded)

        prompt_low = shopping_prompts.SYSTEM_PROMPT.lower()
        self.assertIn("store_rating_5", prompt_low)
        self.assertIn("not_in_catalog", prompt_low)

        rows = shopping_tools.load_rows(db_path=self.test_db_path)
        self.assertEqual(len(rows), 1000)
        for row in rows:
            self.assertNotIn("store_rating_5", row)

        prod_rows, avail_cols = shopping_tools.load_product_rows(db_path=self.test_db_path)
        self.assertEqual(len(prod_rows), 1000)
        self.assertIn("rating_5", avail_cols)

        normalized_all = [shopping_tools.normalize_product_row(r) for r in prod_rows]
        self.assertTrue(all(item is not None for item in normalized_all))
        self.assertEqual(len(normalized_all), 1000)
        for item in normalized_all:
            assert item is not None
            self.assertNotIn("store_rating_5", item)
            self.assertGreater(item["discount_price_cny"], 0)
            self.assertIsNotNone(item["rating_5"])
            self.assertGreaterEqual(item["rating_5"], 1.0)
            self.assertLessEqual(item["rating_5"], 5.0)
            self.assertGreaterEqual(item["trust_score"], 0)
            self.assertLessEqual(item["trust_score"], 100)

        # Verifikasi kebal walau baris input mentah menyisipkan store_rating_5 palsu
        synthetic = dict(prod_rows[0])
        synthetic["store_rating_5"] = 4.9123
        norm_syn = shopping_tools.normalize_product_row(synthetic)
        assert norm_syn is not None
        self.assertNotIn("store_rating_5", norm_syn)
        self.assertNotIn("4.9123", norm_syn["_blob"])

    def test_2_not_in_catalog_guard_and_keyword_aliases(self) -> None:
        """Test 2: Guard NOT_IN_CATALOG menangkap barang asing & 5 alias Studio mengembalikan produk relevan."""
        for bad_kw in ("backpack", "tas ransel", "kaos kaki", "kabel hdmi", "kulkas"):
            self.assertIsNotNone(shopping_tools.check_not_in_catalog(bad_kw), bad_kw)

        ooc_res = shopping_tools.advise_products(
            max_budget=250.0,
            keyword="backpack",
            mode="best_one",
            relax_soft_filters=True,
            db_path=self.test_db_path,
        )
        self.assertEqual(ooc_res["meta"]["not_in_catalog_term"], "backpack")
        self.assertIsNotNone(ooc_res["relaxed_notice"])
        self.assertIn("katalog", ooc_res["relaxed_notice"].lower())
        self.assertGreater(len(ooc_res["records"]), 0)
        self.assertLessEqual(ooc_res["records"][0]["price"], 250.0)

        # Uji 5 alias kata kunci Studio (semuanya harus cocok tepat di katalog tanpa relaxation)
        expected_aliases = {
            "headset": "蓝牙耳机",
            "powerbank": "USB-C充电线",
            "casing": "手机壳",
            "laptop": "无线鼠标",
            "skincare": "硅胶洁面刷",
        }
        for kw, expected_zh in expected_aliases.items():
            res = shopping_tools.advise_products(
                max_budget=250.0,
                keyword=kw,
                mode="single_best",
                db_path=self.test_db_path,
            )
            self.assertIsNone(res["relaxed_notice"], kw)
            self.assertGreater(len(res["records"]), 0, kw)
            self.assertIn(expected_zh, [r["product_zh"] for r in res["records"]], kw)

    def test_3_budget_lock_bundler_and_anti_trap_audit(self) -> None:
        """Test 3: Mode bundle mengunci max_budget 100%, bebas duplikat jenis, & trust_score/audit_badge valid."""
        bundle_res = shopping_tools.advise_products(
            max_budget=250.0,
            mode="bundle",
            priority="balanced",
            db_path=self.test_db_path,
        )
        records = bundle_res["records"]
        self.assertIn(len(records), (2, 3))
        total = bundle_res["meta"]["bundle_total"]
        self.assertLessEqual(total, 250.0)
        self.assertAlmostEqual(total, sum(r["price"] for r in records), places=2)
        self.assertEqual(len({r["product_zh"] for r in records}), len(records))

        valid_badges = {"Teruji & Aman", "Layak Pertimbang", "Waspada: Cek Kualitas / Ulasan Minim"}
        for rec in records:
            self.assertNotIn("store_rating_5", rec)
            self.assertGreaterEqual(rec["trust_score"], 0)
            self.assertLessEqual(rec["trust_score"], 100)
            self.assertIn(rec["audit_badge"], valid_badges)

        # Saat filter lunak dilonggarkan (Toys + headset pada budget 30), max_budget tetap terkunci 100%
        tight_res = shopping_tools.advise_products(
            max_budget=30.0,
            category="Toys",
            keyword="headset",
            mode="budget_bundle",
            db_path=self.test_db_path,
        )
        self.assertIsNotNone(tight_res["relaxed_notice"])
        self.assertGreater(len(tight_res["records"]), 0)
        self.assertLessEqual(tight_res["meta"]["bundle_total"], 30.0)
        for rec in tight_res["records"]:
            self.assertLessEqual(rec["price"], 30.0)

    def test_4_numbers_are_grounded_guard_blocks_hallucinated_llm_summary(self) -> None:
        """Test 4: numbers_are_grounded menolak ringkasan LLM berangka palsu & endpoint memakai fallback aman."""
        sample_records = [
            {
                "name": "Earbud Bluetooth",
                "product_zh": "蓝牙耳机",
                "price": 159.28,
                "original_price": 216.15,
                "discount_percent": 26.3,
                "rating": 4.7,
                "review_count": 13870,
                "trust_score": 98,
                "audit_badge": "Teruji & Aman",
            }
        ]
        self.assertTrue(
            shopping_tools.numbers_are_grounded(
                "Pilih Earbud Bluetooth seharga 159.28 CNY (diskon 26.3%, rating 4.7/5, 13,870 ulasan, trust 98/100) dalam budget 200.",
                sample_records,
                extra_allowed_numbers=[200.0, 159.28, 40.72],
            )
        )
        self.assertFalse(
            shopping_tools.numbers_are_grounded(
                "Hanya ¥99999 dengan rating 5.9!",
                sample_records,
                extra_allowed_numbers=[200.0],
            )
        )
        self.assertFalse(
            shopping_tools.numbers_are_grounded(
                "Cuma Rp 50000 dan gratis ongkir 包邮!",
                sample_records,
                extra_allowed_numbers=[200.0],
            )
        )

        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", side_effect=lambda **_kw: _HallucinatingLLM()),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Guard QA", "guard_c3@hantong.ai")
            res = client.post(
                "/api/v1/studio/shopping/advise",
                headers=headers,
                json={
                    "mode": "single_best",
                    "category": "Electronics",
                    "keyword": "headset",
                    "max_budget": 200.0,
                    "priority": "safe_trusted",
                },
            )
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()
            self.assertNotIn("99999", data["ai_tradeoff_summary"])
            self.assertNotIn("77777", data["ai_tradeoff_summary"])
            self.assertNotIn("8888", data["ai_tradeoff_summary"])
            self.assertNotIn("5.9", data["ai_tradeoff_summary"])

    def test_5_studio_shopping_endpoint_e2e_and_error_propagation(self) -> None:
        """Test 5: Endpoint /studio/shopping/advise mode single_best & budget_bundle patuh kontrak + error LLM dipropagasi."""
        with (
            patch.object(main, "init_db", side_effect=lambda: db.ensure_db_initialized(self.test_db_path)),
            patch.object(llm_gateway, "get_llm", side_effect=lambda **_kw: _Always429LLM()),
            TestClient(main.app) as client,
        ):
            headers = self._register_and_headers(client, "Shopping E2E", "shop_c3@hantong.ai")

            req_top_keys = {
                "mode", "priority", "max_budget", "relaxed_notice",
                "bundle_total", "remaining_budget", "winner",
                "alternatives", "items", "ai_tradeoff_summary",
            }
            req_item_keys = {
                "name", "product_zh", "category", "platform", "price",
                "original_price", "discount_percent", "rating", "review_count",
                "specs", "trust_score", "audit_badge", "audit_reason",
            }

            for mode in ("single_best", "budget_bundle"):
                res = client.post(
                    "/api/v1/studio/shopping/advise",
                    headers=headers,
                    json={
                        "mode": mode,
                        "max_budget": 180.0,
                        "priority": "safe_trusted",
                    },
                )
                self.assertEqual(res.status_code, 200, res.text)
                data = res.json()
                self.assertTrue(req_top_keys.issubset(data.keys()))
                self.assertEqual(data["mode"], mode)
                self.assertLessEqual(data["bundle_total"], 180.0)
                self.assertAlmostEqual(
                    data["remaining_budget"],
                    round(180.0 - data["bundle_total"], 2),
                    places=2,
                )
                self.assertIsNotNone(data["winner"])
                self.assertGreater(len(data["items"]), 0)
                for item in data["items"]:
                    self.assertTrue(req_item_keys.issubset(item.keys()))
                    self.assertNotIn("store_rating_5", item)

        for exc_cls, msg in (
            (LLMRateLimitError, "429 Rate Limit"),
            (LLMServiceUnavailableError, "503 Unavailable"),
            (LLMConfigurationError, "Missing API Key"),
        ):
            with patch.object(shopping_agent, "get_llm", return_value=_RaiseDirectLLMError(exc_cls(msg))):
                with self.assertRaises(exc_cls):
                    shopping_agent.run("simulasi percakapan beli earbud")


if __name__ == "__main__":
    unittest.main()
