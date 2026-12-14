"""Thin opt-in Telegram transport for rekomendasi tindakan (rencana Q2).

A photo sent without a caption is archived first, exactly as before. Then,
only when AIOS_PHOTO_RECOMMENDATION_ENABLED=1, and only for the Owner, an
Admin or a Karyawan, it is looked at in the background:

1. The local AI (never Claude) says what kind of paper it is, so a bank
   transfer or statement never leaves the server.
2. A surat jalan, nota or PO is read with that paper's own instructions, by
   the local AI too: the kind is only a guess, so a bank paper guessed wrong
   still never leaves the server (fail closed). A photo sent with a caption
   keeps the fast reader, because the person named the paper.
3. `Recommender` matches the names against the database lists and asks
   when a name is not found or fits two lists.
4. The recommendation is the existing preview of that paper, with its
   Simpan button shown as Jalankan. Pressing it is the existing Simpan.
"""
import asyncio
from datetime import datetime, timedelta, timezone
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.goods_receipt import PHOTO_EXECUTOR, PHOTO_TASKS, PhotoReaders, _picture, outgoing
from core.app.business_members import Reply
from core.app.customer_registration import Actor
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, TooManyItems, form_from_reading
from core.app.photo_recommendation import (
    CLASSIFY_INSTRUCTIONS, CLASSIFY_REQUEST, CLASSIFY_SCHEMA, NOTA, PAPERS, PO, RUN, SURAT_JALAN,
    Recommender,
)
from core.app.purchase_order_photo import PO_READING_INSTRUCTIONS, PO_READING_SCHEMA, form_from_po_reading
from core.app.sales_photo import SALES_READING_INSTRUCTIONS, SALES_READING_SCHEMA, form_from_sales_reading

LOOKING = ("📷 Foto tanpa keterangan sudah diarsipkan. Saya cek dulu jenisnya dengan AI di server; "
           "bisa beberapa menit. Tunggu saja, tidak perlu kirim ulang.")
READING = "Foto terbaca sebagai {kind}. Sekarang saya baca isinya dengan AI di server; bisa beberapa menit…"
UNREADABLE = ("Jenis foto belum bisa dikenali. Foto tetap diarsipkan. Bila ini surat jalan, nota, atau PO, "
              "kirim ulang dengan keterangan: barang masuk, baca nota, atau catat po.")
PAPER_FAILURE = ("Isi foto belum bisa dibaca. Coba foto ulang lebih terang dan lurus, atau kirim dengan "
                 "keterangan: barang masuk, baca nota, atau catat po.")
ONLY_PO_DECIDERS = "Foto terbaca sebagai PO. PO hanya dicatat oleh Owner dan Admin, jadi tidak dibaca lebih lanjut."
TOO_MANY = ("Kertas ini berisi {count} barang, lebih dari batas satu catatan. Tidak ada yang dicatat. "
            "Ketik formnya dibagi dua.")
NOT_ON = "Fitur untuk {kind} belum aktif di server, jadi belum ada rekomendasi."
KIND_NAME = {SURAT_JALAN: "surat jalan", NOTA: "nota penjualan", PO: "PO pembelian"}
SIMPAN, JALANKAN = "✅ Simpan", "▶️ Jalankan"
REQUESTS = {SURAT_JALAN: None, NOTA: "Read this sales nota.", PO: "Read this purchase order."}


def configured_photo_recommendation():
    """On with AIOS_PHOTO_RECOMMENDATION_ENABLED=1; needs goods receipt (roles and lists)."""
    if (os.environ.get("AIOS_PHOTO_RECOMMENDATION_ENABLED") != "1"
            or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1"):
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return Recommender(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


def _today():
    return datetime.now(timezone(timedelta(hours=7))).date()  # WIB, as the bot's days


def unlabeled_photo(message):
    """A photo (or image file) with no caption, sent by the person themselves."""
    if message is None or _picture(message) is None:
        return False
    caption = getattr(message, "caption", None)
    return ((caption is None or (type(caption) is str and not caption.strip()))
            and getattr(message, "forward_origin", None) is None
            and getattr(message, "sender_chat", None) is None
            and getattr(message, "via_bot", None) is None)


def handle_unlabeled_photo(update, services):
    """Start the background look at a photo without a caption; True when started.

    services: the bot_data dict (photo_recommendation, goods_photo_reader,
    goods_receipt, sales, purchase_order).
    """
    message = getattr(update, "message", None)
    recommender = services.get("photo_recommendation")
    reader = services.get("goods_photo_reader")
    user, chat = getattr(update, "effective_user", None), getattr(update, "effective_chat", None)
    if recommender is None or reader is None or user is None or chat is None or not unlabeled_photo(message):
        return False
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    task = asyncio.get_running_loop().create_task(_look(message, actor, recommender, reader, services))
    PHOTO_TASKS.add(task)
    task.add_done_callback(PHOTO_TASKS.discard)
    return True


async def _look(message, actor, recommender, reader, services):
    try:
        await _look_steps(message, actor, recommender, reader, services)
    except Exception:
        pass  # Telegram delivery failed; nothing was saved without a button press.


async def _look_steps(message, actor, recommender, reader, services):
    try:
        allowed = await asyncio.to_thread(recommender.authorized, actor)
    except Exception:
        return  # The archive reply already answered.
    if not allowed:
        return  # Others keep today's answer: archived only.
    photo = _picture(message)
    if (getattr(photo, "file_size", None) or 0) > MAX_PHOTO_BYTES:
        return
    readers = reader if isinstance(reader, PhotoReaders) else PhotoReaders(reader)
    await message.reply_text(LOOKING, parse_mode=None)
    loop = asyncio.get_running_loop()
    try:
        file = await photo.get_file()
        image = bytes(await file.download_as_bytearray())
        kind = await loop.run_in_executor(PHOTO_EXECUTOR, classify, readers.slow, image)
    except Exception:
        await message.reply_text(UNREADABLE, parse_mode=None)
        return
    bot = message.get_bot()
    if kind not in PAPERS:
        await _deliver(bot, recommender.not_a_paper(actor, kind).replies)
        return
    await message.reply_text(READING.format(kind=KIND_NAME[kind]), parse_mode=None)
    await _read_and_start(bot, actor, recommender, readers, services, kind, image, message.message_id)


def classify(local, image):
    """The kind of paper, by the local AI only: a bank paper never leaves the server."""
    answer = local.read(image, instructions=CLASSIFY_INSTRUCTIONS, schema=CLASSIFY_SCHEMA,
                        request=CLASSIFY_REQUEST)
    kind = answer.get("jenis") if type(answer) is dict else None
    return kind if type(kind) is str else "lainnya"


def read_paper(kind, chosen, image):
    """(form, notes, written) for a surat jalan, nota or PO, read by `chosen`."""
    if kind == SURAT_JALAN:
        form, problem = form_from_reading(chosen.read(image))
        return form, [] if problem is None else ["Perhatian: " + problem], None
    if kind == NOTA:
        reading = chosen.read(image, instructions=SALES_READING_INSTRUCTIONS, schema=SALES_READING_SCHEMA,
                              request=REQUESTS[NOTA])
        return form_from_sales_reading(reading, False, today=_today())
    reading = chosen.read(image, instructions=PO_READING_INSTRUCTIONS, schema=PO_READING_SCHEMA,
                          request=REQUESTS[PO])
    form, notes = form_from_po_reading(reading)
    return form, notes, None


async def _read_and_start(bot, actor, recommender, readers, services, kind, image, message_id, forced=False):
    if kind == PO:
        orders = services.get("purchase_order")
        try:
            allowed = orders is not None and await asyncio.to_thread(orders.authorized, actor)
        except Exception:
            allowed = False
        if not allowed:  # checked before reading, as for a PO photo with its caption
            await bot.send_message(actor.chat_id, ONLY_PO_DECIDERS if orders is not None
                                   else NOT_ON.format(kind=KIND_NAME[PO]), parse_mode=None)
            return
    loop = asyncio.get_running_loop()
    try:
        # Local AI only: the kind is a guess, so this photo may still be a bank paper.
        result = await loop.run_in_executor(PHOTO_EXECUTOR, read_paper, kind, readers.slow, image)
    except TooManyItems as error:
        await bot.send_message(actor.chat_id, TOO_MANY.format(count=error.count), parse_mode=None)
        return
    except Exception:
        await bot.send_message(actor.chat_id, PAPER_FAILURE, parse_mode=None)
        return
    form, notes, written = result
    extra = {"image": image, "notes": list(notes), "written": written}
    try:
        step = await asyncio.to_thread(recommender.start, actor, kind, form, extra, forced)
    except Exception:
        await bot.send_message(actor.chat_id, FAILURE, parse_mode=None)
        return
    await _run(bot, actor, recommender, readers, services, step, message_id)


async def _run(bot, actor, recommender, readers, services, step, message_id):
    """Send a step: its messages, then the preview when ready, or read again as another kind."""
    await _deliver(bot, step.replies)
    if step.reread is not None:
        image = (step.extra or {}).get("image")
        if image is None:
            return
        await _read_and_start(bot, actor, recommender, readers, services, step.reread, image, message_id,
                              forced=True)
        return
    if step.ready is None:
        return
    ready = step.ready
    notes, written = ready.extra.get("notes") or [], ready.extra.get("written")
    await bot.send_message(actor.chat_id, ready.header, parse_mode=None)
    if ready.kind == SURAT_JALAN:
        goods = services.get("goods_receipt")
        if goods is None:
            await bot.send_message(actor.chat_id, NOT_ON.format(kind=KIND_NAME[ready.kind]), parse_mode=None)
            return
        if notes:
            await bot.send_message(actor.chat_id, "\n".join(notes), parse_mode=None)
        try:
            reply = await asyncio.to_thread(goods.handle, actor, message_id, ready.form)
        except Exception:
            reply = FAILURE
        text, markup = outgoing(reply)
        rows = () if markup is None else tuple(tuple((button.text, button.callback_data) for button in row)
                                               for row in markup.inline_keyboard)
        await _deliver(bot, [jalankan(Reply(actor.chat_id, text, rows))])
        return
    service = services.get("sales" if ready.kind == NOTA else "purchase_order")
    if service is None:
        await bot.send_message(actor.chat_id, NOT_ON.format(kind=KIND_NAME[ready.kind]), parse_mode=None)
        return
    try:
        if ready.kind == NOTA:
            replies = await asyncio.to_thread(service.prepare_read, actor, ready.form, notes, written)
        else:
            replies = await asyncio.to_thread(service.prepare_read, actor, message_id, ready.form, notes)
    except Exception:
        await bot.send_message(actor.chat_id, FAILURE, parse_mode=None)
        return
    await _deliver(bot, [jalankan(reply) for reply in replies])


def _jalankan_text(text):
    return (str(text).replace("Tekan Simpan untuk menyimpan", "Tekan Jalankan untuk mencatat")
            .replace("tekan Simpan", "tekan Jalankan"))


def _label(label):
    return JALANKAN if label == SIMPAN else label


def jalankan(reply):
    """The preview's Simpan shown as Jalankan; the button data (the existing Simpan) is unchanged."""
    if not isinstance(reply, Reply):
        return reply
    if not reply.buttons:
        return Reply(reply.chat_id, _jalankan_text(reply.text), (), reply.force_reply)
    buttons = reply.buttons
    if buttons and type(buttons[0][0]) is str:  # one row of (label, data)
        buttons = tuple((_label(label), data) for label, data in buttons)
    else:
        buttons = tuple(tuple((_label(label), data) for label, data in row) for row in buttons)
    return Reply(reply.chat_id, _jalankan_text(reply.text), buttons, reply.force_reply)


async def handle_photo_recommendation_callback(update, services):
    """A button on a recommendation question; False if the data is not ours."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or not RUN.fullmatch(data):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    recommender = services.get("photo_recommendation")
    if recommender is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, "Rekomendasi foto belum aktif." if recommender is None
                                   else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        step = await asyncio.to_thread(recommender.press, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: a token is used once.
    reader = services.get("goods_photo_reader")
    readers = reader if isinstance(reader, PhotoReaders) or reader is None else PhotoReaders(reader)
    if readers is None and step.reread is not None:
        await bot.send_message(chat.id, "Membaca foto belum diaktifkan.", parse_mode=None)
        return True
    # The question's own message ID orders the preview's draft after the photo.
    task = asyncio.get_running_loop().create_task(
        _run_safely(bot, actor, recommender, readers, services, step, message.message_id))
    PHOTO_TASKS.add(task)
    task.add_done_callback(PHOTO_TASKS.discard)
    return True


async def _run_safely(*args):
    try:
        await _run(*args)
    except Exception:
        pass  # Telegram delivery failed; nothing was saved without a button press.
