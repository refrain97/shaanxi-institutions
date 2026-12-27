"""Previously missed issuer wording and forecast vs actual labels."""

import unittest

from collector import reading, scan
from collector.base import ROOT, read
from collector.topics import classify


class ExpandedRegister(unittest.TestCase):
    def test_new_issuer_titles(self):
        for title, kind in [
            ("参与竞拍某公司60%股权进展的公告", "资产交易"),
            ("关于对外股权投资暨关联交易的公告", "对外投资"),
            ("关于增资某某科技有限公司的公告", "股权增资"),
            ("关于申请注册发行超短期融资券的公告", "债务融资"),
            ("关于签署《金融业务服务协议》的公告", "金融服务协议"),
            ("关于控股子公司在全国中小企业股份转让系统正式挂牌的公告", "挂牌进展"),
            ("关于公司向银行申请并购贷款的公告", "专项贷款"),
            ("关于参与竞拍国有股权的法律意见书", ""),
            ("关于对外股权投资的管理制度", ""),
            ("关于本期不存在对外投资的公告", ""),
            ("关于向股东会提交授信及提供担保的公告", ""),
            ("截至二零二五年十二月三十一日止年度之特別股息 (更新）", "分红方案"),
            ("2025年年度权益分派方案实施公告", "权益分派"),
            ("2025年度权益分派预案公告", "分红方案"),
            ("主要交易 出售目標公司", "资产交易"),
        ]:
            self.assertEqual(classify(title), kind, title)
            if kind:
                self.assertIn(kind, reading.RULES)

    def test_reopen_unknown_register_records_only_on_full_review(self):
        row = [
            "c12261234",
            "600000.SH",
            "2026-02-12",
            "关于参与竞拍60%股权的公告",
            "https://static.cninfo.com.cn/finalpage/2026-02-12/12261234.PDF",
        ]

        def batch(prior=(), checked=(), full=True):
            return scan.incremental(prior, [row], [row], checked, {}, "2026-12-26", full)

        self.assertEqual(batch(), [row + ["资产交易"]])
        self.assertFalse(batch(full=False))
        self.assertFalse(batch(checked={row[0]}))
        self.assertFalse(
            batch([dict(id="other", level="原文核读", links=[[row[-1], "公告"]], kind="资产交易")])
        )

    def test_different_business_days_and_fund_retention(self):
        rows = read(ROOT / "collector/notice_reviews.json")
        milestones = [x for x in rows.values() if x[7] == "供销大集 · 国投农产品"]
        self.assertEqual(len(milestones), 5)
        self.assertEqual(milestones[-1][1], "2026-05-13")
        self.assertIn("保证金", milestones[-1][4])
        self.assertIn("4.4394%", rows["c1225446663"][4])
        self.assertIn("169.0909 万股", rows["c1225446663"][4])
        placements = read(ROOT / "collector/placements.json")
        self.assertEqual(placements["updates"]["c1225446663"]["attach"], "SVT421")

    def test_net_income_forecast_excludes_prior_period_and_adjusted_amounts(self):
        title = "2026年第一季度业绩预亏公告"
        self.assertEqual(classify(title), "业绩预告")
        lines = reading.lines(
            "预计2025年第一季度归属于上市公司的净利润为-28,777万元左右。\n预计2026年第一季度归属于上市公司的净利润为-26,480万元左右。\n扣非后为-25,340万元。\n上年同期归属于上市公司的净利润为1,000万元。"
        )
        got = reading.forecast_text([lines], title)
        self.assertEqual(got, (1, "2026 年第一季度预计归母净利润约为 -26,480 万元。"))
        for text in [
            "预计2026年第一季度归属于上市公司股东的扣除非经常性损益净利润为100万元至300万元。",
            "预计2026年第一季度归属于上市公司股东的净利润较上年增加50万元至79万元。",
            "预计2026年第一季度归属于上市公司股东的净利润为12万元至3亿元。",
            "预计2025年第一季度归属于上市公司股东的净利润为1万元至2万元。",
            "预计2026年第一季度归属于上市公司股东的净利润为1万元至2万元。预计2026年第一季度归属于上市公司股东的净利润为2万元至3万元。",
        ]:
            self.assertIsNone(reading.forecast_text([reading.lines(text)], title))
        self.assertIsNone(reading.forecast_text([lines], title + "的更正公告"))
        self.assertIsNone(reading.forecast_text([lines], "关于控股子公司" + title))

    def test_loss_reordering_and_bank_units(self):
        item = "公司预计2026年上半年度实现归属于母公司所有者的净利润为-4.20亿元到-5.00亿元。"
        self.assertEqual(
            reading.forecast_text([[item]], "2026年半年度业绩预告"),
            (1, "2026 年半年度预计归母净利润为 -5.00 亿元 至 -4.20 亿元。"),
        )
        data = [
            "主要会计数据",
            "单位：千元",
            "营业收入 2,885,902 2,038,926 41.54%",
            "归属于母公司股东的净利润 755,866 711,993 6.16%",
        ]
        result = reading.fin_data([data], "定期报告")
        self.assertIn("2,885,902 千元", result[1])
        self.assertIn("755,866 千元", result[1])
        self.assertNotIn("711,993", result[1])
