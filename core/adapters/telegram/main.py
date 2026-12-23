import os
import sys
import time
import traceback

from dotenv import load_dotenv
from telegram import Update
from telegram.error import BadRequest, NetworkError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ApplicationHandlerStop,
    ContextTypes,
    MessageHandler,
    TypeHandler,
    filters,
)

from core.ingestion.universal_ingestion import ingest_telegram_message
from core.mission.status import mission_status
from core.adapters.telegram.auth_evidence import CAPTURE_DISPATCHER
from core.adapters.telegram.business_members import (
    configured_members,
    handle_members,
    handle_members_callback,
)
from core.adapters.telegram.admin_brain import (
    configured_admin_brain,
    handle_admin_brain,
    handle_admin_brain_callback,
)
from core.adapters.telegram.purchase_report import configured_purchase_report, handle_purchase_report
from core.adapters.telegram.goods_export import configured_goods_export, handle_goods_export
from core.adapters.telegram.price_history import configured_price_history, handle_price_history
from core.adapters.telegram.material_usage import configured_material_usage, handle_material_usage
from core.adapters.telegram.purchase_order import (
    configured_purchase_order,
    handle_purchase_order,
    handle_purchase_order_callback,
    handle_purchase_order_edit,
)
from core.adapters.telegram.receipt_correction import (
    configured_receipt_correction,
    handle_receipt_correction,
    handle_receipt_correction_callback,
)
from core.adapters.telegram.stock_count import (
    configured_stock_count,
    handle_stock_count,
    handle_stock_count_callback,
    handle_stock_count_edit,
)
from core.adapters.telegram.stock_minimums import configured_stock_minimums, handle_stock_minimums
from core.adapters.telegram.finance import configured_finance, handle_finance, handle_finance_callback
from core.adapters.telegram.campaigns import configured_campaigns, handle_campaign_callback, handle_campaigns
from core.adapters.telegram.knowledge import configured_knowledge, handle_knowledge
from core.adapters.telegram.link_reader import configured_link_reader, handle_link, handle_link_callback
from core.adapters.telegram.sheet_import import handle_sheet_import
from core.adapters.telegram.video_reader import configured_video_reader, handle_video
from core.adapters.telegram.voice import configured_voice, dictation, handle_voice
from core.adapters.telegram.order_plan import configured_order_plan, handle_order_plan
from core.adapters.telegram.content import (configured_content, configured_poster, handle_content,
                                            handle_content_callback)
from core.adapters.telegram.product_images import (
    configured_product_images,
    handle_product_images,
    handle_product_images_callback,
)
from core.adapters.telegram.monthly_advice import configured_monthly_advice, handle_monthly_advice, monthly_rounds
from core.adapters.telegram.finance_import import (
    configured_finance_import,
    handle_finance_import,
    handle_finance_import_callback,
)
from core.adapters.telegram.photo_kind import (
    configured_photo_kind,
    handle_photo_kind,
    handle_photo_kind_callback,
)
from core.adapters.telegram.transfer_proof import (
    configured_transfer_proof,
    handle_transfer_proof,
    handle_transfer_proof_callback,
)
from core.adapters.telegram.product_stock import configured_product_stock, handle_product_stock
from core.adapters.telegram.web_login import (configured_reports_only, configured_web_data, configured_web_login,
                                              answer_reports_only, handle_web_login,
                                              web_address)
from core.adapters.web.server import WebServer
from core.adapters.telegram.record_edits import (
    configured_record_edits,
    handle_record_edits,
    handle_record_edits_callback,
)
from core.adapters.telegram.stock_records import (
    configured_stock_records,
    handle_stock_records,
    handle_stock_records_callback,
)
from core.adapters.telegram.products import configured_products, handle_products, handle_products_callback
from core.adapters.telegram.sales import configured_sales, handle_sales, handle_sales_callback
from core.adapters.telegram.suppliers import (
    configured_suppliers,
    handle_suppliers,
    handle_suppliers_callback,
)
from core.adapters.telegram.goods_receipt import (
    configured_goods_photo_reader,
    configured_goods_receipt,
    handle_goods_callback,
    handle_goods_receipt,
    reader_name,
)
from core.adapters.telegram.photo_recommendation import (
    configured_photo_recommendation,
    handle_photo_recommendation_callback,
    handle_recommended_photo,
)
from core.adapters.telegram.choice_memory import (
    configured_choice_memory,
    handle_choice_memory,
    handle_choice_memory_callback,
    offer_choices,
)
from core.adapters.telegram.specialist_router import (
    configured_specialist_router,
    handle_router,
    handle_router_callback,
    router_user,
)
from core.adapters.telegram.menu import handle_menu, handle_menu_callback, show_menu
from core.adapters.telegram.customer_registration import (
    configured_registration,
    handle_customer_callback,
    handle_customer_registration,
)

load_dotenv("/opt/aios/runtime/config/runtime.env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return

    await update.message.reply_text(
        "🤖 AIOS Online\n\n"
        "Version : 0.2.0\n"
        "Status  : Healthy"
    )
    await show_menu(update.message, update.effective_chat)


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    await show_menu(update.message, update.effective_chat)


async def route_business(update, context):
    """True when a business handler or Mission Control answered the message.

    Also the path of a command the Otak Admin usaha chose (rencana O1).
    """
    goods = getattr(context, "bot_data", {}).get("goods_receipt")
    reader = getattr(context, "bot_data", {}).get("goods_photo_reader")
    memory = getattr(context, "bot_data", {}).get("choice_memory")
    if await handle_members(update, getattr(context, "bot_data", {}).get("business_members")):
        return True
    # Tautan masuk web AIOS (rencana W1a).
    if await handle_web_login(update, getattr(context, "bot_data", {}).get("web_login")):
        return True
    # Memori pilihan (M2): ingatan, lupa <kata>, ingat <kata> = <arti>.
    if await handle_choice_memory(update, memory):
        return True
    # Pembuat Konten (KT1): buat konten ... untuk ..., konten, konten D-n.
    if await handle_content(update, getattr(context, "bot_data", {}).get("content"),
                            getattr(context, "bot_data", {}).get("social_posting")):
        return True
    # Gambar produk (AS1–AS3): a photo captioned gambar <produk>, gambar, gambar G-n.
    if await handle_product_images(update, getattr(context, "bot_data", {}).get("product_images")):
        return True
    if await handle_campaigns(update, getattr(context, "bot_data", {}).get("campaigns")):
        return True
    # Baca link (I5): baca <link> or a link alone; summarized, kept in Pengetahuan only after the Owner's ✅.
    if await handle_link(update, getattr(context, "bot_data", {}).get("link_reader")):
        return True
    # Pengetahuan (I4): a file captioned simpan pengetahuan, tanya: ..., pengetahuan; before every file reader.
    if await handle_knowledge(update, getattr(context, "bot_data", {}).get("knowledge")):
        return True
    # Excel/CSV into records (DK3): baca produk, catat po, impor bank on a table file; before their photo/PDF readers.
    data = getattr(context, "bot_data", {})
    if await handle_sheet_import(update, data.get("products"), data.get("purchase_order"), data.get("finance_import")):
        return True
    # Before goods receipt: a bare "supplier" line would read as a form label.
    if await handle_suppliers(update, getattr(context, "bot_data", {}).get("suppliers")):
        return True
    # Bare ubah / hapus produk, pesanan, hapus biaya (M1b-2): buttons to pick from.
    if await handle_record_edits(update, getattr(context, "bot_data", {}).get("record_edits")):
        return True
    # Before sisa bahan and goods receipt: the form has a "Bahan:" line.
    if await handle_products(update, getattr(context, "bot_data", {}).get("products"), reader):
        return True
    # Before every photo/file reader: an e-Statement PDF stays here (never archived, never to an AI).
    if await handle_finance_import(update, getattr(context, "bot_data", {}).get("finance_import")):
        return True
    # Before every other photo reader: a transfer receipt is read by the local AI only.
    if await handle_transfer_proof(update, getattr(context, "bot_data", {}).get("transfer_proof"), reader):
        return True
    # Saran bulanan (K5b) before keuangan: "saran bulanan" is its own command.
    if await handle_monthly_advice(update, getattr(context, "bot_data", {}).get("monthly_advice")):
        return True
    if await handle_finance(update, getattr(context, "bot_data", {}).get("finance")):
        return True
    if await handle_stock_records(update, getattr(context, "bot_data", {}).get("stock_records")):
        return True
    if await handle_product_stock(update, getattr(context, "bot_data", {}).get("product_stock")):
        return True
    # Before goods receipt: an order form has a "Barang:" line.
    if await handle_sales(update, getattr(context, "bot_data", {}).get("sales"), reader, memory):
        return True
    if await handle_stock_count(update, getattr(context, "bot_data", {}).get("stock_count")):
        return True
    if await handle_purchase_report(update, getattr(context, "bot_data", {}).get("purchase_report")):
        return True
    if await handle_material_usage(update, getattr(context, "bot_data", {}).get("material_usage")):
        return True
    # Perencana (O9): rencana, rencana P-12, rencana 500 <produk>; read only.
    if await handle_order_plan(update, getattr(context, "bot_data", {}).get("order_plan")):
        return True
    if await handle_purchase_order(update, getattr(context, "bot_data", {}).get("purchase_order"), reader, memory):
        return True
    if await handle_goods_export(update, getattr(context, "bot_data", {}).get("goods_export")):
        return True
    if await handle_price_history(update, getattr(context, "bot_data", {}).get("price_history")):
        return True
    if await handle_stock_minimums(update, getattr(context, "bot_data", {}).get("stock_minimums")):
        return True
    # Before goods receipt: the command contains "barang masuk".
    if await handle_receipt_correction(update, getattr(context, "bot_data", {}).get("receipt_correction")):
        return True
    registration = getattr(context, "bot_data", {}).get("customer_registration")
    if await handle_customer_registration(update, registration):
        return True
    if await handle_goods_receipt(update, goods, reader, memory):
        return True

    text = (update.message.text or "").strip().lower()

    # ===== Mission Control =====
    if text == "status":
        await update.message.reply_text(mission_status())
        return True

    return False


async def route_business_offering(update, context):
    """route_business; after a corrected photo reading, offer to remember each changed word (M2)."""
    if await route_business(update, context):
        await offer_choices(update, getattr(context, "bot_data", {}).get("choice_memory"))
        return True
    return False


async def route_photo(update, context):
    """A photo whose kind the person confirmed (rencana Q1, Ya): with rekomendasi
    tindakan on (rencana Q2) a surat jalan, nota or PO gets its recommendation
    with [Jalankan] [Batal]; otherwise, as in Q1, the business chain as if captioned."""
    if await handle_recommended_photo(update, getattr(context, "bot_data", {})):
        return True
    return await route_business(update, context)


async def answer_message(update, context):
    """True when the menu, the business chain or the Otak answered a message (chat and web)."""
    # Memahami video (I6): a video's words are heard and summarized here, for 📚 Pengetahuan.
    if await handle_video(update, getattr(context, "bot_data", {}).get("video_reader")):
        return True
    # Perintah suara (I3): a voice message is heard on this server, then answered as the same sentence typed.
    if await handle_voice(update, getattr(context, "bot_data", {}).get("voice"),
                          lambda spoken: answer_message(spoken, context)):
        return True
    if await handle_menu(update):
        return True
    router = getattr(context, "bot_data", {}).get("specialist_router")
    if await router_user(update, router):
        # Specialist Router (rencana R1b): one door for the Owner's and Admins' text, photos and mutasi; off unless enabled.
        photo_kind = getattr(context, "bot_data", {}).get("photo_kind")
        if await handle_router(update, router,
                               lambda business_update: route_business_offering(business_update, context),
                               lambda photo_update: handle_photo_kind(photo_update, photo_kind)):
            return True
    else:
        if await route_business_offering(update, context):
            return True
        # A photo without a caption: the local AI names its kind first (rencana Q1); off unless enabled.
        if await handle_photo_kind(update, getattr(context, "bot_data", {}).get("photo_kind")):
            return True
        brain = getattr(context, "bot_data", {}).get("admin_brain")
        if await handle_admin_brain(update, brain, lambda command_update: route_business(command_update, context)):
            return True
    return False


async def handle_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    goods = getattr(context, "bot_data", {}).get("goods_receipt")
    reader = getattr(context, "bot_data", {}).get("goods_photo_reader")
    if getattr(update, "edited_message", None) is not None:
        if await handle_stock_count_edit(update, getattr(context, "bot_data", {}).get("stock_count")):
            return
        if await handle_purchase_order_edit(update, getattr(context, "bot_data", {}).get("purchase_order")):
            return
        if await handle_goods_receipt(update, goods):
            return
        registration = getattr(context, "bot_data", {}).get("customer_registration")
        await handle_customer_registration(update, registration)
        return
    if (
        update.message is None
        or update.effective_user is None
        or update.effective_chat is None
    ):
        return

    # Only the immutable allowlisted snapshot is prepared here. Disk work has a
    # single nonblocking admission slot and never delays unrelated ingestion.
    CAPTURE_DISPATCHER.submit(update)

    if await answer_message(update, context):
        return
    ingestion = await ingest_telegram_message(update.message, context)

    if not ingestion.register_handoff_ready:
        return

    response = (
        "🤖 AIOS menerima input.\n\n"
        f"Jenis : {ingestion.input_type.value}\n"
        f"Request : {update.message.message_id}"
    )

    if ingestion.stored_path:
        response += f"\n\nDisimpan:\n{ingestion.stored_path}"

    if ingestion.manifest_path:
        response += f"\n\nManifest:\n{ingestion.manifest_path}"

    if ingestion.metadata:
        response += (
            f"\n\nMime : {ingestion.metadata.get('mime_type')}"
            f"\nUkuran : {ingestion.metadata.get('file_size_bytes')} byte"
        )

        if "width" in ingestion.metadata:
            response += (
                f"\nResolusi : "
                f"{ingestion.metadata['width']} x "
                f"{ingestion.metadata['height']}"
            )

    await update.message.reply_text(response)


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await handle_menu_callback(update, lambda command_update: route_business(command_update, context)):
        return
    if await handle_photo_recommendation_callback(update, getattr(context, "bot_data", {})):
        return
    if await handle_router_callback(update, getattr(context, "bot_data", {}).get("specialist_router"),
                                    lambda command_update: route_business(command_update, context)):
        return
    if await handle_choice_memory_callback(update, getattr(context, "bot_data", {}).get("choice_memory")):
        return
    brain = getattr(context, "bot_data", {}).get("admin_brain")
    if await handle_admin_brain_callback(update, brain, lambda command_update: route_business(command_update, context)):
        return
    if await handle_members_callback(update, getattr(context, "bot_data", {}).get("business_members")):
        return
    if await handle_finance_import_callback(update, getattr(context, "bot_data", {}).get("finance_import")):
        return
    if await handle_transfer_proof_callback(update, getattr(context, "bot_data", {}).get("transfer_proof")):
        return
    if await handle_photo_kind_callback(update, getattr(context, "bot_data", {}).get("photo_kind"),
                                        lambda photo_update: route_photo(photo_update, context)):
        return
    if await handle_link_callback(update, getattr(context, "bot_data", {}).get("link_reader")):
        return
    if await handle_content_callback(update, getattr(context, "bot_data", {}).get("content"),
                                     getattr(context, "bot_data", {}).get("social_posting")):
        return
    if await handle_product_images_callback(update, getattr(context, "bot_data", {}).get("product_images")):
        return
    data = getattr(context, "bot_data", {})
    if await handle_campaign_callback(update, data.get("campaigns"), data.get("content"), data.get("product_images")):
        return
    if await handle_suppliers_callback(update, getattr(context, "bot_data", {}).get("suppliers")):
        return
    if await handle_sales_callback(update, getattr(context, "bot_data", {}).get("sales")):
        return
    if await handle_products_callback(update, getattr(context, "bot_data", {}).get("products")):
        return
    if await handle_purchase_order_callback(update, getattr(context, "bot_data", {}).get("purchase_order")):
        return
    if await handle_stock_count_callback(update, getattr(context, "bot_data", {}).get("stock_count")):
        return
    if await handle_receipt_correction_callback(update, getattr(context, "bot_data", {}).get("receipt_correction")):
        return
    if await handle_stock_records_callback(update, getattr(context, "bot_data", {}).get("stock_records")):
        return
    if await handle_record_edits_callback(update, getattr(context, "bot_data", {}).get("record_edits")):
        return
    if await handle_finance_callback(update, getattr(context, "bot_data", {}).get("finance")):
        return
    registration = getattr(context, "bot_data", {}).get("customer_registration")
    if await handle_customer_callback(update, registration):
        return
    await handle_goods_callback(update, getattr(context, "bot_data", {}).get("goods_receipt"))


# Times of recent polling connection problems, to show when they persist.
NETWORK_WINDOW_SECONDS = 600
_NETWORK_PROBLEMS = []


async def handle_error(update, context: ContextTypes.DEFAULT_TYPE):
    """One line for a polling connection problem; full detail otherwise.

    The library retries polling by itself; without a handler every short
    network drop printed a whole traceback to the journal. The line keeps the
    cause and how many happened in the last 10 minutes, so a lasting outage
    stays visible.
    """
    error = getattr(context, "error", None)
    if update is None and isinstance(error, NetworkError) and not isinstance(error, BadRequest):
        now = time.monotonic()
        _NETWORK_PROBLEMS[:] = [t for t in _NETWORK_PROBLEMS if now - t < NETWORK_WINDOW_SECONDS] + [now]
        cause = type(error.__cause__ or error).__name__
        print(f"Telegram connection problem ({cause}), {len(_NETWORK_PROBLEMS)} in the last 10 minutes; "
              "retrying automatically.", flush=True)
        return
    # Type and stack only: messages can carry user text or addresses.
    print(f"Unhandled Telegram exception: {type(error).__name__}", file=sys.stderr, flush=True)
    traceback.print_tb(getattr(error, "__traceback__", None), file=sys.stderr)


async def set_commands(app):
    """The commands in Telegram's own Menu button next to the chat box."""
    commands = ([("web", "Tautan masuk web AIOS")] if app.bot_data.get("telegram_reports_only")
                else [("menu", "Buka menu tombol"), ("start", "Cek bot dan buka menu")])
    try:
        await app.bot.set_my_commands(commands)
    except Exception as error:
        print(f"Bot commands not set ({type(error).__name__}); /menu still works.", flush=True)


async def reports_only_gate(update, context):
    """Rencana W2: with AIOS_TELEGRAM_REPORTS_ONLY=1 the chat only sends reports; the rest is on the web."""
    if await answer_reports_only(update, getattr(context, "bot_data", {})):
        raise ApplicationHandlerStop


class _WebContext:
    def __init__(self, bot_data):
        self.bot_data = bot_data


async def start_web(app):
    """The web page (rencana W1a): same handlers, same process; on with AIOS_WEB_ENABLED=1."""
    login = app.bot_data.get("web_login")
    if login is None:
        return
    context = _WebContext(app.bot_data)

    async def answer_text(update, bot):
        return await answer_message(update, context)

    async def answer_press(update, bot):
        await handle_callback(update, context)
        return True

    server = WebServer(login, answer_text, answer_press, app.bot, configured_web_data(),
                       app.bot_data.get("business_members"), voice=app.bot_data.get("voice") is not None,
                       dictate=dictation(app.bot_data["voice"]) if app.bot_data.get("voice") is not None
                       and app.bot_data["voice"].installed() else None)  # I3-b: no 🎤 without the model
    host, port = web_address()
    try:
        await server.start(host, port)
    except OSError as error:
        print(f"Web: NOT started on {host}:{port} ({type(error).__name__})", flush=True)
        return
    app.bot_data["web_server"] = server
    print(f"Web: enabled on {host}:{port}", flush=True)


async def post_init(app):
    await set_commands(app)
    await start_web(app)
    advice = app.bot_data.get("monthly_advice")
    if advice is not None:
        # K5b: the monthly advice is made from the 1st, 08:30 WIB, and sent to the Owner once.
        app.create_task(monthly_rounds(app, advice))


def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN belum diisi di runtime.env")

    app = Application.builder().token(TOKEN).build()
    app.post_init = post_init

    app.bot_data["customer_registration"] = configured_registration()
    app.bot_data["goods_receipt"] = configured_goods_receipt()
    app.bot_data["goods_photo_reader"] = configured_goods_photo_reader()
    app.bot_data["business_members"] = configured_members()
    app.bot_data["web_login"] = configured_web_login()
    # Rencana W2: everything on the web; the chat only sends reports (and the `web` link).
    app.bot_data["telegram_reports_only"] = configured_reports_only()
    app.bot_data["suppliers"] = configured_suppliers()
    app.bot_data["stock_count"] = configured_stock_count()
    app.bot_data["receipt_correction"] = configured_receipt_correction()
    app.bot_data["purchase_report"] = configured_purchase_report()
    app.bot_data["finance"] = configured_finance()
    app.bot_data["finance_import"] = configured_finance_import()
    app.bot_data["monthly_advice"] = configured_monthly_advice()
    app.bot_data["content"] = configured_content()
    app.bot_data["social_posting"] = configured_poster()
    app.bot_data["product_images"] = configured_product_images()
    app.bot_data["campaigns"] = configured_campaigns()
    app.bot_data["knowledge"] = configured_knowledge()
    app.bot_data["link_reader"] = configured_link_reader()
    app.bot_data["video_reader"] = configured_video_reader(app.bot_data["link_reader"])
    app.bot_data["voice"] = configured_voice()
    app.bot_data["order_plan"] = configured_order_plan()
    app.bot_data["material_usage"] = configured_material_usage()
    app.bot_data["goods_export"] = configured_goods_export()
    app.bot_data["price_history"] = configured_price_history()
    app.bot_data["stock_minimums"] = configured_stock_minimums()
    app.bot_data["purchase_order"] = configured_purchase_order()
    app.bot_data["products"] = configured_products()
    app.bot_data["product_stock"] = configured_product_stock()
    app.bot_data["stock_records"] = configured_stock_records()
    app.bot_data["record_edits"] = configured_record_edits()
    app.bot_data["sales"] = configured_sales()
    app.bot_data["admin_brain"] = configured_admin_brain()
    app.bot_data["choice_memory"] = configured_choice_memory()
    # Reads the same memories (M2) before it proposes anything.
    app.bot_data["specialist_router"] = configured_specialist_router(app.bot_data["choice_memory"])
    # The same memory as `ingatan` / `lupa`: names on transfers use the same table and Ya buttons.
    app.bot_data["transfer_proof"] = configured_transfer_proof(app.bot_data["finance"], app.bot_data["sales"],
                                                               app.bot_data["choice_memory"])
    app.bot_data["photo_kind"] = configured_photo_kind()
    app.bot_data["photo_recommendation"] = configured_photo_recommendation()
    # Before everything else: in reports-only mode nothing below runs for chat input.
    app.add_handler(TypeHandler(Update, reports_only_gate), group=-1)
    # All edits, including slash-command edits, invalidate before command routing.
    app.add_handler(MessageHandler(filters.UpdateType.EDITED_MESSAGE, handle_update))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(MessageHandler(~filters.COMMAND, handle_update))
    app.add_error_handler(handle_error)

    print("AIOS Telegram Adapter Online...", flush=True)
    print("Telegram: " + ("REPORTS ONLY (everything on the web)" if app.bot_data["telegram_reports_only"]
                          else "full menu"), flush=True)
    # Visible in journalctl, so a missing runtime.env line is noticed early.
    # flush: under systemd stdout is block-buffered while polling runs.
    print(
        "Customer registration: "
        + ("enabled" if app.bot_data["customer_registration"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Goods receipt: "
        + ("enabled" if app.bot_data["goods_receipt"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Goods photo reading: "
        + ("DISABLED" if app.bot_data["goods_photo_reader"] is None
           else f"enabled ({reader_name(app.bot_data['goods_photo_reader'].fast)} first, "
                "local fallback)"
           if getattr(app.bot_data["goods_photo_reader"], "fast", None) is not None
           else "enabled (local AI only)"),
        flush=True,
    )

    print(
        "Business members: "
        + ("enabled" if app.bot_data["business_members"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Suppliers: " + ("enabled" if app.bot_data["suppliers"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Stock count: " + ("enabled" if app.bot_data["stock_count"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Receipt correction: " + ("enabled" if app.bot_data["receipt_correction"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Purchase report: " + ("enabled" if app.bot_data["purchase_report"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Material usage: " + ("enabled" if app.bot_data["material_usage"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Transfer proof photos: "
        + ("DISABLED" if app.bot_data["transfer_proof"] is None
           else "enabled (local AI only)" if app.bot_data["goods_photo_reader"] is not None
           else "enabled (photo reading off)"),
        flush=True,
    )
    print("Photo kind (uncaptioned photos): "
          + ("enabled (local AI only)" if app.bot_data["photo_kind"] is not None else "DISABLED"), flush=True)
    print("Photo recommendation: "
          + ("enabled" if app.bot_data["photo_recommendation"] is not None else "DISABLED"), flush=True)
    print("Monthly advice: " + ("DISABLED" if app.bot_data["monthly_advice"] is None
                                else "enabled (local AI only)" if os.environ.get("AIOS_BRAIN_ENABLED") == "1"
                                else "enabled (numbers only, no local AI)"), flush=True)
    content = app.bot_data["content"]
    print("Content maker: " + ("DISABLED" if content is None
                               else f"enabled ({', '.join(content.writers) or 'no AI'})"), flush=True)
    print("Buffer posting: " + ("enabled" if app.bot_data.get("social_posting") else "DISABLED"), flush=True)
    print("Campaigns: " + ("enabled" if app.bot_data["campaigns"] is not None else "DISABLED"), flush=True)
    knowledge = app.bot_data["knowledge"]
    print("Knowledge: " + ("DISABLED" if knowledge is None else "enabled (local AI)" if knowledge.has_model
                           else "enabled (search only, no local AI)"), flush=True)
    links = app.bot_data["link_reader"]
    print("Link reader: " + ("DISABLED" if links is None else f"enabled ({', '.join(links.writers) or 'no AI'})"),
          flush=True)
    video = app.bot_data["video_reader"]
    print("Video reader: " + ("DISABLED" if video is None else "enabled (AI lokal)" if video.installed()
                              else "enabled, model NOT downloaded"), flush=True)
    print("Order plan: " + ("enabled" if app.bot_data["order_plan"] is not None else "DISABLED"), flush=True)
    voice = app.bot_data["voice"]
    print("Voice commands: " + ("DISABLED" if voice is None else "enabled (local AI)" if voice.installed()
                                else "enabled, model NOT downloaded"), flush=True)
    print("Product images: " + ("enabled" if app.bot_data["product_images"] is not None else "DISABLED"),
          flush=True)
    print("Choice memory: " + ("enabled" if app.bot_data["choice_memory"] is not None else "DISABLED"), flush=True)
    print("Admin brain: " + ("enabled" if app.bot_data["admin_brain"] is not None else "DISABLED"), flush=True)
    print("Specialist router: " + ("enabled (Owner and Admin)" if app.bot_data["specialist_router"] is not None
                                   else "DISABLED"), flush=True)
    print(
        "Goods export: " + ("enabled" if app.bot_data["goods_export"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Price history: " + ("enabled" if app.bot_data["price_history"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Stock minimums: " + ("enabled" if app.bot_data["stock_minimums"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Purchase orders: " + ("enabled" if app.bot_data["purchase_order"] is not None else "DISABLED"),
        flush=True,
    )
    print(
        "Products: " + ("enabled" if app.bot_data["products"] is not None else "DISABLED"),
        flush=True,
    )

    app.run_polling()


if __name__ == "__main__":
    main()
