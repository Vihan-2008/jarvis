"""Sending through Apple's Mail app (jcc/macmail.py), with osascript stood in for. No Mail app is ever asked here, so how
the real one answers these scripts is not covered by any test: it has to be tried on a Mac with an account set up."""
import subprocess
import unittest
from unittest import mock

from jcc import macmail, mailer, system, voice_tools
from tests.test_mac import OnAMac


class Mail:
    """Stands in for osascript and the Mail app behind it."""

    def __init__(self, accounts=("asha@icloud.com",)):
        self.accounts, self.calls, self.draft, self.sent, self.outbox, self.refuse = list(accounts), [], None, [], [], ""
        self.takes, self.signature = "taken", ""

    def __call__(self, argv, **kw):
        script, given = argv[2], argv[3:]
        name = next(n for n in ("ACCOUNTS", "DRAFT", "LOOK", "SEND", "WAITING") if getattr(macmail, n) == script)
        self.calls.append((name, given))
        if self.refuse and name in self.refuse[0]:
            return subprocess.CompletedProcess(argv, 1, "", self.refuse[1])
        out = ""
        if name == "ACCOUNTS":
            out = "\n".join(self.accounts) + "\n"
        elif name == "DRAFT":
            self.draft = {"subject": given[0], "body": given[1] + self.signature, "sender": f"Asha <{given[2]}>", "to": given[3:]}
            out = "41"
        elif name == "LOOK":
            d = self.draft
            out = macmail.END.join(["here", d["sender"], d["subject"], "\n".join(d["to"]) + "\n", d["body"]]) if d else "gone"
        elif name == "SEND":
            out = self.takes
            if out == "taken":
                self.sent.append(self.draft)
        elif name == "WAITING":
            out = str(self.outbox.pop(0) if len(self.outbox) > 1 else self.outbox[0] if self.outbox else 0)
        return subprocess.CompletedProcess(argv, 0, out + "\n", "")

    def names(self):
        return [name for name, _ in self.calls]


class TestSending(unittest.TestCase):
    def one(self, mail):
        return macmail.draft(["ben@example.com"], "Lunch", "At one?\nAsha", "asha@icloud.com", run=mail)

    def send(self, mail, draft):
        return macmail.send(draft, run=mail, pause=lambda s: None)

    def test_the_message_is_never_part_of_a_script(self):
        mail = Mail()
        words = '" & (do shell script "touch /tmp/x") & "'
        macmail.draft(["ben@example.com"], words, words, "asha@icloud.com", run=mail)
        self.assertEqual(mail.calls, [("DRAFT", [words, words, "asha@icloud.com", "ben@example.com"])])

    def test_the_draft_that_was_agreed_is_sent(self):
        mail = Mail()
        mail.signature = "\n\n-- \nSent from my Mac"
        self.assertEqual(self.send(mail, self.one(mail)), ("sent", ""))
        self.assertEqual(len(mail.sent), 1)

    def test_a_draft_that_was_changed_or_closed_is_not_sent(self):
        for change, why in (({"to": ["eve@example.com"]}, "who it goes to"), ({"to": ["ben@example.com", "eve@example.com"]}, "who it goes to"),
                            ({"subject": "Dinner"}, "subject"), ({"body": "At two?"}, "text"), ({"sender": "Asha <asha@work.example>"}, "another account")):
            mail = Mail()
            draft = self.one(mail)
            mail.draft.update(change)
            how, said = self.send(mail, draft)
            self.assertEqual((how, mail.sent), ("not sent", []), change)
            self.assertIn(why, said.lower())
        mail = Mail()
        draft = self.one(mail)
        mail.draft = None
        self.assertEqual(self.send(mail, draft)[0], "not sent")

    def test_every_doubt_is_said(self):
        mail = Mail()
        mail.outbox = [1]
        self.assertEqual(self.send(mail, self.one(mail)), ("not confirmed", "It is still in Mail's Outbox."))
        mail = Mail()
        mail.takes = "refused"
        self.assertEqual(self.send(mail, self.one(mail))[0], "not confirmed")
        mail = Mail()
        mail.refuse = (("SEND",), "timed out")
        self.assertEqual(self.send(mail, self.one(mail))[0], "not confirmed")

    def test_the_switch_macos_wants_is_named(self):
        mail = Mail()
        mail.refuse = (("ACCOUNTS",), "execution error: Not authorized to send Apple events to Mail. (-1743)")
        with self.assertRaises(macmail.Problem) as told:
            macmail.accounts(run=mail)
        self.assertIn("Automation", str(told.exception))

    def test_which_account(self):
        two = ["asha@icloud.com", "asha.k@school.example"]
        self.assertEqual(macmail.pick("", two), "")
        self.assertEqual(macmail.pick("Mail app", two), "")
        self.assertEqual(macmail.pick("my school one", two), "")
        self.assertEqual(macmail.pick("asha.k", two), "asha.k@school.example")
        self.assertEqual(macmail.pick("icloud", two), "asha@icloud.com")
        self.assertEqual(macmail.pick("from asha@icloud.com", two), "asha@icloud.com")
        self.assertEqual(macmail.pick("someone@else.example", two[:1]), "", "an address that is not there is never replaced by another")
        self.assertEqual(macmail.pick("", two[:1]), "asha@icloud.com")


class TestTheTool(OnAMac):
    def setUp(self):
        super().setUp()
        self.mail = Mail()
        for patch in (mock.patch.object(macmail.subprocess, "run", self.mail), mock.patch.object(macmail.time, "sleep", lambda s: None),
                      mock.patch.object(mailer, "_app_name", None), mock.patch.object(mailer, "_mac_handler", lambda: "com.apple.mail")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_it_is_shown_then_agreed_then_sent(self):
        said = self.toolbox().send_email("ben@example.com", "Lunch", "At one?")
        self.assertEqual(said, "Sent to ben@example.com from Mail on this Mac (asha@icloud.com). Tell the user it was sent and which account it went from.")
        self.assertEqual(self.mail.names(), ["ACCOUNTS", "DRAFT", "LOOK", "SEND", "WAITING", "WAITING"])

    def test_with_two_accounts_the_owner_is_asked_and_their_answer_is_used(self):
        self.mail.accounts.append("asha.k@school.example")
        box = self.toolbox()
        said = box.send_email("ben@example.com", "Lunch", "At one?")
        self.assertIn("NOT sent yet", said)
        self.assertNotIn("DRAFT", self.mail.names())
        self.assertIn("from Mail on this Mac (asha.k@school.example)", box.send_email("ben@example.com", "Lunch", "At one?", "asha.k@school.example"))

    def test_a_no_leaves_the_draft(self):
        box = self.toolbox()
        gate = box.gate

        def no(tool, *rest, **more):
            if tool == "send_email":
                raise voice_tools.Refused("The user said no.")
            return gate(tool, *rest, **more)
        box.gate = no
        self.assertIn("NOT sent. The message is written and open as a draft", box.send_email("ben@example.com", "Lunch", "At one?"))
        self.assertNotIn("SEND", self.mail.names())

    def test_the_mac_calls_its_app_mail(self):
        self.assertEqual(mailer.app_label(), "Mail on this Mac")
        for said in ("Mail", "apple mail", "Mail on this Mac"):
            self.assertEqual(mailer.choose(said, online=True, address="x@gmail.com"), "app", said)


class TestWhichMailApp(unittest.TestCase):
    def test_the_owners_choice_of_app_is_read(self):
        import plistlib
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.plist"
            self.assertEqual(mailer._mac_handler(path), "com.apple.mail")
            path.write_bytes(plistlib.dumps({"LSHandlers": [{"LSHandlerURLScheme": "http", "LSHandlerRoleAll": "com.google.chrome"},
                                                            {"LSHandlerURLScheme": "mailto", "LSHandlerRoleAll": "com.microsoft.Outlook"}]}))
            self.assertEqual(mailer._mac_handler(path), "com.microsoft.outlook")


if __name__ == "__main__":
    unittest.main()
