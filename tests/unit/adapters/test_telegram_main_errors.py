import io
from contextlib import redirect_stdout
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from telegram.error import BadRequest, NetworkError, TimedOut

from core.adapters.telegram.main import _NETWORK_PROBLEMS, handle_error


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

    async def test_polling_network_problem_is_one_counted_line(self):
        _NETWORK_PROBLEMS.clear()
        cause = OSError("reset")
        try:
            raise NetworkError("httpx.ReadError: ") from cause
        except NetworkError as error:
            chained = error
        expected = []
        with patch("core.adapters.telegram.main.time.monotonic", side_effect=[0, 30, 700]):
            for number, error in enumerate((chained, raised(TimedOut()), chained)):
                out, err = await self.run_handler(None, error)
                self.assertEqual(err, "")
                expected.append(out)
        self.assertEqual(expected, [
            "Telegram connection problem (OSError), 1 in the last 10 minutes; retrying automatically.\n",
            "Telegram connection problem (TimedOut), 2 in the last 10 minutes; retrying automatically.\n",
            # Older problems fall out of the window.
            "Telegram connection problem (OSError), 1 in the last 10 minutes; retrying automatically.\n",
        ])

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
