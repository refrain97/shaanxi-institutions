import unittest

from collector.reading import (
    checked_amount,
    fin_data,
    hk_data,
    lines,
    match,
    quote,
    statement_cells,
)
from collector.scan import trusted, validate


class Reading(unittest.TestCase):
    def test_acquisition_summary_does_not_start_with_a_circular_list_fragment(self):
        fragment = "及(iv)有關公司全部股權的估值報告以及隨附資料,預期將於2027年1月18日寄發予股東。"
        self.assertIsNone(quote([[fragment]], "并购重组"))
        purchase = "於2026年12月24日，本公司訂立買賣協議，以人民幣51,000,000元收購示例公司全部股權。"
        page, body = quote([[purchase], [fragment]], "并购重组")
        self.assertEqual(page, 1)
        self.assertIn("51,000,000", body)

    def test_annual_results_do_not_fall_through_to_quarterly_breakdown(self):
        quarters = [
            "2025年年度报告",
            "六、分季度主要财务指标",
            "单位:元",
            "第一季度 第二季度 第三季度 第四季度",
            "营业收入 390,041,245.37 448,470,645.87 595,384,413.08 738,499,014.14",
        ]
        self.assertIsNone(fin_data([quarters], "定期报告"))
        source = (
            "主要会计数据\n2025年 2024年 本年比上年增减\n调整前 调整后 调整后\n"
            "营业收入\n（元）\n2,172,395,31\n8.46\n1,420,927,38\n5.78\n1,420,927,38\n5.78\n52.89%\n"
            "归属于上市公\n司股东的净利\n润（元）\n405,081,143.\n83\n186,939,254.43\n186,939,254.43\n116.69%"
        )
        visual = ["主要会计数据", "2025年 2024年 本年比上年增减", "调整前 调整后 调整后", "营业收入 52.89%"]
        hit = fin_data([visual, quarters], "定期报告", cells=statement_cells([source]))
        self.assertEqual(hit[0], 1)
        self.assertIn("营业收入 2,172,395,318.46 元", hit[1])
        self.assertIn("归母净利润 405,081,143.83 元", hit[1])
        self.assertNotIn("390,041", hit[1])

    def test_growth_rate_on_amount_baseline(self):
        header = "主要会计数据\n单位：元 币种：人民币\n2025年 2024年 本期比上年同期增减(%) 2023年\n"
        visual = lines(header + "1,392,147,1 1,015,072,0 650,472,212\n营业收入 37.15\n34.16 33.82 .47")
        source = header + "营业收入\n1,392,147,1\n34.16\n1,015,072,0\n33.82\n37.15\n650,472,212\n.47"
        cells = statement_cells(
            [source, "归属于上市公司股东的净利润\n16,660,233.\n53\n14,054,113.\n37\n18.54"]
        )
        self.assertEqual(cells[1][:3], [2, "归母净利润", "元"])
        self.assertEqual(cells[1][-1][0], "16,660,233.53")
        self.assertIsNone(fin_data([visual], "定期报告"))
        self.assertIsNone(fin_data([visual], "定期报告", corrected=True, cells=cells))
        hit = fin_data([visual], "定期报告", cells=cells)
        self.assertIn("1,392,147,134.16 元", hit[1])
        self.assertNotIn("37.15 元", hit[1])
        self.assertIsNone(
            fin_data([visual], "定期报告", cells=statement_cells([source.replace("37.15", "34.15")]))
        )

    def test_never_skip_to_prior_year_or_percentage(self):
        for first in ("—", "不适用", "4,555,87", "3.2%", "1,234.129,385.20"):
            rows = [
                "主要会计数据",
                "本报告期 上年同期 同比增减",
                "单位：元",
                "营业收入 " + first + " 234,567.89 54.12",
            ]
            self.assertIsNone(fin_data([rows], "定期报告"), first)
        self.assertIsNone(checked_amount(["1,234.56", "0", "2.00"]))
        self.assertIsNone(checked_amount(["1,234.56", "—", "2.00"]))
        self.assertEqual(checked_amount(["-75,000.00", "-100,000.00", "25.00%"]), "-75,000.00")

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
        doc = "证券代码：600021\\n公司拟使用不超过人民币1200万元的自有资金进行现金管理。".replace("\\n", "\n")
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


class BodyRules(unittest.TestCase):
    def test_unlock_uses_current_total_and_listing_day(self):
        from collector.transactions import unlock_schedule

        title = "首次公开发行部分限售股上市流通公告"
        text = "特别提示：本次股票上市流通总数为12,345,678股。本次股票上市流通日期为2027年1月6日。"
        details = "一、原始发行情况。2026年1月6日首发上市，发行总数为9,000万股。"
        notice = match([text + details], "600000.SH", title, "限售解禁", "2026-12-29", "source")
        self.assertIn("12,345,678 股", notice["body"])
        self.assertEqual(notice["dates"], [["2027-01-06", "限售股上市流通"]])
        self.assertNotIn("减持", notice["body"])
        for sample in (details, text * 2, text.replace("1月6", "2月30"), text.replace("2027", "2025")):
            self.assertIsNone(unlock_schedule(sample, title, "2026-12-29"))

    def test_proposed_repurchase_has_open_and_closed_endpoints(self):
        from collector.reading import repurchase

        title = "关于以集中竞价交易方式回购股份的方案"
        first = "本次回购资金总额不低于人民币1,000万元（含）且不超过人民币2,000万元（不含）。"
        cap = "回购股份价格：不超过人民币7.11元/股（含）。"
        summary = repurchase([lines(first + cap)], title)
        self.assertEqual(summary, (1, "拟回购 1,000万元(含) 至 2,000万元(不含)，价格上限 7.11元/股(含)。"))
        self.assertIsNone(repurchase([lines(first + cap * 2)], title))
        self.assertIsNone(repurchase([lines(first + cap)], title + "调整公告"))

    def test_current_and_corrected_financial_column(self):
        rows = [
            "主要会计数据",
            "单位：元",
            "本期 修正前 修正后",
            "营业收入 16,819.33 17,500.01 18,695.89",
            "归属于上市公司股东的净利润 1,885.68 -1,123.60 3,200.00",
        ]
        hit = fin_data([rows], "业绩快报", corrected=True)
        self.assertIn("修正后", hit[1])
        self.assertIn("17,500.01 元", hit[1])
        self.assertIn("-1,123.60 元", hit[1])
        self.assertNotIn("16,819", hit[1])
        self.assertIsNone(fin_data([rows[:2] + rows[3:]], "业绩快报", corrected=True))
        self.assertIsNone(fin_data([["主要会计数据", "单位：美元", *rows[2:]]], "业绩快报", corrected=True))

    def test_distribution_excludes_last_cycle(self):
        from collector.reading import distribution

        text = (
            "上年每10股派发现金红利3.1元。公司拟向全体股东每10股派发现金红利1.80元（含税），每10股转增2股。"
        )
        title = "年度利润分配预案"
        n, body = distribution([["目录"], lines(text)], title)
        self.assertEqual(n, 2)
        self.assertIn("每10股派发现金红利1.80元（含税）", body)
        self.assertIn("转增2股", body)
        self.assertNotIn("3.1", body)
        self.assertIsNone(distribution([[text]], "关于调整分配方案的公告"))
        self.assertIsNone(distribution([["上年每股派0.7元。"]], title))

    def test_conservative_actual_repurchase(self):
        from collector.reading import repurchase

        title = "关于回购股份的进展公告"
        text = "累计已回购股数69,595股累计已回购股数占总股本比例0.0529%累计已回购金额9,998,372.19元"
        self.assertIn("9,998,372.19元", repurchase([[text]], title)[1])
        self.assertIsNone(repurchase([[text]], "关于股权激励限制性股票回购注销公告"))
        self.assertIsNone(repurchase([["截至2026年5月20日，公司计划累计回购358,000股。"]], title))
        current = "截至2026年5月31日，公司累计已回购股份1,990,000股。"
        self.assertIn("1,990,000 股", repurchase([[current]], title)[1])
        self.assertIsNone(repurchase([[current]], "关于股份回购实施完毕公告"))

    def test_pledge_does_not_copy_cumulative_or_wrong_units(self):
        from collector.reading import pledge

        line = "合计 3,570,000 9.90% 0.65%"
        title = "股东股份质押"
        self.assertIn("3,570,000 股", pledge([["本次质押 数量(股)", line]], title)[1])
        for header in ["本次质押 数量(万股)", "本次质押后累计质押股份", "本次解除质押股数"]:
            self.assertIsNone(pledge([[header, line]], title))
        self.assertIsNone(pledge([["本次质押", line]], "股份质押及解除"))

    def test_forecast_direction_and_units(self):
        from collector.reading import outlook

        header = ["项目 本报告期 上年同期", "归属于上市公司股东的净利润"]
        fields = outlook([[*header, *lines("亏损：1,200万元至1,000万元")]])
        self.assertEqual(fields[1], "预计归母净亏损 1,000 万元 至 1,200 万元。")
        for unit in [
            "1,000至1,200",
            "盈利1,000万元至1,200元",
            "盈利-1000万元至-800万元",
            "同比上升50%至55%",
        ]:
            self.assertIsNone(outlook([[*header, unit]]), unit)

    def test_no_conflation_of_nominations_and_appointments(self):
        from collector.reading import appointments

        action = "同意聘任李明先生为公司总经理"
        self.assertIn("总经理", appointments([[action + "。"]])[1])
        for text in [
            "不" + action + "。",
            "拟" + action + "。",
            "关于" + action + "的议案",
            "曾任董事。" + action + "。",
        ]:
            self.assertIsNone(appointments([[text]]))

    def test_agency_decision_stage(self):
        from collector.topics import classify

        for doc, stage in [
            ("立案告知书", "监管立案"),
            ("行政处罚事先告知书", "行政处罚告知"),
            ("行政处罚决定书", "行政处罚决定"),
            ("警示函", "监管措施"),
        ]:
            self.assertEqual(classify("关于收到《" + doc + "》的公告"), stage)
            for prefix in ("最近五年", "终止", "近三年", "不存在", "核查意见"):
                self.assertNotEqual(classify(prefix + "收到《" + doc + "》的公告"), stage)
