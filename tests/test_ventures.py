import unittest

from collector import capital, ventures


class Crosspost(unittest.TestCase):
    def setUp(self):
        self.title = "西安示例技术有限公司完成天使轮融资"
        self.text = "西安财金科创天使基金已完成对西安示例技术有限公司的天使轮投资。"
        self.row = dict(title=self.title, content=self.text, publishDate="2026-01-01T17:00:00Z")

    def test_crossposts_on_final_page(self):
        rows = [dict(self.row, id=i, publishDate="2025-11-25T02:00:00Z") for i in range(10)]
        rows[0].update(self.row)
        rows[-1].update(self.row)
        calls = []

        def feed(url, **kw):
            if url.endswith("list"):
                page = kw["params"]["pageNum"]
                return dict(
                    code=200, data=dict(pageNum=page, total=len(rows), list=rows[(page - 1) * 8 : page * 8])
                )
            calls.append(url)
            return dict(code=200, data=rows[int(url.split("/")[-1])])

        posts, _, _ = ventures.financing(feed)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["kind"], "基金下投")
        self.assertEqual(posts[0]["date"], "2026-01-02")
        rows[-1]["id"] = 0
        with self.assertRaises(ValueError):
            list(ventures.archive(feed))

    def test_proposed_round_is_not_completed(self):
        for prefix in ("拟", "计划", "若", "尚未", "预计", "意向", "如果"):
            with self.subTest(prefix=prefix):
                row, _ = ventures.identify("2026-01-01", self.title, prefix + self.text, "test")
                self.assertIsNone(row)
        row, _ = ventures.identify("2026-01-01", self.title, "由天使基金投资的" + self.title, "test")
        self.assertEqual(row["kind"], "被投企业融资")

    def test_capital_company_name_and_date(self):
        title = "陕投资本成长基金完成对示例技术投资"
        lead = "近日，西安示例技术有限公司宣布完成天使轮融资。本轮融资由陕投资本成长基金领投。"
        text = f'<div class="ar_title"><h3>{title}</h3><span class="time">06 2026.03</span></div><div class="ar_article">{lead}</div>'

        def read(raw, stamp="2026-03-06"):
            return capital.investment(raw, stamp, title, capital.BASE + "500.html")

        row = read(text)
        self.assertEqual(row["target"], "西安示例技术有限公司")
        self.assertEqual(row["stage"], "领投")
        self.assertNotIn("product", row)
        self.assertIsNone(read(text.replace("宣布完成", "拟完成")))
        self.assertIsNone(read(text.replace("西安示例技术", "西安其他")))
        with self.assertRaises(ValueError):
            read(text, "2026-03-07")

    def test_directory_repetition_does_not_report_success(self):
        records = [
            f'<a href="/article/{i}"><span class="date">2026-02-26</span><b class="title">项目开工</b></a>'
            for i in range(5)
        ]

        def page(url):
            return "<title>工作动态</title>" + "".join(records)

        with self.assertRaisesRegex(ValueError, "翻页"):
            capital.archive(page, ["gongzuodongtai"], "2026-01-01", True)
        records.pop()
        with self.assertRaisesRegex(ValueError, "条数"):
            capital.archive(page, ["gongzuodongtai"], "2026-01-01", True)
