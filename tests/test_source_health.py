import contextlib
import io
import json
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import requests

import run
from core import aoty, downloader, telegram
from core.source_health import SourceDegraded, retry_after_seconds
from sources import aoty_feed, aoty_compare, goodreads, letterboxd_watchlist


def response(status, headers=None, text=""):
    r = requests.Response()
    r.status_code = status
    r.url = "https://example.invalid"
    r.headers.update(headers or {})
    r._content = text.encode()
    return r


class SourceHealthTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(aoty, "COOLDOWN_FILE", self.root / "cooldown.json"))
        self.enterContext(patch.object(aoty.time, "sleep"))
        self.enterContext(patch.object(aoty.time, "time", return_value=1000))

    def test_aoty_refusal_stops_all_further_requests_in_scope(self):
        with patch.object(aoty.SESSION, "get", return_value=response(403)) as get:
            for fetch in (aoty.profile, aoty.followers, aoty.incoming_list, aoty.ratings_page):
                with self.assertRaises(SourceDegraded):
                    fetch()
            get.assert_called_once()
        self.assertEqual(json.loads(aoty.COOLDOWN_FILE.read_text()), {
            "until": 1000 + 6 * 3600, "status": 403,
        })
        with (
            patch.object(aoty.time, "time", return_value=1000 + 6 * 3600),
            patch.object(aoty.SESSION, "get", return_value=response(200, text="ok")) as get,
        ):
            self.assertEqual(aoty.profile(), "ok")
            get.assert_called_once()

    def test_aoty_429_long_retry_after_not_shortened(self):
        with patch.object(aoty.SESSION, "get", return_value=response(429, {"Retry-After": "86400"})) as get:
            with self.assertRaises(SourceDegraded):
                aoty.profile()
            self.assertEqual(json.loads(aoty.COOLDOWN_FILE.read_text())["until"], 87400)
            with self.assertRaises(SourceDegraded):
                aoty.followers()
            get.assert_called_once()

    def test_aoty_unexpected_http_status_not_degraded(self):
        with patch.object(aoty.SESSION, "get", return_value=response(401)) as get:
            with self.assertRaises(requests.HTTPError):
                aoty.profile()
            get.assert_called_once()
            self.assertFalse(aoty.COOLDOWN_FILE.exists())

    def test_aoty_corrupt_cooldown_fails_loudly_without_request(self):
        aoty.COOLDOWN_FILE.write_text("bad json")
        with patch.object(aoty.SESSION, "get") as get:
            with self.assertRaises(ValueError):
                aoty.profile()
            get.assert_not_called()

    def test_aoty_compare_does_not_write_notification_state_on_refusal(self):
        state = self.root / "ratings.json"
        original = '{"ratings": {}, "next_page": 2, "initialized": false}'
        state.write_text(original)
        with (
            patch.object(aoty_compare, "AOTY_USER", "fixture"),
            patch.object(aoty_compare, "STATE_FILE", state),
            patch.object(aoty.SESSION, "get", return_value=response(403)),
            patch.object(aoty_compare, "send") as send,
        ):
            with self.assertRaises(SourceDegraded):
                aoty_compare.run()
            send.assert_not_called()
        self.assertEqual(state.read_text(), original)

    def test_goodreads_retired_feed_is_degraded_no_updates_or_retries(self):
        for status in (404, 410):
            with self.subTest(status=status):
                with (
                    patch.object(goodreads, "GOODREADS_USER_ID", "fixture"),
                    patch.object(downloader.requests, "request", return_value=response(status)) as get,
                    patch.object(goodreads, "cache_diff") as cache,
                    patch.object(goodreads, "send") as send,
                ):
                    with self.assertRaises(SourceDegraded):
                        goodreads.run()
                    get.assert_called_once()
                    cache.assert_not_called()
                    send.assert_not_called()

    def test_goodreads_later_refusal_does_not_send_partial_snapshot(self):
        with (
            patch.object(goodreads, "GOODREADS_USER_ID", "fixture"),
            patch.object(downloader.requests, "request", side_effect=[response(200, text="<rss/>"), response(404)]) as get,
            patch.object(goodreads, "parse_rss_items", return_value=[{"id": "x"}]),
            patch.object(goodreads, "cache_diff") as cache,
            patch.object(goodreads, "send") as send,
        ):
            with self.assertRaises(SourceDegraded):
                goodreads.run()
            self.assertEqual(get.call_count, 2)
            cache.assert_not_called()
            send.assert_not_called()

    def test_watchlist_403_degraded_without_parse_or_send(self):
        with (
            patch.object(letterboxd_watchlist, "LETTERBOXD_USER", "fixture"),
            patch.object(downloader.requests, "request", return_value=response(403)) as get,
            patch.object(letterboxd_watchlist, "parse") as parse,
            patch.object(letterboxd_watchlist, "notify_new_items") as notify,
        ):
            with self.assertRaises(SourceDegraded):
                letterboxd_watchlist.run()
            get.assert_called_once()
            parse.assert_not_called()
            notify.assert_not_called()

    def test_downloader_terminal_http_auth_and_retry_after(self):
        for status, headers in [(401, {}), (403, {}), (404, {}), (429, {"Retry-After": "120"})]:
            with self.subTest(status=status):
                with patch.object(downloader.requests, "request", return_value=response(status, headers)) as get:
                    with self.assertRaises(requests.HTTPError):
                        downloader.download_text("https://example.invalid")
                    get.assert_called_once()
        self.assertGreater(retry_after_seconds(format_datetime(datetime.now(timezone.utc) + timedelta(hours=1)), 0), 3500)

    def test_downloader_transient_error_still_retries(self):
        with patch.object(downloader.requests, "request", side_effect=[response(503), response(200, text="ok")]) as get:
            self.assertEqual(downloader.download_text("https://example.invalid"), "ok")
            self.assertEqual(get.call_count, 2)

    def test_telegram_requires_explicit_confirmation(self):
        for payload in (None, {}, {"ok": False}, {"ok": "true"}):
            mocked = Mock()
            mocked.json.return_value = payload
            with self.assertRaisesRegex(RuntimeError, "nao confirmou"):
                telegram._confirmed_response(mocked)
        mocked.json.return_value = {"ok": True, "result": {}}
        self.assertEqual(telegram._confirmed_response(mocked), mocked.json.return_value)

    def test_runner_scheduled_degradation_visible_and_sibling_runs(self):
        later = Mock()
        summary = self.root / "summary.md"
        modules = ["aoty_feed", "aoty_followers", "aoty_incoming", "serializd"]
        def importer(name):
            if name == "sources.aoty_feed":
                return aoty_feed
            if name == "sources.serializd":
                return SimpleNamespace(run=later)
            self.fail(f"Consulta AOTY repetida: {name}")
        output = io.StringIO()
        with (
            patch.object(aoty_feed, "AOTY_USER", "fixture"),
            patch.object(aoty.SESSION, "get", return_value=response(403)) as get,
            patch.object(aoty_feed, "send") as send,
            patch.object(aoty_feed, "cache_diff") as cache,
            patch("sys.argv", ["run.py", "--allow-degraded", *modules]),
            patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": str(summary)}),
            contextlib.redirect_stdout(output),
            patch.object(run.importlib, "import_module", side_effect=importer),
        ):
            run.main()
            get.assert_called_once()
            send.assert_not_called()
            cache.assert_not_called()
        later.assert_called_once()
        self.assertIn("Degradados: 3", output.getvalue())
        report = summary.read_text()
        self.assertIn("| aoty_followers | degradado |", report)
        self.assertIn("| serializd | concluido |", report)

    def test_normal_and_heavy_known_failures_do_not_make_job_fail(self):
        mods = ["aoty_feed", "aoty_followers", "aoty_incoming", "goodreads",
                "letterboxd_watchlist", "serializd"]
        actual = {
            "sources.aoty_feed": aoty_feed,
            "sources.goodreads": goodreads,
            "sources.letterboxd_watchlist": letterboxd_watchlist,
            "sources.aoty_compare": aoty_compare,
        }
        other = Mock()
        def importer(name):
            return actual.get(name, SimpleNamespace(run=other))
        with (
            patch.object(aoty_feed, "AOTY_USER", "fixture"),
            patch.object(aoty_compare, "AOTY_USER", "fixture"),
            patch.object(aoty_compare, "STATE_FILE", self.root / "ratings.json"),
            patch.object(goodreads, "GOODREADS_USER_ID", "fixture"),
            patch.object(letterboxd_watchlist, "LETTERBOXD_USER", "fixture"),
            patch.object(aoty.SESSION, "get", return_value=response(403)) as aoty_get,
            patch.object(downloader.requests, "request", side_effect=[response(404), response(403)]) as get,
            patch.object(aoty_feed, "send") as aoty_send,
            patch.object(goodreads, "send") as books_send,
            patch.object(letterboxd_watchlist, "notify_new_items") as watchlist_send,
            patch.object(run.sys, "argv", ["run.py", "--allow-degraded", *mods]),
            contextlib.redirect_stdout(io.StringIO()) as log,
            patch.object(run.importlib, "import_module", side_effect=importer),
        ):
            run.main()
            self.assertIn("Degradados: 5", log.getvalue())
            self.assertIn("Falhas  : 0", log.getvalue())
            aoty_get.assert_called_once()
            self.assertEqual(get.call_count, 2)
            aoty_send.assert_not_called()
            books_send.assert_not_called()
            watchlist_send.assert_not_called()
            other.assert_called_once()
            # Heavy is a different scope. Simulate its separate health cache.
            aoty.COOLDOWN_FILE.unlink()
            run.sys.argv = ["run.py", "--allow-degraded", "aoty_compare", "steam_wishlist"]
            run.main()
            self.assertEqual(aoty_get.call_count, 2)
            self.assertEqual(other.call_count, 2)
            self.assertFalse(aoty_compare.STATE_FILE.exists())
            self.assertIn("Degradados: 1", log.getvalue())

    def test_runner_manual_degraded_and_internal_error_still_fail(self):
        for args, failure in [([], SourceDegraded("fonte")), (["--allow-degraded"], RuntimeError("parser")), (["--allow-degraded"], PermissionError("state")), (["--allow-degraded"], RuntimeError("Telegram nao confirmou"))]:
            with self.subTest(args=args, failure=failure):
                later = Mock()
                def importer(name):
                    return SimpleNamespace(run=Mock(side_effect=failure)) if name == "sources.aoty_feed" else SimpleNamespace(run=later)
                with (
                    patch("sys.argv", ["run.py", *args, "aoty_feed", "serializd"]),
                    patch.object(run.traceback, "print_exc"),
                    contextlib.redirect_stdout(io.StringIO()),
                    patch.object(run.importlib, "import_module", side_effect=importer),
                ):
                    with self.assertRaises(SystemExit) as raised:
                        run.main()
                    self.assertEqual(raised.exception.code, 1)
                later.assert_called_once()


if __name__ == "__main__":
    unittest.main()
