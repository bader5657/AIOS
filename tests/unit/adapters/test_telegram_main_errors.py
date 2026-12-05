import io
from contextlib import redirect_stdout
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from telegram.error import BadRequest, NetworkError, TimedOut

from core.adapters.telegram.main import handle_error


def raised(error):
    try:
        raise error
    except Exception as caught:
        return caught


class TelegramErrorHandlerTests(unittest.IsolatedAsyncioTestCase):
    async def run_handler(self, update, error):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), patch("core.adapters.telegram.main.sys.stderr", err):
            await handle_error(update, SimpleNamespace(error=error))
        return out.getvalue(), err.getvalue()

    async def test_polling_network_drop_is_one_quiet_line(self):
        for error in (NetworkError("httpx.ReadError: "), TimedOut()):
            out, err = await self.run_handler(None, raised(error))
            self.assertEqual(out, "Telegram connection dropped briefly; reconnecting automatically.\n")
            self.assertEqual(err, "")
            self.assertNotIn("error", out.lower())  # restart checks grep for "error"

    async def test_other_failures_keep_their_detail_without_the_message(self):
        for update, error in ((None, BadRequest("chat not found host=db")),
                              (object(), NetworkError("in a handler")),
                              (None, RuntimeError("password=secret"))):
            out, err = await self.run_handler(update, raised(error))
            self.assertEqual(out, "")
            self.assertIn(f"Unhandled Telegram exception: {type(error).__name__}", err)
            self.assertIn("raise error", err)  # the stack is still there
            self.assertNotIn("secret", err)
            self.assertNotIn("host=db", err)


if __name__ == "__main__":
    unittest.main()
