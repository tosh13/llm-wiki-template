"""ファイルシステムと本文で文字の合成方法が異なる場合の照合。"""
import runpy
import tempfile
import unittest
import unicodedata
from pathlib import Path

check = runpy.run_path(str(Path(__file__).with_name("wiki-health.py")))["check"]


class ReferenceTest(unittest.TestCase):
    def test_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pages = root / "wiki" / "concepts"
            pages.mkdir(parents=True)
            src = root / "sources"
            src.mkdir()
            name = "サンプルガイド"
            (src / (name + ".md")).write_text("sample", encoding="utf-8")
            actual = next(src.iterdir()).stem
            other = "NFD" if actual == name else "NFC"
            for text, missing in [(unicodedata.normalize(other, name), False), ("別資料", True)]:
                with self.subTest(missing=missing):
                    (pages / "entry.md").write_text("# Entry" + chr(10) + "[[" + text + "]]", encoding="utf-8")
                    issues, _ = check(str(root))
                    for prefix in ("sources ", "未作成ページ"):
                        self.assertEqual(any(i.startswith(prefix) for i in issues), missing)


if __name__ == "__main__":
    unittest.main()
