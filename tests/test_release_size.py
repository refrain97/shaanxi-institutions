import tempfile
import unittest
from pathlib import Path

from collector.base import data_revisions, read, write
from collector.runtime import monthly_bytes, record_sizes


class PublishedFiles(unittest.TestCase):
    def test_unchanged_history_reuses_its_url(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            write(folder / "index.json", {"at": "2026-12-25"})
            write(folder / "events-2026-01.json", ["备案"])
            write(folder / "docs-2026-12.json", ["公告甲"])
            first = data_revisions(folder)
            self.assertEqual(set(first), {"events-2026-01", "docs-2026-12"})
            write(folder / "index.json", {"at": "2026-12-27", "revisions": first})
            write(folder / "events-2026-01.json", ["备案"])
            self.assertEqual(first, data_revisions(folder))
            write(folder / "docs-2026-12.json", ["公告乙"])
            second = data_revisions(folder)
            self.assertEqual(first["events-2026-01"], second["events-2026-01"])
            self.assertNotEqual(first["docs-2026-12"], second["docs-2026-12"])

    def test_changes_and_final_size_include_the_index(self):
        with tempfile.TemporaryDirectory() as root:
            site = Path(root)
            data = site / "data"
            (site / "app.js").write_text("/* 机构 */", encoding="utf-8")
            (site / ".DS_Store").write_bytes(b"not for upload")
            write(data / "events-2026-01.json", ["陕西"])
            write(data / "docs-2026-01.json", ["公告"])
            write(data / "recent.json", ["陕西"])
            for value, sign in ((["陕西", "增资"], 1), ([], -1), ([], 0)):
                before = monthly_bytes(data)
                write(data / "events-2026-01.json", value)
                write(data / "recent.json", value)
                metrics = {}
                record_sizes(data, {"runs": [metrics], "note": "好" * 313}, metrics, before)
                actual = sum(p.stat().st_size for p in data.glob("*.json"))
                self.assertEqual(metrics, read(data / "index.json")["runs"][0])
                self.assertEqual(metrics["siteBytes"], actual + (site / "app.js").stat().st_size)
                self.assertEqual(metrics["dataBytes"], actual)
                self.assertEqual(metrics["monthlyDelta"], monthly_bytes(data) - before)
                self.assertEqual(sign, (metrics["monthlyDelta"] > 0) - (metrics["monthlyDelta"] < 0))
