import unittest
from copy import deepcopy
from unittest.mock import patch

from collector import references, scan
from collector.base import DATA, month_rows, previous, read
from collector.portfolio import FOLLOWUPS, ISSUERS, REPORTS, check_anchor, participant
from collector.topics import classify
from collector.tracks import ACTION_FILES, EVIDENCE, FINANCING_FILES


class Readers(unittest.TestCase):
    def test_ownership_threshold(self):
        for t in [
            "关于控股股东、实际控制人及其一致行动人权益变动触及1%及5%刻度的提示性公告",
            "关于持股5%以上股东权益变动触及1%刻度及持股比例低于5%的提示性公告",
            "关于控股股东及其一致行动人权益被动稀释触及1%刻度的提示性公告",
        ]:
            self.assertEqual(classify(t), "持股变动")
        self.assertEqual(classify("关于公司实际控制人拟发生变更的提示性公告"), "控制权变化")
        self.assertEqual(
            classify("关于实际控制人与部分一致行动人解除一致行动关系的提示性公告"), "一致行动关系"
        )

    def test_no_duplicate_supporting_announcements(self):
        self.assertFalse(set(ACTION_FILES) & (set(EVIDENCE) | set(FINANCING_FILES)))
        extra = [k for group in ACTION_FILES.values() for k in group]
        self.assertEqual(len(set(extra)), len(extra))
        self.assertFalse(set(extra) & set(ACTION_FILES))

    def test_counterparty_share_rounding(self):
        party = deepcopy(ISSUERS["rounds"]["c1225652018"][1][0])
        parsed = participant(party)
        self.assertEqual(parsed["consideration"]["firstShares"], 13739495)
        for field in ["firstShares", "priceFen", "stockFen"]:
            bad = deepcopy(party)
            bad[-1][field] += 10000
            with self.assertRaises(ValueError):
                participant(bad)
        self.assertEqual(parsed["consideration"]["cashFen"], 5107500000)

    def test_registry_homonym_and_page_boundary(self):
        full = "西安示例投资基金合伙企业（有限合伙）"
        idx = references.make_index(
            {
                "SA0001": full,
                "SA0002": full.replace("示例", "另例"),
                "SA0003": full.replace("示例", "另 例"),
            }
        )
        self.assertEqual(len(idx), 1)
        text = [
            "本页没有该产品，只出现西安示例投资基金的简称。" * 6,
            "关联方为西安示例投资基金合伙企业\\n (有限合伙)，本页未作金额判断。".replace("\\n", "\n"),
            "西安另例投资基金合伙企业（有限合伙）",
        ]
        self.assertEqual(references.locate(text, idx), {"pages": 3, "funds": {"SA0001": [[2, ["关联方"]]]}})
        self.assertEqual(references.locate(["公司" * 55 + full[:8], full[8:]], idx)["funds"], {})
        with self.assertRaises(ValueError):
            references.locate([""], idx)

    def test_oversized_appendix_preserves_text(self):
        import pymupdf

        with pymupdf.open() as fixture:
            first = fixture.new_page()
            first.insert_text((25, 40), "Text layer for the complete document." * 3, fontsize=7)
            second = fixture.new_page(width=3350, height=5264)
            second.insert_text((25, 40), "Shaanxi Example Investment Partnership")
            result = references.pdf_check(
                fixture.tobytes(), {"ShaanxiExampleInvestmentPartnership": "SA0001"}
            )
            self.assertEqual(result, {"pages": 2, "funds": {"SA0001": [[2, []]]}})
            fixture.new_page(width=8000, height=9000)
            with self.assertRaises(ValueError):
                references.pdf_check(fixture.tobytes(), {})

    def test_manual_review_has_no_publishing_step(self):
        with (
            patch.dict("os.environ", FUND_REFERENCES="1"),
            patch.object(references, "review") as review,
            patch.object(scan, "harvest") as harvest,
        ):
            scan.draft()
            review.assert_called_once_with()
            harvest.assert_not_called()
        self.assertEqual(references.scan_kind("2026年半年度报告"), "定期报告")
        self.assertEqual(references.scan_kind("关于更换持续督导保荐代表人的公告"), "")
        self.assertTrue(references.scan_kind("首次公开发行股票并在科创板上市招股说明书"))

    def test_manager_identity(self):
        rec = dict(
            managersInfo=[dict(managerId="80")],
            fundName="陕西示例创业投资合伙企业（有限合伙）",
            fundNo="SA0001",
            id=801,
            putOnRecordDate=1672574400000,
        )
        with patch("collector.funds.paged", return_value=[rec]):
            self.assertFalse(references.regular_catalog(dict(code="P1000001", mid="999")))
            got = references.regular_catalog(dict(code="P1000001", mid="80"))
            self.assertEqual(got["SA0001"][2], "2023-01-01")


@unittest.skipUnless((DATA / "index.json").exists(), "需要正式快照")
class Dossiers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if previous()["version"] < 8:
            raise unittest.SkipTest("升级前快照")
        cls.events = {x["id"]: x for x in month_rows("events")}
        cls.orgs = read(DATA / "orgs.json")

    def timeline(self, key):
        return sorted(
            (r for r in self.events.values() if r.get("story") == self.events[key]["story"]),
            key=lambda r: r["date"],
        )

    def test_out_of_province_fund(self):
        group = self.timeline("c1225680707")
        self.assertEqual(
            [r["date"] for r in group], ["2026-11-17", "2026-11-18", "2026-11-20", "2026-11-21"]
        )
        self.assertEqual(
            [e["kind"] for e in group], ["基金认缴", "基金设立", "陕西关联备案", "基金备案进展"]
        )
        self.assertEqual(group[2]["number"], group[3]["product"]["number"])
        self.assertEqual(group[2]["number"], "SLW607")
        self.assertEqual(group[2]["custodian"], "交通银行股份有限公司")
        self.assertFalse(any("product" in e for e in group[:2]))
        self.assertTrue(all("pe" in e["tags"] and "sec" not in e["tags"] for e in group))

    def test_explicit_deal_identity(self):
        self.assertEqual(len(self.timeline("c1225012102")), 2)
        self.assertEqual({r["org"] for r in self.timeline("c1225012102")}, {"301306.SZ", "300775.SZ"})
        medical = self.timeline("c1225691806")
        if previous()["version"] >= 11:
            self.assertEqual(medical[0]["id"], "tjyg26")
            self.assertEqual(medical[0]["kind"], "关联企业股权结构")
            self.assertEqual(medical[0]["participants"][0]["pct"], "5.00%")
            medical = medical[1:]
        self.assertEqual({r["id"] for r in medical}, {"c1225691806", "c1225692972", "s4245846b7f012a79"})
        self.assertEqual(
            {e["org"] for e in self.timeline("c1225720303")}, {"300140.SZ", "oc9d3eceaa74c9513"}
        )
        for a, b in [
            ("c1225644442", "sc27f1036cceefaa3"),
            ("c1225688042", "c1225688038"),
            ("c1225421171", "c1225670198"),
        ]:
            self.assertNotEqual(self.events[a]["story"], self.events[b]["story"])

    def test_swap_not_a_subscription(self):
        event = deepcopy(self.events["c1225652018"])
        self.assertEqual(event["kind"], "并购重组")
        self.assertEqual(
            [r["consideration"]["firstShares"] for r in event["participants"]],
            [13739495, 3271308, 2617046, 1962785],
        )
        check_anchor(event, self.orgs)
        event["kind"] = "基金下投"
        with self.assertRaises(ValueError):
            check_anchor(event, self.orgs)

    def test_shareholder_approval_is_a_distinct_stage(self):
        for k in ("c1225038146", "c1225094368", "c1225168915", "c1225171400"):
            group = self.timeline(k)
            self.assertEqual([r["stage"] for r in group[:2]], ["提请股东会授权", "股东会通过授权"])
            self.assertFalse(any("allocation" in r for r in group))
        self.assertIn("终止", self.timeline("c1225029742")[-1]["stage"])
        self.assertEqual(len(self.timeline("c1225144046")), 9)
        self.assertEqual(len(self.timeline("c1225406042")), 9)

    def test_report_supplement_retains_primary_and_filing(self):
        events = self.events
        notes = [r for r in events.values() if r.get("reportId")]
        expected = set(ISSUERS["notes"])
        if previous()["version"] >= 11:
            expected.update(REPORTS["notes"])
        if previous()["version"] >= 13:
            expected.update(FOLLOWUPS["notes"])
        self.assertEqual({r["id"] for r in notes}, expected)
        for one in notes:
            with self.subTest(ident=one["id"]):
                parent = events[one["reportId"]]
                self.assertIn(parent["org"], [one["org"], *one.get("related", [])])
                self.assertEqual((parent["date"], parent["links"][0][0]), (one["date"], one["links"][0][0]))
                self.assertIn("页", one["links"][0][2])
                self.assertTrue(
                    "product" in one
                    or "participants" in one
                    or (one["kind"] == "资产交易" and "pe" not in one["tags"])
                    or (
                        one["id"] in FOLLOWUPS["notes"]
                        and one["kind"] == "对外投资"
                        and one["org"] == parent["org"]
                        and one["tags"] == ["listed"]
                    )
                )
        group = self.timeline("fnyh0126")
        self.assertEqual(sum(r["kind"] == "基金下投" for r in group), 1)
        self.assertEqual(events["fnyh0126"]["dates"][-1][0], "2026-01-19")
        self.assertEqual(events["fnyh0227"]["dates"][0][0], "2026-02-27")
        self.assertEqual(events["fnyh0126"]["product"]["number"], events["f2602132040102065"]["number"])
        self.assertEqual(events["fnyh0826"]["product"]["number"], "SVR224")
        self.assertEqual(events["fnch2026"]["kind"], "投后动态")
        self.assertIn("累计", events["fnch2026"]["body"])

    def test_report_scope_is_not_fresh_deployment(self):
        for key, pages in (("fnsm2025", [34, 34, 225, 225]), ("fnsm2026", [20, 20, 183, 183])):
            row = deepcopy(self.events[key])
            self.assertEqual([x["reportPage"] for x in row["participants"]], pages)
            self.assertEqual(len({x["number"] for x in row["participants"]}), 4)
            row["kind"] = "基金下投"
            with self.assertRaises(ValueError):
                check_anchor(row, self.orgs)
        group = self.timeline("fnkw2026")
        self.assertEqual([e["id"] for e in group], ["fnkw2025", "fnkw2026"])
        self.assertTrue(all(e["kind"] == "基金实缴" for e in group))
        self.assertIn("5,000", group[-1]["body"])

    def test_transfer_and_cash_settlement(self):
        rows = self.timeline("c1225000287")
        self.assertEqual(
            [r["date"] for r in rows], ["2026-03-07", "2026-03-24", "2026-04-01", "2026-05-26"]
        )
        self.assertTrue(all(r["product"]["number"] == "SD5852" for r in rows))
        self.assertIn("1,581.25", rows[-1]["body"])
        self.assertNotIn("基金下投", [r["kind"] for r in rows])
