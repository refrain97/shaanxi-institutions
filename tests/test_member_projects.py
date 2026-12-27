"""Pagination, role attribution, and two-source evidence for project timelines."""

import unittest
from collections import Counter
from copy import deepcopy
from unittest.mock import patch

from collector import members
from collector.base import DATA, month_rows, previous
from collector.portfolio import EXTENSIONS
from collector.reading import RULES
from collector.topics import classify


def sample(i, day="2026-03-20"):
    return dict(
        CategoryName="会员资讯",
        Id=i,
        LinkUrl=f"/newsinfo/{i}.html",
        Name="【会员资讯】测试",
        QTime=day,
        Short="",
    )


def feed(rows, limit=8):
    return lambda n: dict(
        IsSuccess=True,
        PageIndex=n,
        PageSize=limit,
        TotalCount=len(rows),
        TotalPages=(len(rows) + limit - 1) // limit,
        Data=rows[n * limit : (n + 1) * limit],
    )


class MemberSources(unittest.TestCase):
    def test_large_pages_return_same_register_and_reject_midstream_changes(self):
        rows = [sample(11230 + i) for i in range(135)] + [
            sample(12000 + i, "2025-11-11") for i in range(140)
        ]
        small, n = members.index_rows(feed(rows))
        large, m = members.index_rows(feed(rows, 50))
        self.assertEqual((len(small), n, m), (135, 18, 4))
        self.assertEqual(large, small)
        with self.assertRaises(ValueError):
            members.index_rows(lambda n: feed(rows, 8 if n else 50)(n))
        with self.assertRaises(ValueError):
            members.index_rows(lambda n: dict(feed(rows, 50)(n), Data=rows[n * 50 : n * 50 + 49]))

    def test_retry_failed_page_once_and_do_not_repeat_good_page(self):
        rows = [sample(12400 + i) for i in range(53)]
        source = feed(rows, 50)
        with (
            patch.object(members, "ARCHIVE", {}),
            patch.object(members, "page", side_effect=[source(0), TimeoutError(), source(1)]) as getter,
            patch("collector.recovery.time.sleep"),
        ):
            items, _, note, record = members.collect()
        self.assertEqual(items, [])
        self.assertEqual(record, {"retried": 1, "recovered": 1})
        self.assertIn("53 条", note)
        self.assertEqual([c.args[0] for c in getter.call_args_list], [0, 1, 1])

    def test_retry_does_not_ignore_access_restriction(self):
        with patch.object(members, "page", side_effect=ValueError("来源限制访问 HTTP 429")) as getter:
            with self.assertRaisesRegex(ValueError, "限制访问"):
                members.collect()
        getter.assert_called_once_with(0)

    def test_cutoff_and_incomplete_or_repeated_pages(self):
        rows = [sample(12345 + i) for i in range(9)] + [sample(12355, "2025-12-20")]
        listing, n = members.index_rows(feed(rows))
        self.assertEqual((len(listing), n), (9, 2))
        for bad in (
            rows[1],
            dict(rows[-1], LinkUrl="https://example.org/"),
            dict(rows[-1], QTime="2026-02-29"),
        ):
            with self.assertRaises(ValueError):
                members.index_rows(feed(rows[:-1] + [bad]))
        with self.assertRaises(ValueError):
            members.index_rows(lambda i: dict(feed(rows)(i), PageIndex=0))
        with self.assertRaises(ValueError):
            members.index_rows(lambda i: dict(feed(rows)(i), Data=[]))
        with patch.object(members, "page", feed(rows)):
            with self.assertRaisesRegex(ValueError, "协会历史"):
                members.collect()

    def test_no_new_investment_from_follow_on_or_intention(self):
        def role(title, short="示例制造近日完成数千万元融资。"):
            return (members.match("12345", "2026-05-01", title, short) or {}).get("kind")

        for title in ("中科创星｜天使轮领投「示例制造」", "敦成投资投资「示例制造」"):
            self.assertEqual(role(title), "基金下投")
            self.assertIsNone(role(title, "示例制造拟完成融资"))
            self.assertIsNone(role(title, "另一家公司完成融资"))
        self.assertEqual(role("中科创星｜投资企业「示例制造」完成C轮融资"), "被投企业融资")
        self.assertIsNone(role("基金拟投资「示例制造」"))
        self.assertIsNone(role("榆煤基金｜赴「示例制造」调研"))
        self.assertIsNone(role("中科创星｜「示例制造」完成C轮融资"))

    def test_only_combine_exact_reprints_within_window(self):
        title = "中科创星｜天使轮领投「示例制造」"
        association = members.match("12345", "2026-05-01", title, "示例制造完成数千万元融资。")
        press = dict(
            association,
            source="中科创星",
            title=title.replace("｜", ""),
            links=[["https://example.org/", "经理人公告"]],
            id="p123",
        )
        merged = members.reconcile([deepcopy(association), deepcopy(press)])
        self.assertEqual([e["id"] for e in merged], ["p123"])
        self.assertEqual(len(merged[0]["links"]), 2)
        self.assertEqual(len(members.reconcile([association, *merged])[0]["links"]), 2)
        for release in (
            dict(press, date="2026-01-01"),
            dict(press, kind="被投企业融资"),
            dict(press, title=title.replace("天使轮", "A轮")),
        ):
            self.assertEqual(len(members.reconcile([release, association])), 2)

    def test_official_fund_news_uses_existing_records(self):
        def li(key, title):
            return f'<li><span>2026-08-13</span><a href="{members.AMC}?id={key}">{title}</a></li>'

        news = [
            li(2591, "陕西金资领投隆基绿能市场化债转股项目成功落地"),
            li(3332, "陕西金资拟领投其他项目"),
            li(3333, "金资基金完成对样本企业的投资"),
            li(3334, "金资基金已投企业挂牌上市"),
        ]
        with patch.object(
            members, "grab", return_value='<ul class="list-unstyled">' + "".join(news) + "</ul>"
        ):
            items, _, _ = members.manager_news()
            self.assertEqual([x["kind"] for x in items], ["融资线索", "投后动态"])

    def test_bond_issuance(self):
        category = classify("关于向不特定对象发行可转换公司债券申请获得交易所受理的公告")
        self.assertEqual(category, "可转债发行")
        self.assertIn(category, RULES)
        self.assertEqual(classify("关于向特定对象发行股票的公告"), "股权融资")
        self.assertEqual(classify("向不特定对象发行可转换公司债券信用评级报告"), "可转债评级")


@unittest.skipUnless((DATA / "index.json").exists(), "需载入正式数据")
class CrossReferences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if previous()["version"] < 7:
            raise unittest.SkipTest("旧版快照待升级")
        cls.events = {e["id"]: e for e in month_rows("events")}

    def test_registry_member_coverage(self):
        visible = Counter(l[0] for e in self.events.values() for l in e["links"])
        for key in EXTENSIONS["members"]:
            self.assertEqual(visible[f"{members.ROOT}/newsinfo/{key}.html"], 1, key)

    def test_placement_and_ipo_roles(self):
        item = self.events["c1225049402"]
        self.assertEqual([x["number"] for x in item["participants"]], ["SVH687", "SVS337"])
        self.assertEqual([x["pct"] for x in item["participants"]], ["2.50%", "0.44%"])
        self.assertNotIn("SQS010", str(item))
        self.assertNotEqual(item["kind"], "基金下投")
        self.assertGreaterEqual(item["steps"], 13)
        self.assertEqual(self.events["lk1225733924"]["stage"], "拟认缴")
        self.assertNotIn("product", self.events["lk1225733924"])

    def test_events_share_history_but_only_one_investment(self):
        for keys in (("tykj0528", "tykj0616"), ("f2607221620105463", "amc2591", "jz20260922")):
            rows = [self.events[k] for k in keys]
            self.assertEqual(len({r["story"] for r in rows}), 1)
            self.assertEqual(sum(r["kind"] == "基金下投" for r in rows), 1)
        self.assertEqual(self.events["amc2591"]["product"]["number"], "SBCS78")
        self.assertEqual(self.events["av11274438"]["dates"][0][0], "2026-07-31")
        self.assertEqual(self.events["f2610231907100145"]["dates"][0][0], "2026-09-04")
        self.assertEqual(self.events["f2610231907100145"]["date"], "2026-10-23")

    def test_warning_is_not_price_adjustment(self):
        rows = [self.events[k] for k in ("o32f548f694e0813d", "c1225598477", "sd9366fc21a04b5fd")]
        self.assertEqual(len({r["story"] for r in rows}), 1)
        self.assertIn("不下修", rows[1]["stage"])
        self.assertNotEqual(rows[1]["story"], self.events["c1225616703"]["story"])
        self.assertFalse(
            any(
                "向不特定对象发行可转换公司债券" in r["title"] and r["kind"] == "股权融资"
                for r in self.events.values()
            )
        )
