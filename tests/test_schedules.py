"""Check the actual printed order of the dates and guard against guesswork."""

import unittest

from collector.build import dedup, source_coverage
from collector.dividends import NEW_SHARES, dividend_info
from collector.topics import classify, report_period


def example(body, code="600001.SH", title="2026年半年度权益分派实施公告"):
    return dividend_info(
        ["证券代码：600001　" + title, body], code, "2026-09-01", title, "https://example.com/s.pdf"
    )


class Schedules(unittest.TestCase):
    def test_reporting_periods(self):
        variants = {
            "交易所样本2026年一季度报告": ("2026", "第一季度"),
            "2026年度一季度报告": ("2026", "第一季度"),
            "2026年三季度报告": ("2026", "第三季度"),
            "2026年第三季度报告": ("2026", "第三季度"),
            "600000_2025年_年度报告": ("2025", "年度"),
            "2026年半年度报告全文": ("2026", "半年度"),
            "2026年半年度报告_2026.08.26": ("2026", "半年度"),
            "二零二五年年報": ("2025", "年度"),
            "中期報告 2026": ("2026", "半年度"),
            "年報 2025": ("2025", "年度"),
        }
        for title, expected in variants.items():
            self.assertEqual(classify(title), "定期报告", title)
            self.assertEqual(report_period(title), expected)
        self.assertEqual(classify("截至二零二六年六月三十日止六個月之中期業績"), "业绩公告")
        self.assertIsNone(report_period("中国西电第三季度报告"))
        self.assertEqual(classify("可能延遲刊發年度業績公佈"), "")
        self.assertEqual(classify("关于延期披露2025年年度报告的公告"), "")
        self.assertEqual(classify("2026年三季度报告披露提示性公告"), "")
        self.assertEqual(classify("2025年年度报告_摘要"), "")

    def test_places_cash_after_shares(self):
        ordinary = "股权登记日最后交易日除权（息）日现金红利发放日Ａ股2026/9/8－2026/9/92026/9/10"
        r = example(ordinary)
        self.assertEqual(
            r["dates"],
            [
                ["2026-09-08", "股权登记日"],
                ["2026-09-09", "除权除息日"],
                ["2026-09-10", "现金红利发放日"],
            ],
        )
        stock = "股权登记日除权（息）日新增无限售条件流通股份上市日2026/9/82026/9/92026/9/10"
        self.assertEqual(example(stock)["dates"][-1], ["2026-09-10", NEW_SHARES])
        both = stock.replace("上市日", "上市日现金红利发放日") + "2026/9/11"
        self.assertEqual(example(both)["dates"][-1], ["2026-09-11", "现金红利发放日"])
        self.assertIsNone(example(ordinary, "600002.SH"))
        self.assertIsNone(example(ordinary, title="权益分派实施公告的更正公告"))
        self.assertIsNone(example(ordinary.replace("9/8", "9/30")))
        self.assertIsNone(example(ordinary.replace("9/8", "9/31")))
        self.assertIsNone(example(ordinary + "。" + stock))

    def test_no_payment_day_implied(self):
        a = "股权登记日为：2026年9月8日，除权除息日为：2026年9月9日。"
        b = "权益登记日为：2026年9月8日除权除息日为：2026年9月9日"
        for code, s in [("600001.SZ", a), ("600001.BJ", b)]:
            events = example(s, code)["dates"]
            self.assertEqual(events, [["2026-09-08", "股权登记日"], ["2026-09-09", "除权除息日"]])
        self.assertIsNone(example(a.split("，")[0], "600001.SZ"))

    def test_background_is_not_primary(self):
        stock = "600001.SH"
        source = "https://example.com/d.pdf"
        primary = "https://example.com/p.pdf"
        title = "2026年半年度权益分派实施公告"
        day = "2026-09-01"
        docs = {"c1": ["c1", stock, day, title, source]}
        earlier = dict(
            id="event",
            kind="股权激励",
            org=stock,
            title="激励价格调整",
            level="往期核读",
            date=day,
            links=[[primary, "调整"], [source, title]],
        )
        dividend = dict(
            id="c1",
            kind="权益分派",
            org=stock,
            title=title,
            level="公告标题",
            date=day,
            links=[[source, title]],
        )
        self.assertNotIn(source, source_coverage([earlier], docs, {}))
        self.assertEqual(len(dedup([earlier, dividend], {stock: dict(kind="listed")})), 2)
        self.assertIn(source, source_coverage([dividend], docs, {}))
