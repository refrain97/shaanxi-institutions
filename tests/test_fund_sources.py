"""Public fund registers, investment roles, distinct transactions and cross-source joins."""

import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from collector import local_funds as local
from collector import refresh, regional
from collector.base import DATA, month_rows, previous, read
from collector.build import dedup, source_history
from collector.portfolio import check_anchor
from collector.positions import FILE, describe
from collector.topics import classify


class PublicSources(unittest.TestCase):
    def test_regional_registration_and_dispatch(self):
        sections = regional.public_sections()
        names = [k for k, _, _ in sections]
        self.assertEqual(len(set(names)), len(sections))
        self.assertGreaterEqual(len(sections), 28)
        self.assertTrue(all(url.startswith("https://") and callable(fn) for _, url, fn in sections))
        self.assertTrue(
            {"中基协 · 陕西关联备案", "中基协 · 券商私募子公司", "省政府投资引导基金"} <= set(names)
        )
        with (
            patch.object(
                regional,
                "public_sections",
                return_value=[(k, u, lambda: ([], {}, "测试来源")) for k, u, _ in sections],
            ),
            patch.object(regional, "write") as out,
            patch("builtins.print"),
        ):
            regional.run()
        value = out.call_args.args[1]
        self.assertEqual([r["name"] for r in value["reports"]], names)
        self.assertTrue(all(r["done"] == 1 for r in value["reports"]))

    def test_refresh_does_not_hide_programming_errors(self):
        def broken():
            raise AttributeError("source missing")

        with self.assertRaises(AttributeError):
            refresh.one(SimpleNamespace(__name__="regional", run=broken))

    def test_location(self):
        yes = [
            "陕西科技股权投资合伙企业（有限合伙）",
            "某创业投资基金（西安）合伙企业（有限合伙）",
            "科技成果转化基金(陕 西)合伙企业（有限合伙）",
            "西咸科技投资合伙企业（有限合伙）",
        ]
        no = [
            "武汉中科投资合伙企业（有限合伙）",
            "雄安康养合伙企业（有限合伙）",
            "陕西某某私募证券投资基金",
            "西藏西安科技合伙企业（有限合伙）",
            "山西安泰投资合伙企业(有限合伙)",
        ]
        for name in yes:
            self.assertTrue(local.linked(name), name)
        for name in no:
            self.assertFalse(local.linked(name), name)

    def test_broker_pagination(self):
        zero = dict(totalElements=0, totalPages=0, number=0, last=True, content=[])
        self.assertEqual(local.fetch("subfund", {}, lambda *a, **kw: zero), [])
        a = dict(totalElements=2, totalPages=2, number=0, last=False, content=[dict(productId="1")])
        b = dict(a, number=1, last=True, content=[dict(productId="2")])

        def run(*pages):
            return local.fetch("subfund", {}, lambda u, **kw: pages[kw["params"]["page"]])

        self.assertEqual(len(run(a, b)), 2)
        for bad in [
            dict(b, number=0),
            dict(b, content=a["content"]),
            dict(b, totalElements=1),
            dict(b, content=[]),
            dict(b, totalPages=3),
        ]:
            with self.assertRaises(ValueError):
                run(a, bad)

    def test_check_both_registers(self):
        r = dict(
            title="西安某创投基金（有限合伙）",
            date="2026-02-02",
            number="F12345",
            links=[["https://example.com", ""]],
        )
        fields = {
            "产品名称": "西安某创投基金(有限合伙)",
            "产品编码": "F12345",
            "管理人名称": "甲公司",
            "备案日期": r["date"],
            "基金类型": "创业投资基金",
        }
        with (
            patch.object(local, "grab", return_value=b""),
            patch.object(local, "table", return_value=fields),
        ):
            local.check_product(r, "甲公司", True)
            with self.assertRaises(ValueError):
                local.check_product(r, "乙公司", True)
            with self.assertRaises(ValueError):
                local.check_product(r, "甲公司", False)
            fields["基金类型"] = "私募证券投资基金"
            with self.assertRaises(ValueError):
                local.check_product(r, "甲公司", True)

    def test_prefer_local_record(self):
        reg = dict(
            org="regional23",
            number="F12345",
            date="2026-03-05",
            title="科创基金",
            kind="陕西关联备案",
            level="公示字段",
            links=[["https://example.com/one", "来源"]],
            tags=["pe"],
            id="first",
        )
        own = dict(reg, org="P111111", kind="产品备案", id="second")
        orgs = {"regional23": {"kind": "source"}, "P111111": {"kind": "pe"}}
        for source in ([reg, own], [own, reg]):
            self.assertEqual([x["id"] for x in dedup(source, orgs)], ["second"])

    def test_old_investment_not_new_action(self):
        for t, cat in [
            ("关于与专业投资机构共同投资的公告", "对外投资"),
            ("关于全资子公司增资扩股及放弃优先认购权的公告", "股权增资"),
            ("关于受让参股公司股权暨与关联方共同投资的公告", "资产交易"),
            ("关于控股股东股份解除冻结的公告", "司法处置与冻结"),
            ("关于涉及诉讼及仲裁的进展公告", "诉讼仲裁"),
            ("关于股份解除质押及再质押的公告", "股份质押"),
            ("关于签订金融服务框架协议暨关联交易的公告", "金融服务协议"),
            ("关于对外投资暨关联交易的核查意见", ""),
            ("关于修订对外投资管理办法的公告", ""),
            ("关于不存在重大诉讼或仲裁的公告", ""),
            ("关于为子公司提供担保的公告", ""),
            ("对外投资管理制度", ""),
        ]:
            self.assertEqual(classify(t), cat, t)

    def test_last_success_not_last_attempt(self):
        first = dict(name="机构", time="2026-03-05", total=2, done=2)
        missed = dict(first, time="2026-03-08", done=1)
        current = source_history([missed], [first])
        self.assertEqual(current[0]["lastSuccess"], first["time"])
        again = source_history([dict(missed, time="2026-03-12", done=0)], current)
        self.assertEqual(again[0]["lastSuccess"], first["time"])

    @unittest.skipUnless((DATA / "index.json").exists(), "需加载正式站数据")
    def test_multiple_sources_do_not_double_count_financing(self):
        events = {row["id"]: row for row in month_rows("events")}
        if "sxdfbd5c2560f75b0e" not in events:
            return
        notice = events["sxdfbd5c2560f75b0e"]
        filing = events["f2603261747104014"]
        self.assertEqual(notice["kind"], "基金认缴")
        self.assertEqual(notice["story"], filing["story"])
        self.assertEqual(filing["number"], notice["product"]["number"])
        self.assertEqual(events["r955d875bc607d5a0"]["kind"], "先投后股")
        self.assertEqual(events["p36cd1fa20817ecc5"]["story"], events["sx3bc0c61573cbdaf0"]["story"])
        self.assertNotEqual(events["sxbe9fcb0454be7dd8"]["story"], events["sx3bc0c61573cbdaf0"]["story"])
        self.assertEqual(
            {
                x["date"][:7]
                for x in events.values()
                if x["kind"] == "基金下投" and x["date"].startswith("2026-")
            },
            {f"2026-{n:02}" for n in range(1, 13)},
        )
        self.assertIn("oe977127f8b49f239", events["c1225401842"]["related"])

    def test_position_facts(self):
        records = read(FILE)
        for allocation in [True, False]:
            sample = next(s for s in records["observations"] if bool(s.get("amount")) == allocation)
            fund = records["funds"][sample["fund"]]
            orgs = {fund[1]: dict(kind="pe", mid=fund[2])}

            def make(changes):
                return describe(dict(sample, **changes), records["issuers"], orgs, {})

            row = make({})
            self.assertEqual(row["kind"], "定增获配" if allocation else "持股披露")
            self.assertEqual("recordDate" in row, not allocation)
            for changes in [dict(shares=-7), dict(shares=True), dict(shares=0), dict(asOf="2100-01-01")]:
                with self.assertRaises(ValueError):
                    make(changes)
            if allocation:
                with self.assertRaises(ValueError):
                    make(dict(amount="12"))
            orgs[fund[1]]["mid"] = "unknown"
            with self.assertRaises(ValueError):
                make({})

    @unittest.skipUnless((DATA / "index.json").exists(), "需加载正式站数据")
    def test_round_links(self):
        if previous()["version"] < 3:
            return
        rows = {e["id"]: e for e in month_rows("events")}
        orgs = read(DATA / "orgs.json")
        w = rows["c1225719981"]
        z = rows["c1225563342"]
        self.assertNotEqual(w["story"], z["story"])
        self.assertEqual(w["story"], rows["o1ee498a9fa865aaa"]["story"])
        self.assertGreaterEqual(w["steps"], 4)
        self.assertGreaterEqual(z["steps"], 3)
        self.assertEqual(len(w["participants"]), 4)
        self.assertEqual([x["manager"] for x in w["participants"] if x["number"] == "SB6666"], ["P1034063"])
        self.assertEqual(
            sum(1 for e in rows.values() if e.get("story") == w["story"] and e["kind"] == "基金下投"), 1
        )
        self.assertNotEqual(rows["c1225401842"]["kind"], "基金下投")
        self.assertEqual(len(rows["c1225401842"]["participants"]), 9 if previous()["version"] >= 8 else 6)
        self.assertGreaterEqual(rows["sxf96f4102fc9b9edc"]["steps"], 5)
        with self.assertRaises(ValueError):
            bad = deepcopy(w)
            bad["participants"][0]["pct"] = "10.00%"
            check_anchor(bad, orgs)
