import unittest

from collector.reading import match
from collector.transactions import compact, eligible, read_transactions

CASH_NOTICE = "关于使用部分闲置募集资金进行现金管理到期赎回的进展公告"
DISPOSAL = "股东减持股份计划结果公告"
PAID_TEXT = "本次收回本金5,000万元，取得收益64,166.67元。"
HEADER = (
    "受托方产品名称关联关系产品类型购买金额（万元）起息日到期日/赎回日预期年化收益率资金来源收益（万元）"
)
ROW = "建设银行中信证券资管聚利稳享 271 号计划无固定收益类10,000.002025.3.272026.3.252.90%自有资金314.40"
PURCHASE = "本次使用闲置募集资金进行现金管理的情况受托方产品名称产品类型金额（万元）起息日到期日预期年化收益率资金来源"
BANK = "招商银行股份有限公司西安分行结构性存款保本浮动收益型5,000.002026.2.252026.4.151.30%闲置募集资金"
SOLD = "股东名称西安中科减持计划首次披露日期2026年3月5日减持数量353,615股减持期间2026年3月17日至2026年6月16日减持方式及对应减持数量集中竞价353,615股减持总金额130,789,720.97元"


def cash(*pages):
    return read_transactions(pages, "现金管理", CASH_NOTICE)


def extract(pages, source_order=None):
    return match(
        pages,
        "600100.SH",
        CASH_NOTICE,
        "现金管理",
        "2026-03-30",
        "https://example.org/announcement.pdf",
        source_order=source_order,
    )


class ActualAmounts(unittest.TestCase):
    def test_latest_quarter_uses_current_balance_and_fund_source(self):
        title = "关于2026年第三季度使用闲置自有资金进行委托理财的公告"
        limit = "同意公司使用不超过30,000万元自有资金进行委托理财。"
        body = "截至2026年9月30日，公司及子公司使用闲置自有资金进行委托理财未到期金额共计20,500万元。"

        def read(*pages):
            return match(
                [limit, *pages], "600100.SH", title, "现金管理", "2026-10-09", "https://example.org/q.pdf"
            )

        for bad in [
            body.replace("9月30日", "6月30日"),
            body.replace("自有", "募集"),
            body.replace("万元", ""),
            body.replace("共计", "预计"),
            body.replace("公司及子公司", "公司不存在"),
        ]:
            self.assertIsNone(read(bad))
        result = read("", body)
        self.assertEqual(result["links"][0][2], "第 3 页")
        self.assertIn("未到期余额为 20,500 万元", result["body"])
        self.assertNotIn("30,000", result["body"])
        self.assertIsNone(read(body, body.replace("20,500", "15,000")))
        empty = body.replace("使用", "不存在使用").replace("金额共计20,500万元", "情况")
        self.assertIn("没有使用自有资金购买且尚未到期", read(empty)["body"])

    def test_same_day_pledge_reads_both_legs(self):
        title = "关于控股股东部分股份解除质押及再质押的公告"
        first = "2026年6月3日，甲集团解除质押公司股份20,000,000股，本次股份解除质押后累计质押公司股份177,000,000股，占公司总股本的20.48%。"
        last = "同日，甲集团再次质押公司股份21,000,000股，累计质押股份198,000,000股（含本次）。"

        def read(page):
            return match([page], "600100.SH", title, "股份质押", "2026-06-04", "https://example.org/p.pdf")

        body = read(first + last)["body"]
        for expected in ("同日再质押 21,000,000 股", "累计质押 198,000,000 股", "甲集团解押 20,000,000 股"):
            self.assertIn(expected, body)
        for bad in [
            "",
            last.replace("甲集团", "乙集团"),
            last.replace("198", "199"),
            last.replace("股（", "万股（"),
            last + first + last,
        ]:
            self.assertIsNone(read(first + bad))
        self.assertIsNone(read(first.replace("6月3日", "6月31日") + last))

    def test_text_retains_different_units_dates_and_page(self):
        limit = "公司拟使用不超过人民币12亿元的闲置募集资金进行现金管理。"
        self.assertIsNone(cash(limit))
        self.assertIsNone(extract([limit]))
        self.assertFalse(eligible("现金管理", CASH_NOTICE, limit))
        entry = extract(["证券代码：600100\n" + limit, "表格乱序"], [limit, PAID_TEXT])
        self.assertEqual(entry["body"], "本页列示，收回本金 5,000 万元，收益 64,166.67 元。")
        self.assertEqual(entry["links"][0][2], "第 2 页")
        self.assertIsNone(extract(["证券代码：600101\n" + limit], [PAID_TEXT]))
        self.assertIn("收益 0 元", cash("公司本次赎回了本金合计人民币0.4亿元，收到理财收益0元。")[1])
        self.assertIsNone(cash("公司本次收回本金5,000万元，取得收益64,166.67。"))

    def test_prevent_converting_conditions_to_payments(self):
        for prefix in (
            "预计",
            "尚未",
            "将于到期日",
            "未能",
            "拟",
            "没有",
            "若能",
            "约定于明日",
            "可能",
            "计划",
            "可",
            "可以提前",
            "将按期",
            "承诺",
            "无法",
        ):
            text = "公司" + prefix + PAID_TEXT[2:]
            with self.subTest(text=text):
                self.assertFalse(eligible("现金管理", CASH_NOTICE, text))
                self.assertIsNone(cash(text))
                self.assertIsNone(extract([text]))
        self.assertIsNone(cash("一、此前十二个月现金管理情况", PAID_TEXT))
        self.assertIsNone(extract(["一、此前十二个月现金管理情况", PAID_TEXT]))
        self.assertIsNone(extract(["二、过去12\n个月内购买的产品", PAID_TEXT]))
        self.assertIsNone(cash("过去 12 个月内购买的理财产品。" + PAID_TEXT))
        self.assertIsNone(cash("近12个月内购买的产品。" + PAID_TEXT))
        self.assertEqual(cash(PAID_TEXT + "二、最近12个月情况" + PAID_TEXT)[1].count("本金"), 1)

    def test_verified_table_boundaries(self):
        rows = ROW + ROW.replace("314.40", "310.26")
        page, body = cash("一、本次赎回的情况", HEADER + rows + "二、存续金额")
        self.assertEqual(page, 2)
        self.assertEqual(body.count("10,000.00 万元"), 2)
        self.assertIn("收益 314.40 万元", body)
        self.assertIn("收益 310.26 万元", body)
        self.assertNotIn("2.90%", body)
        for ambiguous in (
            HEADER + ROW,
            "赎回的情况" + HEADER.replace("万元", "元") + ROW,
            "赎回的情况" + HEADER.replace("/赎回日", "") + ROW,
            "赎回的情况" + HEADER + ROW + ROW[:-6],
            "赎回的情况" + HEADER + ROW + "没有解析到的第二行",
            "过去12个月赎回的情况" + HEADER + ROW,
            "赎回的情况" + HEADER + ROW.replace("自有资金", ""),
        ):
            with self.subTest(page=ambiguous):
                self.assertIsNone(cash(ambiguous))

    def test_identical_contracts_and_mixed_funding_preserve_counts(self):
        body = cash(PURCHASE + BANK + BANK + "二、其他")[1]
        self.assertIn("2 笔招商银行", body)
        self.assertIn("每笔认购 5,000.00 万元", body)
        body = cash(PURCHASE + BANK + BANK.replace("募集资金", "自有资金"))[1]
        self.assertEqual(body.count("认购"), 2)
        self.assertNotIn("赎回", body)
        self.assertIsNone(cash(PURCHASE + "是否赎回" + BANK))
        self.assertIsNone(cash(PURCHASE + BANK * 6))

    def test_sales_result_preserves_actual_shares_and_does_not_cross_rows(self):
        page, body = read_transactions(["公司披露减持计划", SOLD], "减持", DISPOSAL)
        self.assertEqual(page, 2)
        self.assertIn("西安中科减持 353,615 股，金额 130,789,720.97 元", body)
        for bad in (
            SOLD.replace("353,615", "353,6"),
            SOLD.replace("减持总金额", "股东名称其他股东减持总金额"),
            SOLD.replace("元", "万元"),
        ):
            self.assertIsNone(read_transactions([bad], "减持", DISPOSAL))
        self.assertIsNone(read_transactions([SOLD], "减持", "股东减持计划预披露公告"))
        for line in (
            "截至减持计划披露日，股东持有公司4,795,000股。",
            "减持计划实施前，持有公司 10 万股。",
            "本次计划减持不超过123,456股。",
            "减持前持股2,101,000股。",
        ):
            self.assertFalse(eligible("减持", DISPOSAL, compact(line)))
        for line in (
            "股东在本次减持计划期间未减持公司股份。",
            "股东集中竞价减持 592,980 股。",
            "一致行动人减持0股。",
        ):
            self.assertTrue(eligible("减持", DISPOSAL, line))
