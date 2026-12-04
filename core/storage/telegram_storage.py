from pathlib import Path
from tempfile import NamedTemporaryFile

from telegram import Message
from telegram.ext import ContextTypes

from core.storage.file_storage import save_file


# Fixed table so the stored name does not depend on the host's mime.types.
_EXTENSION_BY_MIME = {
    "audio/ogg": ".ogg",
    "audio/opus": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/aac": ".aac",
    "audio/flac": ".flac",
    "audio/x-flac": ".flac",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
}


def _extension_from_mime(attachment) -> str:
    """Storage extension from the MIME type Telegram reports, if known."""
    mime_type = getattr(attachment, "mime_type", None)
    if not isinstance(mime_type, str):
        return ""
    return _EXTENSION_BY_MIME.get(mime_type.split(";", 1)[0].strip().lower(), "")


async def save_telegram_attachment(
    message: Message,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    media_type: str,
) -> str | None:
    telegram_file = None
    original_filename = None
    suffix = ""
    # Used for the stored name only when the sender supplied no filename
    # extension; never guessed when Telegram does not state the format.
    fallback_extension = ""

    if media_type == "image" and message.photo:
        telegram_file = await context.bot.get_file(message.photo[-1].file_id)
        suffix = ".jpg"
        # Telegram delivers PhotoSize objects as JPEG.
        fallback_extension = ".jpg"

    elif media_type == "voice" and message.voice:
        telegram_file = await context.bot.get_file(message.voice.file_id)
        suffix = ".ogg"
        fallback_extension = _extension_from_mime(message.voice)

    elif media_type == "document" and message.document:
        telegram_file = await context.bot.get_file(message.document.file_id)
        original_filename = message.document.file_name
        suffix = Path(original_filename or "").suffix

    elif media_type in ("pdf", "doc", "spreadsheet"):
        telegram_file = await context.bot.get_file(message.document.file_id)
        original_filename = message.document.file_name
        suffix = Path(original_filename or "").suffix

    elif media_type == "video" and message.video:
        telegram_file = await context.bot.get_file(message.video.file_id)
        original_filename = getattr(message.video, "file_name", None)
        suffix = Path(original_filename or "").suffix or ".mp4"
        fallback_extension = _extension_from_mime(message.video)

    elif media_type == "audio" and message.audio:
        telegram_file = await context.bot.get_file(message.audio.file_id)
        original_filename = message.audio.file_name
        suffix = Path(original_filename or "").suffix or ".mp3"
        fallback_extension = _extension_from_mime(message.audio)

    if telegram_file is None:
        return None

    with NamedTemporaryFile(suffix=suffix, delete=False) as temporary_file:
        temporary_path = temporary_file.name

    try:
        await telegram_file.download_to_drive(temporary_path)
        return save_file(
            temporary_path,
            storage_class=media_type,
            original_filename=original_filename,
            fallback_extension=fallback_extension,
        )
    except OSError:
        return None
    finally:
        Path(temporary_path).unlink(missing_ok=True)
