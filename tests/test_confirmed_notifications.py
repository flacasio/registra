import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

import run
from core import confirmed_notifications as state
from sources import lastfm_loved, serializd, steam_badges, steam_reviews


def items(*ids):
    return [{"id": value} for value in ids]


class ConfirmedNotificationsTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict("os.environ", {
            "REZISTRO_CACHE_DIR": str(self.root / "legacy"),
            "REZISTRO_CONFIRMED_NOTIFICATIONS_DIR": str(self.root / "confirmed"),
        })
        env.start()
        self.addCleanup(env.stop)
        self.send = self.enterContext(patch.object(state, "send", return_value={"ok": True}))

    def read(self, module):
        path = self.root / "confirmed" / f"{module}.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def notify(self, values, module="steam_badges"):
        return state.notify_confirmed_items(module, values, lambda row: row["id"], "vazio")

    def test_stale_legacy_cache_does_not_replay_snapshot(self):
        legacy = self.root / "legacy" / "steam_badges.json"
        legacy.parent.mkdir()
        legacy.write_text('["antigo"]')
        self.assertEqual(self.notify(items("antigo", "ja-enviado", "ja-enviado")), 0)
        self.send.assert_not_called()
        self.assertEqual(self.read("steam_badges"), ["antigo", "ja-enviado"])
        self.assertEqual(json.loads(legacy.read_text()), ["antigo"])

    def test_partial_delivery_only_retries_unacknowledged(self):
        self.notify(items("old"))
        self.send.side_effect = [{"ok": True}, {"ok": False}]
        with self.assertRaisesRegex(RuntimeError, "nao confirmou"):
            self.notify(items("b", "a", "old"))
        self.assertEqual(self.send.call_args_list, [call("a"), call("b")])
        self.assertEqual(self.read("steam_badges"), ["a", "old"])

        self.send.reset_mock()
        self.send.side_effect = None
        self.assertEqual(self.notify(items("b", "b", "a", "old")), 1)
        self.assertEqual(self.notify(items("b", "a", "old")), 0)
        self.send.assert_called_once_with("b")

    def test_empty_does_not_initialize_or_erase_state(self):
        self.assertEqual(self.notify([]), 0)
        self.assertFalse((self.root / "confirmed").exists())
        self.notify(items("old"))
        self.assertEqual(self.notify([]), 0)
        self.assertEqual(self.read("steam_badges"), ["old"])

    def test_invalid_state_is_not_replaced(self):
        self.notify(items("a"))
        path = self.root / "confirmed" / "steam_badges.json"
        path.write_text('{"seen": ["a"]}')
        with self.assertRaisesRegex(ValueError, "invalido"):
            self.notify(items("b"))
        self.send.assert_not_called()
        self.assertEqual(path.read_text(), '{"seen": ["a"]}')

    def test_large_snapshot_does_not_drop_ids_and_replay(self):
        old = items(*[str(i) for i in range(600)])
        self.notify(old)
        self.assertEqual(self.notify(items("new") + old), 1)
        self.assertEqual(self.notify(items("new") + old), 0)
        self.send.assert_called_once_with("new")

    def test_three_real_monitors_do_not_replay_with_sibling_failure(self):
        real_import = run.importlib.import_module
        records = items("old")

        def load_module(name):
            if name == "sources.aoty_feed":
                raise RuntimeError("upstream failure")
            return real_import(name)

        with (
            patch("sys.argv", ["run.py", "aoty_feed", "lastfm_loved", "steam_badges", "serializd"]),
            patch.object(run.importlib, "import_module", side_effect=load_module),
            patch.object(run.traceback, "print_exc"),
            patch.object(lastfm_loved, "loved_tracks", side_effect=lambda: records),
            patch.object(lastfm_loved, "parse", side_effect=lambda item: item),
            patch.object(lastfm_loved, "make_card", side_effect=lambda item: ("loved", item["id"])),
            patch.object(steam_badges, "STEAM_USER", "fixture"),
            patch.object(steam_badges, "badges", return_value="fixture"),
            patch.object(steam_badges, "parse", side_effect=lambda _: records),
            patch.object(steam_badges, "make_card", side_effect=lambda item: ("badge", item["id"])),
            patch.object(serializd, "SERIALIZD_USER", "fixture"),
            patch.object(serializd, "download_activity", return_value={}),
            patch.object(serializd, "parse", side_effect=lambda _: records),
            patch.object(serializd, "make_card", side_effect=lambda item: ("serializd", item["id"])),
        ):
            for snapshot in [items("old"), items("new", "old"), items("new", "old")]:
                records[:] = snapshot
                with self.assertRaises(SystemExit) as raised:
                    run.main()
                self.assertEqual(raised.exception.code, 1)

        self.assertEqual(self.send.call_args_list, [
            call(("loved", "new")), call(("badge", "new")), call(("serializd", "new")),
        ])
        for module in ("lastfm_loved", "steam_badges", "serializd"):
            self.assertEqual(self.read(module), ["new", "old"])

    def test_steam_reviews_enriches_only_new_card(self):
        snapshot = [{"id": "old", "appid": 1}]
        with (
            patch.object(steam_reviews, "reviews", return_value="fixture"),
            patch.object(steam_reviews, "parse_all", side_effect=lambda _: snapshot),
            patch.object(steam_reviews, "game_details", return_value={"name": "Game"}) as detail,
            patch.object(steam_reviews, "make_card", side_effect=lambda item: item),
        ):
            steam_reviews.run()
            snapshot.insert(0, {"id": "new", "appid": 2})
            steam_reviews.run()
            steam_reviews.run()
        detail.assert_called_once_with(2)
        self.send.assert_called_once_with({"id": "new", "appid": 2, "game": "Game"})
