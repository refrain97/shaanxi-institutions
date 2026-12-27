"""One press release can cover two targets, just as one report can have several notes."""

import unittest
from copy import deepcopy

from collector import build, members, portfolio
from collector.base import DATA, month_rows, previous


class PublicEvidence(unittest.TestCase):
    def test_separate_note_keeps_primary_financial_report(self):
        main = dict(
            id="c1",
            org="300861.SZ",
            title="2026年半年度报告",
            kind="定期报告",
            level="正文摘录",
            date="2026-08-26",
            links=[["https://static.cninfo.com.cn/example.pdf", "半年度报告", "第7页"]],
        )
        note = dict(main, reportId="c1", id="fn1", title="龙腾增资完成", kind="对外投资", level="原文核读")
        for pair in ([note, main], [main, note]):
            rows = build.dedup(deepcopy(pair), {"300861.SZ": dict(kind="listed")})
            self.assertEqual({r["id"] for r in rows}, {"fn1", "c1"})

    def test_abbreviated_fund_identity_does_not_transfer_to_other_funds(self):
        detail = ["SSJ298", "投资", "陕西科创航天种子基金"]
        self.assertEqual(portfolio.participant(detail)["manager"], "P1011065")
        with self.assertRaises(ValueError):
            portfolio.participant(["SBBK77", *detail[1:]])

    @unittest.skipUnless((DATA / "index.json").is_file(), "待加载线上数据")
    def test_title_map_preserves_two_projects_and_only_one_robotics_round(self):
        if previous()["version"] < 13:
            self.skipTest("旧版快照")
        rows = {r["id"]: r for r in month_rows("events")}
        for key in portfolio.FOLLOWUPS["members"]:
            seen = [
                e
                for e in rows.values()
                if any(t[0] == f"{members.ROOT}/newsinfo/{key}.html" for t in e["links"])
            ]
            self.assertEqual(len(seen), 2 if key == "11272145" else 1)
            if key == "11272145":
                self.assertEqual({e["target"] for e in seen}, {"明泰智能", "智联脑机"})
                for r in seen:
                    self.assertEqual(r["kind"], "基金下投")
                    self.assertEqual(r["participants"][0]["number"], "SSJ298")
                    self.assertEqual(r["level"], "官方目录")
                    self.assertFalse(r["funding"]["amount"] or r["funding"]["contribution"])
        dates = [r for r in rows.values() if r.get("story") == "智联脑机 · 股权融资"]
        self.assertEqual(sum(r["kind"] == "基金下投" for r in dates), 1)
        self.assertEqual(rows["pe4958765cfa45fa76"]["kind"], "融资线索")
        self.assertEqual(rows["sxjj0325vis"]["kind"], "被投企业融资")

    @unittest.skipUnless((DATA / "index.json").is_file(), "待加载线上数据")
    def test_announced_ratio_and_completed_amount_stay_separate(self):
        if previous()["version"] < 13:
            self.skipTest("旧版快照")
        rows = {r["id"]: r for r in month_rows("events")}
        early = rows["c1225401842"]
        media = rows["sxlt0703"]
        actual = rows["fnlt0826"]
        self.assertEqual(len({e["story"] for e in (early, media, actual)}), 1)
        self.assertIn("5.729%", early["body"])
        self.assertIn("5.57%", actual["body"])
        self.assertEqual(actual["reportId"], "c1225504403")
        self.assertEqual(actual["links"][0][0], rows["c1225504403"]["links"][0][0])
        self.assertEqual(media["kind"], "机构领投")
        self.assertNotIn("participants", media)
        self.assertEqual(rows["h12295746"]["story"], rows["sxhk23350907"]["story"])
        self.assertEqual(rows["sxhk23350907"]["date"], "2026-09-07")
        self.assertEqual(rows["h12295746"]["kind"], "指数调整")
        self.assertEqual(rows["sxhk23350907"]["kind"], "港股通调整")
