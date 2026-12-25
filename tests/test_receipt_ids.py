"""Every request, chat and answer has an id of its own: two with the same one are written over each other."""

import re
import threading
import unittest
from datetime import datetime
from unittest import mock

from jcc import receipts
from jcc.chats import Chats
from tests.test_assistant_voice import AssistantCase

SHAPE = re.compile(r"\d{8}-\d{6}-[0-9a-f]{4}")
NOON = datetime(2031, 5, 6, 12, 0, 0)


class TestIds(unittest.TestCase):
    def setUp(self):
        fresh = mock.patch.object(receipts, "_given", {})
        fresh.start()
        self.addCleanup(fresh.stop)

    def test_many_within_one_second(self):
        ids = [receipts.new_id(NOON) for _ in range(20_000)]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(all(SHAPE.fullmatch(one) and one.startswith("20310506-120000-") for one in ids))

    def test_several_threads_at_once(self):
        ids, start = [], threading.Barrier(8)

        def ask():
            start.wait()
            ids.extend([receipts.new_id(NOON) for _ in range(2_000)])
        threads = [threading.Thread(target=ask) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((len(ids), len(set(ids))), (16_000, 16_000))

    def test_the_clock_goes_back(self):
        with mock.patch.object(receipts._rand, "token_hex", return_value="beef"):
            self.assertEqual([receipts.new_id(at) for at in (NOON, NOON.replace(hour=13), NOON)],
                             ["20310506-120000-beef", "20310506-130000-beef", "20310506-120000-bef0"])

    def test_a_full_second_goes_on_in_the_next(self):
        receipts._given["20310506-120000-"] = set(range(0x10000))
        self.assertRegex(receipts.new_id(NOON), r"^20310506-120001-[0-9a-f]{4}$")

    def test_the_ending_is_drawn_and_not_counted(self):
        # After a restart nothing is known of the ids given before, so they must not start from the same place.
        firsts = set()
        for _ in range(50):
            receipts._given.clear()
            firsts.add(receipts.new_id(NOON))
        self.assertGreater(len(firsts), 40)


class TestNoMessageIsLost(AssistantCase):
    def test_messages_of_one_second_all_stay(self):
        chats = Chats(self.cfg)
        cid = chats.create()["id"]
        with mock.patch.object(receipts, "_given", {}), mock.patch.object(receipts._rand, "token_hex", return_value="ffff"):
            for i in range(5):
                chats.update(cid, message={"role": "user", "content": f"number {i}", "receipt": receipts.new_id(NOON)})
        self.assertEqual([m["content"] for m in chats.get(cid)["messages"]], [f"number {i}" for i in range(5)])
