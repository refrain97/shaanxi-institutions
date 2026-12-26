import datetime as dt
import unittest

from collector.base import CN, DATA, ROOT, month_rows, read
from collector.build import dedup, reviewed, valid_url
from collector.excerpts import text_pick
from collector.funds import filing, manager, paged
from collector.listed import cn_rows
from collector.topics import classify
from collector.verify import verify


def millis(d):
    return int(dt.datetime.fromisoformat(d).replace(tzinfo=CN).timestamp() * 1000)


class Collection(unittest.TestCase):
    def test_fund_paging(self):
        def respond(url, params, json, **kw):
            i = params["page"]
            return dict(
                number=i, totalPages=2, totalElements=2, last=i == 1, content=[dict(id=str(i + 10))]
            )

        self.assertEqual(len(paged("fund", {}, respond)), 2)

        def repeat(*args, **kw):
            r = respond(*args, **kw)
            r["content"][0]["id"] = "10"
            return r

        with self.assertRaises(ValueError):
            paged("fund", {}, repeat)
        with self.assertRaises(ValueError):
            paged("fund", {}, lambda *args, **kw: {})

    def test_no_false_empty(self):
        def empty(*args, **kw):
            return {"number": 0, "totalPages": 0, "totalElements": 0, "content": []}

        self.assertEqual(paged("fund", {}, empty), [])
        with self.assertRaises(ValueError):
            paged("fund", {}, lambda *a, **kw: dict(empty(), totalElements=4))

    def test_fund_identity(self):
        m = dict(code="P1000001", mid="8888")
        row = dict(
            id=1122,
            managersInfo=[dict(managerId=8888)],
            fundName="甲",
            fundNo="ABC123",
            putOnRecordDate=millis("2026-02-04"),
            establishDate=millis("2026-01-30"),
        )
        self.assertEqual(filing(row, m, "2026-01-01")["date"], "2026-02-04")
        with self.assertRaises(ValueError):
            filing(row, dict(m, mid="888"), "2026-01-01")
        with self.assertRaises(ValueError):
            filing(row, m, "2026-02-05")
        with self.assertRaises(ValueError):
            filing(dict(row, establishDate=millis("2026-03-01")), m, "2026-01-01")

    def test_regional_match(self):
        row = dict(
            primaryInvestType="私募股权、创业投资基金管理人",
            registerNo="P1000001",
            id=567,
            managerName="机构",
        )
        self.assertEqual(manager(dict(row, officeProvince="陕西省"))["kind"], "pe")
        with self.assertRaises(ValueError):
            manager(dict(row, registerProvince="山西省"))
        self.assertEqual(
            manager(dict(row, registerProvince="陕西省", officeProvince="陕西省"))["scope"],
            "陕西注册及办公",
        )

    def test_issuer(self):
        item = dict(
            secCode="600001",
            orgId="org",
            announcementTime=millis("2026-01-04"),
            announcementTitle="增持计划公告",
            announcementId="1234",
            adjunctUrl="finalpage/2026-01-04/1234.PDF",
        )

        def query(row, n=1):
            return cn_rows(
                [dict(code="600001.SH", issuer="org")],
                "2026-01-01",
                "2026-01-06",
                lambda *a, **kw: dict(totalAnnouncement=n, hasMore=False, announcements=[row]),
            )

        self.assertEqual(query(item)[0][1], "600001.SH")
        for r in [
            dict(item, orgId="other"),
            dict(item, announcementTime=millis("2026-01-07")),
            dict(item, adjunctUrl="../incorrect.pdf"),
        ]:
            with self.assertRaises(ValueError):
                query(r)
        with self.assertRaises(ValueError):
            query(item, n=2)

    def test_negative_examples(self):
        for title in [
            "本次交易不构成重大资产重组的公告",
            "筹划发行股份购买资产的法律意见",
            "股东无减持计划的声明",
            "关于公司为子公司提供担保的公告",
            "关于股份回购前十名股东情况的公告",
            "关于首次公开发行股票募集资金使用完毕及募集资金专项账户注销完成的公告",
            "关于不涉及股份回购的公告",
            "关于增持计划的专项核查意见",
            "董事会关于本次交易前12个月内购买、出售资产的说明",
        ]:
            with self.subTest(title=title):
                self.assertEqual(classify(title), "")

    def test_positives(self):
        for title, kind in [
            ("关于拟收购资产的公告", "并购重组"),
            ("发行股份及支付现金购买资产的预案", "并购重组"),
            ("关于减少注册资本暨回购股份的公告", "股份回购"),
            ("关于股东减持股份预披露公告", "减持"),
            ("回购注销部分限制性股票的公告", "股权激励"),
            ("关于闲置募集资金现金管理到期赎回的公告", "现金管理"),
            ("首次公开发行限售股份上市流通公告", "限售解禁"),
            ("关于控股股东协议转让股份的提示性公告", "股份转让"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(classify(title), kind)

    def test_quotes_require_identity(self):
        t = "证券代码：600001。公司本次拟使用闲置资金购买产品，额度不超过人民币两千万元。"
        self.assertTrue(text_pick([t], "600001", "现金管理"))
        self.assertIsNone(text_pick([t], "600002", "现金管理"))

    def test_same_day_separate_items(self):
        row = dict(
            org="a",
            date="2026-01-04",
            level="原文核读",
            title="武汉项目",
            links=[["https://example.org/file.pdf", "资料"]],
            kind="项目融资",
            id="a",
        )
        other = dict(row, title="合肥项目", id="b")
        copy = dict(row, title="合肥项目原文标题", id="c", level="公告标题")
        self.assertEqual(len(dedup([copy, row, other], {"a": {"kind": "listed"}})), 2)

    def test_untrusted_links(self):
        for value in [
            "file:///private",
            "javascript:alert(1)",
            "https://user:pass@example.org/",
            "https://example.org/?token=xx",
        ]:
            self.assertFalse(valid_url(value))

    @unittest.skipUnless((DATA / "index.json").is_file(), "仅在载入发布数据时执行")
    def test_snapshot(self):
        verify()
        docs = {r[0]: r for r in month_rows("docs")}
        review = reviewed(docs)
        self.assertEqual(len(review), len(read(ROOT / "collector/reviewed.json")))


if __name__ == "__main__":
    unittest.main()
