import http.server
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

import requests


class _FakeAddonManager:
    @staticmethod
    def getConfig(_name):
        return {}


class _FakeServer:
    def __init__(self, *_args, **_kwargs):
        pass

    def serve_forever(self):
        pass


def _load_addon():
    fake_aqt = types.SimpleNamespace(
        mw=types.SimpleNamespace(addonManager=_FakeAddonManager())
    )
    spec = importlib.util.spec_from_file_location(
        "yomichan_forvo_server", Path(__file__).with_name("__init__.py")
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    with mock.patch.dict(sys.modules, {"aqt": fake_aqt}), mock.patch.object(
        http.server, "ThreadingHTTPServer", _FakeServer
    ):
        spec.loader.exec_module(module)
    return module


addon = _load_addon()


class ForvoTests(unittest.TestCase):
    def test_failed_request_is_not_retried(self):
        forvo = addon.Forvo(addon.ForvoConfig())
        forvo.session.get = mock.Mock(side_effect=requests.Timeout)

        self.assertEqual(forvo._get("/word/test/"), "")
        forvo.session.get.assert_called_once()

    def test_complete_lookup_respects_total_timeout(self):
        config = addon.ForvoConfig(
            request_timeout_seconds=3,
            lookup_timeout_seconds=5,
        )
        forvo = addon.Forvo(config)
        clock = [0]
        request_timeouts = []

        def get(_url, timeout):
            request_timeouts.append(timeout)
            clock[0] += timeout
            raise requests.Timeout

        forvo.session.get = get
        with mock.patch.object(addon.time, "monotonic", side_effect=lambda: clock[0]):
            self.assertEqual(forvo.lookup("term", "reading"), [])

        self.assertEqual(request_timeouts, [3, 2])

    def test_duplicate_term_and_reading_are_only_queried_once(self):
        forvo = addon.Forvo(addon.ForvoConfig())
        forvo.word = mock.Mock(return_value=[])
        forvo.search = mock.Mock(return_value=[])

        self.assertEqual(forvo.lookup("same", "same"), [])

        forvo.word.assert_called_once()
        forvo.search.assert_called_once()

    def test_lookup_stops_after_finding_audio(self):
        forvo = addon.Forvo(addon.ForvoConfig())
        expected = [{"name": "Forvo", "url": "https://example.com/audio.mp3"}]
        forvo.word = mock.Mock(return_value=expected)
        forvo.search = mock.Mock(return_value=[])

        self.assertEqual(forvo.lookup("term", "reading"), expected)

        forvo.word.assert_called_once()
        forvo.search.assert_not_called()


if __name__ == "__main__":
    unittest.main()
