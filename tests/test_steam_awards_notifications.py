import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

import run
from sources import steam_awards


def entries(*ids):
    return [{"id": award_id} for award_id in ids]


class SteamAwardsNotificationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name) / "awards" / "seen.json"

    def test_bootstraps_without_sending_old_history(self):
        with patch.object(steam_awards, "send") as send:
            self.assertEqual(steam_awards._notify_awards([], self.state), 0)
            self.assertFalse(self.state.exists())
            self.assertEqual(steam_awards._notify_awards(entries("old", "old"), self.state), 0)
            send.assert_not_called()
        self.assertEqual(self.state.read_text(), '["old"]')

    def test_partial_send_retries_only_unconfirmed_and_deduplicates(self):
        steam_awards._notify_awards(entries("old"), self.state)
        snapshot = entries("failed", "sent", "sent", "old")
        with (
            patch.object(steam_awards, "make_card", side_effect=lambda award: award["id"]),
            patch.object(steam_awards, "send", side_effect=[{"ok": True}, {"ok": False}]) as send,
        ):
            with self.assertRaisesRegex(RuntimeError, "nao confirmou"):
                steam_awards._notify_awards(snapshot, self.state)
            self.assertEqual(send.call_args_list, [call("sent"), call("failed")])
        self.assertEqual(self.state.read_text(), '["old", "sent"]')

        with (
            patch.object(steam_awards, "make_card", side_effect=lambda award: award["id"]),
            patch.object(steam_awards, "send", return_value={"ok": True}) as send,
        ):
            self.assertEqual(steam_awards._notify_awards(snapshot, self.state), 1)
            self.assertEqual(steam_awards._notify_awards(snapshot, self.state), 0)
            send.assert_called_once_with("failed")

    def test_corrupt_state_fails_without_resetting(self):
        self.state.parent.mkdir()
        self.state.write_text('{"sent": true}')
        with patch.object(steam_awards, "send") as send:
            with self.assertRaisesRegex(ValueError, "invalido"):
                steam_awards._notify_awards(entries("next"), self.state)
            send.assert_not_called()
        self.assertEqual(self.state.read_text(), '{"sent": true}')

    def test_runner_fails_but_two_runs_send_one_batch(self):
        steam_awards._notify_awards(entries("old"), self.state)
        original_import = run.importlib.import_module

        def import_module(name):
            if name == "sources.aoty_feed":
                raise RuntimeError("upstream unavailable")
            return original_import(name)

        with (
            patch.dict(os.environ, {"REZISTRO_STEAM_AWARDS_STATE": str(self.state)}),
            patch.object(steam_awards, "STEAM_USER", "fixture"),
            patch.object(steam_awards, "awards", return_value="fixture"),
            patch.object(steam_awards, "parse", return_value=entries("new", "old")),
            patch.object(steam_awards, "make_card", side_effect=lambda award: award["id"]),
            patch.object(steam_awards, "send", return_value={"ok": True}) as send,
            patch.object(run.importlib, "import_module", side_effect=import_module),
            patch.object(run.traceback, "print_exc"),
            patch("sys.argv", ["run.py", "aoty_feed", "steam_awards"]),
        ):
            for _ in range(2):
                with self.assertRaises(SystemExit) as raised:
                    run.main()
                self.assertEqual(raised.exception.code, 1)
            send.assert_called_once_with("new")


if __name__ == "__main__":
    unittest.main()
