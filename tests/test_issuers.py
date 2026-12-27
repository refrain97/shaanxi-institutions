import unittest
from copy import deepcopy

from collector import associated, university
from collector.base import DATA, month_rows, previous, read
from collector.portfolio import check_anchor
from collector.topics import classify
from collector.tracks import supporting_files
from collector.verify import reviewed_coverage


class IssuerEvidence(unittest.TestCase):
    def test_auction_beyond_keyword_and_no_false_repurchase(self):
        for title, expected in (
            ("关于控股股东所持部分股份拟被拍卖的提示性公告", "司法处置与冻结"),
            ("关于一致行动人竞拍控股股东股份进展暨重新拍卖公告", "司法处置与冻结"),
            ("关于公司预重整债权申报的公告", "破产重整"),
            ("关于法院同意公司在重整期间继续经营及自行管理财产和营业事务的公告", "破产重整"),
            ("关于收到撤诉裁定的公告", "诉讼仲裁"),
            ("关于股权回购进展公告", "股权回购"),
            ("关于清算注销控股子公司的进展公告", "清算注销"),
            ("关于发行股份购买资产部分股份解除限售的提示性公告", "限售解禁"),
            ("关于未涉及重整债权申报的公告", ""),
            ("关于拍卖闲置设备的公告", ""),
            ("关于股东不存在司法冻结的公告", ""),
        ):
            self.assertEqual(classify(title), expected, title)

    def test_attachments_require_matching_date_and_issuer(self):
        item = dict(org="A", date="2026-04-24", id="c1225171019", links=[])
        ref = "c1225170969"
        docs = {ref: [ref, "B", "2026-04-24", "报告书", "https://example.org/report.pdf"]}
        with self.assertRaises(ValueError):
            supporting_files(item, docs)
        docs[ref][1:3] = ["A", "2026-04-25"]
        with self.assertRaises(ValueError):
            supporting_files(item, docs)
        docs[ref][2] = item["date"]
        supporting_files(item, docs)
        supporting_files(item, docs)
        self.assertEqual(len(item["links"]), 1)

    @unittest.skipUnless((DATA / "index.json").exists(), "需载入正式数据")
    def test_different_courts_are_separate_and_derivative_doc_is_indexed(self):
        if previous()["version"] < 4:
            self.skipTest("旧版快照待升级")
        rows = list(month_rows("events"))
        by_id = {r["id"]: r for r in rows}
        docs = {r[0]: r for r in month_rows("docs")}
        bank = by_id["scb38bdf5d85e6b73"]
        cinema = by_id["s26975469e75e19b0"]
        self.assertIn("上海浦东", bank["story"])
        self.assertIn("西安雁塔", cinema["story"])
        self.assertEqual(bank["story"], by_id["ob10d8e5e77385752"]["story"])
        self.assertEqual(cinema["story"], by_id["c1225658424"]["story"])
        self.assertNotEqual(by_id["c1225358854"]["story"], by_id["c1225538581"]["story"])
        self.assertEqual(by_id["c1225392075"]["story"], by_id["c1225420081"]["story"])
        self.assertEqual(by_id["c1225686802"]["alsoCovers"], by_id["c1225729419"]["story"])
        self.assertNotEqual(by_id["c1225686802"]["story"], by_id["c1225729419"]["story"])
        self.assertNotIn("c1225680705", by_id)
        self.assertIn(docs["c1225680705"][4], [p[0] for p in by_id["c1225680704"]["links"]])
        plan = by_id["h12452744"]
        self.assertIn("2026-12-27", dict(plan["dates"]))
        self.assertEqual(plan["source"], "披露易")
        self.assertEqual(plan["date"], "2026-12-14")
        altered = deepcopy(plan)
        altered["dates"][0][0] = "2026-12-30"
        with self.assertRaises(ValueError):
            reviewed_coverage(rows + [altered], docs)

    def test_same_code_different_target(self):
        k = "600683.SH"
        header = "证券代码：600683 证券简称：示例。"
        text = "正在筹划收购西安奇芯光电科技有限公司股权。"
        self.assertIsNone(associated.locate(k, [header + "公司筹划收购其他企业股权。"]))
        self.assertIsNone(associated.locate(k, [header.replace("600683", "600682") + text]))
        self.assertIsNone(associated.locate(k, [header + "西安奇芯光电科技有限公司就补贴作出说明。"]))
        self.assertEqual(associated.locate(k, [header, text]), 2)
        prior = dict(org="issuer", stage="终止", date="2026-07-12", story="旧交易")
        item = ["c123", k, "2026-08-30", "关于收购股权的进展公告", "https://example.com/123.pdf"]
        self.assertNotIn("story", associated.link(item, prior, [header, text]))
        prior["stage"] = "筹划中"
        self.assertEqual(associated.link(item, prior, [header, text])["story"], prior["story"])

    def test_campus_financing(self):
        raw = "陕西甲乙丙科技有限公司完成数千万元天使轮融资。"
        item, name = university.reported("999", "完成数千万元天使轮融资", "2026-07-11", raw)
        self.assertEqual(name, "陕西甲乙丙科技有限公司")
        self.assertEqual(item["kind"], "股权融资")
        self.assertNotIn("pe", item["tags"])
        self.assertIsNone(university.reported("999", "完成融资", "2026-07-11", raw.replace("陕西", "山西")))
        self.assertIsNone(
            university.reported("999", "计划融资", "2026-07-11", raw.replace("完成", "拟完成"))
        )
        with self.assertRaises(ValueError):
            university.reported("25781", "测试", "2026-07-09", "陕西御风翱翔科技有限责任公司宣布融资。")
        image, name = university.reported("26681", "欧卡智舶完成C轮融资", "2026-09-24", "")
        self.assertEqual(image["level"], "官方目录")

    @unittest.skipUnless((DATA / "index.json").exists(), "需载入正式数据")
    def test_links_survive(self):
        if not any(r["name"] == associated.TOPIC for r in previous()["reports"]):
            return
        events = list(month_rows("events"))
        orgs = read(DATA / "orgs.json")
        by_id = {r["id"]: r for r in events}
        self.assertGreaterEqual(by_id["sdd8cbcde5831e946"]["steps"], 15)
        self.assertGreaterEqual(by_id["c1225676449"]["steps"], 8)
        self.assertEqual(by_id["n25781"]["kind"], "基金下投")
        self.assertEqual(by_id["n26681"]["story"], by_id["n23561"]["story"])
        self.assertEqual(by_id["n26191"]["kind"], "股权融资")
        self.assertIn("casstar", by_id["n25781"]["related"])
        self.assertGreaterEqual(len([e for e in events if e["org"] == "casstar"]), 47)
        self.assertGreaterEqual(len([e for e in events if e.get("product")]), 4)
        self.assertFalse(any(e.get("date") == "2025-09-16" for e in events))
        for e in events:
            check_anchor(e, orgs, previous()["version"])
