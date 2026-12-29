"""A public review record is separate from any tender, approval, or actual issuance."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from collector import underwriting as u

TODAY = "2026-12-29"


def record(n, updated=TODAY, **changes):
    return {
        "BOND_TYPE": "3",
        "BOND_NUM": f"{n:032x}",
        "AUDIT_STATUS": "1",
        "AUDIT_NAME": "甲公司面向专业投资者公开发行公司债券",
        "FULL_NAME": "甲公司",
        "ACCEPT_DATE": "2025-11-06",
        "PUBLISH_DATE": updated,
        "PLAN_ISSUE_AMOUNT": "12.30",
        "WRITER_NAME": "第一证券, 第二证券，第三证券",
        **changes,
    }


def pages(*batches):
    def request(url, params, headers, **kwargs):
        assert url == u.QUERY and headers["Referer"] == u.INDEX
        assert params["area"] == "陕西" and params["sqlId"] == "ZQ_XMLB"
        n = params["pageHelp.pageNo"]
        return {"pageHelp": {"pageNo": n, "total": sum(map(len, batches))}, "result": batches[n - 1]}

    return request


class ShaanxiProjects(unittest.TestCase):
    @patch.object(u, "SIZE", 2)
    def test_updated_this_year_is_not_received_this_year(self):
        rows = u.fetch(
            pages([record(1), record(2)], [record(3, u.START), record(4, "2025-12-31")]), TODAY, u.START
        )
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["accepted"], "2025-11-06")
        self.assertEqual(rows[0]["updated"], TODAY)
        self.assertEqual(rows[0]["amount"], "12.30")
        self.assertEqual(rows[0]["firms"], ["第一证券", "第二证券", "第三证券"])
        self.assertEqual(rows[0]["type"], "大公募")

    @patch.object(u, "SIZE", 2)
    def test_rejects_partial_malformed_or_conflicting_pages(self):
        for request in [
            pages([record(1)], [record(2)]),
            pages([record(1), record(2)], [record(2)]),
            pages([record(1, "2026-12-28"), record(2)]),
            pages([record(1, "2026-12-30")]),
            pages([None]),
            pages([{}]),
            lambda *args, **kw: None,
            lambda *args, **kw: {"pageHelp": None, "result": []},
            lambda *args, **kw: {"pageHelp": {"pageNo": 2, "total": 1}, "result": [record(1)]},
        ]:
            with self.assertRaises(ValueError):
                u.fetch(request, TODAY, u.START)

    def test_issuer_status_and_amount(self):
        for change in [
            {"PLAN_ISSUE_AMOUNT": "0"},
            {"PLAN_ISSUE_AMOUNT": "十亿元"},
            {"BOND_NUM": None},
            {"ACCEPT_DATE": "2027-01-02"},
            {"AUDIT_STATUS": "99"},
            {"BOND_TYPE": "X"},
            {"WRITER_NAME": "甲证券,甲证券"},
            {"FULL_NAME": None},
            {"AUDIT_NAME": "https://example.com"},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                u.parse(record(1, **change), TODAY)
        row = u.parse(
            record(1, AUDIT_STATUS="9", AUDIT_SUB_STATUS="901", ACCEPT_DATE="-", WRITER_NAME="-"), TODAY
        )
        self.assertEqual(row["stage"], u.PAUSED)
        self.assertEqual(row["accepted"], "")
        self.assertEqual(row["firms"], [])

    def test_merge_cannot_erase_or_move_a_mandate(self):
        old = u.parse(record(2, "2026-10-20"), TODAY)
        current = u.parse(record(2, AUDIT_STATUS="4"), TODAY)
        remain = u.parse(record(3, "2026-03-01"), TODAY)
        self.assertEqual(u.merge([old, remain], [current], TODAY)["rows"], [current, remain])
        for changes in [{"issuer": "乙公司"}, {"type": "ABS"}, {"updated": "2026-09-01"}, {"firms": []}]:
            with self.assertRaises(ValueError):
                u.merge([old], [{**current, **changes}], TODAY)

    def test_issuer_and_original_holder_must_match_exactly(self):
        orgs = {"a": {"kind": "listed", "full": "甲公司"}, "b": {"kind": "state", "full": "乙公司"}}
        rows = [
            u.parse(record(k, FULL_NAME=name, BOND_TYPE=kind), TODAY)
            for k, (name, kind) in enumerate(
                [
                    ("甲公司", "1"),
                    ("乙公司", "1"),
                    ("甲公司,乙公司", "2"),
                    ("甲公司", "2"),
                    ("甲公司子公司", "5"),
                ]
            )
        ]
        entries = u.assignments({"rows": rows}, orgs)
        self.assertEqual([r["role"] for r in entries], ["bond"] * 3 + ["abs"] * 3)
        self.assertTrue(all(r["org"] == "a" and not r["items"] for r in entries))
        self.assertTrue(entries[0]["proofs"][0][4].endswith(rows[0]["id"]))

    def test_explicit_prospectus_roles_dont_depend_on_name_order(self):
        book = u.read(u.ROOT / "collector/underwriting_seed.json")
        u.validate_book(book, TODAY)
        row = next(r for r in book["rows"] if r["id"] == u.HUAQIN)
        orgs = {"688281.SH": {"kind": "listed", "full": row["issuer"]}}
        entries = u.assignments({"rows": [{**row, "firms": list(reversed(row["firms"]))}]}, orgs)
        self.assertEqual({r["firm"]: r["role"] for r in entries}, u.SIGNERS)
        for r in entries:
            self.assertEqual(r["items"], ["s65af610ba0390e92"])
            self.assertEqual(r["proofs"][0][2], 10)
            self.assertEqual(r["proofs"][0][4], u.PROSPECTUS)
        with self.assertRaises(ValueError):
            u.validate({**row, "firms": ["其他证券"]}, TODAY)

    def test_region_mismatch_keeps_prior_book(self):
        row = u.parse(record(1), TODAY)
        old = {"asof": TODAY, "rows": [row]}
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(u, "WORK", Path(folder)),
            patch.object(u, "prior", return_value=old),
        ):
            with self.assertRaises(ValueError):
                u.collect(pages([record(2)]), TODAY)
            self.assertEqual(u.build(TODAY), old)
            u.collect(pages([record(1, AUDIT_STATUS="4")]), TODAY)
            self.assertEqual(u.build(TODAY)["rows"][0]["stage"], "通过")


if __name__ == "__main__":
    unittest.main()
