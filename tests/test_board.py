"""A fund mention in a proposed private placement is only a reading lead."""

import os
import unittest
from unittest.mock import patch

from collector import board, references, scan

UID = "01ab8d77fe926578a99da77eefb09112"
DAY = "2026-01-02"
RAW = {
    "destFilePath": "/disclosure/2026/" + DAY + "/" + UID + ".pdf",
    "publishDate": DAY,
    "companyCd": "875266",
    "disclosureTitle": "[临时公告]甲:股票定向发行认购结果公告",
}


class PlacementReview(unittest.TestCase):
    @patch.dict(os.environ, {"BOARD_PLACEMENTS": "1", "FUND_REFERENCES": "1"})
    def test_private_mode_precedence(self):
        with patch("collector.references.review") as run:
            scan.draft()
            run.assert_called_once_with(board=True)

    def test_safe_paths(self):
        item = [
            "n" + UID,
            "875266.NQ",
            DAY,
            "甲:股票定向发行认购结果公告",
            board.HOST + RAW["destFilePath"],
            "发行认购结果",
        ]
        self.assertTrue(board.trusted(item))
        self.assertFalse(scan.trusted(item))
        for i, field in [
            (0, "n../abc"),
            (1, "875266.SH"),
            (2, "2026-01-01"),
            (3, "说明书"),
            (4, "https://example.org/abc.pdf"),
            (4, item[4] + "?url=foo"),
        ]:
            other = item[:]
            other[i] = field
            self.assertFalse(board.trusted(other))

    def test_pagination_must_be_complete(self):
        response = {"totalPages": 1, "totalElements": 1, "content": [RAW]}
        with patch.object(board, "query", return_value=response):
            self.assertEqual(board.search("发行认购结果")[0][0], "n" + UID)
            response["totalElements"] = 2
            with self.assertRaisesRegex(ValueError, "缺页"):
                board.search("发行认购结果")
            response["totalPages"] = 2
            with self.assertRaisesRegex(ValueError, "重复"):
                board.search("发行认购结果")

    def test_preserve_series_number(self):
        import pymupdf

        with pymupdf.open() as pdf:
            page = pdf.new_page()
            for y, text in [
                (40, "陕西共赢新合股权投资合"),
                (58, "伙企业（有限合伙）"),
                (76, "西安测试第3期基金"),
                (94, "陕西省挂牌企业拟认购股份，最高金额不代表实缴。"),
            ]:
                page.insert_text((80, y), text, fontname="china-s")
            names = references.make_index(
                {
                    "SBNU25": "陕西共赢新合股权投资合伙企业（有限合伙）",
                    "DEMO03": "西安测试第3期基金",
                    "DEMO02": "西安测试第2期基金",
                }
            )
            result = references.pdf_check(pdf.tobytes(), names, board=True)
        self.assertEqual(result["regional"], [1])
        self.assertEqual(set(result["funds"]), {"SBNU25", "DEMO03"})
        self.assertEqual(result["pages"], 1)
        self.assertNotIn("body", result)


class PlacementRecords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from collector.portfolio import PLACEMENTS

        cls.book = PLACEMENTS
        cls.records = {r["id"]: r for r in PLACEMENTS["events"]}

    def event(self, key):
        from copy import deepcopy

        from collector.portfolio import join

        r = deepcopy(self.records[key])
        join(r)
        return r

    def test_recognize_one_paid_leg_per_story(self):
        from collector.verify import verify_subscription

        events = [self.event(k) for k in self.records if k.startswith("nqyt")]
        self.assertEqual({e["product"]["number"] for e in events}, {"SBNU25"})
        self.assertEqual(self.book["updates"]["f2602091727102681"]["story"], events[0]["story"])
        self.assertEqual(len({e["story"] for e in events}), 1)
        self.assertEqual([e["id"] for e in events if e["kind"] == "基金下投"], ["nqyt1211"])
        row = self.event("nqyt1211")
        verify_subscription(row)
        self.assertEqual(row["subscription"]["cashFen"], 4399998540)
        self.assertEqual(row["subscription"]["quantity"], 1094527)
        self.assertIn("2.14%", self.event("nqyt1222")["body"])
        row["subscription"]["cashFen"] += 1
        with self.assertRaisesRegex(ValueError, "不符"):
            verify_subscription(row)

    def test_existing_holding_and_proposal_are_separate(self):
        from collector.verify import verify_subscription

        row = self.event("nqmy0422")
        verify_subscription(row)
        self.assertEqual(row["subscription"]["quantity"], 1600000)
        self.assertIn("3,200,000", self.event("nqmy0806")["body"])
        self.assertFalse(
            any(r["kind"] == "基金下投" for r in self.records.values() if r.get("ticker") == "872610.NQ")
        )
        row.update(kind="基金下投", stage="已缴足认购款")
        with self.assertRaisesRegex(ValueError, "结果公告"):
            verify_subscription(row)

    def test_bid_is_never_an_allocation_and_lp_commitment_is_not_cash(self):
        quote = self.event("npzy0324")
        self.assertEqual(quote["kind"], "申购报价")
        self.assertNotIn("shares", quote)
        self.assertNotIn("subscription", quote)
        self.assertIn("未获配", quote["stage"])
        plan = self.event("nprt0519")
        self.assertEqual(plan["kind"], "基金认缴")
        self.assertNotIn("product", plan)
        self.assertEqual(self.book["updates"]["f2605211013109230"]["story"], plan["story"])

    def test_same_round_two_payments(self):
        from collector.portfolio import participant

        rows = [self.event(k) for k in ("nqxj1117", "nqxj1210", "nqxj1222")]
        self.assertEqual(len({r["story"] for r in rows}), 1)
        self.assertEqual([r["kind"] == "基金下投" for r in rows], [False, True, False])
        for r in rows:
            self.assertNotIn("subscription", r)
            self.assertEqual({f["number"] for f in r["participants"]}, {"SB2041", "SAPC70"})
        paid = [f["subscription"] for r in rows for f in r["participants"] if "subscription" in f]
        self.assertEqual(len(paid), 2)
        self.assertEqual(sum(p["quantity"] for p in paid), 395778)
        self.assertEqual(sum(p["cashFen"] for p in paid), 2999997240)
        with self.assertRaisesRegex(ValueError, "金额不符"):
            participant(["SB2041", "现金认购", 1, dict(paid[0], quantity=1)])
        with self.assertRaisesRegex(ValueError, "混淆"):
            participant(["SB2041", "方案列名", 1, paid[0]])

    def test_official_amount_disagrees_with_price_times_shares(self):
        from collector.verify import verify_subscription

        row = self.event("nqjx0313")
        verify_subscription(row)
        s = row["subscription"]
        self.assertEqual(s["cashFen"] - s["quantity"] * s["priceFen"], 2945)
        with self.assertRaisesRegex(ValueError, "差异"):
            verify_subscription(dict(row, id="nqother", differenceFen=2945))
        with self.assertRaisesRegex(ValueError, "差异"):
            verify_subscription(dict(row, body="认购公告"))
        row.pop("differenceFen")
        with self.assertRaisesRegex(ValueError, "不符"):
            verify_subscription(row)

    def test_cancelled_subscription_and_local_issuer(self):
        nodes = [self.event(k) for k in ("nqly0617", "nqly0807", "nqly1020", "nqly1106")]
        self.assertEqual(len({n["story"] for n in nodes}), 1)
        self.assertEqual({n["product"]["number"] for n in nodes}, {"SAXD89"})
        self.assertEqual(nodes[-1]["kind"], "发行终止")
        for row in nodes:
            self.assertEqual(row["tags"], ["sec"])
            if row["kind"] == "认购方案":
                self.assertEqual(row["subscription"]["cashFen"], 406250000)
            else:
                self.assertNotIn("subscription", row)
            self.assertNotIn(row["kind"], ("产品备案", "基金下投"))
        for k in ("nqsl0423", "nqxc0116", "nqlk1111", "nqhr0616"):
            row = self.event(k)
            self.assertIn(row["kind"], {"挂牌融资", "股东名册核对"})
            self.assertNotIn("product", row)
            self.assertNotIn("participants", row)
