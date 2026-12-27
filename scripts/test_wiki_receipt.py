import copy
from pathlib import Path
import tempfile
import unittest

import wiki_receipt as audit


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("index.md", "index/a.md", "wiki/a.md", "sources/not-covered.md"):
            p = self.root / name
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(b"one")
        self.page = self.root / "wiki/a.md"

    def stable(self, paths):
        return [["current", "clear", "sent"] for _ in paths]

    def scan(self):
        return audit.scan(self.root, self.stable)[0]

    def test_changed_same_size_and_missing(self):
        sender = self.scan()
        self.assertEqual(len(sender["rows"]), 3)
        self.assertTrue(audit.compare(sender, self.scan())["complete"])
        self.page.write_bytes(b"two")
        self.assertEqual(audit.compare(sender, self.scan())["counts"]["different"], 1)
        incomplete = self.scan()
        del incomplete["rows"]["index.md"]
        self.assertFalse(audit.compare(incomplete, incomplete)["complete"])
        self.assertEqual(audit.compare(incomplete, sender)["counts"]["receiver_only"], 1)

    def test_unresolved_on_either_side(self):
        original = self.scan()
        for index, flag in enumerate(("old", "conflict", "pending", None)):
            for value in (flag, "unknown") if index < 3 else (flag,):
                other = copy.deepcopy(original)
                other["rows"]["wiki/a.md"][index] = value
                for pair in ((original, other), (other, original)):
                    self.assertFalse(audit.compare(*pair)["complete"])

    def test_no_transfer_of_old_or_absent(self):
        def mixed(paths):
            return [["old", "clear", "sent"], ["absent", "clear", "sent"],
                    ["current", "conflict", "sent"]]
        report, content = audit.scan(self.root, mixed, True)
        self.assertFalse(content)
        self.assertEqual(audit.summary(report)["hashed"], 2)

    def test_racing(self):
        def change(paths):
            with self.page.open("ab") as f:
                f.write(b"!")
            return self.stable(paths)
        with self.assertRaises(RuntimeError):
            audit.scan(self.root, change)

    def test_symlink(self):
        (self.root / "wiki/link.md").symlink_to(self.page)
        with self.assertRaises(ValueError):
            self.scan()


if __name__ == "__main__":
    unittest.main()
