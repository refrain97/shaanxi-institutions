"""Source calendars, missed pages and evidence for subscriptions."""

import os
import unittest
from unittest.mock import patch

from collector import recovery, regional
from collector import state_news as news
from collector.base import START, month_rows, previous, soup
from collector.portfolio import REGISTERS

ORIGIN = "https://www.ca-ht.com/lists/14"


def markup(day, number, extra=""):
    return f"""<div class="xinwen-con"><h1>{day}</h1><h2><a href="/show/{number}">集团与甲公司签署协议</a></h2><p>实际会议日期为 2025-12-15</p></div>{extra}"""


def more(n):
    return f'<ul class="pagination"><a href="?page={n}">{n}</a></ul>'


class StateSources(unittest.TestCase):
    def test_retry_uses_validated_pages_in_memory_only_for_this_run(self):
        urls = []
        saved = {}

        def fetch(url, **_):
            urls.append(url)
            if url == ORIGIN:
                return markup("2026-05-25", 1, more(2))
            if len(urls) == 2:
                raise ConnectionError("interrupted")
            return markup("2026-02-05", 2)

        def attempt():
            return news.archive(
                "长安汇通", ORIGIN, regional.state_rows, begin=START, fetch=fetch, checked=saved
            )

        status = {}
        rows, n = recovery.retry(attempt, delay=0, record=status)
        self.assertEqual((len(rows), n), (2, 2))
        self.assertEqual(status, {"retried": 1, "recovered": 1})
        self.assertEqual(urls, [ORIGIN, ORIGIN + "?page=2", ORIGIN + "?page=2"])
        self.assertFalse(saved)
        attempt()
        self.assertEqual(urls[-2:], [ORIGIN, ORIGIN + "?page=2"])

    def test_page_with_invalid_navigation_is_not_cached(self):
        saved = {}
        with self.assertRaises(ValueError):
            news.archive(
                "长安汇通",
                ORIGIN,
                regional.state_rows,
                begin=START,
                fetch=lambda *a, **kw: markup("2026-09-08", 1, more(3).replace(">3<", ">2<")),
                checked=saved,
            )
        self.assertFalse(saved)

    def test_coal_group_both_columns_and_no_foreign_links(self):
        host = "https://www.shccig.com"
        urls = []

        def fetch(url, **_):
            urls.append(url)
            return f"""<div class="xinwen-list2"><ul>
                <li><a href="/Article/view?id={len(urls)}">子企业项目正式投产</a>2026-02-26</li>
                <li><a href="https://example.org/Article/view?id=30">某企业签约</a>2026-02-25</li>
                </ul></div>"""

        rows, n = news.archive("陕煤集团", host, regional.state_rows, begin=START, fetch=fetch)
        self.assertEqual((len(rows), n), (2, 2))
        self.assertTrue(all(h.startswith(host + "/Article/") for h in rows))
        self.assertEqual(
            urls, [host + "/index/Lists/index.html?id=14", host + "/index/Lists/index.html?id=15"]
        )

    def test_title_alone_cannot_turn_a_product_launch_into_an_ipo(self):
        for title in (
            "秦岭号华风专列西安首发",
            "陕西黄金首款投资银条重磅上市",
            "贸易公司举行师带徒结对签约仪式",
            "参加冬季运动会赞助企业签约仪式",
            "引导基金2026年投资管理工作专题会召开",
            "被投企业动态 | 甲公司完成首轮融资",
        ):
            self.assertIsNone(regional.state_kind(title), title)
        for title, kind in (
            ("发债15亿元，票面利率1.60%", "债务融资"),
            ("新增5年期绿色中期票据", "债务融资"),
            ("与邮储银行联合举办邮好债专场路演", "融资路演"),
            ("通过港交所上市聆讯", "企业融资"),
            ("持续增持省属国有上市公司股份", "持股变动"),
            ("旬邑200MW风电项目全容量并网", "项目进展"),
        ):
            self.assertEqual(regional.state_kind(title), kind)

    def test_issuer_stakes_are_distinct_from_partnership_shares(self):
        entries = REGISTERS[4]["events"]
        by_id = {row["id"]: row for row in entries}
        self.assertEqual(by_id["sxdp0410"]["product"]["number"], "SH8772")
        self.assertEqual(by_id["sxdp0415"]["product"]["number"], "SQS010")
        self.assertEqual(by_id["sxdp0410"]["story"], by_id["sxdp0415"]["story"])
        self.assertNotIn("shares", by_id["sxdp0410"])
        self.assertEqual(by_id["sxaet0415"]["kind"], "间接持股结构")
        self.assertEqual(by_id["sxsec0518"]["product"]["number"], "SASP39")
        self.assertEqual(by_id["sxsec0518"]["story"], by_id["sxsec0515"]["story"])
        self.assertEqual(by_id["sxsec0515"]["kind"], "投后动态")
        self.assertEqual(by_id["sxsec0518"]["kind"], "基金下投")
        self.assertEqual(by_id["sxqiy0615"]["product"]["number"], "SAKA27")
        capital = [e for e in entries if e.get("ticker") == "2335.HK"]
        self.assertEqual(sum(e["kind"] == "基金下投" for e in capital), 1)
        self.assertNotIn("product", next(e for e in capital if e["kind"] == "基金下投"))

    def test_one_verified_group_release_even_if_it_reappears_in_an_index(self):
        if previous().get("version", 0) < 10:
            return
        rows = list(month_rows("events"))
        for fragment in ("/show/1273", "/show/1269", "/show/1270", "/info/1012/3121.htm"):
            group = [e for e in rows if any(fragment in link[0] for link in e["links"])]
            self.assertEqual(len(group), 1, fragment)
        bids = [r for r in rows if r.get("ticker") == "603089.SH" and r["kind"] == "申购报价"]
        self.assertEqual({e["product"]["number"] for e in bids}, {"SBNL91", "SAYY47"})
        self.assertTrue(all("17 名" in e["body"] and not e.get("allocation") for e in bids))

    def test_disclosure_date_and_incremental_stop(self):
        raw = [
            markup("2026-12-09", 4, more(2)),
            markup("2026-12-01", 3, more(3)),
            markup("2026-01-10", 2, more(4)),
            markup("2025-12-15", 1),
        ]
        urls = []

        def fetch(url, **_):
            urls.append(url)
            return raw[len(urls) - 1]

        def collect(start):
            urls.clear()
            return news.archive("长安汇通", ORIGIN, regional.state_rows, begin=start, fetch=fetch)

        rows, n = collect("2026-12-04")
        self.assertEqual(n, 2)
        self.assertEqual(urls, [ORIGIN, ORIGIN + "?page=2"])
        self.assertEqual(rows["https://www.ca-ht.com/show/4"][1], "2026-12-09")
        rows, n = collect(START)
        self.assertEqual(n, 4)
        self.assertEqual(len(rows), 3)

    def test_no_empty_stale_or_repeated_index(self):
        for page in ("<p>维护</p>", markup("2025-09-18", 1), markup("2026-01-01", 2, more(2))):
            with self.assertRaises(ValueError):
                news.archive(
                    "长安汇通", ORIGIN, regional.state_rows, begin=START, fetch=lambda *a, **k: page
                )

    def test_partial_pinned_content_and_foreign_navigation(self):
        first = markup("2025-03-09", 7) + markup("2026-02-02", 8) + markup("2026-02-02", 9, more(2))

        def fetch(url, **kw):
            return first if url == ORIGIN else markup("2026-01-02", 10)

        docs, n = news.archive("长安汇通", ORIGIN, regional.state_rows, begin=START, fetch=fetch)
        self.assertEqual((len(docs), n), (3, 2))
        page = soup('<div class="pagination"><a href="https://other.invalid/?page=2">2</a></div>')
        with self.assertRaisesRegex(ValueError, "校验"):
            news.next_page("长安汇通", ORIGIN, ORIGIN, page, 2)

    def test_issuer_date_and_finance_pagination(self):
        p = soup(
            '<a href="/article/100"><div class="date"><div class="year">2026</div><div class="day">03-03</div></div><div class="title">基金设立</div><p>关联日 1 月 3 日</p></a>'
        )
        url = "https://www.sxigc.com/list/jituanyaowen"
        self.assertEqual(
            list(regional.state_rows("陕投集团", url, p)),
            [("基金设立", "2026-03-03", "https://www.sxigc.com/article/100")],
        )
        first = "https://www.sxcjtz.cn/zxzx/gsdt1.htm"
        self.assertEqual(
            news.next_page("陕财投", first, first, soup('<a href="gsdt1/31.htm">下页</a>'), 2),
            first[:-4] + "/31.htm",
        )
        with self.assertRaisesRegex(ValueError, "页码"):
            news.next_page("陕财投", first, first, soup('<a href="https://other.invalid/">下页</a>'), 2)

    @patch.dict(os.environ, {"ARCHIVE_SCAN": "0"})
    def test_catch_up_after_failed_run(self):
        state = {
            "reports": [
                dict(
                    name="长安汇通",
                    done=0,
                    total=1,
                    lastSuccess="2026-05-25T15:11:00+08:00",
                    time="2026-05-29T10:00:00+08:00",
                )
            ]
        }
        with patch("collector.state_news.previous", return_value=state):
            self.assertEqual(news.target_day("长安汇通"), "2026-05-18")
            with patch.dict(os.environ, {"ARCHIVE_SCAN": "1"}):
                self.assertEqual(news.target_day("长安汇通"), START)
            self.assertEqual(news.target_day("陕西有色"), START)

    def test_fund_trail_before_and_after_filing(self):
        book = REGISTERS[4]
        rounds = book["rounds"]
        self.assertEqual({v[0] for v in rounds["sxsolar0211"][1]}, {"SXY604", "SJX183"})
        self.assertTrue(all(v[1] == "原投资方" for v in rounds["sxsolar0723"][1]))
        if previous().get("version", 0) < 10:
            return
        rows = {e["id"]: e for e in month_rows("events")}
        anchor = rows["sxiat1216"]
        group = sorted(
            (e for e in rows.values() if e.get("story") == anchor["story"]), key=lambda r: r["date"]
        )
        self.assertEqual(
            [r["stage"] for r in group],
            ["母基金签约", "母基金备案", "审议子基金方案", "子基金备案", "A3 轮融资"],
        )
        self.assertEqual([e["product"]["number"] for e in group if e["kind"] == "基金下投"], ["SK8523"])
        self.assertEqual(rows["sxsolar0211"]["kind"], "基金下投")
        self.assertEqual(rows["sxsolar0723"]["kind"], "被投企业融资")
