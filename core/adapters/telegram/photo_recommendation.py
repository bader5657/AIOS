"""Thin opt-in Telegram transport for rekomendasi tindakan (rencana Q2).

Builds on the pengenal jenis foto (rencana Q1, `photo_kind`): a photo sent
without a caption is looked at by the local AI, and the person confirms its
kind with Ya (or picks one). For a surat jalan, nota or PO, Q1 then hands the
photo on with the matching caption. With AIOS_PHOTO_RECOMMENDATION_ENABLED=1
it comes here instead of straight to that reader:

1. The paper is read by the reader that already reads it, exactly as a photo
   sent with that caption (Claude or AI Router first, the local AI as
   fallback): the person has named the paper, as with a caption.
2. `Recommender` matches the names against the database lists and asks when
   a name is not found or fits two lists.
3. The recommendation is the existing preview of that paper, with its Simpan
   button shown as Jalankan. Pressing it is the existing Simpan.

Off, Q1 goes on exactly as before. A photo sent with a caption never comes here.
"""
import asyncio
from datetime import datetime, timedelta, timezone
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.choice_memory import recall_then
from core.adapters.telegram.goods_receipt import (
    FAST_EXECUTOR, PHOTO_EXECUTOR, PHOTO_TASKS, PhotoReaders, _alert_owner, _picture, outgoing, reader_name,
)
from core.app.business_members import Reply
from core.app.customer_registration import Actor
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, TooManyItems, form_from_reading
from core.app.photo_recommendation import NOTA, PO, RUN, SURAT_JALAN, Recommender
from core.app.purchase_order_photo import PO_READING_INSTRUCTIONS, PO_READING_SCHEMA, form_from_po_reading
from core.app.sales_photo import SALES_READING_INSTRUCTIONS, SALES_READING_SCHEMA, form_from_sales_reading

# The captions Q1 hands on (core.app.photo_kind.KINDS) -> the paper.
CAPTION_KINDS = {"barang masuk": SURAT_JALAN, "baca nota": NOTA, "catat po": PO}
READING_FAST = "Membaca isi foto {kind}, biasanya kurang dari 1 menit. Tunggu saja, tidak perlu kirim ulang."
READING_SLOW = "Membaca isi foto {kind}, bisa sampai 10 menit. Tunggu saja, tidak perlu kirim ulang."
FALLBACK_NOTICE = ("Pembaca foto cepat sedang tidak tersedia, foto dibaca AI lokal; bisa sampai 10 menit. "
                   "Tunggu saja, tidak perlu kirim ulang.")
PAPER_FAILURE = ("Isi foto belum bisa dibaca. Coba foto ulang lebih terang dan lurus, atau kirim dengan "
                 "keterangan: barang masuk, baca nota, atau catat po.")
ONLY_PO_DECIDERS = "PO hanya dicatat oleh Owner dan Admin."
TOO_MANY = ("Kertas ini berisi {count} barang, lebih dari batas satu catatan. Tidak ada yang dicatat. "
            "Ketik formnya dibagi dua.")
NOT_ON = "Fitur untuk {kind} belum aktif di server, jadi belum ada rekomendasi."
PHOTO_OFF = "Membaca foto belum diaktifkan."
KIND_NAME = {SURAT_JALAN: "surat jalan", NOTA: "nota penjualan", PO: "PO pembelian"}
SIMPAN, JALANKAN = "✅ Simpan", "▶️ Jalankan"
REQUESTS = {NOTA: "Read this sales nota.", PO: "Read this purchase order."}


def configured_photo_recommendation():
    """On with AIOS_PHOTO_RECOMMENDATION_ENABLED=1; needs goods receipt (roles and lists).
    Photos reach it only through the pengenal jenis foto (AIOS_PHOTO_CLASSIFIER_ENABLED=1)."""
    if (os.environ.get("AIOS_PHOTO_RECOMMENDATION_ENABLED") != "1"
            or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1"):
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return Recommender(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


def _today():
    return datetime.now(timezone(timedelta(hours=7))).date()  # WIB, as the bot's days


def _readers(reader):
    return reader if isinstance(reader, PhotoReaders) or reader is None else PhotoReaders(reader)


async def handle_recommended_photo(update, services):
    """A photo Q1 hands on after Ya; True when the recommendation takes it.

    services: the bot_data dict (photo_recommendation, goods_photo_reader,
    goods_receipt, sales, purchase_order).
    """
    message = getattr(update, "message", None)
    recommender = services.get("photo_recommendation")
    caption = getattr(message, "caption", None)
    kind = CAPTION_KINDS.get(" ".join(caption.split()).casefold()) if type(caption) is str else None
    user, chat = getattr(update, "effective_user", None), getattr(update, "effective_chat", None)
    if recommender is None or kind is None or user is None or chat is None or _picture(message) is None:
        return False
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    task = asyncio.get_running_loop().create_task(_start(message, actor, kind, recommender, services))
    PHOTO_TASKS.add(task)
    task.add_done_callback(PHOTO_TASKS.discard)
    return True


async def _start(message, actor, kind, recommender, services):
    bot = message.get_bot()
    try:
        readers = _readers(services.get("goods_photo_reader"))
        if readers is None:
            await bot.send_message(actor.chat_id, PHOTO_OFF, parse_mode=None)
            return
        try:
            allowed = await asyncio.to_thread(recommender.authorized, actor)
        except Exception:
            allowed = False
        if not allowed:
            await bot.send_message(actor.chat_id, "Akses ditolak.", parse_mode=None)
            return
        photo = _picture(message)
        if (getattr(photo, "file_size", None) or 0) > MAX_PHOTO_BYTES:
            return
        file = await photo.get_file()
        image = bytes(await file.download_as_bytearray())
        await _read_and_start(bot, actor, recommender, readers, services, kind, image, message.message_id)
    except Exception:
        pass  # Telegram delivery failed; nothing was saved without a button press.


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
    fast, slow = readers.fast, readers.slow
    await bot.send_message(actor.chat_id, (READING_SLOW if fast is None else READING_FAST)
                           .format(kind=KIND_NAME[kind]), parse_mode=None)
    loop = asyncio.get_running_loop()
    result = None
    try:
        if fast is not None:
            try:
                result = await loop.run_in_executor(FAST_EXECUTOR, read_paper, kind, fast, image)
                print(f"Recommendation photo: read with {reader_name(fast)}", flush=True)
            except TooManyItems:
                raise
            except Exception as error:
                status = getattr(error, "status", None)
                # Journal only: never the key, the photo or the answer text.
                print(f"Recommendation photo: {reader_name(fast)} unavailable "
                      f"({status or type(error).__name__}), reading with local AI", flush=True)
                await bot.send_message(actor.chat_id, FALLBACK_NOTICE, parse_mode=None)
                goods = services.get("goods_receipt")
                if goods is not None:
                    await _alert_owner(_Sender(bot), goods, readers, status, fast)
        if result is None:
            result = await loop.run_in_executor(PHOTO_EXECUTOR, read_paper, kind, slow, image)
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


class _Sender:
    """What `_alert_owner` needs of a message: the bot."""

    def __init__(self, bot):
        self._bot = bot

    def get_bot(self):
        return self._bot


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

    async def preview(form):
        await bot.send_message(actor.chat_id, ready.header, parse_mode=None)
        if ready.kind == SURAT_JALAN:
            goods = services.get("goods_receipt")
            if goods is None:
                await bot.send_message(actor.chat_id, NOT_ON.format(kind=KIND_NAME[ready.kind]),
                                       parse_mode=None)
                return
            if notes:
                await bot.send_message(actor.chat_id, "\n".join(notes), parse_mode=None)
            try:
                reply = await asyncio.to_thread(goods.handle, actor, message_id, form)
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
                replies = await asyncio.to_thread(service.prepare_read, actor, form, notes, written)
            else:
                replies = await asyncio.to_thread(service.prepare_read, actor, message_id, form, notes)
        except Exception:
            await bot.send_message(actor.chat_id, FAILURE, parse_mode=None)
            return
        await _deliver(bot, [jalankan(reply) for reply in replies])

    # Memori pilihan (M2): remembered words are asked about first, [Ya] [Ubah].
    await recall_then(_Sender(bot), actor, services.get("choice_memory"), ready.form, preview, message_id)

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
    if type(buttons[0][0]) is str:  # one row of (label, data)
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
    readers = _readers(services.get("goods_photo_reader"))
    if readers is None and step.reread is not None:
        await bot.send_message(chat.id, PHOTO_OFF, parse_mode=None)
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
