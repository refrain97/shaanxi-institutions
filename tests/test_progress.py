import unittest
from unittest.mock import patch

from collector import progress, scan


def doc(i):
    return [
        "c" + str(i),
        "600000.SH",
        "2026-12-26",
        "关于使用闲置募集资金进行现金管理的公告",
        f"https://static.cninfo.com.cn/finalpage/2026-12-26/{i}.PDF",
    ]


class Calendar(unittest.TestCase):
    def test_transient_different_from_ambiguous(self):
        prev = progress.update(
            {}, {"c8888": {"error": "Timeout"}, "c8889": {"error": "未定位可靠段落"}}, "2026-12-20", 1
        )
        self.assertTrue(progress.due(prev["c8888"], "2026-12-21", 1))
        self.assertFalse(progress.due(prev["c8889"], "2026-12-21", 1))
        self.assertTrue(progress.due(prev["c8889"], "2026-12-21", 2))
        self.assertTrue(progress.due(prev["c8889"], "2026-12-21", 1, True))
        new = progress.update(prev, {"c8888": {"reading": {}}}, "2026-12-21", 1)
        self.assertEqual(set(new), {"c8889"})

    def test_repeat_only_when_due(self):
        rows = [doc(1010), doc(1011)]
        prior = [dict(id=r[0], links=[[r[4], r[3]]], kind="现金管理", level="公告标题") for r in rows]
        recent = progress.update({}, {"c1011": {"error": "未定位可靠段落"}}, "2026-12-25", scan.VERSION)
        batch = scan.incremental(
            prior, rows, rows + [doc(1012), doc(1013)], {"c1012"}, recent, "2026-12-27"
        )
        self.assertEqual({v[0] for v in batch}, {"c1010", "c1013"})
        self.assertEqual({v[-1] for v in batch}, {"现金管理"})
        prior[0]["level"] = "正文摘录"
        self.assertEqual(scan.incremental(prior, rows, rows, set(), recent, "2026-12-27"), [])

    def test_retry_one_unavailable(self):
        cases = [doc(3456) + ["现金管理"], doc(3457) + ["现金管理"]]
        calls = []

        def run(row):
            calls.append(row[0])
            if row[0] == "c3457":
                return {"error": "未定位可靠段落"}
            if len(calls) == 1:
                return {"error": "ReadTimeout"}
            return {"reading": {"body": "示例"}}

        stats = {}
        with patch.object(scan, "fetch_record", run):
            answers = scan.harvest(cases, jobs=1, pause=0, stats=stats)
        self.assertEqual(calls, ["c3456", "c3457", "c3456"])
        self.assertEqual(stats, dict(retried=1, recovered=1))
        self.assertIn("reading", answers["c3456"])

    def test_only_public_pending(self):
        orgs = {"x": {"kind": "listed"}}
        es = [dict(id="c1000", org="x", level="公告标题")]
        state = progress.ledger(es, {"c2222": ["无关", 1, "2026-12-20", 1]}, orgs)
        self.assertEqual(list(state["queue"]), ["c1000"])
        progress.verify(state, es, orgs, "2026-12-26")
        state["listed"]["公告标题"] += 1
        with self.assertRaises(ValueError):
            progress.verify(state, es, orgs, "2026-12-26")
