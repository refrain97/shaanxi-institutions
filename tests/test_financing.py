import unittest
from copy import deepcopy

from collector import portfolio, reading, references, topics
from collector.base import DATA, month_rows, previous, read
from collector.build import reviewed


class FundingNotices(unittest.TestCase):
    def test_abbreviated_product_is_explicit_and_not_a_local_feeder(self):
        match = portfolio.participant(["SATB15", "投资", "苏州力拓信新股权投资基金"])
        self.assertIn("苏州工业园区", match["name"])
        for name in ("陕西力拓信新", "力拓信新股权投资基金", "苏州力拓信新科创基金"):
            with self.assertRaises(ValueError):
                portfolio.participant(["SATB15", "投资", name])

    @unittest.skipUnless((DATA / "index.json").is_file(), "已发布数据未下载")
    def test_filing_cash_and_first_investment_remain_distinct(self):
        if previous()["version"] < 11:
            self.skipTest("升级前快照")
        items = list(month_rows("events"))
        byid = {e["id"]: e for e in items}

        def timeline(key):
            return sorted(
                (e for e in items if e.get("story") == byid[key]["story"]), key=lambda e: e["date"]
            )

        su = timeline("peltsz26")
        self.assertEqual([x["kind"] for x in su], ["陕西关联备案", "基金设立", "基金下投"])
        self.assertEqual(su[0]["number"], su[2]["participants"][0]["number"])
        self.assertIn("未披露基金单独出资", su[2]["body"])
        self.assertNotIn("product", byid["peltqf26"])
        self.assertNotEqual(byid["peltqf26"]["story"], su[2]["story"])
        jf = timeline("jxzlhk02")
        self.assertEqual([x["date"] for x in jf], ["2026-02-02", "2026-03-20", "2026-03-23", "2026-08-29"])
        self.assertEqual([x["kind"] for x in jf], ["基金认缴", "陕西关联备案", "基金备案进展", "基金实缴"])
        self.assertNotIn("product", jf[0])
        self.assertIn("39%", jf[0]["body"])
        self.assertIn("港交所", jf[2]["body"])
        self.assertEqual(jf[1]["number"], jf[2]["product"]["number"])
        self.assertEqual(jf[2]["product"], jf[3]["product"])
        for ident in ("guoz126", "xagms26", "sxhxb26", "xajpkt26", "ctkct26"):
            stages = timeline(ident)
            self.assertEqual(len(stages), 2)
            self.assertEqual(sum(r["kind"] == "陕西关联备案" for r in stages), 1)
            self.assertNotIn("基金下投", [e["kind"] for e in stages])
        self.assertNotIn("product", byid["sxhxb26"])
        self.assertIn("/subfund/", byid["xagms26"]["product"]["url"])
        self.assertIn("未列示本次金额", byid["guoz126"]["body"])
        self.assertEqual([e["date"] for e in timeline("sxassets0916")], ["2026-09-16", "2026-09-17"])
        issue = byid["yacmbs0314"]
        self.assertEqual(issue["dates"][0], ["2026-03-10", "发行日"])
        self.assertNotIn("product", issue)

    def test_share_ownership_vs_execution(self):
        for title, expected in [
            ("关于实际控制人权益变动触及1%整数倍的公告", "持股变动"),
            ("关于持股比例因公司回购注销被动增加触及1%及5%整数倍的公告", "持股变动"),
            ("股东询价转让结果报告书暨权益变动触及1%整数倍的公告", "股份转让"),
            ("关于控股股东减持计划实施完毕暨持股变动触及1%整数倍的公告", "减持"),
            ("关于控股股东获得增持专项贷款承诺书的公告", "专项贷款"),
            ("关于取得金融机构回购专项贷款承诺函的公告", "专项贷款"),
            ("关于对全资子公司增资及提供担保的公告", "股权增资"),
        ]:
            self.assertEqual(topics.classify(title), expected, title)
            self.assertIn(expected, reading.RULES)

    def test_avoid_misleading_debt_classification(self):
        for title in (
            "关于未取得增持贷款承诺书的公告",
            "关于公司资产证券化管理办法的公告",
            "关于投资建设项目管理制度的公告",
            "关于未发生借款的公告",
            "向控股股东借款暨关联交易的法律意见书",
        ):
            self.assertFalse(topics.funding_notice(title), title)
        self.assertNotEqual(topics.classify("关于向（预）重整投资人借款暨关联交易的进展公告"), "关联借款")
        self.assertNotEqual(topics.classify("关于为子公司办理流动资金借款提供担保的公告"), "关联借款")

    def test_notice_headings_do_not_prove_actual_financing(self):
        examples = {
            "关于持有型不动产资产支持专项计划（机构间REIT）的公告": "资产证券化",
            "申请应收账款保理业务额度的公告": "保理业务",
            "关于《应收款项清偿计划书》进展公告": "应收款清偿",
            "关于委托贷款进展的公告": "委托贷款",
            "关于公司进行融资租赁的公告": "融资租赁",
            "关于拟投资建设新项目的公告": "项目投资",
            "公司债券获得中国证监会注册批复的公告": "债务融资",
            "关于累计新增借款超过上年末净资产的百分之二十的公告": "新增借款披露",
        }
        for title, kind in examples.items():
            self.assertEqual(topics.classify(title), kind)
            self.assertIn(kind, reading.RULES)
            self.assertIsNone(
                reading.match(
                    [
                        "证券代码：600123\n"
                        + title
                        + "\n本公司及董事会全体成员保证公告内容真实、准确、完整。"
                    ],
                    "600123.SH",
                    title,
                    kind,
                    "2026-12-10",
                    "https://example.org/report.pdf",
                )
            )

    def test_related_notice_requires_exact_reference_and_product(self):
        evidence = dict(
            id="confirmed",
            level="原文核读",
            date="2026-05-07",
            kind="基金下投",
            participants=[dict(number="TEST22", role="增资方")],
            links=[["source", "投资进展", "第 3 页"]],
        )
        rows = [
            ["id", "600123.SH", "2026-05-05", "投资协议", "source", "TEST22", [3], ""],
            ["id", "600123.SH", "2026-05-05", "投资协议", "source", "TEST23", [3], ""],
            ["second", "600123.SH", "2026-05-08", "补充公告", "other", "TEST22", [4], ""],
        ]
        for bad in [
            dict(evidence, level="公告标题"),
            dict(evidence, links=[["source", "投资进展"]]),
            dict(evidence, participants=[]),
        ]:
            self.assertEqual(references.linked_evidence([bad], rows), {})
        result = references.linked_evidence([evidence, deepcopy(evidence)], rows)
        self.assertEqual(
            result, {"id/TEST22": [dict(id="confirmed", kind="基金下投", role="增资方", at="2026-05-07")]}
        )

    @unittest.skipUnless((DATA / "index.json").is_file(), "公告目录未下载")
    def test_different_mandates_and_subsequent_disbursement(self):
        docs = {r[0]: r for r in month_rows("docs")}
        events = {e["id"]: e for e in reviewed(docs, "financing_reviews.json")}

        def chain(no):
            story = events["c1225" + no]["story"]
            return [r for r in events.values() if r["story"] == story]

        self.assertEqual([r["stage"] for r in chain("073687")], ["部分收款", "预计收款", "第二期收齐"])
        self.assertEqual(len(chain("073687")), 3)
        self.assertNotEqual(events["c1225153318"]["story"], events["c1225153319"]["story"])
        self.assertEqual(events["c1225392601"]["story"], events["c1225588596"]["story"])
        self.assertNotEqual(events["c1225105804"]["story"], events["c1225368792"]["story"])
        self.assertIn("11.79 亿元", events["c1225368792"]["body"])
        self.assertIn("40 亿元", events["c1225747230"]["body"])
        self.assertIn("4.95 亿元", events["c1225747230"]["title"])
        for ident, row in events.items():
            self.assertIn(row["kind"], reading.RULES)
            self.assertEqual(row["links"][0][0], docs[ident][-1])
            self.assertRegex(row["links"][0][2], r"^第 \d+(?:[、–]\d+)* 页$")

    @unittest.skipUnless((DATA / "index.json").is_file(), "已发布数据未下载")
    def test_cash_proceeds_and_disposals_have_an_explicit_subject(self):
        if previous()["version"] < 11:
            self.skipTest("升级前快照")
        events = {r["id"]: r for r in month_rows("events")}
        paid = events["c1225042229"]
        for item in ("建设银行", "中信证券资管", "各 1 亿元", "314.40 万元", "310.26 万元"):
            self.assertIn(item, paid["body"])
        self.assertEqual(paid["links"][0][2], "第 2 页")
        sold = events["c1225374362"]
        self.assertEqual(sold["kind"], "减持")
        self.assertEqual(sold["product"]["number"], "SM5861")
        for item in ("592,980 股", "212,975,674.10 元", "4,795,000 股", "西高投减持 0 股"):
            self.assertIn(item, sold["body"])
        release = events["c1225067307"]
        self.assertEqual(release["kind"], "限售解禁")
        self.assertEqual(set(release["tags"]), {"pe", "sec", "listed"})
        self.assertEqual([p["number"] for p in release["participants"]], ["SBBF61", "SAKR32"])
        orgs = read(DATA / "orgs.json")
        portfolio.check_anchor(release, orgs)
        for invalid in (dict(release, tags=["listed", "pe"]), dict(release, shares=1)):
            with self.assertRaises(ValueError):
                portfolio.check_anchor(invalid, orgs)
        orgs[release["participants"][1]["manager"]]["kind"] = "pe"
        with self.assertRaises(ValueError):
            portfolio.check_anchor(release, orgs)

    @unittest.skipUnless((DATA / "index.json").is_file(), "已发布数据未下载")
    def test_holders_and_limited_partners_are_not_portfolio_transactions(self):
        if previous()["version"] < 11:
            self.skipTest("升级前快照")
        events = {r["id"]: r for r in month_rows("events")}
        orgs = read(DATA / "orgs.json")
        held = events["fnjhjc26"]
        self.assertEqual(held["kind"], "上市公司持有基金")
        self.assertIn("10,000,253.34 元", held["body"])
        self.assertIn("sec", held["tags"])
        self.assertEqual(held["product"]["number"], "SB8468")
        self.assertNotIn("shares", held)
        self.assertTrue(held["related"])
        payment = events["fnyjzl26"]
        self.assertEqual(payment["kind"], "基金实缴")
        self.assertIn("3,000 万元", payment["body"])
        self.assertIn("29,918,849.78 元", payment["body"])
        earlier = events["fnxbkt26"]
        self.assertLess(earlier["date"], earlier["product"]["filed"])
        self.assertEqual(earlier["product"]["number"], "SADU83")
        self.assertIn("早于", earlier["body"])
        portfolio.check_anchor(earlier, orgs)
        for invalid in (
            dict(earlier, kind="基金下投"),
            dict(earlier, id="duplicate"),
            dict(earlier, body="缺少日期说明"),
            dict(held, shares=1),
        ):
            with self.assertRaises(ValueError):
                portfolio.check_anchor(invalid, orgs)
        for ident in ("c1225171019", "m67141f3af586139c"):
            self.assertIn("交易前持股", events[ident]["productRole"])
            self.assertEqual(events[ident]["product"]["number"], "SET746")
            self.assertEqual(events[ident]["kind"], "并购重组")
        for ident, count in (("tjst26", 7), ("tjoz26", 11)):
            self.assertEqual(events[ident]["kind"], "关联企业股权结构")
            self.assertEqual(len(events[ident]["participants"]), count)

    @unittest.skipUnless((DATA / "index.json").is_file(), "已发布数据未下载")
    def test_ledger_has_consistent_article_links(self):
        if previous()["version"] < 11:
            return
        data = read(DATA / "mentions.json")
        events = {e["id"]: e for e in month_rows("events")}
        keyed = {(r[0] + "/" + r[5]): r for r in data["rows"]}
        self.assertEqual(len(data["evidence"]), data["summary"]["linked"])
        for key, related in data["evidence"].items():
            ident, _, _, _, url, number, _, _ = keyed[key]
            for row in related:
                item = events[row["id"]]
                self.assertEqual(item["level"], "原文核读")
                self.assertTrue(any(x[0] == url for x in item["links"]))
                self.assertIn(
                    number,
                    {p["number"] for p in item.get("participants", [])}
                    | {item.get("product", {}).get("number")},
                )
        self.assertEqual(
            {r["kind"] for r in data["evidence"]["c1225128935/SBRX64"]}, {"基金下投", "基金实缴"}
        )
