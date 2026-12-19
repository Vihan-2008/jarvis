"""Setting up the private vault backup on GitHub (jcc/vault_git.py)."""
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from jcc import vault_git


def no_account(args, **kwargs):
    """What git answers when this PC holds no GitHub account."""
    return subprocess.CompletedProcess(args, 1, "", "no credential")


class Setup(unittest.TestCase):
    def test_setup_reaches_the_key_store_and_says_plainly_when_no_github_account_is_there(self):
        # It once stopped earlier with a NameError, before it had asked the key store anything.
        asked = []
        def run(args, **kwargs):
            asked.append(kwargs.get("input", ""))
            return no_account(args, **kwargs)
        cfg = SimpleNamespace(raw={"vault_git": {"username": "octo-cat"}})
        with patch.object(vault_git.subprocess, "run", run):
            with self.assertRaisesRegex(ValueError, "GitHub authentication is required"):
                vault_git.setup(cfg)
        self.assertEqual(asked, ["protocol=https\nhost=github.com\nusername=octo-cat\n\n"])

    def test_a_username_that_is_not_a_github_name_is_left_out_of_the_question(self):
        asked = []
        def run(args, **kwargs):
            asked.append(kwargs.get("input", ""))
            return no_account(args, **kwargs)
        cfg = SimpleNamespace(raw={"vault_git": {"username": "bad name\nhost=evil.example"}})
        with patch.object(vault_git.subprocess, "run", run):
            with self.assertRaises(ValueError):
                vault_git.setup(cfg)
        self.assertEqual(asked, ["protocol=https\nhost=github.com\n\n"])


if __name__ == "__main__":
    unittest.main()
