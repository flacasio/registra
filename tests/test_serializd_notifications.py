import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run
from sources import serializd


class SerializdNotificationsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name) / "serializd" / "seen.json"

    def seen(self):
        return json.loads(self.state.read_text(encoding="utf-8"))

    def test_first_snapshot_does_not_send_history(self):
        with patch.object(serializd, "send") as send:
            self.assertEqual(serializd._notify_activities(
                [{"id": "b"}, {"id": "a"}, {"id": "b"}], self.state), 0)
        send.assert_not_called()
        self.assertEqual(self.seen(), ["b", "a"])

    def test_empty_snapshot_does_not_initialize_or_change_state(self):
        self.assertEqual(serializd._notify_activities([], self.state), 0)
        self.assertFalse(self.state.exists())
        serializd._save_state(self.state, ["old"])
        self.assertEqual(serializd._notify_activities([], self.state), 0)
        self.assertEqual(self.seen(), ["old"])

    def test_partial_send_and_next_run_retry_only_unconfirmed_card(self):
        old, a, b = [{"id": key} for key in ("old", "a", "b")]
        serializd._save_state(self.state, ["old"])
        with patch.object(serializd, "make_card", side_effect=lambda item: item["id"]), \
             patch.object(serializd, "send", side_effect=[{"ok": True}, TimeoutError]) as send:
            with self.assertRaises(TimeoutError):
                serializd._notify_activities([b, a, old], self.state)
            self.assertEqual([c.args[0] for c in send.call_args_list], ["a", "b"])
        self.assertEqual(self.seen(), ["a", "old"])

        with patch.object(serializd, "make_card", side_effect=lambda item: item["id"]), \
             patch.object(serializd, "send", return_value={"ok": True}) as send:
            self.assertEqual(serializd._notify_activities([b, b, a, old], self.state), 1)
            send.assert_called_once_with("b")
        self.assertEqual(self.seen(), ["b", "a", "old"])

    def test_telegram_ok_false_does_not_mark_activity_seen(self):
        serializd._save_state(self.state, ["old"])
        with patch.object(serializd, "make_card"), \
             patch.object(serializd, "send", return_value={"ok": False}):
            with self.assertRaisesRegex(RuntimeError, "Telegram"):
                serializd._notify_activities([{"id": "new"}], self.state)
        self.assertEqual(self.seen(), ["old"])

    def test_invalid_state_is_not_overwritten(self):
        serializd._save_state(self.state, ["old"])
        self.state.write_text('{"not": "a list"}', encoding="utf-8")
        with patch.object(serializd, "send") as send:
            with self.assertRaisesRegex(ValueError, "Serializd"):
                serializd._notify_activities([{"id": "a"}], self.state)
        send.assert_not_called()
        self.assertEqual(self.seen(), {"not": "a list"})

    def test_run_uses_configured_file_and_keeps_same_activity_limit(self):
        with patch.dict("os.environ", {"REZISTRO_SERIALIZD_STATE": str(self.state)}), \
             patch.object(serializd, "SERIALIZD_USER", "fixture"), \
             patch.object(serializd, "download_activity", return_value={}) as download, \
             patch.object(serializd, "parse", return_value=[{"id": i} for i in range(7)]), \
             patch.object(serializd, "send") as send:
            serializd.run()
        download.assert_called_once_with()
        send.assert_not_called()
        self.assertEqual(self.seen(), ["0", "1", "2", "3", "4"])

    def test_runner_reports_sibling_failure_without_replaying_acknowledged_card(self):
        serializd._save_state(self.state, ["old"])
        real_import = run.importlib.import_module

        def load_source(name):
            if name == "sources.aoty_feed":
                raise RuntimeError("fixture: upstream unavailable")
            return real_import(name)

        with (
            patch.dict("os.environ", {"REZISTRO_SERIALIZD_STATE": str(self.state)}),
            patch.object(serializd, "SERIALIZD_USER", "fixture"),
            patch.object(serializd, "download_activity", return_value={}),
            patch.object(serializd, "parse", return_value=[{"id": "new"}, {"id": "old"}]),
            patch.object(serializd, "make_card", side_effect=lambda item: item["id"]),
            patch.object(serializd, "send", return_value={"ok": True}) as send,
            patch.object(run.importlib, "import_module", side_effect=load_source),
            patch.object(run.traceback, "print_exc"),
            patch("sys.argv", ["run.py", "aoty_feed", "serializd"]),
        ):
            for _ in range(2):
                with self.assertRaises(SystemExit) as result:
                    run.main()
                self.assertEqual(result.exception.code, 1)
            send.assert_called_once_with("new")
