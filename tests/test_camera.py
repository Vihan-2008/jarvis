"""The camera panel as the assistant reaches it (jcc/camera.py). There is no camera here: the window is a stand-in."""
import base64
import threading
import types
import unittest

from jcc import camera, policy, quick
from jcc.camera import Camera, boxes, picks

JPEG = base64.b64encode(b"\xff\xd8\xff\xe0 a picture").decode()


class Window:
    """Answers as the page does."""
    def __init__(self, **says):
        self.told, self.says = [], says
        self.camera = Camera(self.hear)

    def hear(self, kind, **event):
        self.told.append(event)
        answer = self.says.get(event["do"])
        if answer is not None:
            threading.Thread(target=lambda: self.camera.told({"id": event.get("id"), **answer})).start()


class TestBoxes(unittest.TestCase):
    def test_every_number_is_checked_and_every_name_is_one_short_line(self):
        good = {"name": "mug", "x": .1, "y": .2, "w": .3, "h": .4}
        self.assertEqual(boxes([good]), [good])
        self.assertEqual(boxes([{**good, "x": -.1, "w": 5e-1, "y": .8, "h": .9}]), [{"name": "mug", "x": 0.0, "y": .8, "w": .4, "h": .2}])
        for bad in ({"x": "left"}, {"x": float("nan")}, {"w": float("inf")}, {"x": 300}, {"w": 0}, {"w": -.2}, {"name": " "}, {"h": None}):
            self.assertEqual(boxes([{**good, **bad}]), [], bad)
        self.assertEqual(boxes("mug") + boxes([None, 3, "x"]) + boxes(None), [])
        self.assertEqual(boxes([{**good, "name": "a\nb" + "c" * 90}])[0]["name"], ("a b" + "c" * 90)[:40])
        self.assertEqual(len(boxes([good] * 50)), camera.MOST)

    def test_which_ones_are_meant(self):
        names = ["blue mug", "keyboard", "phone"]
        self.assertEqual(picks(names, "the mug"), ["blue mug"])
        self.assertEqual(picks(names, "the mug and my phone"), ["blue mug", "phone"])
        self.assertEqual(picks(names, "the mug and the lamp"), [], "one that is not there: none is guessed")


class TestCamera(unittest.TestCase):
    def test_off_it_shows_nothing(self):
        window = Window()
        self.assertEqual((window.camera.look(), window.camera.mark([{}], "")), ({"message": camera.OFF}, camera.OFF))
        self.assertEqual(window.told, [])

    def test_it_opens_and_says_so_only_when_the_window_does(self):
        window = Window(open={"action": "state", "on": True, "names": []})
        self.assertIn("The camera is on, large", window.camera.open())
        broken = Window(open={"action": "state", "on": False, "problem": "Another app is using the camera."})
        self.assertIn("did not come on: Another app is using the camera.", broken.camera.open())

    def test_a_question_asked_while_it_starts_waits_for_it(self):
        window = Window(still={"action": "still", "data": JPEG})
        window.camera.begin()
        threading.Timer(.15, lambda: window.camera.told({"action": "state", "on": True, "names": []})).start()
        self.assertEqual(window.camera.look()["picture"], JPEG)
        refused = Window()
        refused.camera.begin()
        threading.Timer(.15, lambda: refused.camera.told({"action": "state", "on": False, "problem": "No."})).start()
        self.assertEqual(refused.camera.look(), {"message": camera.OFF})

    def test_a_window_that_was_opened_for_it_is_told_once(self):
        window = Window()
        window.camera.begin()
        self.assertEqual([window.camera.told({"action": "wanted"})["wanted"] for _ in range(2)], [True, False])

    def test_a_look_is_one_picture_and_nothing_that_is_not_one_passes(self):
        window = Window(still={"action": "still", "data": JPEG})
        window.camera.told({"action": "state", "on": True, "names": ["mug"]})
        got = window.camera.look()
        self.assertEqual(got["picture"], JPEG)
        self.assertIn("Never say who a person is", got["message"])
        for data in ("", "not base64!", base64.b64encode(b"<svg>").decode()):
            window.says["still"] = {"action": "still", "data": data}
            self.assertNotIn("picture", window.camera.look())

    def test_a_few_stills_and_never_a_stream(self):
        window = Window(still={"action": "still", "data": JPEG})
        window.camera.on = True
        got = [window.camera.look() for _ in range(camera.LOOKS + 2)]
        self.assertEqual(sum("picture" in one for one in got), camera.LOOKS)
        self.assertIn("enough", got[-1]["message"])
        window.camera.looks = [at - camera.WITHIN for at in window.camera.looks]
        self.assertIn("picture", window.camera.look(), "later it may look again")

    def test_what_had_moved_is_said(self):
        window = Window(mark={"action": "marked", "lost": ["phone"]})
        window.camera.told({"action": "state", "on": True, "names": []})
        rows = [{"name": name, "x": .1, "y": .1, "w": .1, "h": .1} for name in ("mug", "phone")]
        said = window.camera.mark(rows, "abc")
        self.assertIn("Highlighted: mug.", said)
        self.assertIn("not highlighted: phone", said)

    def test_boxes_come_off_by_name(self):
        window = Window()
        window.camera.told({"action": "state", "on": True, "names": ["mug", "phone", "pumpkin"]})
        window.camera.unmark(keep="the pumpkin")
        window.camera.unmark(drop="phone")
        window.camera.unmark()
        self.assertEqual([event["names"] for event in window.told], [["mug", "phone"], ["phone"], ["mug", "phone", "pumpkin"]])
        self.assertIn("no box with that name", window.camera.unmark(keep="lamp"))

    def test_rules(self):
        decide = lambda do, **more: policy.decide("camera", {"do": do}, policy.Context(**more)).verdict
        self.assertEqual([decide("open"), decide("look"), decide("close", exposed=True)], ["allow"] * 3)
        for level in ("risky", "bypass"):
            self.assertEqual(decide("open", exposed=True, level=level), "confirm", "a web page never gets it put on")
        self.assertEqual((policy.marks("camera", {"do": "look"}), policy.marks("camera", {"do": "mark"})), ((True, True), (False, False)))


class TestSaid(unittest.TestCase):
    def setUp(self):
        self.box, self.done = quick.Quick(types.SimpleNamespace(), types.SimpleNamespace(), None), []
        self.box.act, self.box.camera = lambda kind, value=None: self.done.append((kind, value)), Camera(lambda *a, **k: None)

    def test_on_off_and_boxes(self):
        self.assertIsNone(self.box._camera("close the camera"), "it is not on")
        for words in ("open the camera", "turn on my camera", "camera on", "turn the camera on"):
            self.assertEqual(self.box._camera(words).say, "Opening the camera.", words)
        for words in ("open the camera app", "open camera settings", "what is a camera", "take a picture"):
            self.assertIsNone(self.box._camera(words), words)
        self.box.camera.told({"action": "state", "on": True, "names": ["blue mug", "phone"]})
        self.done.clear()
        for words, value in (("take the boxes off", ("", "")), ("take the boxes off except the mug", ("mug", "")), ("clear all the boxes but the phone", ("phone", "")), ("only keep the mug", ("mug", "")),
                             ("remove the box from the phone", ("", "the phone")), ("turn off the camera", "close")):
            self.assertIsNotNone(self.box._camera(words), words)
            self.assertEqual(self.done.pop(), ("camera", value), words)
        for words in ("take the boxes off except the lamp", "highlight the mug", "remove the box from the lamp"):
            self.assertIsNone(self.box._camera(words), words)
