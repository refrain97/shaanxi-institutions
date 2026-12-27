import unittest
from collector.reading import match, fin_data, hk_data, quote
from collector.scan import trusted, validate


class Reading(unittest.TestCase):
    def test_no_swapped_or_glued_cells(self):
        lines = [
            "主要会计数据和财务指标",
            "单位：元 币种：人民币",
            "项目 本报告期 去年同期 同比增减",
            "营业收入 16,819,148,680.83 -7.08 43,864,357,778.38",
            "归属于上市公司股东的净",
            "-1,029,166,344.61 不适用 -4,713,270,772.66",
            "利润",
        ]
        result = fin_data([lines], "定期报告")
        self.assertIn("16,819,148,680.83 元", result[1])
        self.assertIn("-1,029,166,344.61 元", result[1])
        self.assertNotIn("43,864", result[1])
        self.assertIsNone(fin_data([["营业收入 1,234.59 66,021.09"]], "定期报告"))
        self.assertIsNone(fin_data([["单位:元", "本报告期", "营业收入 2,024.556,222.99"]], "定期报告"))

    def test_identity(self):
        doc = "证券代码：600021\\n公司拟使用不超过人民币1200万元的自有资金进行现金管理。".replace(
            "\\n", "\n"
        )
        args = ("600023.SH", "现金管理", "现金管理", "2026-12-25", "https://static.cninfo.com.cn/a.pdf")
        self.assertIsNone(match([doc], *args))
        hit = match([doc.replace("600021", "600023")], *args)
        self.assertIn("不超过", hit["body"])
        self.assertIn("第 1 页", hit["links"][0][-1])

    def test_safety(self):
        t = [
            "c123456",
            "600023.SH",
            "2026-02-01",
            "现金管理",
            "https://static.cninfo.com.cn/finalpage/2026-02-01/123456.PDF",
            "现金管理",
        ]
        self.assertTrue(trusted(t))
        for u in [
            "https://outside.example/finalpage/2026-02-01/123456.PDF",
            t[4].replace("123456", "654321"),
            "http://static.cninfo.com.cn/finalpage/2026-02-01/123456.PDF",
        ]:
            self.assertFalse(trusted(t[:4] + [u, t[5]]))
        with self.assertRaises(ValueError):
            validate(
                {
                    "reading": {
                        "title": "现金管理",
                        "links": [[t[4], t[3], "第 1 页"]],
                        "body": "联系地址及联系电话待核查。",
                    }
                },
                t,
            )
        self.assertIsNone(quote([["本公司保证以下减持内容的真实、准确、完整。"]], "减持"))

    def test_currency(self):
        items = ["財務摘要", "2026年 2025年", "人民幣百萬元人民幣百萬元", "收入 2,917.7 3,112.7 -6.3%"]
        self.assertEqual(hk_data([items]), (1, "财务报表首列，收入 2,917.7 人民幣百萬元。"))
        self.assertIsNone(hk_data([items[-1:]]))
