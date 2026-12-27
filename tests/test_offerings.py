"""National primary offering documents are evidence candidates, not new holdings."""

import datetime as dt
import os
import unittest
from unittest.mock import patch

from collector import offerings, scan
from collector.base import CN as TZ


def sample(
    when="2026-01-02", ident="12345678", code="688813", title="甲公司首次公开发行股票科创板上市公告书"
):
    return dict(
        secCode=code,
        announcementId=ident,
        announcementTime=int(dt.datetime.fromisoformat(when).replace(tzinfo=TZ).timestamp() * 1000),
        announcementTitle=title,
        adjunctUrl=f"finalpage/{when}/{ident}.PDF",
    )


def results(arr, more=False, total=None):
    return dict(totalAnnouncement=len(arr) if total is None else total, hasMore=more, announcements=arr)


def listings(word):
    if word == "招股说明书":
        return {}
    return offerings.pages(word, request=lambda *a, **k: results([sample()]))


class Offerings(unittest.TestCase):
    def test_title_exclusions_and_two_markets(self):
        for title in (
            "发行情况报告书披露的提示性公告",
            "首次公开发行股票并上市网下初步配售结果公告（更新前）",
            "H股招股说明书",
            "可转换公司债券上市公告书",
            "发行股份购买资产新增股份上市公告书摘要",
            "证券股份有限公司关于甲公司发行情况报告书的核查意见",
            "招股说明书（更正公告）",
        ):
            self.assertFalse(offerings.type_of(title), title)
        for title, kind in [
            ("向不特定合格投资者公开发行股票并在北京证券交易所上市公告书", "新股上市"),
            ("招股说明书（更正后）", "招股说明书"),
            ("首次公开发行股票并上市网下初步配售结果公告", "新股配售"),
            ("公司向特定对象发行A股股票上市公告书", "非公开发行"),
            ("发行股份购买资产实施情况暨新增股份上市公告书", "并购换股"),
        ]:
            self.assertEqual(offerings.type_of(title), kind)
        self.assertEqual(offerings.security("920312"), "920312.BJ")
        self.assertEqual(offerings.security("301011"), "301011.SZ")
        self.assertFalse(offerings.security("875266"))

    def test_inconsistent_number_requeries_disjoint_days(self):
        left = sample("2026-01-01", "123400")
        right = sample("2026-01-02", "123401")

        def api(_, data):
            start, end = data["seDate"].split("~")
            if start == end:
                return results([left if start.endswith("01") else right])
            return (
                results([right], True, total=2) if data["pageNum"] == 1 else results([left], False, total=5)
            )

        rows = offerings.pages("上市公告书", "2026-01-01", "2026-01-02", api)
        self.assertEqual(sorted(rows), [("688813", "123400"), ("688813", "123401")])
        with self.assertRaisesRegex(ValueError, "条数"):
            offerings.pages(
                "上市公告书", "2026-01-02", "2026-01-02", lambda *a, **kw: results([right], total=2)
            )

    def test_crosscheck_and_identity(self):
        docs = offerings.queue(fetch=listings)
        self.assertEqual(len(docs), 1)
        r = docs[0]
        self.assertTrue(offerings.trusted(r))
        for field, value in (
            (0, "c123"),
            (1, "688813.SZ"),
            (2, "2025-12-31"),
            (4, r[4] + "?download"),
            (4, r[4].replace(".cn/", ".cn.invalid/")),
            (5, "招股说明书"),
        ):
            broken = r.copy()
            broken[field] = value
            self.assertFalse(offerings.trusted(broken))

        def by_issuer(batch, start, end):
            self.assertEqual(batch, [dict(code="688813.SH", issuer="firm")])
            self.assertEqual(start, "2026-01-01")
            self.assertEqual(end, "2026-01-02")
            return [
                [
                    "c12345679",
                    "688813.SH",
                    "2026-01-01",
                    "甲公司首次公开发行股票招股说明书",
                    offerings.CN + "finalpage/2026-01-01/12345679.PDF",
                ]
            ]

        found = offerings.prospectuses(listings, {"688813": "firm"}, by_issuer)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][-1], "招股说明书")

    @patch.dict(os.environ, {"ISSUE_REVIEW": "offers", "FUND_REFERENCES": "1"})
    def test_only_private_draft(self):
        with patch("collector.references.review") as run:
            scan.draft()
        run.assert_called_once_with(market="offers")
