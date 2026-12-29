"""Broker names are only evidence for the stated role, transaction and period."""

import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from collector import partners as p
from collector import desks, scan
from collector.topics import classify
from collector.base import read, ROOT, DATA, month_rows, write

FIRM = "华泰联合证券有限责任公司"
OTHER = "国泰海通证券股份有限公司"
ACCOUNT = "关于开立回购贷款专用证券账户的公告"
OPT = "关于股票期权激励计划预留授予第二个行权期自主行权的公告"
PLAN = "关于员工持股计划证券账户开立的公告"


def source(i, title=ACCOUNT):
    return [
        f"c{10000 + i}",
        "000610.SZ",
        "2026-12-05",
        title,
        f"https://static.cninfo.com.cn/finalpage/2026-12-05/{i + 10000}.PDF",
    ]


class Provider(unittest.TestCase):
    def test_new_account_within_share_repurchase(self):
        self.assertEqual(classify(ACCOUNT), "股份回购")
        self.assertEqual(desks.lane({"kind": "股份回购", "title": "新增回购贷款专用证券账户"}), "buyback")
        self.assertEqual(desks.lane({"kind": "破产重整", "title": "公司申请重整借款"}), "")
        self.assertTrue(p.wanted(source(1)))
        self.assertTrue(scan.trusted(source(1) + [p.CODE]))
        self.assertFalse(scan.trusted(source(1)[:4] + ["https://example.org/10001.PDF", p.CODE]))

    def test_bank_depository_and_application_are_not_account_providers(self):
        for s in [
            "贷款银行为某银行。通过中国证券登记结算有限责任公司开立回购专用证券账户。",
            "公司拟在" + FIRM + "开立回购专用证券账户。",
            "公司尚未在" + FIRM + "开立回购专用证券账户。",
            "公司已在" + FIRM + "开立普通证券账户。贷款银行为甲银行。",
            "保荐机构：" + OTHER + "。公司已开立回购专用证券账户。",
            "回购专户开户券商为" + FIRM + "变更为另一家机构。",
            "回购专户开户券商为甲证券股份有限公司。",
        ]:
            with self.subTest(s=s):
                self.assertEqual(p.body_roles(ACCOUNT, [s]), [])
        text = "公司已在" + FIRM + "西安营业部开立了回购贷款专用证券账户，账号为000000000。"
        roles = p.body_roles(ACCOUNT, ["前言", text])
        self.assertEqual(roles, [["buyback", FIRM, 2]])
        self.assertNotIn("000000000", json.dumps(roles))
        self.assertFalse(p.body_roles("关于股东股票质押式回购交易的公告", [text]))

    def test_trustee_is_specific_to_the_named_issue(self):
        title = "关于“甲22转债”付息的公告"
        statement = "保荐人：" + FIRM + "。可转债受托管理人：" + OTHER
        self.assertTrue(p.wanted(["c12345", "600000.SH", "2026-12-29", title]))
        self.assertEqual(p.body_roles(title, ["首页", statement]), [["trustee", OTHER, 2]])
        self.assertFalse(p.body_roles(title, [statement.replace("可转债", "原可转债")]))
        self.assertFalse(p.body_roles(title, [statement, "可转债受托管理人：" + FIRM]))
        self.assertFalse(p.body_roles("关于选聘承销机构的公告", [statement]))

    def test_options_and_employee_plan_need_explicit_distinct_roles(self):
        msg = "公司已聘请" + OTHER + "（以下简称“国泰海通”）作为本次自主行权主办券商。"
        self.assertEqual(p.body_roles(OPT, ["封面", msg, msg]), [["exercise", OTHER, 2]])
        self.assertFalse(p.body_roles(PLAN, [msg]))
        self.assertFalse(p.body_roles(OPT, ["拟聘请" + OTHER + "作为本次自主行权主办券商。"]))
        self.assertFalse(p.body_roles(OPT, ["与" + FIRM + "合作。股票期权采用自主行权模式。"]))
        self.assertFalse(p.body_roles(PLAN, ["员工持股计划已在" + OTHER + "开立资金账户。"]))
        self.assertEqual(
            p.body_roles(PLAN, ["员工持股计划已在" + OTHER + "开立证券账户。"]), [["employee", OTHER, 1]]
        )
        self.assertFalse(p.body_roles(OPT, ["前言"] * 16 + [msg]))

    def test_pledge_is_a_shareholder_transaction(self):
        title = "关于股东办理股票质押式回购交易的进展公告"
        self.assertEqual(
            p.body_roles(title, ["股东与" + OTHER + "进行的股票质押式回购交易。"]), [["pledge", OTHER, 1]]
        )
        self.assertEqual(p.body_roles(ACCOUNT, ["股东与" + OTHER + "进行的股票质押式回购交易。"]), [])

    def test_advisers_and_sponsors_are_not_other_counterparties(self):
        title = FIRM + "关于某公司现金管理的核查意见"
        self.assertEqual(p.authors(title), [FIRM])
        self.assertFalse(p.authors("关于" + title))
        self.assertFalse(p.authors("某公司与" + title))
        self.assertEqual(p.authors(OTHER + "、" + title), [OTHER, FIRM])
        self.assertEqual(
            p.body_roles(title, [FIRM + "作为公司的保荐机构，对闲置资金进行核查"]), [["check", FIRM, 1]]
        )
        self.assertFalse(p.body_roles(title, [FIRM + "作为公司顾问，对现金管理进行核查。"]))
        self.assertEqual(p.body_roles("公司重整计划", ["财务顾问 指 " + FIRM]), [["reorg", FIRM, 1]])
        self.assertFalse(p.body_roles("公司重整计划", ["投资人财务顾问指" + FIRM]))
        self.assertEqual(p.body_roles("重大资产购买报告书", ["独立财务顾问指" + FIRM]), [["ma", FIRM, 1]])
        self.assertFalse(p.body_roles("法律意见书：重大资产购买报告书", ["独立财务顾问指" + FIRM]))
        self.assertEqual(p.category("consult", "北京博星证券投资顾问有限公司"), "advice")
        self.assertEqual(p.category("check", FIRM), "review")
        self.assertEqual(p.category("buyback", ""), "open")

    def test_adviser_named_only_in_the_body_of_a_signed_opinion(self):
        title = FIRM + "关于甲公司发行股份购买资产之部分股份解禁的核查意见"
        sentence = (
            FIRM
            + "（以下简称“本机构”）作为甲公司发行股份购买资产暨关联交易的独立财务顾问，对本次流通出具意见。"
        )
        self.assertEqual(p.body_roles(title, ["封面", sentence]), [["ma", FIRM, 2]])
        self.assertFalse(p.body_roles(title, [sentence.replace(FIRM, OTHER)]))
        self.assertFalse(p.body_roles(title, [sentence.replace("作为", "拟作为")]))
        self.assertFalse(p.body_roles(title, ["不再" + sentence]))
        self.assertFalse(p.body_roles(title, [sentence.replace("作为", "作为债权人")]))
        self.assertFalse(
            p.body_roles(title, [FIRM + "作为甲公司购买资产的主承销商，" + OTHER + "担任独立财务顾问。"])
        )
        self.assertFalse(p.body_roles(FIRM + "关于甲公司理财的核查意见", [sentence]))

    def test_reuse_normal_reader_and_carry_only_failed_candidates(self):
        old, a, b, c, d = map(source, range(5))
        hit = [["buyback", OTHER, 1]]
        with (
            TemporaryDirectory() as tmp,
            patch.object(p, "DATA", Path(tmp)),
            patch.object(p, "WORK", Path(tmp)),
            patch.object(p, "month_rows", return_value=[old]),
        ):
            write(Path(tmp) / "partners.json", {"retry": {old[0]: 1}})

            def fetch(rows, **kwargs):
                self.assertEqual({d[0] for d in rows}, {old[0], c[0], d[0]})
                self.assertEqual(kwargs["jobs"], 2)
                return {old[0]: {"service": hit}, c[0]: {"error": "ReadTimeout"}, d[0]: {"service": []}}

            p.scan_new({a[0]: {"service": hit}, b[0]: {"service": []}}, [a, b, c, d], fetch)
            result = read(Path(tmp) / "partner-update.json")
            self.assertEqual(set(result["auto"]), {old[0], a[0]})
            self.assertEqual(result["retry"], {c[0]: 1})

    def test_backlog_is_bounded_without_losing_deferred_titles(self):
        docs = [source(i) for i in range(40)]
        with (
            TemporaryDirectory() as tmp,
            patch.object(p, "DATA", Path(tmp)),
            patch.object(p, "WORK", Path(tmp)),
            patch.object(p, "month_rows", return_value=[]),
        ):

            def fetch(rows, **kwargs):
                self.assertEqual(len(rows), 24)
                return {r[0]: {"service": []} for r in rows}

            p.scan_new({}, docs, fetch)
            result = read(Path(tmp) / "partner-update.json")
            self.assertEqual(len(result["retry"]), 16)
            self.assertEqual(set(result["retry"].values()), {0})

    def test_link_only_exact_scope_and_exclude_title_signatures(self):
        rev = {
            "org": "000610.SZ",
            "firm": FIRM,
            "role": "reorg",
            "subject": "重整",
            "summary": "核对财务顾问",
            "story": "重整",
            "proofs": [["c10001", "2026-12-05", 6]],
        }
        docs = {r[0]: r for r in [source(1, "重整计划"), source(2, OTHER + "关于股权激励的核查意见")]}
        points = [
            dict(id=f"c{10001 + i}", org="000610.SZ", story=name, lane="deals")
            for i, name in enumerate(["重整", "另一事项"])
        ]

        def read_inputs(path):
            return [rev] if path.name == "partner_reviews.json" else {}

        with patch.object(p, "read", side_effect=read_inputs):
            data = p.bundle(docs, points, {}, {})
            self.assertEqual(data["rows"][0]["items"], ["c10001"])
            self.assertEqual(data["rows"][1]["tier"], "review")
            self.assertEqual(data["rows"][1]["items"], [])
            self.assertEqual(data["rows"][1]["proofs"][0][2], 0)
            data["rows"][1]["tier"] = "mandate"
            with self.assertRaises(ValueError):
                p.verify(data, docs, points)
            docs["c10001"][1] = "000001.SZ"
            with self.assertRaises(ValueError):
                p.bundle(docs, points, {}, {})

    @unittest.skipUnless((DATA / "board-listed.json").exists(), "requires the 2026 register")
    def test_verified_source_register_including_preupgrade(self):
        rows = read(DATA / "board-listed.json")["rows"]
        docs = {r[0]: r for r in month_rows("docs")}
        book = p.bundle(docs, rows, {}, {})
        leads = book["rows"]

        def linked(k):
            return [(r["role"], r["firm"]) for r in leads if k in r["items"]]

        self.assertEqual(linked("c1225745894"), [("reorg", FIRM)])
        self.assertEqual(linked("c1225313032"), [("exercise", OTHER)])
        self.assertNotIn(("exercise", OTHER), linked("c1225618569"))
        self.assertEqual(linked("c1224988919"), [("check", OTHER)])
        self.assertEqual(linked("c1225658810"), [("buyback", "")])
        for k, v in read(ROOT / "collector" / "partner_seed.json").items():
            self.assertEqual(docs[k][1:3], v[:2])
            self.assertTrue(p.wanted(docs[k]))
