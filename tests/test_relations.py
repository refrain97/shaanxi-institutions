"""Explicit evidence is required for links between different kinds of records."""

import unittest

from collector.build import source_history
from collector.funds import safe_application
from collector.portfolio import (
    ANCHORS,
    JK_COMPANY,
    JK_ID,
    JK_NUMBER,
    check_anchor,
    jk_document,
    join,
)
from collector.topics import classify
from collector.tracks import connect


class Relationships(unittest.TestCase):
    def test_disclosure_period(self):
        def record(title, symbol="600000.SH"):
            r = dict(
                id="example",
                org=symbol,
                date="2026-06-01",
                title=title,
                kind=classify(title),
                level="公告标题",
            )
            return connect(r, dict(name="某公司", kind="listed"))

        proposal = record("关于2025年度利润分配方案及2026年中期分红授权的公告")
        final = record("2025年年度权益分派实施公告")
        self.assertEqual(proposal["story"], final["story"])
        self.assertEqual(final["stage"], "分派实施公告")
        for other in [
            record("2026年半年度利润分配预案的公告"),
            record("2025年年度报告"),
            record("2025年年度权益分派实施公告", "000001.SZ"),
            record("2025年前三季度权益分派实施公告"),
        ]:
            self.assertNotEqual(proposal["story"], other["story"])
        self.assertNotIn("story", record("关于控股子公司2025年度业绩快报的公告"))
        self.assertNotIn("story", record("关于权益分派实施公告"))
        self.assertEqual(record("2025年年度报告")["story"], record("2025年度业绩快报公告")["story"])
        self.assertNotEqual(record("2025年度业绩预告")["story"], record("2026年第一季度报告")["story"])

    def test_distinguish_announcements(self):
        for name, expected in [
            ("2026年第三季度报告", "定期报告"),
            ("关于2025年度业绩快报的公告", "业绩快报"),
            ("2026年度第七期短期融资券发行结果公告", "债务融资"),
            ("2025年第一期中期票据付息公告", "债券兑付与付息"),
            ("2026年半年度利润分配方案的公告", "分红方案"),
            ("2025年度权益分派实施公告", "权益分派"),
            ("关于变更董事会秘书的公告", "上市公司人事"),
            ("关于可转债赎回的公告", "可转债进展"),
        ]:
            self.assertEqual(classify(name), expected, name)
        for name in [
            "某公司关于本年度业绩预告的关注公告",
            "2026年度股权激励计划实施考核办法",
            "关于发行股份及支付现金购买资产的审核意见",
            "临时受托管理事务报告（关于董事长辞职）",
            "2025年度业绩快报说明会",
            "关于年度报告审核问询函的回复",
            "2026年半年度报告摘要",
        ]:
            self.assertEqual(classify(name), "", name)

    def test_investment_relation(self):
        name = ANCHORS["SBBK77"][0]

        def from_text(text):
            raw = (
                '<title>甲项目</title><div class="ll"><span>发布时间：2026/01/16</span></div>'
                + '<div class="ar_article"><p>'
                + text
                + "</p></div>"
            ).encode()
            return jk_document(
                raw, "https://www.xajkfh.com/c/2026/01161096.shtml", "2026-01-16", "甲项目", ANCHORS
            )

        text = JK_COMPANY + "旗下" + name + "完成对西安甲科技有限公司（以下简称“甲”）的投资。"
        r = from_text(text)
        self.assertEqual(r["target"], "西安甲科技有限公司")
        self.assertEqual(r["product"]["number"], "SBBK77")
        self.assertEqual(r["date"], "2026-01-16")
        self.assertEqual(r["product"]["filed"], "2025-09-16")
        check_anchor(r, {JK_NUMBER: dict(kind="pe", mid=JK_ID)})
        with self.assertRaises(ValueError):
            check_anchor(r, {JK_NUMBER: dict(kind="pe", mid="123")})
        for altered in [
            text.replace("完成", "计划完成"),
            text.replace("完成", "未完成"),
            text.replace(name, "成长基金"),
            text.replace("甲科技有限公司", "甲项目"),
            text.replace(JK_COMPANY, "投资管理方"),
        ]:
            self.assertIsNone(from_text(altered))
        item = {
            "id": "r233ede8cd6efa6d5",
            "kind": "被投企业融资",
            "title": "秦氢元完成融资",
            "links": [],
        }
        join(join(item))
        self.assertEqual(item["kind"], "被投企业融资")
        self.assertEqual(len(item["links"]), 2)

    def test_state_regression(self):
        finished = dict(submitted="2026-11-11", what="变更", state="办理通过")
        review = dict(finished, state="正在办理")
        self.assertEqual(safe_application(review, finished), finished)
        for older in [review, {}, dict(finished, submitted="2026-11-01")]:
            with self.assertRaises(ValueError):
                safe_application(finished, older)
        self.assertEqual(
            safe_application(finished, dict(review, submitted="2026-12-22"))["state"], "正在办理"
        )

    def test_outage_does_not_reset_time(self):
        ok = dict(name="来源", done=2, total=2, time="2026-12-20")
        failed = dict(ok, done=0, time="2026-12-22")
        case = source_history([failed], [ok])
        self.assertEqual(case[0]["lastSuccess"], "2026-12-20")
        again = source_history([dict(ok, done=1, time="2026-12-23")], case)
        self.assertEqual(again[0]["lastSuccess"], "2026-12-20")
        self.assertEqual(
            source_history([dict(ok, time="2026-12-24")], again)[0]["lastSuccess"], "2026-12-24"
        )
