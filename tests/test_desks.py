"""Regressions for the business views, including the pre-upgrade release input."""

import copy
import unittest
from unittest.mock import patch

from collector import desks
from collector.reading import match, order_terms
from collector.topics import classify


def event(key, kind, title, **extra):
    return {
        "id": key,
        "org": "688498.SH",
        "date": "2026-11-14",
        "title": title,
        "kind": kind,
        "tags": ["listed"],
        "level": "原文核读",
        **extra,
    }


class Focus(unittest.TestCase):
    def test_incentives_and_ordinary_buybacks_are_separate(self):
        for k, t, expected in [
            ("股权激励归属进展", "首次授予第二期", "employees"),
            ("股份回购", "回购注销部分限制性股票", "employees"),
            ("股份回购", "第二轮回购注销减少注册资本", "buyback"),
            ("回购", "回购用于员工持股计划", "buyback"),
            ("股权回购", "原股东回购子公司股权", "deals"),
            ("限售解禁", "首发前限售股上市流通", "shareholders"),
            ("限售解禁", "限制性股票解除限售", "employees"),
            ("股份转让", "大宗交易及询价转让", "shareholders"),
            ("产品中标", "产品中标公告", "orders"),
            ("经营合同履行进展", "设备验收", "orders"),
            ("金融投资", "开展外汇套期保值", "hedging"),
            ("基金认缴", "认购产业基金", "investing"),
            ("现金管理", "结构性存款到期赎回", "cash"),
        ]:
            with self.subTest(kind=k, title=t):
                self.assertEqual(desks.lane(event("a", k, t)), expected)

    def test_financing_requires_an_equity_action(self):
        for k, t in [
            ("再融资", "发行公司债"),
            ("再融资", "可转债下修转股价"),
            ("财务资助", "借款并提供担保"),
            ("项目投资", "投资百亿建设光电产业园"),
            ("股份增持", "获得增持专项贷款承诺"),
            ("分红方案", "回购股份视同分红"),
            ("上市公司人事", "董秘变动"),
            ("对外投资", "成立全资子公司经营工业园"),
        ]:
            with self.subTest(kind=k):
                self.assertFalse(desks.lane(event("a", k, t)))
        for k, t in [
            ("再融资", "延长定增授权"),
            ("向特定对象发行股票", "董事会通过发行案"),
            ("股权增资", "与战略投资方共同增资"),
            ("对外投资", "拟投资参与重庆欣晖 B+ 轮"),
            ("对外投资", "全资子公司拟以 2.85 亿元增资芜湖云港，取得 33% 股权"),
            ("对外投资补充确认", "补充审议参股交易"),
        ]:
            self.assertEqual(desks.lane(event("a", k, t)), "equity")

    def test_do_not_assign_an_ambiguous_fund_to_a_listed_company(self):
        companies = {"a": {"kind": "listed"}, "b": {"kind": "listed"}, "m": {"kind": "pe"}}
        row = event("a", "基金实缴", "管理人记录", org="m", related=["a", "b"])
        self.assertIsNone(desks.issuer(row, companies))
        row["related"] = ["b"]
        self.assertEqual(desks.issuer(row, companies), "b")
        row["kind"] = "投后动态"
        self.assertIsNone(desks.issuer(row, companies))

    def test_one_round_is_one_investment_not_each_investor(self):
        with patch.object(desks, "POINTS", []):
            rows = [
                event(
                    "round",
                    "基金下投",
                    "甲、乙共同出资",
                    participants=[{"name": "甲"}, {"name": "乙"}],
                    funding={"reported": "2025-12-15"},
                ),
                event(
                    "prior", "被投企业融资", "投资企业「测试」完成 A 轮", participants=[{"name": "原投资方"}]
                ),
                event("lead", "机构领投", "平台领投"),
                event("signal", "融资线索", "待核"),
                event("bond", "企业融资", "发行债券"),
                event("new", "产品备案", "正式备案"),
                event("local", "陕西关联备案", "本地关联"),
                event("change", "变更申请", "主体变更"),
            ]
            for row in rows:
                row.update(tags=["pe"], org="manager")
            idx = desks.indexes(rows, {"manager": {"kind": "pe"}})["board-funds.json"]
            by_id = {e["id"]: e for e in idx["rows"]}
            self.assertEqual(set(by_id), {"round", "prior", "lead", "new", "local"})
            self.assertTrue(by_id["round"]["matched"])
            self.assertEqual(by_id["round"]["funding"]["reported"], "2025-12-15")
            self.assertNotIn("matched", by_id["prior"])
            self.assertEqual(by_id["prior"]["target"], "测试")
            self.assertEqual([e["id"] for e in idx["changes"]["pe"]], ["change"])
            self.assertFalse(idx["changes"]["sec"])

    def test_repeatable_and_checked(self):
        rows = [
            event("x", "现金管理", "现金管理", biz="wrong"),
            event("z", "上市公司人事", "董事改选", biz="wrong"),
        ]
        with patch.object(desks, "POINTS", []):
            issuers = {"688498.SH": {"kind": "listed"}}
            result = desks.indexes(rows, issuers)
            self.assertEqual(result, desks.indexes(list(reversed(rows)), issuers, verify=True))
            self.assertNotIn("biz", rows[1])
            rows[0]["biz"] = "equity"
            with self.assertRaises(ValueError):
                desks.indexes(rows, issuers, verify=True)

    def test_reviewed_series_and_disclosure_months(self):
        points = desks.point_map(desks.POINTS)
        chip = {
            k: d
            for k, (issuer, lane, date, d) in points.items()
            if issuer == "688498.SH" and lane == "orders" and date.startswith("2026-12")
        }
        self.assertEqual(sum(v["amount"] for v in chip.values()), 4240)
        self.assertEqual(points["c1224933131"][2], "2026-01-15")
        self.assertEqual(points["c1224933131"][3]["amount"], 3602)
        self.assertEqual(points["c1225091978"][3]["amount"], 6441)
        self.assertNotIn("amount", points["s1b8ba0f76ae217e0"][3])
        self.assertNotEqual(points["c1225746100"][3]["story"], points["c1225421794"][3]["story"])
        first = points["od0cbbcdb7e9b5df9"][3]
        result = points["s452169188ad6db63"][3]
        self.assertEqual(first["story"], result["story"])
        self.assertIn("187,597", first["metric"])
        self.assertIn("174,038", result["metric"])
        self.assertIn("13,559", result["note"])
        self.assertNotEqual(result["story"], points["c1225671578"][3]["story"])
        self.assertNotEqual(result["story"], points["s36349914ab722483"][3]["story"])

    def test_reject_mislabeled_amount_date_or_issuer(self):
        record = copy.deepcopy(next(g for g in desks.POINTS if g.get("series")))
        points = desks.point_map([record])
        key = record["points"][0][0]
        with self.assertRaises(ValueError):
            desks.case_row(event(key, "重大合同", "公告"), "UNKNOWN", "orders", points)
        with self.assertRaises(ValueError):
            desks.point_map([record, record])
        record["points"][0][-1] += 9
        with self.assertRaises(ValueError):
            desks.point_map([record])


class OrderReading(unittest.TestCase):
    def test_titles(self):
        for title in [
            "中国西电产品中标公告",
            "关于签订日常经营重大订单的公告",
            "关于签订日常经营销售框架合同的公告",
            "关于盐湖提锂日常经营合同的终止公告",
            "关于收到项目中标通知书的公告",
            "高铁电气：自愿披露关于项目中标的公告",
        ]:
            self.assertEqual(classify(title), "重大合同", title)
        self.assertNotEqual(classify("2025年度独立董事述职报告-屈中标"), "重大合同")

    def test_order_page_and_issuer_guard(self):
        pages = ["证券代码：688498。收到客户采购订单。", "订单金额：约人民币 24.60 亿元（不含税）。"]
        t = "关于签订日常经营重大订单的公告"
        got = match(pages, "688498.SH", t, "重大合同", "2026-12-23", "u")
        self.assertIn("约 24.60 亿元（不含税）", got["body"])
        self.assertEqual(got["links"][0][2], "第 2 页")
        self.assertIsNone(match(pages, "688499.SH", t, "重大合同", "2026-12-23", "u"))
        point = desks.order_point(event("x", "重大合同", t, body=got["body"], level="正文摘录"))
        self.assertEqual(point["amount"], 2460)

    def test_distinct_orders_or_non_current_figures_never_summed(self):
        for body in [
            "订单金额：500万美元。",
            "订单金额约1亿元至2亿元。",
            "去年订单金额2亿元。",
            "原订单金额1亿元。",
            "订单金额1亿元。订单金额2亿元。",
            "预计订单金额：2亿元。",
        ]:
            self.assertIsNone(order_terms(["销售订单。" + body], "签订重大订单"), body)
        self.assertIsNone(order_terms(["订单金额1亿元。销售订单"], "订单终止"))
        for t in ["订单金额 3 亿元。", "销售合同金额 2 亿元（不含税）。"]:
            self.assertFalse(
                desks.order_point(event("a", "重大合同", "原合同履行进展", level="正文摘录", body=t))
            )

    def test_take_total_not_largest_component(self):
        text = "中标金额合计约为41.2893亿元。总中标金额为26.3199亿元。总中标金额为14.9694亿元。"
        step = order_terms([text], "产品中标公告")
        self.assertIn("41.2893", step[1])
        self.assertNotIn("26.3199", step[1])
        self.assertEqual(
            desks.order_point(event("a", "重大合同", "产品中标公告", level="正文摘录", body=step[1]))[
                "amount"
            ],
            4129,
        )

    def test_limits_and_tentative_amounts_not_orders(self):
        for text, label in [
            ("本协议总金额上限为1,479,562,505.88元（含税）。", "框架上限"),
            ("销售合同。合同金额合计为15,555,000元。合同总价暂定。", "暂定销售合同金额"),
        ]:
            body = order_terms([text], "签订重大合同")[1]
            self.assertIn(label, body)
            self.assertFalse(
                desks.order_point(event("m", "重大合同", "签订重大合同", level="正文摘录", body=body))
            )

    def test_different_tax_basis_separate_and_no_rounding_of_tiny_orders(self):
        def amount(text):
            return desks.order_point(event("a", "重大合同", "客户订单", body=text, level="正文摘录"))

        inc = amount("订单金额 1,550 万元（含税）。")
        exc = amount("订单金额 0.155 亿元（不含税）。")
        self.assertNotEqual(inc["story"], exc["story"])
        self.assertEqual(inc["amount"], 16)
        self.assertEqual(inc["amount"], exc["amount"])
        self.assertFalse(amount("订单金额 50 万元。"))
        self.assertFalse(amount("订单金额 1.1.5 万元。"))
