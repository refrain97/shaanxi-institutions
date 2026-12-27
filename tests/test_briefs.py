"""Compact reading copy must stay consistent with primary records and day-level statistics."""

import copy
import unittest
from unittest.mock import patch

from collector import briefs


def row(**fields):
    return dict(
        dict(
            id="c1",
            org="600000.SH",
            date="2026-02-06",
            kind="股权融资",
            level="原文核读",
            title="关于对外投资的公告",
            stage="待批准",
            body="原始金额与条件。",
            source="巨潮资讯",
            links=[["https://example.org/report.PDF", "原文"]],
        ),
        **fields,
    )


class ReadingCopy(unittest.TestCase):
    def test_only_later_unambiguous_entries_on_the_same_timeline(self):
        story = "甲公司（600000.SH） · 2025 年度分红"
        plan = row(kind="分红方案", story=story)
        paid = row(id="c2", kind="权益分派", date="2026-05-05", story=story)
        other = dict(paid, id="c3", org="601111.SH")
        earlier = dict(paid, id="c4", date="2026-04-12", story="乙公司 · 2025 年度分红")
        later = dict(paid, id="c5", date="2026-05-17", kind="分红方案", stage="更新派息金额")
        rows = [plan, other, paid, earlier, later]
        briefs.prepare(rows, [])
        self.assertEqual(plan["storyNext"], ["c2", "2026-05-05", "分派实施公告"])
        self.assertEqual(paid["storyNext"], ["c5", "2026-05-17", "更新派息金额"])
        self.assertNotIn("storyNext", other)
        self.assertNotIn("storyNext", later)
        plan["storyNext"][0] = "c3"
        with self.assertRaisesRegex(ValueError, "后续"):
            briefs.validate_saved(rows)
        rows.append(dict(paid, id="c6"))
        briefs.prepare(rows, [])
        self.assertNotIn("storyNext", plan)
        briefs.prepare(rows, [], verify=True)

    def test_placement_follow_up_does_not_turn_a_quote_into_a_fill(self):
        product = row(story="甲基金 · 乙公司", kind="产品备案", number="SA1234")
        quote = row(id="s2", story=product["story"], kind="定增报价", stage="未获配", date="2026-03-10")
        self.assertEqual(briefs.story_links([quote, product]), {"c1": ["s2", "2026-03-10", "未获配"]})
        quote["level"] = "官方目录"
        self.assertFalse(briefs.story_links([quote, product]))
        quote.update(level="原文核读", kind="现金管理")
        self.assertFalse(briefs.story_links([quote, product]))

    def test_edits_expire_with_any_source_change(self):
        raw = row()
        edits = {"c1": [briefs.signature(raw), "短标题", "拟投 100 万元。尚待批准。", 3]}
        for key, new in (
            ("org", "600001.SH"),
            ("date", "2026-03-06"),
            ("title", "更正"),
            ("body", "实际出资情况。"),
            ("stage", "终止"),
            ("links", [["https://example.org/correction.pdf", "更正"]]),
        ):
            with patch.object(briefs, "EDITS", edits), self.subTest(key=key):
                event = copy.deepcopy(raw)
                briefs.prepare([event], [])
                self.assertEqual(event["briefPage"], 3)
                self.assertEqual(event["brief"], edits["c1"][2])
                self.assertEqual({k: event[k] for k in raw}, raw)
                briefs.prepare([event], [], verify=True)
                event[key] = new
                with self.assertRaises(ValueError):
                    briefs.prepare([event], [], verify=True)
                briefs.prepare([event], [])
                self.assertTrue(all(x not in event for x in ("brief", "briefPage", "headline")))

    def test_avoid_generic_or_stale_qualifiers(self):
        parts = [
            "某公司拟收购目标公司 51% 股权。",
            "本次履行日常信息披露义务。" * 7,
            "尚未签署正式协议。",
            "最终价格与交割日期未披露。",
        ]
        copy = briefs.short_text(row(body="".join(parts)))
        for i in (0, 2, 3):
            self.assertIn(parts[i], copy)
        self.assertLess(len(copy), len("".join(parts)))
        cautious = row(body="", stage="", level="公告标题", title="关于终止公募REITs项目的公告")
        self.assertIn("仅核对", briefs.short_text(cautious))
        self.assertNotIn("上市进展", briefs.short_text(cautious))

    def test_exact_cny_table_rounding_sign_and_units(self):
        e = row(
            kind="定期报告",
            level="正文摘录",
            body="主要财务数据（本报告期），营业收入 168,369,399.40 元，归母净利润 -123,456.78 元。",
        )
        self.assertEqual(briefs.short_text(e), "本报告期营业收入约 1.68 亿元。归母净亏损约 12.35 万元。")
        e.update(body="业绩快报（首列），营业总收入 101,000 万元，归母净利润 2,000 万元。", kind="业绩快报")
        self.assertIn("按原表首列", briefs.short_text(e))
        self.assertIn("10.10 亿元", briefs.short_text(e))
        self.assertIn("2,000.00 万元", briefs.short_text(e))
        e["body"] = "主要财务数据（本报告期），营业收入 123,456,789 港元。"
        self.assertEqual(briefs.short_text(e), e["body"])
        self.assertEqual(briefs.compact_money("-0.50", "元"), "-0.50 元")

    def test_shorten_only_duplicated_attribution(self):
        issuer = {"name": "新源", "full": "新源（集团）股份有限公司"}
        head = "新源(集团)股份有限公司2026年02月6日披露，"
        fact = "本次拟投资 1 亿元。" + "事项背景已在会议材料说明。" * 8 + "方案需经股东会审议。款项未到账。"
        e = row(body=head + fact, level="往期核读")
        s = briefs.short_text(e, issuer)
        self.assertEqual(s, "本次拟投资 1 亿元。方案需经股东会审议。款项未到账。")
        self.assertEqual(e["body"], head + fact)
        for text in [
            head.replace("6日", "5日"),
            head.replace("新源", "新城"),
            head.replace("披露，", "召开股东会，"),
        ]:
            self.assertTrue(briefs.short_text(dict(e, body=text + fact), issuer).startswith(text))

    def test_saved_snapshot_requires_link_and_evidence(self):
        e = row(kind="金融招采", story="甲公司债", bidNext=["b", "2026-02-18", "中标公示"])
        after = dict(e, id="b", date="2026-02-18", stage="中标公示", brief="结果已公示。")
        del after["bidNext"]
        briefs.validate_saved([e, after])
        for bad in [
            dict(after, story="乙公司债"),
            dict(after, stage="候选人公示"),
            dict(after, date=e["date"]),
            dict(after, brief=""),
            dict(after, briefPage=False),
            dict(after, briefPage=-1),
        ]:
            with self.assertRaises(ValueError):
                briefs.validate_saved([e, bad])

    def test_dividend_dates_and_quotes(self):
        e = row(
            kind="权益分派",
            level="正文摘录",
            body="公告安排为2026-02-09 股权登记日、2026-02-10 除权除息日。",
            dates=[["2026-02-09", "股权登记日"], ["2026-02-10", "除权除息日"]],
        )
        self.assertEqual(briefs.short_text(e), "股权登记日为 2026-02-09。除权除息日为 2026-02-10。")
        e["dates"][0][0] = "2026-09-01"
        self.assertEqual(briefs.short_text(e), e["body"])
        raw = "“公司拟使用最高额不超过20,000万元人民币的闲置自有资金购买理财产品,可循环使用。”"
        e.update(kind="现金管理", body=raw)
        briefs.prepare([e], [])
        self.assertEqual(e["body"], raw)
        self.assertIn("不超过20,000万元", e["brief"])
        self.assertIn("，可循环", e["brief"])

    def test_filings_never_use_a_later_date_or_other_managers(self):
        def product(i, date="2026-01-09", custodian="甲证券", org="A", **extras):
            return dict(id=str(i), org=org, date=date, custodian=custodian, **extras)

        filings = [
            product(1),
            product(2),
            product(3, "2026-01-11"),
            product(4, "2025-12-31"),
            product(5, org="B"),
            product(6, custodian="乙银行"),
            product(7, pending=True),
            product(8, custodian=""),
        ]
        stats = briefs.product_counts(filings[::-1])
        self.assertEqual(stats["1"], (5, 2, False))
        self.assertEqual(stats["2"], stats["1"])
        self.assertEqual(stats["3"], (6, 3, False))
        self.assertEqual(stats["5"], (1, 1, False))
        e = row(
            number="ABC123",
            kind="产品备案",
            body="成立于 2025-12-25，2026-01-09 备案。公示托管人：甲证券。",
            **filings[0],
        )
        s = briefs.filing(e, stats["1"])
        self.assertIn("年内备案 5 只，其中 2 只", s)
        self.assertIn("甲证券", s)
        self.assertIn("2025-12", s)
        self.assertNotIn("甲证券", briefs.filing(e, stats["7"]))
        e.update(body="", custodian="")
        self.assertIn("未列明托管人", briefs.filing(e, stats["8"]))
        self.assertNotIn("其中", briefs.filing(e, stats["8"]))

    def test_applications_and_observation_days(self):
        e = row(kind="变更申请", title="人员变更 · 退回补正", dateType="提交日", body="2026-02-17 查见状态")
        copy = briefs.compose(e, {})
        self.assertIn("2 月 6 日提交", copy["brief"])
        self.assertIn("2 月 17 日查询", copy["brief"])
        self.assertIn("实际变更尚未确认", copy["brief"])
        e.update(kind="申请公示", dateType="观察日", body="2026-01-11 提交", title="变更申请 · 办理通过")
        copy = briefs.compose(e, {})
        self.assertIn("1 月 11 日提交", copy["brief"])
        self.assertIn("2 月 6 日查询", copy["brief"])
        self.assertIn("生效日期仍需核实", copy["brief"])

    def test_portfolio_allocation_is_not_a_holding(self):
        old = row(recordDate="2026-01-30", shares=1000, unrestricted=True)
        self.assertIn("无限售条件股份 1,000 股", briefs.portfolio(old))
        self.assertIn("仅代表该时点", briefs.portfolio(old))
        new = row(shares=1000, allocation="11220.00", ipo=dict(priceFen=1122, restricted=0, tradable=1000))
        note = briefs.portfolio(new)
        self.assertIn("每股 11.22 元", note)
        self.assertIn("获配金额 11,220.00 元", note)
        self.assertIn("限售 0 股，无限售 1,000 股", note)
        self.assertNotIn("持股", note)

    def test_no_implied_award_without_source(self):
        e = row(
            kind="金融招采",
            service="债券承销",
            level="历史目录",
            title="某集团公司债券主承销商招标公告",
            body="",
            stage="招标公告",
            story="公司债",
        )
        e2 = dict(
            e, id="c2", title="某集团公司债券主承销商中标候选人公示", date="2026-02-09", stage="候选人公示"
        )
        e3 = dict(e, id="c3", title="某集团公司债券主承销商中标公示", date="2026-02-15", stage="中标公示")
        data = [e, e2, e3]
        briefs.prepare(data, [])
        self.assertIn("未列投标截止时间", e["brief"])
        self.assertIn("候选人", e2["brief"])
        self.assertIn("未列明中标机构和费率", e3["brief"])
        self.assertEqual(e["bidNext"], ["c3", "2026-02-15", "中标公示"])
        self.assertNotIn("bidNext", e3)
        with self.assertRaises(ValueError):
            briefs.prepare([e, e2], [], verify=True)
        briefs.prepare([e, e2], [])
        self.assertEqual(e["bidNext"][0], "c2")
