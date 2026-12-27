"""Regression tests for the 2026 backfill and chronology."""

import unittest
from collections import Counter

from collector.base import DATA, START, month_rows, previous, read
from collector.build import metrics
from collector.funds import reconcile
from collector.investments import STARS, investment_role, star_page
from collector.procurement import convert, license_timeline
from collector.tracks import connect


class PublicHistory(unittest.TestCase):
    def test_publisher_chain_is_private_to_read_and_removed(self):
        from pathlib import Path
        from unittest.mock import patch

        import requests

        from collector.investments import stars

        seen = []

        def page(url, *, verify, allow_redirects):
            self.assertEqual(url, STARS)
            self.assertFalse(allow_redirects)
            seen.append(Path(verify))
            bundle = seen[0].read_bytes()
            defaults = Path(requests.certs.where()).read_bytes()
            self.assertTrue(bundle.startswith(defaults))
            extra = bundle[len(defaults) :]
            self.assertEqual(extra.count(b"-----BEGIN CERTIFICATE-----"), 2)
            self.assertNotIn(b"PRIVATE KEY", extra)
            return '<a href="/news/a"><h2 class="title">中科创星领投「甲」</h2><span class="time">2026-01-06</span></a>'.encode()

        with patch("collector.investments.grab", side_effect=page):
            rows, _, _ = stars()
        self.assertEqual(len(rows), 1)
        self.assertFalse(seen[0].exists())

    def test_absent_directory_does_not_deactivate(self):
        old = {"P1000001": dict(kind="pe", name="管理人", scope="陕西办公", asof="2026-01-01")}
        self.assertEqual(reconcile({}, old, False), old)
        archived = reconcile({}, old, True)
        self.assertTrue(archived["P1000001"]["stale"])
        self.assertNotIn("stale", old["P1000001"])

    def test_issuer_roles(self):
        groups = [
            ("中科创星天使轮领投「甲公司」", "基金下投"),
            ("中科创星天使轮项目「乙公司」完成数千万元Pre-A轮融资", "被投企业融资"),
            ("中科创星投资企业「甲公司」获得奖项", ""),
            ("投资机构参加融资路演", ""),
            ("中科创星投资企业「丙」完成年度交付", ""),
            ("中科创星投资企业入选年度名单", ""),
        ]
        for title, want in groups:
            self.assertEqual(investment_role(title), want, title)

    def test_no_admin_link(self):
        data = '<a href="/wp-admin/post-new.php"><h2 class="title">中科创星天使轮投资「甲」</h2><span class="time">2026-01-06</span></a>'
        _, rows, _ = star_page(data.encode(), STARS)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0]["links"]), 1)
        self.assertEqual(rows[0]["links"][0][0], STARS)

    def test_bidding(self):
        r = dict(
            id="abcdef",
            province="610000",
            publishTime="2026-04-01",
            title="陕西某单位选聘公司债券承销商招标公告",
            url="/information/deal/html/a/610000/9002/20260401/abcdef.html",
            informationTypeText="交易公告",
            businessTypeText="其他",
        )
        e = convert(r)
        self.assertEqual(e["kind"], "金融招采")
        self.assertIsNone(convert(dict(r, title="县医院建设地方政府专项债券项目施工招标")))
        self.assertIsNone(convert(dict(r, title="40%股权转让竞价003", businessTypeText="国有产权")))
        with self.assertRaises(ValueError):
            convert(dict(r, province="140000"))
        with self.assertRaises(ValueError):
            convert(dict(r, url="https://example.com/abcdef.html"))
        dupe = dict(
            e,
            source="陕西交易目录",
            links=[["https://www.sxggzyjy.cn/", "交易公告"]],
            title="[招标公告]" + r["title"],
        )
        changed = dict(e, date="2026-05-03", id="unique")
        grouped = license_timeline([dupe, e, changed])
        self.assertEqual(len(grouped), 2)
        self.assertEqual(len(grouped[0]["links"]), 2)

    def test_reconcile_application_time(self):
        org = {"kind": "sec", "name": "管理人"}
        source = dict(
            org="P1000000",
            id="x",
            kind="变更办理状态",
            date="2026-12-24",
            title="12月17日提交的申请退回补正",
        )
        a = connect(source, org)
        b = connect(dict(source, date="2026-12-17", kind="变更申请", title="主体变更"), org)
        self.assertEqual(a["story"], b["story"])

    def test_custody_not_investment(self):
        orgs = {"A": {"kind": "pe"}, "B": {"kind": "sec", "stale": True}}
        rows = [
            dict(org="A", kind="产品备案", date="2026-01-02", tags=["pe"]),
            dict(org="B", kind="产品备案", date="2026-01-07", tags=["sec"]),
            dict(org="A", kind="基金下投", date="2026-01-08", tags=["pe"]),
            dict(org="A", kind="被投企业融资", date="2026-01-23", tags=["pe", "ipo"]),
        ]
        self.assertEqual(
            metrics(rows, orgs)["2026-01"],
            {"pe": 1, "sec": 1, "secHistory": 1, "invest": 1, "portfolio": 1},
        )

    @unittest.skipUnless((DATA / "index.json").exists(), "需加载正式站数据")
    def test_historical_year(self):
        if previous()["version"] < 2:
            return
        records = list(month_rows("events"))
        orgs = read(DATA / "orgs.json")
        codes = Counter(x["number"] for x in records if x["kind"] == "产品备案")
        self.assertTrue(all(codes[k] == 1 for k in ["SBEK76", "SAVM06", "SANG03", "SBPM56"]))
        for kind in ("sec", "pe"):
            seen = {
                r["date"][:7] for r in records if r["kind"] == "产品备案" and orgs[r["org"]]["kind"] == kind
            }
            self.assertTrue({f"2026-{m:02d}" for m in range(1, 13)} <= seen)
        ht = [e for e in records if e.get("story") == "华天科技 · 华羿微电"]
        self.assertGreaterEqual(len(ht), 11)
        self.assertTrue(
            {"同意注册", "标的已过户", "配套股份上市安排", "过渡期审计"} <= set(e.get("stage") for e in ht)
        )
        self.assertTrue(
            any(e.get("stage") == "终止" and e.get("story") == "金利华电 · 中科西光" for e in records)
        )
        self.assertNotIn(
            "1225419258", " ".join(e["links"][0][0] for e in records if "奇芯光电" in e["title"])
        )
        self.assertTrue(all(e["date"] >= START for e in records))


if __name__ == "__main__":
    unittest.main()
