import unittest
from unittest.mock import patch

import pymupdf

from collector import references, topics
from collector.base import month_rows
from collector.scan import trusted


class ReferenceTables(unittest.TestCase):
    def test_prebuyback_and_new_categories_are_searchable(self):
        title = "关于回购股份事项前十大股东和前十大无限售条件股东持股情况的公告"
        self.assertTrue(references.scan_kind(title))
        self.assertFalse(topics.classify(title))
        for heading in ("关联交易的核查意见", "出售基金份额", "控股子公司清算", "股權及關連交易"):
            self.assertTrue(references.scan_kind(heading))
        self.assertFalse(references.scan_kind("关联交易管理办法"))

    def test_selected_urls_pass_reader_constraints(self):
        docs = [row + [kind] for row in month_rows("docs") if (kind := references.scan_kind(row[3]))]
        self.assertGreater(len(docs), 2000)
        self.assertTrue(all(trusted(row) for row in docs))

    def test_each_name_only_once_per_page_in_either_table_order(self):
        with pymupdf.open() as doc:
            for _ in range(2):
                doc.new_page()
            data = doc.tobytes()
        text1 = " " * 10 + "AVentures LP" + "1234567890" * 11
        text2 = "BPartners LP" + "9" * 80

        def layer(page, *args, **kwargs):
            ordered = kwargs.get("sort")
            if page.number == 1:
                return text2 if ordered else text1 + text2
            return "AVentures 1,234 LP" if ordered else text1

        with patch.object(pymupdf.Page, "get_text", layer):
            res = references.pdf_check(data, {"AVenturesLP": "ABC123", "BPartnersLP": "DEF123"})
        self.assertEqual([row[0] for row in res["funds"]["ABC123"]], [1, 2])
        self.assertEqual([row[0] for row in res["funds"]["DEF123"]], [2])
        self.assertEqual(res["pages"], 2)
