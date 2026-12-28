"""Delivery dates must survive years, changed coverage and repeated publication."""

import unittest
from collector import signals


def item(sid, date="2026-01-05"):
    return dict(id=sid, org="000610.SZ", date=date, lane="deals", kind="重整", title="重整进度")


class Bulletin(unittest.TestCase):
    def test_initial_import_uses_the_preceding_register_not_the_deploy_day(self):
        row = item("earlier")
        new = item("late", "2026-01-04")
        first = signals.compile_signals([row, new], "2026-12-28", baseline=[row])
        self.assertEqual([r[4] for r in first], ["2026-01-05", "2026-12-28"])
        self.assertEqual(first, signals.compile_signals([row, new], "2027-03-01", first))
        signals.verify_signals(first, [row, new], "2027-03-01")

    def test_new_and_revised_items_are_delivered_once(self):
        a, b, c = item("a"), item("b"), item("c")
        old = signals.compile_signals([a, b], "2026-12-26")
        revised = {**b, "note": "公司已更新实施方案"}
        new = signals.compile_signals([a, revised, c], "2026-12-28", old)
        self.assertEqual(new[0], old[0])
        self.assertNotEqual(new[1][5], old[1][5])
        self.assertEqual(new[1][4], new[2][4])
        self.assertEqual(new[2][4], "2026-12-28")
        self.assertEqual(new, signals.compile_signals([a, revised, c], "2026-12-29", new))

    def test_finding_a_provider_reopens_a_case_but_more_citations_do_not(self):
        row = item("first")
        before = signals.compile_signals([row], "2026-01-05")
        role = dict(tier="mandate", role="reorg", firm="甲证券", items=["first"])
        checked = signals.compile_signals([row], "2026-12-09", before, partners=[role])
        self.assertNotEqual(before[0][-1], checked[0][-1])
        more = [{**role, "proofs": [["later"]]}, {**role, "tier": "review", "role": "check"}]
        self.assertEqual(checked, signals.compile_signals([row], "2026-12-10", checked, partners=more))
        signals.verify_signals(checked, [row], "2026-12-10", more)

    def test_edited_delivery_date_and_wrong_company_are_rejected(self):
        row = item("a")
        data = signals.compile_signals([row], "2026-12-28")
        for field, value in [(4, "2027-01-01"), (4, "2026-01-02"), (1, "000001.SZ"), (5, "bad")]:
            copy = data[0][:]
            copy[field] = value
            with self.assertRaises(ValueError):
                signals.verify_signals([copy], [row], "2026-12-28")
        with self.assertRaises(ValueError):
            signals.verify_signals(data * 2, [row, row], "2026-12-28")

    def test_keyword_delivery_deduplicates_only_one_unambiguous_primary_source(self):
        r = item("one")
        d = ["c10001", r["org"], r["date"], r["title"], "https://example.org/a.PDF"]
        e = {**r, "links": [[d[-1], "", ""], ["https://example.org/b.pdf", "", ""]]}
        secondary = ["c10002", *d[1:-1], "https://example.org/b.pdf"]
        docs = {d[0]: d, secondary[0]: secondary}
        baseline = signals.document_watch(docs, [r], [e], "2026-12-28", {secondary[0]: secondary}, {})
        self.assertEqual(baseline["also"], {d[0]: "one"})
        self.assertEqual(baseline["late"][d[0]][:2], ["2026-01", "2026-12-28"])
        self.assertEqual(
            baseline, signals.document_watch(docs, [r], [e], "2027-01-02", docs, baseline["late"])
        )
        another = {**e, "id": "two"}
        self.assertEqual(
            signals.document_watch(docs, [r, another], [e, another], "2026-12-28", docs, {})["also"], {}
        )
        other_org = {**e, "org": "000001.SZ"}
        self.assertEqual(
            signals.document_watch(docs, [other_org], [other_org], "2026-12-28", docs, {})["also"], {}
        )

    def test_updated_original_title_receives_a_new_version(self):
        prior = ["c10001", "000610.SZ", "2026-01-01", "第一稿", "https://example.org/a.PDF"]
        docs = {"c10001": [*prior[:3], "修订稿", prior[-1]]}
        saved = signals.document_watch(docs, [], [], "2026-02-12", {"c10001": prior}, {})
        self.assertEqual(saved["late"]["c10001"][1], "2026-02-12")
        saved["late"]["c10001"][2] = "bad"
        with self.assertRaises(ValueError):
            signals.document_watch(docs, [], [], "2026-02-12", docs, saved["late"])
