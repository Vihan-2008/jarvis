"""The Wi-Fi check: only reads, names no network, and does not find trouble where there is none."""
import types
import unittest
from unittest import mock

from jcc import quick, system, wifi

LINK = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Physical address       : aa:bb:cc:dd:ee:ff
    SSID                   : Secret House 50 %
    AP BSSID               : 11:22:33:44:55:66
    Band                   : 2.4 GHz
    Channel                : 6
    Receive rate (Mbps)    : 144.4
    Transmit rate (Mbps)   : 72.2
    Signal                 : 41%
    Profile                : Secret House
"""
GERMAN = """
    Band                   : 5 GHz
    Kanal                  : 36
    Empfangsrate (MBit/s)  : 866,7
    \u00dcbertragungsrate (MBit/s) : 780
    Signal                 : 88%
"""
NEAR = "SSID 1 : Secret House\n" + "".join(f"    BSSID {i} : 11:22:33:44:55:{i:02d}\n         Signal : {s}%\n         Channel : {c}\n" for i, (c, s) in enumerate([(6, 41), (6, 70), (3, 60), (10, 50), (9, 45), (11, 90), (6, 12), (36, 80)]))
ROUTE = "          0.0.0.0          0.0.0.0      192.168.1.1    192.168.1.20     35\n          0.0.0.0          0.0.0.0      10.8.0.1    10.8.0.2     200\n"
PING = "Reply from 192.168.1.1: bytes=32 time=3ms TTL=64\nReply from 192.168.1.1: bytes=32 time<1ms TTL=64\nRequest timed out.\nMinimum = 0ms, Maximum = 3ms, Average = 1ms\n"
MAC = """      Interfaces:
        en0:
          Status: Connected
          Current Network Information:
            Secret House:
              PHY Mode: 802.11ax
              Channel: 100 (5GHz, 80MHz)
              Network Type: Infrastructure
              Signal / Noise: -58 dBm / -92 dBm
              Transmit Rate: 864
          Other Local Wi-Fi Networks:
            Neighbour:
              Channel: 100 (5GHz, 80MHz)
              Signal / Noise: -70 dBm / -92 dBm
            Far One:
              Channel: 6 (2GHz, 20MHz)
"""


def runner(calls, link=LINK):
    def run(argv, seconds=0):
        calls.append(argv)
        return {"netsh": NEAR if "networks" in argv else link, "route": ROUTE, "ping": PING}[argv[0]]
    return run


class TestReading(unittest.TestCase):
    def test_windows_in_english_and_german(self):
        self.assertEqual(wifi.windows_link(LINK), {"signal": 41, "band": "2.4", "channel": 6, "rate": 72.2})
        self.assertEqual(wifi.windows_link(GERMAN), {"signal": 88, "band": "5", "channel": 36, "rate": 780.0})
        self.assertEqual(wifi.windows_link("There is no wireless interface on the system."), {})
        self.assertEqual(wifi.windows_link("Network shell commands need location permission\nms-settings:privacy-location"), {"blocked": True})

    def test_who_shares_the_airwaves(self):
        link, others = wifi.windows_link(LINK), wifi.windows_others(NEAR)
        self.assertEqual(len(others), 8)
        self.assertEqual(wifi.sharing(link, others), 4, "not the own one, one across the channels, too faint a one, nor 5 GHz; channel 11 is clear of 6")

    def test_a_mac(self):
        link, others = wifi.mac_link(MAC)
        self.assertEqual(link, {"signal": 84, "channel": 100, "band": "5", "rate": 864.0})
        self.assertEqual(others, [(100, 60)])
        self.assertEqual(wifi.mac_link("Status: Off"), ({}, []))

    def test_pings(self):
        self.assertEqual(wifi.answer_times(PING), [3.0, 0.5], "not the totals at the end")
        self.assertEqual(wifi.answer_times("64 bytes from 192.168.1.1: icmp_seq=0 ttl=64 time=4.512 ms\nround-trip min/avg/max/stddev = 4.5/4.5/4.5/0.0 ms\n"), [4.512])


@mock.patch.object(system, "kind", return_value="windows")
class TestLooking(unittest.TestCase):
    def test_only_reads_and_names_nothing(self, _):
        calls = []
        said = wifi.check(runner(calls), lambda *a, **k: mock.Mock())
        self.assertIn("41%", said)
        self.assertNotIn("Secret", said)
        self.assertNotRegex(said, r"\d+\.\d+\.\d+\.\d+|(?:[0-9a-f]{2}:){5}")
        self.assertEqual(sorted(" ".join(argv) for argv in calls), ["netsh wlan show interfaces", "netsh wlan show networks mode=bssid", "ping -n 4 -w 1000 192.168.1.1", "route print -4 0.0.0.0"])

    def test_a_program_that_is_missing_is_no_crash(self, _):
        def broken(argv, seconds=0):
            raise FileNotFoundError(argv[0])

        def cut(*a, **k):
            raise OSError("no network")
        self.assertIn("could not reach the internet", wifi.check(broken, cut))


class TestExplaining(unittest.TestCase):
    GOOD = {"signal": 95, "band": "5", "rate": 866.0, "sharing": 0, "router": 3.0, "lost": 0, "site": 40.0, "failed": 0}

    def said(self, **changed):
        return wifi.explain({**self.GOOD, **changed})

    def test_good_is_called_good(self):
        self.assertTrue(self.said().startswith("Your Wi-Fi looks fine: "))
        self.assertIn("did not test the download speed", self.said())
        self.assertIn("looks fine", self.said(router=45.0, lost=2), "a router that is slow to answer such questions is no trouble by itself")

    def test_each_trouble(self):
        for changed, words in (({"signal": 30}, "signal is weak"), ({"band": "2.4"}, "5 GHz"), ({"sharing": 6}, "same airwaves"), ({"rate": 12.0}, "12 Mbps"),
                               ({"router": 90.0, "site": 600.0}, "unsteady"), ({"site": 600.0}, "beyond the router"), ({"site": None, "failed": 3}, "could not reach the internet")):
            self.assertIn(words, self.said(**changed), changed)
        self.assertLessEqual(len(self.said(signal=30, band="2.4", sharing=9, site=None, failed=3)), 400, "two things to do at most: it is read out")

    def test_not_on_wifi_or_not_allowed_to_look(self):
        rest = {k: v for k, v in self.GOOD.items() if k in ("router", "lost", "site", "failed")}
        self.assertIn("not connected by Wi-Fi", wifi.explain(rest))
        self.assertIn("Location is off", wifi.explain({**rest, "blocked": True}))
        self.assertNotIn("Your Wi-Fi looks fine", wifi.explain({**rest, "blocked": True}))


class TestAsking(unittest.TestCase):
    def test_what_starts_it(self):
        did = []
        box = quick.Quick(types.SimpleNamespace(), types.SimpleNamespace(), None, lambda kind, value=None: did.append(kind) or "Fine.")
        with mock.patch.object(system, "kind", return_value="windows"):
            for ask in ("Why is my Wi-Fi so slow?", "why is my wifi slow", "check my internet", "what's wrong with my wi-fi", "is my internet slow", "my wifi is slow", "Jarvis, how strong is my wifi signal?",
                        "my internet is really slow today, whats wrong", "Why is the wifi so slow in the kitchen?", "wifi keeps dropping, can you check it?", "The internet keeps cutting out"):
                did.clear()
                self.assertTrue(getattr(box._wifi(quick.normalise(ask)), "say", "").startswith("Fine."), ask)
            for ask in ("open wifi settings", "why is my computer slow", "turn off the wifi", "what is wifi", "check my email", "why is the internet called the internet", "my internet bill is slow to arrive", "is the internet bad for children", "my wifi is slow so write an email to my provider", "explain why my wifi is slow at school in an essay"):
                self.assertIsNone(box._wifi(quick.normalise(ask)), ask)

    def test_dropping_is_not_answered_as_slowness(self):
        fine = wifi.explain({"signal": 96, "band": "5", "rate": 780.0, "router": 6.0, "site": 33.0})
        box = quick.Quick(types.SimpleNamespace(), types.SimpleNamespace(), None, lambda kind, value=None: fine)
        with mock.patch.object(system, "kind", return_value="windows"):
            said = box._wifi(quick.normalise("wifi keeps dropping, can you check it?")).say
            self.assertIn("ask me again the moment it does", said)
            self.assertNotIn("is slow", said)
            self.assertNotIn("drops", box._wifi(quick.normalise("why is my wifi slow")).say)


if __name__ == "__main__":
    unittest.main()
