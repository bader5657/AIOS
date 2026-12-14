import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from core.mission import status


class FixedDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 8, 3, 14, 5, 6, tzinfo=tz)


class MissionStatusTests(unittest.TestCase):
    def test_reports_exact_evidenced_status_fields(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            image_root = root / "images"
            manifest_root = root / "manifests"
            image_root.mkdir()
            manifest_root.mkdir()
            (image_root / "first.jpg").touch()
            (image_root / "second.png").touch()
            (manifest_root / "first.json").touch()

            with (
                patch.object(status, "IMAGE_ROOT", image_root),
                patch.object(status, "MANIFEST_ROOT", manifest_root),
                patch.object(status, "datetime", FixedDateTime),
                patch.dict(
                    os.environ,
                    {
                        "AIOS_ENV": "verification",
                        "AIOS_CUSTOMER_REGISTRATION_ENABLED": "1",
                        "AIOS_CUSTOMER_REGISTRATION_DATABASE_URL": "host=db",
                        "AIOS_GOODS_RECEIPT_ENABLED": "0",
                    },
                ),
            ):
                result = status.mission_status()

        self.assertEqual(
            result,
            "🤖 AIOS Mission Control\n\n"
            "Status      : Running\n"
            "Version     : 0.2.0\n"
            "Environment : verification\n\n"
            "Storage\n"
            "Images      : 2\n"
            "Manifest    : 1\n\n"
            "Fitur\n"
            "Pelanggan   : aktif\n"
            "Barang masuk: nonaktif\n"
            "Baca foto   : nonaktif\n"
            "Pendaftaran : nonaktif\n"
            "Supplier    : nonaktif\n"
            "Sisa bahan  : nonaktif\n"
            "Koreksi     : nonaktif\n"
            "Batas stok  : nonaktif\n"
            "PO          : nonaktif\n"
            "Produk      : nonaktif\n"
            "Keuangan    : nonaktif\n"
            "Otak        : nonaktif\n"
            "Jenis foto  : nonaktif\n\n"
            "Time        : 2026-08-03 14:05:06",
        )
        self.assertNotIn("host=db", result)

    def test_goods_receipt_feature_line(self):
        base = {k: v for k, v in os.environ.items() if not k.startswith("AIOS_GOODS_RECEIPT_")}
        with patch.dict(os.environ, {**base, "AIOS_GOODS_RECEIPT_ENABLED": "1",
                                     "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}, clear=True):
            self.assertIn("Barang masuk: aktif", status.mission_status())
        for extra in ({}, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}):
            with patch.dict(os.environ, {**base, **extra}, clear=True):
                self.assertIn("Barang masuk: nonaktif", status.mission_status())

    def test_supplier_line_needs_goods_receipt(self):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("AIOS_GOODS_RECEIPT_") and k != "AIOS_SUPPLIERS_ENABLED"}
        goods = {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}
        with patch.dict(os.environ, {**base, **goods, "AIOS_SUPPLIERS_ENABLED": "1"}, clear=True):
            self.assertIn("Supplier    : aktif", status.mission_status())
        for extra in (goods, {"AIOS_SUPPLIERS_ENABLED": "1"}):
            with patch.dict(os.environ, {**base, **extra}, clear=True):
                self.assertIn("Supplier    : nonaktif", status.mission_status())

    def test_stock_minimums_line_needs_goods_receipt(self):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("AIOS_GOODS_RECEIPT_") and k != "AIOS_STOCK_MINIMUMS_ENABLED"}
        goods = {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}
        with patch.dict(os.environ, {**base, **goods, "AIOS_STOCK_MINIMUMS_ENABLED": "1"}, clear=True):
            self.assertIn("Batas stok  : aktif", status.mission_status())
        for extra in (goods, {"AIOS_STOCK_MINIMUMS_ENABLED": "1"}):
            with patch.dict(os.environ, {**base, **extra}, clear=True):
                self.assertIn("Batas stok  : nonaktif", status.mission_status())

    def test_purchase_orders_line_needs_goods_receipt(self):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("AIOS_GOODS_RECEIPT_") and k != "AIOS_PURCHASE_ORDERS_ENABLED"}
        goods = {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}
        with patch.dict(os.environ, {**base, **goods, "AIOS_PURCHASE_ORDERS_ENABLED": "1"}, clear=True):
            self.assertIn("PO          : aktif", status.mission_status())
        for extra in (goods, {"AIOS_PURCHASE_ORDERS_ENABLED": "1"}):
            with patch.dict(os.environ, {**base, **extra}, clear=True):
                self.assertIn("PO          : nonaktif", status.mission_status())

    def test_products_line_needs_goods_receipt(self):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("AIOS_GOODS_RECEIPT_") and k != "AIOS_PRODUCTS_ENABLED"}
        goods = {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}
        with patch.dict(os.environ, {**base, **goods, "AIOS_PRODUCTS_ENABLED": "1"}, clear=True):
            self.assertIn("Produk      : aktif", status.mission_status())
        for extra in (goods, {"AIOS_PRODUCTS_ENABLED": "1"}):
            with patch.dict(os.environ, {**base, **extra}, clear=True):
                self.assertIn("Produk      : nonaktif", status.mission_status())

    def test_finance_line_follows_goods_receipt(self):
        base = {k: v for k, v in os.environ.items() if not k.startswith("AIOS_GOODS_RECEIPT_")}
        goods = {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}
        with patch.dict(os.environ, {**base, **goods}, clear=True):
            self.assertIn("Keuangan    : aktif (data di server sendiri)", status.mission_status())
        with patch.dict(os.environ, base, clear=True):
            self.assertIn("Keuangan    : nonaktif", status.mission_status())

    def test_brain_line_needs_goods_receipt(self):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("AIOS_GOODS_RECEIPT_") and k != "AIOS_BRAIN_ENABLED"}
        goods = {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}
        with patch.dict(os.environ, {**base, **goods, "AIOS_BRAIN_ENABLED": "1"}, clear=True):
            self.assertIn("Otak        : aktif (AI lokal)", status.mission_status())
        for extra in (goods, {"AIOS_BRAIN_ENABLED": "1"}):
            with patch.dict(os.environ, {**base, **extra}, clear=True):
                self.assertIn("Otak        : nonaktif", status.mission_status())

    def test_photo_kind_line_is_always_local_only(self):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("AIOS_GOODS_RECEIPT_") and k != "AIOS_PHOTO_KIND_ENABLED"}
        goods = {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}
        keys = {"AIOS_ANTHROPIC_API_KEY": "uji", "AIOS_AI_ROUTER_API_KEY": "uji"}
        with patch.dict(os.environ, {**base, **goods, **keys, "AIOS_PHOTO_KIND_ENABLED": "1"}, clear=True):
            self.assertIn("Jenis foto  : aktif (AI lokal saja)", status.mission_status())
        for extra in (goods, {"AIOS_PHOTO_KIND_ENABLED": "1"}):
            with patch.dict(os.environ, {**base, **extra}, clear=True):
                self.assertIn("Jenis foto  : nonaktif", status.mission_status())

    def test_photo_reading_line_follows_the_flag(self):
        base = {k: v for k, v in os.environ.items() if not k.startswith("AIOS_GOODS_RECEIPT_")}
        with patch.dict(os.environ, {**base, "AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "1"}, clear=True):
            self.assertIn("Baca foto   : aktif", status.mission_status())
        for extra in ({}, {"AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "0"}):
            with patch.dict(os.environ, {**base, **extra}, clear=True):
                self.assertIn("Baca foto   : nonaktif", status.mission_status())

    def test_photo_reading_line_names_ai_router_when_its_key_is_set(self):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith(("AIOS_GOODS_RECEIPT_", "AIOS_AI_ROUTER_"))}
        on = {**base, "AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "1", "AIOS_AI_ROUTER_API_KEY": "k"}
        with patch.dict(os.environ, on, clear=True):
            self.assertIn("Baca foto   : aktif (AI Router, cadangan AI lokal)\n", status.mission_status())
        with patch.dict(os.environ, {**base, "AIOS_AI_ROUTER_API_KEY": "k"}, clear=True):
            self.assertIn("Baca foto   : nonaktif\n", status.mission_status())

    def test_an_anthropic_key_names_claude_for_photos_and_the_brain(self):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith(("AIOS_GOODS_RECEIPT_", "AIOS_AI_ROUTER_", "AIOS_ANTHROPIC_", "AIOS_BRAIN_"))}
        on = {**base, "AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "1", "AIOS_AI_ROUTER_API_KEY": "k",
              "AIOS_ANTHROPIC_API_KEY": "sk-ant-x", "AIOS_BRAIN_ENABLED": "1",
              "AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}
        with patch.dict(os.environ, on, clear=True):
            text = status.mission_status()
        self.assertIn("Baca foto   : aktif (Claude, cadangan AI lokal)\n", text)
        self.assertIn("Otak        : aktif (Claude, cadangan AI lokal)", text)
        self.assertNotIn("sk-ant", text)

    def test_customer_feature_is_reported_inactive_unless_fully_configured(self):
        cases = (
            {},
            {"AIOS_CUSTOMER_REGISTRATION_ENABLED": "1"},
            {"AIOS_CUSTOMER_REGISTRATION_DATABASE_URL": "host=db"},
            {
                "AIOS_CUSTOMER_REGISTRATION_ENABLED": "0",
                "AIOS_CUSTOMER_REGISTRATION_DATABASE_URL": "host=db",
            },
        )
        base = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("AIOS_CUSTOMER_REGISTRATION_")
        }
        for extra in cases:
            with self.subTest(extra=extra), patch.dict(os.environ, {**base, **extra}, clear=True):
                self.assertFalse(status.customer_registration_configured())
                self.assertIn("Pelanggan   : nonaktif", status.mission_status())

    def test_uses_unknown_when_environment_is_absent(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            image_root = root / "images"
            manifest_root = root / "manifests"
            image_root.mkdir()
            manifest_root.mkdir()

            environment = os.environ.copy()
            environment.pop("AIOS_ENV", None)
            with (
                patch.object(status, "IMAGE_ROOT", image_root),
                patch.object(status, "MANIFEST_ROOT", manifest_root),
                patch.object(status, "datetime", FixedDateTime),
                patch.dict(os.environ, environment, clear=True),
            ):
                result = status.mission_status()

        self.assertIn("Environment : unknown", result)

    def test_counts_only_top_level_entries_and_json_manifests(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            image_root = root / "images"
            manifest_root = root / "manifests"
            image_root.mkdir()
            manifest_root.mkdir()

            (image_root / "image.jpg").touch()
            (image_root / "nested").mkdir()
            (image_root / "nested" / "not_top_level.jpg").touch()
            (manifest_root / "included.json").touch()
            (manifest_root / "excluded.txt").touch()
            (manifest_root / "nested").mkdir()
            (manifest_root / "nested" / "not_top_level.json").touch()

            with (
                patch.object(status, "IMAGE_ROOT", image_root),
                patch.object(status, "MANIFEST_ROOT", manifest_root),
                patch.object(status, "datetime", FixedDateTime),
            ):
                result = status.mission_status()

        self.assertIn("Images      : 2", result)
        self.assertIn("Manifest    : 1", result)


if __name__ == "__main__":
    unittest.main()
