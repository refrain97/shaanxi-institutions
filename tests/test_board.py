"""A fund mention in a proposed private placement is only a reading lead."""

import os
import unittest
from unittest.mock import patch

from collector import board, references, scan

UID = "01ab8d77fe926578a99da77eefb09112"
DAY = "2026-01-02"
RAW = {
    "destFilePath": "/disclosure/2026/" + DAY + "/" + UID + ".pdf",
    "publishDate": DAY,
    "companyCd": "875266",
    "disclosureTitle": "[临时公告]甲:股票定向发行认购结果公告",
}


class PlacementReview(unittest.TestCase):
    @patch.dict(os.environ, {"BOARD_PLACEMENTS": "1", "FUND_REFERENCES": "1"})
    def test_private_mode_precedence(self):
        with patch("collector.references.review") as run:
            scan.draft()
            run.assert_called_once_with(board=True)

    def test_safe_paths(self):
        item = [
            "n" + UID,
            "875266.NQ",
            DAY,
            "甲:股票定向发行认购结果公告",
            board.HOST + RAW["destFilePath"],
            "发行认购结果",
        ]
        self.assertTrue(board.trusted(item))
        self.assertFalse(scan.trusted(item))
        for i, field in [
            (0, "n../abc"),
            (1, "875266.SH"),
            (2, "2026-01-01"),
            (3, "说明书"),
            (4, "https://example.org/abc.pdf"),
            (4, item[4] + "?url=foo"),
        ]:
            other = item[:]
            other[i] = field
            self.assertFalse(board.trusted(other))

    def test_pagination_must_be_complete(self):
        response = {"totalPages": 1, "totalElements": 1, "content": [RAW]}
        with patch.object(board, "query", return_value=response):
            self.assertEqual(board.search("发行认购结果")[0][0], "n" + UID)
            response["totalElements"] = 2
            with self.assertRaisesRegex(ValueError, "缺页"):
                board.search("发行认购结果")
            response["totalPages"] = 2
            with self.assertRaisesRegex(ValueError, "重复"):
                board.search("发行认购结果")

    def test_preserve_series_number(self):
        import pymupdf

        with pymupdf.open() as pdf:
            page = pdf.new_page()
            for y, text in [
                (40, "陕西共赢新合股权投资合"),
                (58, "伙企业（有限合伙）"),
                (76, "西安测试第3期基金"),
                (94, "陕西省挂牌企业拟认购股份，最高金额不代表实缴。"),
            ]:
                page.insert_text((80, y), text, fontname="china-s")
            names = references.make_index(
                {
                    "SBNU25": "陕西共赢新合股权投资合伙企业（有限合伙）",
                    "DEMO03": "西安测试第3期基金",
                    "DEMO02": "西安测试第2期基金",
                }
            )
            result = references.pdf_check(pdf.tobytes(), names, board=True)
        self.assertEqual(result["regional"], [1])
        self.assertEqual(set(result["funds"]), {"SBNU25", "DEMO03"})
        self.assertEqual(result["pages"], 1)
        self.assertNotIn("body", result)
