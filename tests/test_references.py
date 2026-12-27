"""Evidence date, allocation and page-link regressions for the 2026 archive."""

import unittest
from copy import deepcopy
from decimal import Decimal
from unittest.mock import patch

from collector import positions, references
from collector.base import DATA, month_rows, previous, read
from collector.portfolio import ANCHORS, ISSUERS, report_notes
from collector.topics import classify


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.raw = read(positions.FILE)
        self.orgs = {r[1]: dict(kind="sec", mid=r[2]) for r in ANCHORS.values()}

    def position(self, item):
        return positions.describe(item, self.raw["issuers"], self.orgs, {})

    def test_ipo_allocations_exact_cash_no_trade_accounts(self):
        items = [e for e in self.raw["observations"] if e.get("ipo") and e["stock"] == "688813.SH"]
        reviewed = [self.position(i) for i in items]
        self.assertEqual(len(reviewed), 5)
        self.assertEqual(sum(e["shares"] for e in reviewed), 6687)
        self.assertEqual(sum(e["ipo"]["restricted"] for e in reviewed), 670)
        self.assertEqual(sum(Decimal(e["allocation"]) for e in reviewed), Decimal("175734.36"))
        for row in reviewed:
            self.assertEqual(row["kind"], "新股网下获配")
            self.assertNotIn("recordDate", row)
            self.assertEqual(row["date"], "2026-03-26")
            self.assertIn(row["ipo"]["row"], (7736, 8544, 8545, 8546, 8547))
            self.assertIn("发行结果", row["links"][0][1])
            self.assertIn("网下初步配售", row["links"][1][1])
            self.assertNotRegex(str(row), r"B\d{9}")
        item = items[0]
        for field in ("tradable", "restricted", "abandoned", "priceFen"):
            bad = deepcopy(item)
            bad["ipo"][field] += 1
            with self.assertRaises(ValueError):
                self.position(bad)
        for bad in (
            dict(item, sources=item["sources"][1:]),
            dict(item, amount="999.99"),
            dict(item, ipo=None),
        ):
            with self.assertRaises(ValueError):
                self.position(bad)

    def test_fund_ledger_is_not_a_shareholder_period(self):
        bad = next(i for i in self.raw["observations"] if i.get("retired") and i["asOf"] == "2026-03-31")
        with self.assertRaisesRegex(ValueError, "报告期间"):
            self.position(bad)

        def points(code):
            return [
                r
                for r in positions.reviewed(self.orgs, {}, 8)
                if r["ticker"] == "000561.SZ" and r["product"]["number"] == code
            ]

        self.assertEqual([r["recordDate"] for r in points("SVZ466")], ["2025-12-31"])
        self.assertEqual(len(points("SJM339")), 4)
        self.assertEqual([r["kind"] for r in points("SVV460")], ["资管计划持股"] * 4)
        self.assertTrue(all("plan" not in r for r in points("SJM339")))

    def test_cross_market_placement_controls(self):
        entries = [r for r in self.raw["observations"] if r.get("ipo") and r.get("revision", 0) <= 10]
        records = [self.position(item) for item in entries]
        self.assertEqual(len(records), 92)
        self.assertEqual(len({r["ticker"] for r in records}), 48)
        self.assertEqual(sum(r["shares"] for r in records), 136349)
        self.assertEqual(sum(Decimal(r["allocation"]) for r in records), Decimal("2537111.76"))
        self.assertEqual(len({(e["product"]["number"], e["ticker"]) for e in records}), len(records))
        self.assertFalse(any(r["ticker"] == "301698.SZ" for r in records))
        scanned = next(r for r in records if r["ticker"] == "001248.SZ")
        self.assertEqual(scanned["ipo"]["row"], 9334)
        self.assertEqual(scanned["links"][1][2], "第 224 页")
        self.assertNotIn("限售", scanned["body"])
        self.assertNotIn("restricted", scanned["ipo"])
        for r in records:
            self.assertNotRegex(str(r), r"\b[A-Z]\d{9}\b")
            self.assertEqual(Decimal(r["allocation"]) * 100, r["shares"] * r["ipo"]["priceFen"])
        partial = next(r for r in entries if r["stock"] == "301639.SZ")
        row = self.position(partial)
        self.assertIn("未见本产品", row["body"])
        self.assertIn("第 3–4 页", row["links"][0][2])
        for changes in (
            dict(abandoned=0),
            dict(abandoned=583),
            dict(listPage=2),
            dict(otherShares=[584, 2]),
            dict(otherShares=[]),
            dict(restricted=0),
            dict(account="unknown"),
        ):
            bad = deepcopy(partial)
            bad["ipo"].update(changes)
            with self.assertRaises(ValueError):
                self.position(bad)

    def test_placement_not_counted_again_at_listing(self):
        items = list(positions.reviewed(self.orgs, {}, 10))
        found = [r for r in items if r.get("ticker") == "688321.SH" and r["kind"] == "定增获配"]
        self.assertEqual({r["product"]["number"] for r in found}, {"SAPC70", "SVH665"})
        self.assertEqual(len(found), 2)
        self.assertTrue(all(r["date"] == "2026-02-26" and len(r["links"]) >= 3 for r in found))
        item = next(e for e in self.raw["observations"] if e.get("priceFen") and e["fund"] == "SAPC70")
        with self.assertRaisesRegex(ValueError, "金额不符"):
            self.position(dict(item, priceFen=item["priceFen"] + 1))

    def test_issuer_risk_does_not_record_a_proposal_as_default(self):
        self.assertEqual(classify("关于部分金融债务逾期进展的公告"), "金融债务逾期")
        self.assertEqual(classify("关于为控股子公司提供担保贷款逾期解除的公告"), "逾期解除")
        self.assertEqual(classify("关于履行担保责任的公告"), "担保代偿")
        self.assertNotEqual(classify("关于本公司不存在借款逾期的公告"), "金融债务逾期")
        self.assertNotEqual(classify("关于公司2026年申请综合授信及提供担保额度预计的公告"), "金融债务逾期")

    def test_unanchored_note_cannot_claim_investment(self):
        bad = deepcopy(ISSUERS["notes"]["fnhkyx06"])
        bad[5] = "基金下投"
        with patch.dict(ISSUERS, notes={"fnbad": bad}), self.assertRaises(ValueError):
            list(
                report_notes(
                    {bad[0]: [bad[0], bad[1], bad[2], "年度报告", "https://example.com/report.pdf"]}
                )
            )


@unittest.skipUnless((DATA / "index.json").is_file(), "站点数据尚未下载")
class PublicReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if previous()["version"] < 8:
            raise unittest.SkipTest("升级前资料")
        cls.index = read(DATA / "mentions.json")
        cls.docs = {d[0]: d for d in month_rows("docs")}
        cls.orgs = read(DATA / "orgs.json")
        cls.events = {e["id"]: e for e in month_rows("events")}

    def test_index_has_named_pages_and_distinct_records(self):
        rows = self.index["rows"]
        self.assertEqual(len({(r[0], r[5]) for r in rows}), len(rows))
        self.assertEqual(set(self.index["funds"]), {r[5] for r in rows})
        self.assertEqual(len({r[0] for r in rows}), self.index["summary"]["documents"])
        for ident, stock, stamp, title, url, n, pages, item in rows:
            self.assertEqual(self.docs[ident], [ident, stock, stamp, title, url])
            self.assertTrue(pages and min(pages) > 0)
            if item:
                self.assertEqual(self.events[item]["org"], stock)
                self.assertEqual(self.events[item]["links"][0][0], url)
        cited = next(r[6] for r in rows if r[0] == "c1225173670" and r[5] == "SD5852")
        self.assertTrue({24, 147}.issubset(cited))
        if previous()["version"] >= 11:
            self.assertEqual(cited, [23, 24, 106, 138, 147, 156])
        early = {r[5] for r in rows if r[2] < self.index["funds"][r[5]]["filed"]}
        self.assertIn("SADU83", early)
        self.assertIn("SLW607", early)

    def test_malformed_or_changed_citation_rejected(self):
        source = read(references.ROOT / "collector/fund_mentions.json")
        key = next(iter(source["matches"]))
        n = next(iter(source["matches"][key][1]))
        for pages in ([0], [1, 1], [], [801], [True]):
            bad = deepcopy(source)
            bad["matches"][key][1][n] = pages
            with patch.object(references, "read", return_value=bad), self.assertRaises(ValueError):
                references.public_index(self.docs, self.events.values(), self.orgs, previous()["today"])
        docs = dict(self.docs)
        docs[key] = [key, *docs[key][1:-1], "https://example.com/changed.pdf"]
        with self.assertRaises(ValueError):
            references.public_index(docs, self.events.values(), self.orgs, previous()["today"])

    def test_supplement_keeps_original_pages_and_roles(self):
        if previous()["version"] < 11:
            self.skipTest("升级前快照")
        summary = self.index["summary"]
        extra = summary["supplement"]
        self.assertEqual(summary["scanned"], 2360 + extra["count"])
        self.assertEqual(summary["pages"], 84690 + extra["pages"])
        self.assertEqual(extra, dict(count=65, pages=2527, ocr=2524, unclear=6))
        self.assertEqual(
            set(self.index["images"]), {"c1225001648", "c1225173672", "c1225192770", "c1225602928"}
        )

        def products(doc):
            return {r[5]: r[6] for r in self.index["rows"] if r[0] == doc}

        self.assertEqual(
            products("c1225001648"), {"SJL036": [14], "SGP360": [15], "SGP601": [15], "SLR316": [15]}
        )
        basis = self.events["c1225001648"]
        self.assertEqual(basis["kind"], "关联企业股权结构")
        self.assertIn("2021 年", basis["body"])
        self.assertEqual([p["pct"] for p in basis["participants"]], ["3.12%", "0.52%", "0.42%", "0.31%"])
        self.assertEqual(
            products("c1225192770"), {n: [91] for n in ("SJX183", "SCD590", "SL7638", "SW6425")}
        )
        self.assertEqual(self.events["fnzmr26"]["kind"], "关联方披露")
        for k in ("c1225192785", "c1225192768", "c1225192770"):
            for n in products("c1225192770"):
                self.assertEqual([r["id"] for r in self.index["evidence"][k + "/" + n]], ["fnzmr26"])
        self.assertEqual(self.index["evidence"]["c1225173672/SD5852"][0]["id"], "fnht25")

    def test_original_holder_not_a_new_deal(self):
        rows = self.events
        self.assertEqual(
            {r["number"] for r in rows["c1225401842"]["participants"]},
            {"SM5861", "STV060", "SJA358", "SVL923", "SZA656", "SSW249", "SVU292", "SSD138", "SXQ416"},
        )
        for ident, number in [
            ("m2402c9a88e437529", "SAMJ11"),
            ("c1225610069", "SAMJ11"),
            ("m7b49f2cd6acd1da9", "SVT421"),
            ("c1225075144", "SJM339"),
        ]:
            self.assertEqual(rows[ident]["product"]["number"], number)
            self.assertNotEqual(rows[ident]["kind"], "基金下投")
        self.assertEqual(rows["fnhj25"]["kind"], "投后动态")
        self.assertEqual(rows["fnhj26"]["kind"], "基金实缴")
        self.assertEqual(rows["fnhkyx06"]["reportId"], "h12350264")
        self.assertEqual(rows["fnhkyx06"]["source"], "披露易")
        self.assertEqual(
            {e["id"] for e in rows.values() if e.get("story") == rows["fnhkyx06"]["story"]},
            {"h12167472", "m013c2d028d271fb4", "h12207511", "fnhkyx06"},
        )

    def test_court_timeline_and_loan_resolution(self):
        def steps(key):
            return sorted(
                [r for r in self.events.values() if r.get("story") == self.events[key]["story"]],
                key=lambda r: r["date"],
            )

        self.assertEqual(len(steps("c1225291198")), 5)
        self.assertEqual(steps("c1225291198")[-1]["stage"], "法院终结预重整")
        self.assertEqual(steps("c1225381520")[-1]["kind"], "逾期解除")
        self.assertEqual(len(steps("c1225585278")), 3)
        self.assertEqual(len(steps("c1225493641")), 4)
        self.assertNotEqual(steps("c1225381520")[0]["story"], steps("c1225493641")[0]["story"])
