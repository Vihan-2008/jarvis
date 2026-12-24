"""The holograms its owner makes (jcc/holomaker.py): only numbers within limits are kept, whoever they come from."""
import base64
import json
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from jcc import customise, holomaker, placement
from tests.test_gui import GuiTestCase

STATIC = Path(holomaker.__file__).with_name("static")


def webp(inside: bytes = b"VP8 0123") -> str:
    data = b"RIFF" + (len(inside) + 4).to_bytes(4, "little") + b"WEBP" + inside
    return "data:image/webp;base64," + base64.b64encode(data).decode()


PICTURES = {"night": webp(), "day": webp(b"VP8 day!")}


class MakerCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cfg = SimpleNamespace(state_dir=Path(folder.name))

    def save(self, name="Aurora", which="", **settings):
        return holomaker.save(self.cfg, which, name, settings, PICTURES)["hologram"]


class TestWhatIsKept(MakerCase):
    def test_a_new_one_is_a_name_and_whole_numbers(self):
        one = self.save(shape=3, hue=12.4)
        self.assertRegex(one["id"], r"^own-[0-9a-f]{8}$")
        self.assertEqual((one["settings"]["shape"], one["settings"]["hue"], one["settings"]["speed"]), (3, 12, 40))
        self.assertEqual(set(one["settings"]), set(holomaker.SETTINGS))
        self.assertEqual(holomaker.made(self.cfg), [one])

    def test_anything_but_numbers_within_their_limits_is_refused(self):
        for wrong in ({"shape": 7}, {"shape": -1}, {"hue": 360}, {"glow": 101}, {"glow": "40"}, {"glow": True}, {"glow": None}, {"glow": float("nan")}, {"glow": float("inf")},
                      {"code": 1}, {"shape": "void main(){}"}, [], None, "orb"):
            with self.assertRaises(ValueError, msg=str(wrong)):
                holomaker.save(self.cfg, "", "One", wrong, PICTURES)
        self.assertEqual(holomaker.made(self.cfg), [])

    def test_the_picture_is_a_small_webp_and_nothing_else(self):
        for wrong in ("", None, "data:text/html;base64,PGI+", "data:image/webp;base64,PHNjcmlwdD4=", "data:image/webp;base64,***", "https://example.com/a.webp", webp(b"x" * 200_100), webp() + "AAAA"):
            with self.assertRaises(ValueError, msg=str(wrong)[:60]):
                holomaker.save(self.cfg, "", "One", {}, {"night": wrong, "day": webp()})
        self.assertFalse((self.cfg.state_dir / holomaker.FOLDER).exists(), "nothing is written for one that was refused")

    def test_only_its_own_pictures_can_be_asked_for(self):
        one = self.save()
        self.assertEqual(holomaker.picture(self.cfg, f"/holo/{one['id']}-day.webp")[:4], b"RIFF")
        for wrong in ("/holo/own-../../x.webp", "/holo/own-12345678.webp", f"/holo/{one['id']}.json", f"/holo/{one['id']}.webp/../x", "/holo/own-0123456789.webp"):
            self.assertIsNone(holomaker.picture(self.cfg, wrong), wrong)

    def test_a_file_somebody_wrote_in_gives_its_right_ones_only(self):
        one = self.save()
        bad = [{**one, "id": "own-../../x"}, {**one, "id": "own-00000001", "settings": {"shape": "alert(1)"}}, {**one, "id": "own-00000002", "name": "</script><script>x"}, one, 7, None, {"id": one["id"]}]
        (self.cfg.state_dir / holomaker.FILE).write_text(json.dumps(bad), "utf-8")
        found = holomaker.made(self.cfg)
        self.assertEqual([each["id"] for each in found], ["own-00000002", one["id"]])
        self.assertNotRegex(found[0]["name"], "[<>]")
        (self.cfg.state_dir / holomaker.FILE).write_text('{"a":1}', "utf-8")
        self.assertEqual(holomaker.made(self.cfg), [])

    def test_names_are_words_and_each_is_used_once(self):
        self.assertEqual(self.save(" My   <b>orb ")["name"], "My b orb")
        for wrong in ("", "  ", None, 5, "MY B ORB"):
            with self.assertRaises(ValueError, msg=str(wrong)):
                self.save(wrong)

    def test_there_is_a_most(self):
        for i in range(holomaker.MOST):
            self.save(f"Number {i}")
        with self.assertRaisesRegex(ValueError, "Delete one first"):
            self.save("One more")


class TestChangingAndDeleting(MakerCase):
    def test_a_change_keeps_its_place_and_gives_its_picture_a_new_address(self):
        first, second = self.save("One"), self.save("Two")
        changed = self.save("One again", first["id"], glow=80)
        self.assertEqual([one["id"] for one in holomaker.made(self.cfg)], [first["id"], second["id"]])
        self.assertGreater(changed["stamp"], first["stamp"])
        with self.assertRaises(ValueError):
            self.save("Three", "own-ffffffff")

    def test_deleting_the_one_in_use_goes_back_to_the_first_and_undo_brings_it_all_back(self):
        one, _ = self.save("One"), self.save("Two")
        placement.set_pref(self.cfg, "nv-hologram", one["id"])
        self.assertTrue(holomaker.remove(self.cfg, one["id"])["used"])
        self.assertEqual(placement.prefs(self.cfg)["nv-hologram"], "")
        self.assertIsNone(holomaker.picture(self.cfg, f"/holo/{one['id']}.webp"))
        back = holomaker.restore(self.cfg)
        self.assertEqual((back["used"], back["made"][0]), (True, one))
        self.assertEqual(placement.prefs(self.cfg)["nv-hologram"], one["id"])
        self.assertIsNotNone(holomaker.picture(self.cfg, f"/holo/{one['id']}.webp"))
        with self.assertRaises(ValueError):
            holomaker.restore(self.cfg)


class TestWhatIsSaid(MakerCase):
    def test_a_new_colour_does_not_claim_the_hologram_its_owner_made(self):
        self.assertEqual(customise.words(customise.change(self.cfg, {"colour": "green"})), "Everything is in green now.")
        placement.set_pref(self.cfg, "nv-hologram", self.save()["id"])
        self.assertEqual(customise.words(customise.change(self.cfg, {"colour": "pink"})), "Everything but your own hologram is in pink now.")


class TestThePageAndTheDrawing(unittest.TestCase):
    def test_the_page_offers_what_is_kept_and_no_more(self):
        page, core = (STATIC / "nova-maker.js").read_text("utf-8"), (STATIC / "nova-core.js").read_text("utf-8")
        for name, choices in (("shape", holomaker.SHAPES), ("made", holomaker.MATERIALS), ("around", holomaker.AROUND), ("move", holomaker.MOVES)):
            listed = re.search(rf"{name}: \['[^']+', \[([^\]]+)\]", page)[1]
            self.assertEqual([word.strip(" '").lower() for word in listed.split(",")], list(choices), name)
        plain = dict(re.findall(r"(\w+): (\d+)", re.search(r"const PLAIN = \{([^}]*)\}", core)[1]))
        self.assertEqual({name: int(value) for name, value in plain.items()}, {name: usual for name, (_, _, usual) in holomaker.SETTINGS.items()})
        for settings in re.findall(r"\['[^']+', \{([^}]*)\}\]", re.search(r"const START = \[(.*?)\n  \];", page, re.S)[1]):
            holomaker.clean({name: int(value) for name, value in re.findall(r"(\w+): (\d+)", settings)})


class TestThroughTheWindow(GuiTestCase):
    def test_one_is_saved_told_to_every_window_shown_and_deleted(self):
        told = []
        self.state.assistant.emit = lambda kind, **more: told.append((kind, more))
        status, done = self.req("POST", "/api/holograms", {"action": "save", "id": "", "name": "Aurora", "settings": {"shape": 2}, "pictures": PICTURES})
        self.assertEqual(status, 200)
        which = done["hologram"]["id"]
        self.assertEqual(told[-1], ("holograms", {"made": done["made"]}))
        self.assertIn(which, self.req("GET", "/")[1])
        self.assertEqual(self.req("POST", "/api/holograms", {"action": "remove", "id": which})[0], 200)
        self.assertEqual(self.req("POST", "/api/holograms", {"action": "restore"})[1]["hologram"]["id"], which)
        self.assertEqual(self.req("POST", "/api/holograms", {"action": "run", "id": which})[0], 400)
