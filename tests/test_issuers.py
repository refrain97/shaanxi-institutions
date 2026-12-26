import unittest

from collector import associated, university
from collector.base import DATA, month_rows, previous, read
from collector.portfolio import check_anchor


class IssuerEvidence(unittest.TestCase):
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
        self.assertIsNone(
            university.reported("999", "完成融资", "2026-07-11", raw.replace("陕西", "山西"))
        )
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
            check_anchor(e, orgs)
