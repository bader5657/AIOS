import os
from datetime import datetime
from pathlib import Path


IMAGE_ROOT = Path("/opt/aios/data/documents/images")
MANIFEST_ROOT = Path("/opt/aios/data/documents/manifests")


def customer_registration_configured() -> bool:
    """Whether runtime.env turns Customer Registration on (config, not health)."""
    return os.getenv("AIOS_CUSTOMER_REGISTRATION_ENABLED") == "1" and bool(
        os.getenv("AIOS_CUSTOMER_REGISTRATION_DATABASE_URL")
    )


def goods_receipt_configured() -> bool:
    """Whether runtime.env turns goods receipt on (config, not health)."""
    return os.getenv("AIOS_GOODS_RECEIPT_ENABLED") == "1" and bool(
        os.getenv("AIOS_GOODS_RECEIPT_DATABASE_URL")
    )


def goods_photo_configured() -> bool:
    """Whether runtime.env turns delivery-note photo reading on (config, not health)."""
    return os.getenv("AIOS_GOODS_RECEIPT_PHOTO_ENABLED") == "1"


def claude_configured() -> bool:
    """Whether an Anthropic API key makes Claude answer first (Otak and photos)."""
    return bool(os.getenv("AIOS_ANTHROPIC_API_KEY"))


def goods_photo_router_configured() -> bool:
    """Whether photos are read first through AI Router (fast, paid), local AI as fallback."""
    return goods_photo_configured() and bool(os.getenv("AIOS_AI_ROUTER_API_KEY"))


def business_members_configured() -> bool:
    """Whether runtime.env turns Admin / Karyawan registration on (config, not health)."""
    return os.getenv("AIOS_BUSINESS_MEMBERS_ENABLED") == "1" and bool(
        os.getenv("AIOS_GOODS_RECEIPT_DATABASE_URL")
    )


def suppliers_configured() -> bool:
    """Whether runtime.env turns the supplier list on (config, not health)."""
    return os.getenv("AIOS_SUPPLIERS_ENABLED") == "1" and goods_receipt_configured()


def stock_count_configured() -> bool:
    """Whether runtime.env turns leftover-stock reports on (config, not health)."""
    return os.getenv("AIOS_STOCK_COUNT_ENABLED") == "1" and goods_receipt_configured()


def receipt_correction_configured() -> bool:
    """Whether runtime.env turns delivery-note cancelling on (config, not health)."""
    return os.getenv("AIOS_RECEIPT_CORRECTION_ENABLED") == "1" and goods_receipt_configured()


def stock_minimums_configured() -> bool:
    """Whether runtime.env turns stok menipis on (config, not health)."""
    return os.getenv("AIOS_STOCK_MINIMUMS_ENABLED") == "1" and goods_receipt_configured()


def purchase_orders_configured() -> bool:
    """Whether runtime.env turns PO pembelian (rencana 8b) on (config, not health)."""
    return os.getenv("AIOS_PURCHASE_ORDERS_ENABLED") == "1" and goods_receipt_configured()


def products_configured() -> bool:
    """Whether runtime.env turns produk dan resep (rencana No 7) on (config, not health)."""
    return os.getenv("AIOS_PRODUCTS_ENABLED") == "1" and goods_receipt_configured()


def admin_brain_configured() -> bool:
    """Whether runtime.env turns the Otak Admin usaha (rencana O1) on (config, not health)."""
    return os.getenv("AIOS_BRAIN_ENABLED") == "1" and goods_receipt_configured()


def photo_kind_configured() -> bool:
    """Whether runtime.env turns the pengenal jenis foto (rencana Q1a) on (config, not health)."""
    return os.getenv("AIOS_PHOTO_KIND_ENABLED") == "1" and goods_receipt_configured()


def mission_status() -> str:
    environment = os.getenv("AIOS_ENV", "unknown")
    customers = "aktif" if customer_registration_configured() else "nonaktif"
    goods = "aktif" if goods_receipt_configured() else "nonaktif"
    photo = "aktif" if goods_photo_configured() else "nonaktif"
    if goods_photo_configured() and claude_configured():
        photo = "aktif (Claude, cadangan AI lokal)"
    elif goods_photo_router_configured():
        photo = "aktif (AI Router, cadangan AI lokal)"
    members = "aktif" if business_members_configured() else "nonaktif"
    suppliers = "aktif" if suppliers_configured() else "nonaktif"
    counts = "aktif" if stock_count_configured() else "nonaktif"
    correction = "aktif" if receipt_correction_configured() else "nonaktif"
    minimums = "aktif" if stock_minimums_configured() else "nonaktif"
    orders = "aktif" if purchase_orders_configured() else "nonaktif"
    products = "aktif" if products_configured() else "nonaktif"
    finance = "aktif (data di server sendiri)" if goods_receipt_configured() else "nonaktif"
    brain = "nonaktif"
    if admin_brain_configured():
        brain = "aktif (Claude, cadangan AI lokal)" if claude_configured() else "aktif (AI lokal)"

    # Always the local AI only, whatever keys exist (Owner 2026-12-15).
    kinds = "aktif (AI lokal saja)" if photo_kind_configured() else "nonaktif"

    image_count = len(list(IMAGE_ROOT.glob("*")))
    manifest_count = len(list(MANIFEST_ROOT.glob("*.json")))

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return (
        "🤖 AIOS Mission Control\n\n"
        "Status      : Running\n"
        "Version     : 0.2.0\n"
        f"Environment : {environment}\n\n"
        "Storage\n"
        f"Images      : {image_count}\n"
        f"Manifest    : {manifest_count}\n\n"
        "Fitur\n"
        f"Pelanggan   : {customers}\n"
        f"Barang masuk: {goods}\n"
        f"Baca foto   : {photo}\n"
        f"Pendaftaran : {members}\n"
        f"Supplier    : {suppliers}\n"
        f"Sisa bahan  : {counts}\n"
        f"Koreksi     : {correction}\n"
        f"Batas stok  : {minimums}\n"
        f"PO          : {orders}\n"
        f"Produk      : {products}\n"
        f"Keuangan    : {finance}\n"
        f"Otak        : {brain}\n"
        f"Jenis foto  : {kinds}\n\n"
        f"Time        : {now}"
    )
