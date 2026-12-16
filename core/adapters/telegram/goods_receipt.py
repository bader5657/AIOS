"""Thin opt-in Telegram transport for the goods-receipt application."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import os
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from core.adapters.telegram.business_members import PACE_SECONDS, _send as _send_reply
from core.adapters.telegram.choice_memory import recall_then
from core.app.customer_registration import Actor
from core.app.goods_receipt import CONFIRM_COMMAND, WIB, GoodsReceipt
from core.app.goods_receipt_form import MAX_ITEMS, input_kind, is_photo_request
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, TooManyItems, form_from_reading

# Prefixed so goods and customer buttons never collide (64-byte limit).
CONFIRM_DATA = re.compile(r"bm:([0-9a-f]{48})")
# Ganti PO (rencana 8d lanjutan): open the choices, then pick one per sheet.
CHOOSE_DATA = re.compile(r"bmpo:([0-9a-f]{48})(?::([0-9]{1,2}))?")
PICK_DATA = re.compile(r"bmp:([0-9]{1,2}):(none|[0-9a-f]{32}-[0-9]{1,2})")
CANCEL_DATA = "batal_barang"
DISABLED = "Fungsi barang masuk belum diaktifkan."
FAILURE = "Permintaan barang masuk belum dapat dipastikan. Ulangi pesan atau tombol yang sama."
PHOTO_DISABLED = "Membaca foto belum diaktifkan. Ketik: catat barang masuk, lalu isi form."
PHOTO_FAILURE = ("Foto surat jalan belum bisa dibaca. Coba foto ulang lebih terang dan lurus, "
                 "atau ketik: catat barang masuk, lalu isi form.")
PHOTO_TOO_LARGE = "Foto terlalu besar (lebih dari 8 MB). Kirim sebagai foto biasa (Galeri, bukan File)."
PHOTO_UNSUPPORTED = ("File ini belum bisa dibaca. Kirim gambar JPG atau PNG, atau kirim sebagai foto "
                     "biasa (Galeri, bukan File).")
# Images sent "as file" keep full resolution; the vision model reads JPEG and PNG.
IMAGE_TYPES = ("image/jpeg", "image/png")
PHOTO_TASKS = set()  # Strong references until each background reading ends.
# One dedicated worker: a backlog of slow readings queues here and never takes
# the shared executor threads that typed forms and Simpan presses need.
PHOTO_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="goods-photo")
# The paid reader answers in seconds; it never waits behind a slow local reading.
FAST_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="goods-photo-fast")
READING_FAST = "Membaca foto surat jalan, biasanya kurang dari 1 menit. Tunggu saja, tidak perlu kirim ulang."
READING_SLOW = "Membaca foto surat jalan, bisa sampai 10 menit. Tunggu saja, tidak perlu kirim ulang."
FALLBACK_NOTICE = ("Pembaca foto cepat sedang tidak tersedia, foto dibaca AI lokal; bisa sampai 10 menit. "
                   "Tunggu saja, tidak perlu kirim ulang.")
ALERT_REFUSED = ("⚠️ {name} menolak membaca foto (kode {status}); kemungkinan kredit habis atau "
                 "kunci salah. Foto sementara dibaca AI lokal (lambat). Isi ulang kredit di {topup}; "
                 "bot otomatis kembali memakai {name}.")
ALERT_LIMIT = ("ℹ️ Batas {limit} foto per hari lewat {name} sudah tercapai. Foto berikutnya hari ini "
               "dibaca AI lokal (lambat). Besok kembali normal.")


def confirmation_buttons(token, choose=False):
    rows = [[
        InlineKeyboardButton("✅ Simpan", callback_data="bm:" + token),
        InlineKeyboardButton("❌ Batal", callback_data=CANCEL_DATA),
    ]]
    if choose:
        rows.append([InlineKeyboardButton("🔁 Ganti PO", callback_data="bmpo:" + token)])
    return InlineKeyboardMarkup(rows)


def _pick_data(command):
    """'pilih_po 0 <ref>' -> 'bmp:0:<ref>' and 'ganti_po <token> 5' -> 'bmpo:<token>:5', the button's data."""
    kind, first, second = command.split(" ")
    return f"bmpo:{first}:{second}" if kind == "ganti_po" else f"bmp:{first}:{second}"


def outgoing(reply):
    """(text, keyboard or None) for a goods reply."""
    buttons = getattr(reply, "buttons", ())
    if buttons:
        return str(reply), InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data=_pick_data(command))
                                                   for label, command in row] for row in buttons])
    preview, marker, confirmation = str(reply).rpartition("\nKirim: ")
    command, _, token = confirmation.partition(" ")
    if marker and command == CONFIRM_COMMAND and CONFIRM_DATA.fullmatch("bm:" + token):
        return (preview + "\nTekan Simpan untuk menyimpan atau Batal untuk membatalkan.",
                confirmation_buttons(token, getattr(reply, "choose", False)))
    return str(reply), None


class PhotoReaders:
    """Fast paid reader (Claude or AI Router) first when configured, local Ollama always as fallback."""

    def __init__(self, slow, fast=None):
        self.slow, self.fast = slow, fast
        self.alerted = {}  # Kind of Owner alert -> WIB date last sent (once a day each).

    def read(self, image):
        return self.slow.read(image)


def _daily_limit(value):
    try:
        limit = int(value)
    except (TypeError, ValueError):
        return None  # Missing or malformed: the reader's default.
    return limit if 0 <= limit <= 10_000 else None


def configured_goods_photo_reader():
    if os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_ENABLED") != "1":
        return None
    from core.adapters.ollama_goods_reader import OllamaDeliveryNoteReader
    slow = OllamaDeliveryNoteReader(
        os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL"), os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_MODEL"))
    fast = None
    key = os.environ.get("AIOS_AI_ROUTER_API_KEY")
    if os.environ.get("AIOS_ANTHROPIC_API_KEY"):
        # Claude directly (Owner 2026-12-11) takes the fast place of AI Router.
        from core.adapters.claude import ClaudeDeliveryNoteReader
        fast = ClaudeDeliveryNoteReader(os.environ["AIOS_ANTHROPIC_API_KEY"], os.environ.get("AIOS_ANTHROPIC_MODEL"),
                                        _daily_limit(os.environ.get("AIOS_ANTHROPIC_DAILY_LIMIT")))
    elif key:
        from core.adapters.ai_router_goods_reader import AiRouterDeliveryNoteReader
        fast = AiRouterDeliveryNoteReader(key, os.environ.get("AIOS_AI_ROUTER_MODEL"),
                                          _daily_limit(os.environ.get("AIOS_AI_ROUTER_DAILY_LIMIT")))
    return PhotoReaders(slow, fast)


def configured_goods_receipt():
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    dsn = os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")
    # Supplier list (rencana no 4) needs migration 0013 and its grants first.
    # Stok menipis (rencana F1) needs migration 0017 and its grants first.
    return GoodsReceipt(PostgresGoodsReceiptTransactions(dsn),
                        suppliers=os.environ.get("AIOS_SUPPLIERS_ENABLED") == "1",
                        minimums=os.environ.get("AIOS_STOCK_MINIMUMS_ENABLED") == "1",
                        # Surat jalan ke PO (8d) also needs migration 0021 and its grants.
                        orders=os.environ.get("AIOS_PURCHASE_ORDERS_ENABLED") == "1")


def _has_picture(message):
    return bool(getattr(message, "photo", None) or getattr(message, "document", None))


def _picture(message):
    """The largest photo size, or an image sent as a file; None for other files."""
    if getattr(message, "photo", None):
        return message.photo[-1]  # Telegram lists sizes smallest first.
    document = getattr(message, "document", None)
    if document is not None and getattr(document, "mime_type", None) in IMAGE_TYPES:
        return document
    return None


def _photo_source(message, kind):
    """The photo to read: captioned with a start command, or replied to with one."""
    if _has_picture(message) and is_photo_request(getattr(message, "caption", None)):
        return message
    replied = getattr(message, "reply_to_message", None)
    if kind == "start" and replied is not None and _has_picture(replied):
        return replied
    return None


async def handle_goods_receipt(update, goods, reader=None, memory=None):
    edited = getattr(update, "edited_message", None)
    message = update.message or edited
    if message is None:
        return False
    kind = input_kind(message.text) if type(message.text) is str else None
    if edited is not None and kind != "form":
        return await _quiet_edit(update, edited, goods)
    source = None if edited is not None else _photo_source(message, kind)
    if kind is None and source is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if goods is None:
        await message.reply_text(DISABLED)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.")
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    if source is not None:
        # Reading can take a while; never hold up the serial update queue for it.
        # A later message has a newer ID, so a slow reading cannot overtake it.
        task = asyncio.get_running_loop().create_task(_read_photo(message, source, actor, goods, reader, memory))
        PHOTO_TASKS.add(task)
        task.add_done_callback(PHOTO_TASKS.discard)
        return True
    try:
        if edited is not None:
            reply = await asyncio.to_thread(goods.invalidate_edit, actor, message.message_id)
        else:
            reply = await asyncio.to_thread(goods.handle, actor, message.message_id, message.text)
    except Exception:
        # Do not disclose database addresses, business data or bearer tokens.
        reply = FAILURE
    try:
        await _send(message, reply)
    finally:
        # A committed save is told to the Owner even if this reply failed.
        if edited is None:
            await _notify(message, reply)
    return True


async def _notify(source, reply):
    """Messages after a save (Owner notice, supplier questions); never undo it."""
    notices = getattr(reply, "notices", ())
    if not notices:
        return
    try:
        bot = source.get_bot()
    except Exception:
        return
    for number, notice in enumerate(notices):
        # Paced per chat; one failed message never stops the others.
        if number and notice.chat_id == notices[number - 1].chat_id:
            await asyncio.sleep(PACE_SECONDS)
        try:
            await _send_reply(bot, notice)
        except Exception:
            pass


async def _send(message, reply):
    text, markup = outgoing(reply)
    if markup is not None:
        await message.reply_text(text, reply_markup=markup, parse_mode=None)
    else:
        await message.reply_text(text, parse_mode=None)


async def _read_photo(message, source, actor, goods, reader, memory=None):
    try:
        await _read_photo_steps(message, source, actor, goods, reader, memory)
    except Exception:
        pass  # Telegram delivery failed; nothing was posted without a Simpan press.


async def _read_photo_steps(message, source, actor, goods, reader, memory=None):
    if reader is None:
        await message.reply_text(PHOTO_DISABLED, parse_mode=None)
        return
    try:
        # Only the Owner and active Admin / Karyawan may use the reader;
        # checked before any download or reading.
        allowed = await asyncio.to_thread(goods.authorized, actor, message.message_id)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return
    if not allowed:
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return
    photo = _picture(source)
    if photo is None:
        await message.reply_text(PHOTO_UNSUPPORTED, parse_mode=None)
        return
    if (getattr(photo, "file_size", None) or 0) > MAX_PHOTO_BYTES:
        await message.reply_text(PHOTO_TOO_LARGE, parse_mode=None)
        return
    readers = reader if isinstance(reader, PhotoReaders) else PhotoReaders(reader)
    fast, slow = readers.fast, readers.slow
    await message.reply_text(READING_SLOW if fast is None else READING_FAST, parse_mode=None)
    loop = asyncio.get_running_loop()
    try:
        file = await photo.get_file()
        image = bytes(await file.download_as_bytearray())
        form = None
        if fast is not None:
            try:
                form, problem = form_from_reading(await loop.run_in_executor(FAST_EXECUTOR, fast.read, image))
                print(f"Goods photo: read with {reader_name(fast)}", flush=True)
            except TooManyItems:
                raise
            except Exception as error:
                form = None
                status = getattr(error, "status", None)
                # Journal only: never the key, the photo or the answer text.
                print(f"Goods photo: {reader_name(fast)} unavailable ({status or type(error).__name__}), "
                      "reading with local AI", flush=True)
                await message.reply_text(FALLBACK_NOTICE, parse_mode=None)
                await _alert_owner(message, goods, readers, status, fast)
        if form is None:
            form, problem = form_from_reading(await loop.run_in_executor(PHOTO_EXECUTOR, slow.read, image))
    except TooManyItems as error:
        await message.reply_text(
            f"Surat jalan ini berisi {error.count} barang; satu catatan maksimal {MAX_ITEMS} barang. "
            "Tidak ada yang dicatat. Ketik: catat barang masuk, lalu isi form dibagi dua.",
            parse_mode=None)
        return
    except Exception:
        await message.reply_text(PHOTO_FAILURE, parse_mode=None)
        return
    note = "" if problem is None else "Perhatian: " + problem + "\n"

    async def preview(form):
        await message.reply_text(
            "Hasil baca foto (dibaca AI, periksa dulu terutama tanggal dan jumlah):\n" + note + "\n" + form
            + "\n\nKalau ada yang salah atau ingin menambah harga: salin teks di atas, "
            "perbaiki, lalu kirim.", parse_mode=None)
        try:
            reply = await asyncio.to_thread(goods.handle, actor, message.message_id, form)
        except Exception:
            reply = FAILURE
        await _send(message, reply)

    # Memori pilihan (M2): remembered words are asked about first, [Ya] [Ubah].
    await recall_then(message, actor, memory, form, preview)


def reader_name(fast, field="name", default="AI Router"):
    """The paid reader's name for messages and the journal (AI Router predates the name)."""
    value = getattr(fast, field, None)
    return value if type(value) is str else default


async def _alert_owner(message, goods, reader, status, fast):
    """Tell the Owner once a day that the paid reader refused or hit its cap."""
    name = reader_name(fast)
    if status == "limit":
        kind, text = "limit", ALERT_LIMIT.format(limit=getattr(fast, "daily_limit", None), name=name)
    elif type(status) is int:
        kind, text = "refused", ALERT_REFUSED.format(status=status, name=name,
                                                     topup=reader_name(fast, "topup", "hPanel"))
    else:
        return  # Timeouts and network blips: the sender notice is enough.
    alerted = reader.alerted
    today = datetime.now(WIB).date()
    if alerted.get(kind) == today:
        return
    alerted[kind] = today
    try:
        owner = await asyncio.to_thread(goods.owner_chat)
        if owner is not None:
            await message.get_bot().send_message(owner, text, parse_mode=None)
    except Exception:
        pass  # The reading itself goes on with the local AI.


async def _quiet_edit(update, edited, goods):
    """An edit that no longer reads as a form still cancels its stored draft."""
    user, chat = update.effective_user, update.effective_chat
    if goods is None or user is None or chat is None:
        return False
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        reply = await asyncio.to_thread(goods.invalidate_edit, actor, edited.message_id, True)
    except Exception:
        return False  # Customer handling continues; a stale preview is rechecked on press.
    if reply is None:
        return False
    await edited.reply_text(reply, parse_mode=None)
    return True


async def handle_goods_callback(update, goods):
    """Map a preview button to the typed command; same authorization path."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    match = CONFIRM_DATA.fullmatch(data) if type(data) is str else None
    choose = CHOOSE_DATA.fullmatch(data) if type(data) is str else None
    pick = PICK_DATA.fullmatch(data) if type(data) is str else None
    if data != CANCEL_DATA and match is None and choose is None and pick is None:
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    if goods is None or message is None or user is None or chat is None:
        reply = DISABLED if goods is None else "Akses ditolak."
        if chat is not None:
            await query.get_bot().send_message(chat.id, reply, parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    if choose is not None:
        text = "ganti_po " + choose.group(1) + ("" if choose.group(2) is None else " " + choose.group(2))
    elif pick is not None:
        text = f"pilih_po {pick.group(1)} {pick.group(2)}"
    else:
        text = "batal barang" if match is None else CONFIRM_COMMAND + " " + match.group(1)
    try:
        # The pressed preview's own message ID orders the request after its draft.
        reply = await asyncio.to_thread(goods.handle, actor, message.message_id, text)
        handled = True
    except Exception:
        reply, handled = FAILURE, False
    # Deliver the outcome first: if sending fails, the keyboard stays as the retry.
    try:
        body, markup = outgoing(reply)
        if markup is not None:
            await query.get_bot().send_message(chat.id, body, reply_markup=markup, parse_mode=None)
        else:
            await query.get_bot().send_message(chat.id, body, parse_mode=None)
    finally:
        # A committed save is told to the Owner even if this reply failed.
        await _notify(query, reply)
    # Ganti PO keeps the preview's buttons: Simpan there still saves (with the picks).
    if handled and choose is None:
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass  # A stale keyboard is harmless: every press is rechecked.
    return True
