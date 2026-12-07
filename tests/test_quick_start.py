"""Opening JARVIS never waits for the network or for slow look-ups: what the window asks for first comes back at once."""
import json
import os
import threading
import time
import unittest
from unittest import mock

from jcc import agents, config, providers
from tests.helpers import EngineTestCase


class TheFirstModelListDoesNotWaitForTheNetwork(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.addCleanup(lambda: (providers._models.clear(), providers._failed.clear()))
        providers._models.clear()
        providers._failed.clear()

    def test_a_list_read_before_is_shown_at_once_and_read_again_in_the_background(self):
        ident = next(i for i, entry in providers.CATALOG.items() if not entry.get("local") and not entry.get("agent") and not entry.get("models"))
        providers._remember(self.cfg, ident, ["model-a", "model-b"])
        kept = json.loads(providers._remembered_file(self.cfg).read_text("utf-8"))
        kept[ident]["at"] -= 86400                                       # (read yesterday: worth asking again)
        providers._remembered_file(self.cfg).write_text(json.dumps(kept), "utf-8")
        providers._models.clear()
        gate, asked = threading.Event(), []

        def slow(cfg, which, *args, **kwargs):
            asked.append(which)
            gate.wait(10)
            raise providers.ProviderError("no network yet")
        with mock.patch.object(providers, "connected", lambda cfg, i: i == ident), mock.patch.object(providers, "_open", slow):
            began = time.monotonic()
            listed = {row["id"]: row for row in providers.listing(self.cfg)}
            self.assertLess(time.monotonic() - began, 2, "not held up by the service")
            self.assertEqual(providers._models[ident][1], ["model-a", "model-b"], "the list it had last time")
            self.assertIn(ident, listed)
            gate.set()
            for worker in [t for t in threading.enumerate() if t.name == "ai-models-later"]:
                worker.join(10)
        self.assertEqual(asked, [ident], "asked again, in the background")


@unittest.skipUnless(os.name == "nt", "Windows only: elsewhere a Windows path cannot even be made")
class FindingTheCodexApp(EngineTestCase):
    def test_the_store_app_is_found_without_starting_powershell(self):
        agents.resolve_command.cache_clear()
        self.addCleanup(agents.resolve_command.cache_clear)
        ran = []
        with mock.patch.object(agents.shutil, "which", lambda name: None), mock.patch.object(agents, "_app_folders", lambda name: []), \
                mock.patch.object(agents.subprocess, "run", lambda *a, **k: ran.append(a)), mock.patch.object(agents.os, "name", "nt"),                 mock.patch.dict(agents.os.environ, {"LOCALAPPDATA": str(self.tmp / "Local"), "APPDATA": str(self.tmp / "Roaming")}):
            # (stand-in Windows folders: with os.name pretending to be "nt", Linux and macOS cannot work out a home folder)
            self.assertIsNone(agents.resolve_command("codex"))
        self.assertEqual(ran, [], "the registry said it is not installed: PowerShell is not asked")
