import unittest
from copy import deepcopy
from unittest.mock import patch

from collector import dockets, listing_flow, oversight, procurement
from collector.portfolio import ANCHORS, product


class Dockets(unittest.TestCase):
    def test_relative_timestamp_requires_one_dated_result_for_the_same_title_and_manager(self):
        key = "c" * 32
        expected = ("", "陕西示例有限公司招募", "陕西示例有限公司管理人")
        calls = []

        def fetch(term, request, *, start, end):
            self.assertEqual(start, end)
            calls.append(start)
            return {key: expected} if start == "2026-12-29" else {}

        with (
            patch.object(dockets, "TODAY", "2026-12-29"),
            patch.object(dockets, "results", side_effect=fetch),
        ):
            cache = {}
            for _ in range(2):
                self.assertEqual(dockets.confirmed_day("西安", key, expected, None, cache), "2026-12-29")
            self.assertEqual(calls, ["2026-12-29", "2026-12-28"])
        for response in [
            {},
            {key: expected},
            {key: ("", "其他公告", expected[2])},
            {key: ("", expected[1], "其他管理人")},
        ]:
            with patch.object(dockets, "results", return_value=response), self.assertRaises(ValueError):
                dockets.confirmed_day("西安", key, expected, None, {})

    def test_relative_time_does_not_override_a_conflicting_absolute_date(self):
        title = "西安示例有限公司招募"
        html = f'<div id="detail_content"><span id="cbt" title="{title}"></span></div><div class="detail_top_con">公开时间：44分钟前 公开人：示例管理人 报名截止时间：2027-01-28 18:00</div>'
        with self.assertRaises(ValueError):
            dockets.detail(html, title, "2026-12-29")
        self.assertEqual(dockets.detail(html, title, "2026-12-29", confirmed=True), "2026-12-29")
        with self.assertRaises(ValueError):
            dockets.detail(html.replace("44分钟前", "2026-12-28"), title, "2026-12-29", confirmed=True)
        self.assertEqual(dockets.registration(html, "2026-12-29"), [["2027-01-28", "报名截止 18:00"]])
        with self.assertRaises(ValueError):
            dockets.registration(html, "2027-01-29")
        for bad in [
            html.replace("报名截止时间", "其他时间"),
            html.replace("18:00", "25:08"),
            html.replace('class="detail_top_con"', ""),
        ]:
            self.assertFalse(dockets.registration(bad, "2026-12-29"))

    def test_relative_publication_across_midnight_only_exports_the_recruitment_fields(self):
        key = "d" * 32
        title = "西安示例有限公司破产重整招募投资人"

        def fake(url, **kw):
            if url == dockets.identity(key):
                return f'<div id="detail_content"><i id="cbt" title="{title}"></i></div><div class="detail_top_con">公开时间：2小时前 公开人：公司管理人 联系人：内部测试 报名截止时间：2027-01-20 12:15</div>'
            q = kw["data"]
            found = q["start"] != "2026-12-29"
            line = (
                f'<li class="clearfix"><div class="cbt"><a href="pcgg/ggxq?id={key}" title="{title}"></a></div>'
                '<div class="center">西安示例有限公司管理人</div><span class="date">2小时前</span></li>'
            )
            return f'<div class="caseList"><div class="in_all"><span>{int(found)}</span></div>{line if found else ""}</div>'

        with (
            patch.object(dockets, "TODAY", "2026-12-29"),
            patch.object(dockets, "TERMS", ["西安"]),
            patch.object(dockets, "KNOWN", {}),
        ):
            rows, orgs, _ = dockets.collect(fake)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["date"], "2026-12-28")
        self.assertEqual(rows[0]["level"], "公示字段")
        self.assertEqual(rows[0]["dates"], [["2027-01-20", "报名截止 12:15"]])
        self.assertNotIn("内部测试", str((rows, orgs)))

    def test_detail_must_confirm_date_and_case(self):
        title = "陕西示例有限公司重整投资人招募"
        text = f'<div id="detail_content"><span id="cbt" title="{title}"></span></div><div class="detail_top_con">公开时间：2026-01-13</div>'
        self.assertEqual(dockets.detail(text, "（2026）陕01破申2号" + title, ""), "2026-01-13")
        with self.assertRaises(ValueError):
            dockets.detail(text, title, "2026-01-14")
        with self.assertRaises(ValueError):
            dockets.detail(text, "其他公司", "")
        with self.assertRaisesRegex(ValueError, "日程"):
            dockets.make(
                "a" * 32,
                "2026-01-13",
                title,
                "陕西示例有限公司",
                "招募",
                "核对",
                dates=[["2026-01-12", "截止"]],
            )

    def test_repeat_and_missing_page_rejected(self):
        def response(total):
            card = (
                '<li class="clearfix"><div class="cbt"><a href="pcgg/ggxq?id='
                + "a" * 32
                + '" title="陕西示例有限公司招募"></a></div><div class="center">管理人</div><div class="date">今天</div></li>'
            )
            return lambda *a, **kw: (
                f'<div class="caseList"><div class="in_all"><span>{total}</span></div>'
                + card * 2
                + "</div>"
            )

        for n in [2, 3]:
            with self.assertRaises(ValueError):
                dockets.results("陕西", response(n))


class Regulator(unittest.TestCase):
    def test_cross_column_identity(self):
        r = dict(
            manuscriptId=7200123,
            publishedTimeStr="2026-01-08",
            title="公司公开事项",
            url="/shaanxi/c104628/c7200123/content.shtml",
            content="文书",
        )
        entry = deepcopy(r)

        def payload(*args, **kw):
            return dict(channelName="主动公开", data=dict(page=1, total=2, results=[r, entry]))

        self.assertEqual(len(oversight.archive(payload)), 1)
        entry["title"] = "发生变更"
        with self.assertRaisesRegex(ValueError, "跨栏目"):
            oversight.archive(payload)

    def test_individual_not_attributed_to_institution(self):
        def assess(who):
            return oversight.new_entity(
                dict(title="关于对" + who + "采取出具警示函措施的决定", content=who + "收到出具警示函")
            )

        self.assertEqual(assess("陕西示例有限公司")["stage"], "警示函")
        self.assertIsNone(assess("陕西示例有限公司原任高管李某"))
        self.assertIsNone(assess("张某"))

    def test_shares_not_percent_or_lots(self):
        code = "SZP128"
        fund = ANCHORS[code][0]
        title = "投资项目全流通备案公示"
        text = f"<title>{title}</title><table><tr><td>序号</td><td>股东名称</td><td>申请全流通股数（股）</td></tr><tr><td>3</td><td>{fund}</td><td>3,685,500</td></tr></table>"

        def parse(raw, day="2026-01-03"):
            return listing_flow.annex(raw, title, day)

        self.assertEqual(parse(text), [[code, 3, 3685500]])
        self.assertFalse(parse(text.replace("（股）", "（万股）")))
        self.assertFalse(parse(text.replace(fund, fund[:6])))
        self.assertFalse(parse(text, "2020-01-01"))
        with self.assertRaises(ValueError):
            parse(text.replace("3,685,500", "36%"))
        with self.assertRaises(ValueError):
            parse(text.replace(title, "另一份通知书"))
        with self.assertRaises(ValueError):
            listing_flow.relation(code, 3, 0)

    def test_registration_is_distinct_from_member(self):
        self.assertIn("/subfund/", product("SABM82")["url"])
        self.assertIn("/fund/", product("SBJD47")["url"])


class Deals(unittest.TestCase):
    @staticmethod
    def entry():
        key = "0061" + "a" * 32
        return procurement.convert(
            dict(
                province="610000",
                id=key,
                publishTime="2026-01-13",
                title="陕西示例有限公司全部股权转让",
                url=procurement.GG + "information/deal/html/a/610000/" + key + ".html",
                informationTypeText="交易结果",
                businessTypeText="国有产权",
            )
        )

    def source(self, amount, buyer="陕西示例科技有限公司"):
        title = self.entry()["title"]
        rows = [
            ("项目编号", "AB-2012"),
            ("项目名称", title),
            ("受让方名称", buyer),
            ("成交金额", amount),
            ("评估值", "8,000,000元 人民币"),
        ]
        table = "".join(f"<tr><th>{a}</th><td>{b}</td></tr>" for a, b in rows)
        return f'<h4 class="h4_o">{title}</h4><p class="p_o">2026-01-13</p><div id="mycontent"><table class="detail_Table">{table}</table></div>'

    def test_result_excludes_assessment_and_malformed_amount(self):
        for amount in ["1,000万元 人民币", "1,00元 人民币", "0元 人民币", "1,000元 人民币"]:
            row = self.entry()
            procurement.supplement(row, self.source(amount))
            self.assertNotIn("8,000,000", row["body"])
            self.assertEqual("成交金额为 1,000元" in row["body"], amount == "1,000元 人民币")
        blank = self.entry()
        procurement.supplement(blank, self.source("元", "/"))
        self.assertIn("未列明", blank["body"])
        with self.assertRaises(ValueError):
            procurement.supplement(self.entry(), self.source("元").replace("01-13", "01-14"))
        protected = self.entry()
        procurement.supplement(protected, self.source("1元 人民币", "张某"))
        self.assertEqual(protected["level"], "官方目录")

    @patch("collector.recovery.time.sleep")
    def test_previously_failed_detail_survives_window(self, _):
        row = self.entry()
        old = {row["id"]: row}
        calls = []

        def read(url, **kw):
            calls.append(url)
            if len(calls) < 4:
                raise TimeoutError()
            return self.source("1,020元 人民币")

        failed = procurement.details({}, old, read)
        self.assertLess(failed["done"], failed["total"])
        self.assertEqual(len(row["links"]), 1)
        current = {}
        totals = procurement.details(current, old, read)
        self.assertEqual(totals["recovered"], 1)
        self.assertEqual(current[row["id"]]["level"], "公示字段")
        self.assertIn("/html/b/", calls[0])
        self.assertEqual(len(calls), 4)

    def test_catalogue_amount_and_service_price_are_distinct(self):
        row = self.entry()
        title = "某公司债券承销服务采购中标结果公示"
        row.update(title=title, kind="金融招采", stage="成交公示")
        body = (
            self.source("元")
            .replace(self.entry()["title"], title)
            .replace("<table", "中标人：西安示例证券有限公司中标价格：195.708034万元；发行额20亿元<table")
        )
        procurement.supplement(row, body)
        self.assertIn("195.708034万元", row["body"])
        self.assertNotIn("20亿元", row["body"])
