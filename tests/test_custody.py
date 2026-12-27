import unittest
from unittest.mock import patch

from collector import custody
from collector.base import TODAY, shift
from collector.funds import FUND


class Register(unittest.TestCase):
    def setUp(self):
        self.orgs = {
            "P001": {"name": "示例基金管理有限公司", "kind": "sec"},
            "P002": {"name": "创投", "kind": "pe"},
        }
        self.day = shift(TODAY, -90)
        self.e = dict(
            id="f9999",
            number="SX0001",
            org="P001",
            title="示例证券投资基金",
            kind="产品备案",
            dateType="备案日",
            date=self.day,
            body="公示托管人：甲证券。",
            links=[[FUND + "9999.html", "协会公示"]],
        )
        self.x = custody.securities([self.e], self.orgs)[0]
        self.table = {
            "基金名称：": self.e["title"],
            "基金编号": self.e["number"],
            "备案时间": self.day,
            "基金管理人名称": self.orgs["P001"]["name"],
            "基金类型": "私募证券投资基金",
            "托管人名称": "甲证券",
        }

    def test_only_securities(self):
        e = self.e
        subset = [dict(e, org="P002"), dict(e, kind="持股披露"), e]
        self.assertEqual(custody.securities(subset, self.orgs), [self.x])
        custody.validate([self.x], subset, self.orgs, {self.day[:7]: {"sec": 1}}, TODAY)
        with self.assertRaises(ValueError):
            custody.validate([self.x], subset, self.orgs, {self.day[:7]: {"sec": 2}}, TODAY)
        for mutations in (
            [e, e],
            [dict(e, dateType="登记日")],
            [dict(e, links=[[FUND + "1234.html", "错误"]])],
            [dict(e, custodian="乙证券")],
        ):
            with self.assertRaises(ValueError):
                custody.securities(mutations, self.orgs)
        self.assertEqual(custody.custodian({"custodian": "无托管"}), "")
        self.assertEqual(custody.custodian({"body": "公示托管人：甲证券。"}), "甲证券")

    def test_field_agreement(self):
        org = self.orgs[self.e["org"]]
        self.assertTrue(custody.confirmed(self.x, org, self.table))
        for k in self.table:
            self.assertFalse(custody.confirmed(self.x, org, {**self.table, k: "错误"}))

    def test_recheck_if_old_or_changed(self):
        def apply(cached, mismatched=False, failed=False):
            with (
                patch.object(custody, "read", side_effect=[cached, self.orgs]),
                patch.object(
                    custody, "grab", side_effect=OSError if failed else None, return_value=b"html"
                ) as src,
                patch.object(custody, "table", return_value={} if mismatched else self.table),
            ):
                row = custody.proof([self.x.copy()], self.orgs)[0]
                return row, src.call_count

        row, n = apply([])
        self.assertEqual((row["checked"], n), (TODAY, 1))
        self.assertEqual(apply([row])[1], 0)
        old = dict(row, checked=shift(TODAY, -60))
        self.assertEqual(apply([old])[1], 1)
        self.assertEqual(apply([old], failed=True)[0]["checked"], old["checked"])
        changed, n = apply([dict(row, custodian="另一家")], True)
        self.assertTrue(changed["pending"])
        self.assertNotIn("checked", changed)
        self.assertNotIn("checked", apply([], failed=True)[0])


if __name__ == "__main__":
    unittest.main()
