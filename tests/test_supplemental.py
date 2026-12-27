import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf

from collector import supplemental as supplement
from collector.base import digest


class SupplementTests(unittest.TestCase):
    def test_supplement_only_accepts_pinned_domestic_disclosures(self):
        row = [
            "c1221234567",
            "600123.SH",
            "2026-02-03",
            "年度审计报告",
            "https://static.cninfo.com.cn/finalpage/2026-02-03/1221234567.PDF",
        ]
        source = {row[0]: digest(*row)}
        self.assertEqual(supplement.register({row[0]: row}, source), [row])
        with self.assertRaises(ValueError):
            supplement.register({row[0]: row[:-1] + ["https://example.org/a.pdf"]}, source)
        replaced = row[:-1] + ["https://example.org/finalpage/2026-02-03/1221234567.PDF"]
        with self.assertRaises(ValueError):
            supplement.register({row[0]: replaced}, {row[0]: digest(*replaced)})

    def test_scan_creates_page_hints_only(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page()
                pdf.new_page()
                pdf.save(path)
            name = "陕西测试基金合伙企业(有限合伙)"
            with patch.object(
                supplement, "extract_image", side_effect=["", "股东" + name + "非公开内容" * 20]
            ):
                result = supplement.examine(path, {name: "TEST31"})
            self.assertEqual(result["funds"], {"TEST31": [[2, ["股东"]]]})
            self.assertEqual(result["ocr"], 2)
            self.assertEqual(result["unclear"], [1])
            self.assertNotIn("非公开内容", str(result))
            with patch.object(supplement, "extract_image", return_value=""):
                unread = supplement.examine(path, {name: "TEST31"})
            self.assertEqual(unread["unclear"], [1, 2])
            self.assertTrue(unread["short"])
            self.assertFalse(unread["funds"])
