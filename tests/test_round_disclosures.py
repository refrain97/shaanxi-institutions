import unittest
from copy import deepcopy

from collector import portfolio
from collector.base import DATA, month_rows, previous, read


class RoundDisclosures(unittest.TestCase):
    def setUp(self):
        self.sample = {
            "id": "p9276f9dc6b1e3ffe",
            "org": "casstar",
            "kind": "基金下投",
            "date": "2026-01-06",
            "dateType": "发布日",
            "source": "中科创星",
            "title": "中科创星天使轮投资「中科千乘」",
            "links": [["https://www.casstar.com.cn/news-center/page/12/", "机构目录"]],
            "tags": ["pe"],
        }

    def test_secondary_report_is_not_a_new_deal_or_payment(self):
        row = portfolio.join(self.sample)
        self.assertEqual(row["funding"]["reported"], "2025-12-05")
        self.assertEqual(row["funding"]["contribution"], "")
        self.assertIn("数千万元", row["funding"]["amount"])
        self.assertEqual(row, portfolio.join(deepcopy(row)))
        portfolio.check_funding(row)
        for patch in (
            {"date": "2025-12-05"},
            {"title": "中科创星天使轮投资「其他公司」"},
            {"kind": "被投企业融资"},
            {"links": row["links"][:1]},
            {"subscription": {"cashFen": 100}},
            {"product": {}},
            {"funding": dict(row["funding"], contribution="数千万元")},
        ):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                portfolio.check_funding(dict(row, **patch))

    def test_directory_may_move_but_source_and_name_must_match(self):
        for patch in (
            {"target": "错误名称"},
            {"date": "2026-02-01"},
            {"links": [["https://example.org/not-the-issuer", "栏目"]]},
        ):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                portfolio.join(dict(self.sample, **patch))

    def test_round_total_is_not_fund_size_or_valuation(self):
        notes = portfolio.FUNDING["updates"]
        for ident in ("sxsec0518", "fnyh0126"):
            self.assertEqual(notes[ident]["funding"]["amount"], "")
            self.assertEqual(notes[ident]["funding"]["contribution"], "")
        self.assertEqual(notes["p047042199a6fa8ac"]["funding"]["role"], "跟投")
        self.assertEqual(notes["p6a583219fc0572f9"]["funding"]["role"], "联合领投")
        self.assertEqual(notes["p36cd1fa20817ecc5"]["funding"]["amount"], "天使轮数亿元")

    @unittest.skipUnless((DATA / "index.json").is_file(), "已发布数据未下载")
    def test_yearly_rounds_and_manager_link(self):
        if previous()["version"] < 12:
            self.skipTest("升级前快照")
        events = {e["id"]: e for e in month_rows("events")}
        data = [events[key] for key in portfolio.FUNDING["updates"]]
        self.assertGreaterEqual(len(data), 76)
        for r in data:
            self.assertEqual(r["kind"], "基金下投")
            self.assertTrue(r["funding"]["investor"])
            portfolio.check_funding(r)
        history = [r for r in data if r["funding"].get("reported", "9999")[:4] < r["date"][:4]]
        self.assertEqual(sum(r["date"] == "2026-01-06" for r in history), 6)
        self.assertEqual(events["zr0921follow"]["kind"], "融资线索")
        self.assertEqual(events["zr0921follow"]["story"], events["p98d273c174189c14"]["story"])
        self.assertEqual(events["p36cd1fa20817ecc5"]["story"], events["sx3bc0c61573cbdaf0"]["story"])
        self.assertNotEqual(events["p36cd1fa20817ecc5"]["story"], events["sxbe9fcb0454be7dd8"]["story"])
        row = events["n23051"]
        portfolio.check_anchor(row, read(DATA / "orgs.json"))
        part = row["participants"][0]
        self.assertEqual(
            (part["number"], part["manager"], part["filed"]), ("SBGG16", "P1072388", "2025-10-10")
        )
        self.assertIn(part["citedName"], row["body"])
        self.assertNotIn("subscription", row)
        self.assertNotIn("SBGG16", [r.get("number") for r in events.values() if r["kind"] == "产品备案"])
        self.assertEqual(row["dates"][-1][0], "2026-02-06")
        self.assertTrue(any(u[0].startswith("https://bisilicon.com/") for u in row["links"]))

    @unittest.skipUnless((DATA / "index.json").is_file(), "已发布数据未下载")
    def test_private_placement_amount_checks(self):
        if previous()["version"] < 12:
            self.skipTest("升级前快照")
        found = 0
        for r in month_rows("events"):
            if r["kind"] != "基金下投" or r.get("ticker", "")[-3:] != ".NQ" or not r.get("funding"):
                continue
            payments = (
                [r["subscription"]]
                if r.get("subscription")
                else [f["subscription"] for f in r["participants"]]
            )
            cash = sum(p["cashFen"] for p in payments)
            self.assertIn(f"{cash // 100:,}.{cash % 100:02d}元", r["funding"]["contribution"])
            self.assertNotIn(r["funding"]["contribution"], r["funding"]["amount"])
            found += 1
        self.assertGreaterEqual(found, 3)
