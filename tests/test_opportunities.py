"""Public stages, source identity, dates and multi-year continuity."""

import unittest
from unittest.mock import patch

from collector import (
    bidsources,
    issuer_bids,
    mandates,
    maturities,
    opportunities,
    procurement,
    topics,
)
from collector.base import read


def notice(key, day, title, stage, **more):
    return dict(
        id=key,
        org="tender",
        kind="金融招采",
        date=day,
        title=title,
        stage=stage,
        source="采购方",
        level="官方目录",
        links=[["https://example.org/" + key, title]],
        tags=["tender"],
        **more,
    )


class Opportunities(unittest.TestCase):
    def test_operating_notices_keep_primary_sources_and_business_stage(self):
        for title, kind in (
            ("关于“隆22转债”付息的公告", "债券兑付与付息"),
            ("关于2027年度投资计划的公告", "年度投资计划"),
            ("关于部分募投项目延期的公告", "募投项目进展"),
            ("控股股东终止通过公开征集方式转让部分公司股份的公告", "股份转让"),
            ("某证券关于募投项目延期的核查意见", ""),
            ("律师事务所关于2027年度投资计划的法律意见书", ""),
        ):
            self.assertEqual(topics.classify(title), kind)
        phase = opportunities.phase
        self.assertEqual(
            phase("plans", "拟审议", "预算", "年度投资计划", "尚需股东会审议通过"), "potential"
        )
        self.assertEqual(phase("plans", "调整通过", "预算", "年度投资计划"), "live")
        self.assertEqual(phase("plans", "", "研发项目延期", "募投项目进展"), "live")
        self.assertEqual(phase("shareholders", "", "终止公开征集转让", "股份转让"), "closed")
        self.assertNotEqual(phase("shareholders", "", "拟终止公开征集转让", "股份转让"), "closed")

    def test_bond_trustee_requires_the_exact_disclosure(self):
        proofs = [
            ["a", "2026-03-09", 5, "债券甲", "https://example.org/a"],
            ["b", "2026-03-12", 2, "债券乙", "https://example.org/b"],
        ]
        registered = dict(firm="甲证券", role="trustee", tier="mandate", items=[], proofs=proofs)
        table = opportunities.appointment_index({"rows": [registered]})
        roles = {"trustee": "债券受托管理人"}
        self.assertEqual(
            opportunities.appointments({"date": "2026-03-15", "id": "a"}, table, roles),
            [["债券受托管理人", "甲证券", "2026-03-09", 5, "https://example.org/a"]],
        )
        self.assertFalse(opportunities.appointments({"date": "2026-03-15", "id": "c"}, table, roles))

    def test_phases_distinguish_steps_from_completed_business(self):
        for lane, step, title, phase in (
            ("deals", "筹划中", "拟出售股权，尚未签约", "potential"),
            ("deals", "重新论证通过", "继续推进股权收购", "live"),
            ("deals", "审计评估中", "拟收购 100% 股权", "live"),
            ("deals", "完成转增登记", "重整转增股本登记完成", "live"),
            ("deals", "完成交割并收到转让款，价款待调整", "已交割，最终价款仍可调整", "live"),
            ("deals", "工商变更完成", "股权交易完成", "closed"),
            ("deals", "董事会决定终止", "决定终止本次交易", "closed"),
            ("employees", "拟作废未归属部分", "部分限制性股票拟作废", "live"),
            ("employees", "行权条件成就", "激励计划第二期行权", "live"),
            ("employees", "本期计划结束", "激励计划实施完毕", "closed"),
            ("buyback", "回购完成", "本期回购实施结果", "closed"),
            ("buyback", "首次成交", "回购计划首次实施", "live"),
            ("buyback", "拟实施", "拟回购股份", "potential"),
            ("buyback", "尚未完成", "回购尚未完成", "potential"),
            ("shareholders", "减持计划终止", "股东终止减持计划", "closed"),
            ("shareholders", "减持结果", "减持股份结果公告", "closed"),
            ("cash", "已赎回，拟继续购买", "收回本金，拟续作", "live"),
            ("debt", "同意注册", "公司债获同意注册，拟择机发行", "live"),
            ("debt", "筹划", "公司拟注册科创债", "potential"),
            ("debt", "", "本期短期融资券兑付完成", "closed"),
            ("debt", "", "本期可转债即将进入转股期", "live"),
            ("funding", "天使轮", "完成天使轮融资", "closed"),
            ("funding", "融资线索", "新一轮融资待核", "potential"),
            ("tender", "中标公示", "公布中标结果", "closed"),
            ("tender", "采购意向", "发行承销商采购计划", "potential"),
            ("tender", "候选人公示", "招标公告", "live"),
        ):
            with self.subTest(title=title):
                self.assertEqual(opportunities.phase(lane, step, title, "发行"), phase)

    def test_do_not_convert_bank_loan_into_bond_mandate(self):
        pick = lambda kind, title: opportunities.lane_for(dict(kind=kind, tags=["ipo"], title=title), {})
        self.assertEqual(pick("债务融资", "拟向银行借款 8 亿元"), "")
        self.assertEqual(pick("债务融资", "拟申请发行中期票据"), "debt")
        self.assertEqual(pick("再融资", "股东会通过 CMBS 发行方案"), "debt")
        self.assertEqual(pick("项目融资", "新建工业厂房"), "")
        self.assertEqual(pick("产品备案", "产品编号已公示"), "product")

    def test_registered_broker_proof_requires_role_item_and_publication_day(self):
        firms = [
            dict(
                firm="甲证券",
                role="ma",
                tier="mandate",
                items=["a"],
                proofs=[["p", "2026-03-09", 4, "文件", "https://example.org/a"]],
            ),
            dict(firm="乙证券", role="opinion", tier="support", items=["a"], proofs=[]),
        ]
        table = opportunities.appointment_index({"rows": firms})
        roles = {"ma": "独立财务顾问"}

        def look(day, key="a"):
            return opportunities.appointments({"date": day, "id": key}, table, roles)

        self.assertFalse(look("2026-03-08"))
        self.assertFalse(look("2026-03-10", "b"))
        self.assertEqual(
            look("2026-03-09"), [["独立财务顾问", "甲证券", "2026-03-09", 4, "https://example.org/a"]]
        )

    def test_project_identity_and_january_are_independent_of_archive_cut(self):
        name = "陕西某集团有限公司2026年非公开公司债券主承销商选聘项目"
        for text in ("招标公告", "更正公告", "中标候选人公示", "中标结果公告"):
            self.assertEqual(
                mandates.named_procurement(name + text),
                "陕西某集团有限公司 · 2026年非公开公司债券主承销商选聘项目",
            )
        self.assertFalse(mandates.named_procurement("陕西某集团有限公司公司债主承销商招标公告"))
        self.assertNotEqual(
            mandates.named_procurement(name + "二次招标公告"), mandates.named_procurement(name + "招标公告")
        )
        unlinked = notice("e", "2027-01-04", "某集团发行债券承销商选聘招标公告", "招标公告")
        rows = procurement.license_timeline(
            [
                notice(
                    "a",
                    "2026-12-16",
                    name + "招标公告",
                    "招标公告",
                    dates=[["2027-01-15", "原公告投标截止 09:00"]],
                ),
                notice("b", "2027-01-02", name + "更正公告", "更正"),
                notice("c", "2027-01-03", name + "中标候选人公示", "候选人公示"),
                notice("d", "2027-01-04", name.replace("2026", "2027") + "招标公告", "招标公告"),
                unlinked,
                dict(unlinked, id="f", title="某集团发行债券承销商公开招标公告"),
            ]
        )
        board = dict(rows=[], lanes={})
        partners = dict(rows=[], roles={})
        work = opportunities.indexes(rows, {"tender": {"kind": "source"}}, board, partners, "2027-01-05")
        self.assertEqual([r["id"] for r in work["work-2026.json"]], ["a"])
        index = {r["id"]: r for r in work["work-2027.json"]}
        self.assertEqual(len(index), 6)
        self.assertEqual(len({index[i]["key"] for i in "abc"}), 1)
        self.assertNotEqual(index["a"]["key"], index["d"]["key"])
        self.assertNotEqual(index["e"]["key"], index["f"]["key"])
        self.assertIn("a", {r["id"] for r in work["morning.json"]["rows"]})

    def test_dates_are_not_interchangeable(self):
        published = "2026-12-18"
        get = mandates.obtain_time
        self.assertIsNone(get("文件获取时间：2026年12月19日09时30分", published))
        self.assertIsNone(get("开标时间：2026年12月19日09时30分", published))
        self.assertEqual(
            get("获取招标文件时间：2026年12月19日09时30分至2026年12月22日17时00分", published),
            ("2026-12-22", "17:00"),
        )
        self.assertIsNone(
            get(
                "购买文件截止时间：2026年12月22日17时00分；获取文件截止时间：2026年12月23日17时00分",
                published,
            )
        )
        record = notice("b", published, "主承销商招标公告", "招标公告")
        text = "获取文件截止时间：2026-12-22 17:00:00 投标文件递交截止时间：2027-01-08 09:30:00"
        mandates.terms(record, text)
        self.assertEqual(
            record["dates"],
            [["2026-12-22", "原公告获取文件截止 17:00"], ["2027-01-08", "原公告投标截止 09:30"]],
        )
        changed = notice("c", published, "主承销商更正公告", "更正")
        mandates.terms(changed, text + "。更正为投标文件递交截止时间：2027-01-11 09:30")
        self.assertEqual(changed["dates"], [["2027-01-11", "更正后投标截止 09:30"]])
        changed.pop("dates")
        mandates.terms(changed, text + "。其他要求不变。")
        self.assertNotIn("dates", changed)
        item = next(dict(a) for a in issuer_bids.REPORTS if a["id"] == "bid-ly-1215")
        item.pop("submit")
        self.assertEqual(
            issuer_bids.reviewed([item])[0]["dates"], [["2026-12-21", "原公告获取文件截止 17:00"]]
        )

    def test_cross_year_history_and_official_links(self):
        records = {e["id"]: e for e in issuer_bids.reviewed()}
        self.assertEqual(records["bid-fx-0123"]["story"], bidsources.WEST)
        self.assertEqual(records["bid-yl-0924"]["stage"], "候选人公示")
        self.assertIn("20251231/", bidsources.WEST_FIRST)
        final = notice(
            "g00615daee154df314bf0b7ddfe7b1b05d479",
            "2026-01-27",
            "陕西西咸新区沣西发展集团有限公司发行海外债结果",
            "中标公示",
        )
        bidsources.enrich([final])
        self.assertEqual(final["story"], records["bid-fx-0123"]["story"])
        early = notice(
            "g0061e9c9925719c3424a80aebb22ef527239",
            "2026-09-01",
            "陕西榆林能源集团有限公司发行债券选聘承销商招标公告",
            "招标公告",
        )
        bidsources.enrich([early])
        bidsources.enrich([early])
        self.assertEqual(len(early["links"]), 2)
        self.assertEqual(early["dates"][0][0], "2026-09-08")
        self.assertEqual(early["dates"][1][0], "2026-09-23")

    def test_procurement_directories_do_not_publish_unrelated_work(self):
        item = """<form id="gform" action="/exp/sigc/bidPlanPage.do"><input id="pageno" value="1">
        <ul class="stzb_notlist"><li><dt><a href="javascript:toView('SN202601001');">公司债主承销商采购计划</a></dt><span>发布日期：2026-01-09</span></li>
        <li><dt><a href="javascript:toView('SN202601002');">公司债发行法律顾问采购计划</a></dt><span>发布日期：2026-01-09</span></li></ul></form>
        <script>var totalCount = '2'</script>""".encode()
        hits, n = bidsources.plan_list(item, 0)
        self.assertEqual(n, 2)
        self.assertEqual(
            hits,
            [
                (
                    "公司债主承销商采购计划",
                    bidsources.ORIGIN + "/ggInfo.do?typ=5&pkid=SN202601001",
                    "2026-01-09",
                )
            ],
        )
        with self.assertRaises(ValueError):
            bidsources.plan_list(item, 0, 2)
        with self.assertRaises(ValueError):
            bidsources.plan_list(item, 1)
        item = '<title>陕西省采购招标有限责任公司</title><li><a href="/portal/notice/detail/id/9911.html" title="发行债券承销商选聘招标公告"></a><span>2026-12-15</span></li>'.encode()
        self.assertEqual(bidsources.agency_list(item)[0][0], "2026-12-15")
        with self.assertRaises(ValueError):
            bidsources.agency_list(b"<title>503</title>")


class Maturities(unittest.TestCase):
    def test_calendar_and_evidence(self):
        self.assertEqual(maturities.add_months("2026-12-31", 2), "2027-02-28")
        self.assertEqual(maturities.add_months("2027-08-31", 6), "2028-02-29")
        self.assertEqual(maturities.add_months("2026-12-29", 6), "2027-06-29")
        book = read(maturities.FILE)
        maturities.validate_book(book, "2026-12-29")
        self.assertGreater(len({r["issuer"] for r in book["rows"]}), 20)
        row = next(r for r in book["rows"] if r["name"] == "26西安高新CP001")
        self.assertEqual(
            (row["issuer"], row["due"], row["value"]), ("西安高新控股有限公司", "2027-01-20", "5")
        )
        with self.assertRaises(ValueError):
            maturities.validate(dict(row, url="https://example.org/202601/"))
        with self.assertRaises(ValueError):
            maturities.validate_book(dict(book, rows=book["rows"] + [row]), "2026-12-29")

    def test_exchange_requires_full_issuer_and_original_amount(self):
        r = dict(
            BOND_CODE="152474",
            ISSUE_OWNER="陕西省西咸新区沣西新城开发建设（集团）有限公司",
            BOND_ABBR="20西咸04",
            BOND_FULL="2020年公司债券",
            START_DATE="2020-04-15",
            END_DATE="2027-04-15",
            ISSUE_VALUE_HM="15.0000",
            ISSUE_VALUE="1500000000",
            SSE_TOTAL_AMT="7.2",
        )
        read_one = lambda **kw: maturities.from_exchange(dict(r, **kw), "152474", "2026-12-29")
        self.assertEqual(read_one()["value"], "15")
        self.assertIsNone(read_one(ISSUE_OWNER="安徽省某投资有限公司", BOND_ABBR="24西投01"))
        self.assertIsNone(read_one(ISSUE_OWNER="山西安泰集团股份有限公司"))
        self.assertIsNone(read_one(BOND_FULL="2020年可续期公司债券"))
        self.assertIsNone(read_one(SSE_TOTAL_AMT="0.0000"))
        self.assertIsNone(read_one(END_DATE="2025-11-11"))
        with self.assertRaises(ValueError):
            read_one(BOND_CODE="123456")
        with self.assertRaises(ValueError):
            read_one(ISSUE_VALUE="150000")
        with self.assertRaises(ValueError):
            read_one(SSE_TOTAL_AMT="150")

    def test_clearing_fields_and_conflicting_titles(self):
        title = "西安高新控股有限公司2026年度第一期短期融资券"
        fields = {
            "产品全称": title,
            "产品简称": "26西安高新CP001",
            "产品代码": "042680027",
            "发行（创设）机构名称": "西安高新控股有限公司",
            "发行（创设）总额（亿元）": "5.00",
            "起息日": "2026-01-20",
            "到期（兑付）日": "2027-01-20",
        }

        def parse(fields, title=title):
            html = (
                "<table>"
                + "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in fields.items())
                + "</table>"
            )
            return maturities.from_clearing(
                html.encode(),
                maturities.SHC + "cp_543/202601/t20260120_1713804.html",
                title + "流通要素公告",
                "2026-12-29",
            )

        self.assertEqual(parse(fields)["value"], "5")
        with self.assertRaises(ValueError):
            parse(fields, title.replace("第一", "第二"))
        with self.assertRaises(ValueError):
            parse(dict(fields, 产品代码="001"))
        with self.assertRaises(ValueError):
            parse({k: v for k, v in fields.items() if k != "发行（创设）总额（亿元）"})
        self.assertIsNone(parse(dict(fields, **{"发行（创设）机构名称": "广西安顺投资有限公司"})))
        self.assertIsNone(parse(dict(fields, **{"到期（兑付）日": "无"})))

    def test_disrupted_pagination_or_details_do_not_advance_watermark(self):
        base = {"rows": [], "until": {"cp_543": "2026-12-21"}, "seen": {}}
        url = maturities.SHC + "cp_543/202612/t20261229_12345.html"
        items = [("2026-12-29", "西安高新控股有限公司流通要素公告", url)] + [
            ("2026-12-28", "其他公告", url + str(n)) for n in range(9)
        ]
        partial = {"code": "042680027"}

        def detail(link, **kwargs):
            if "index_1" in link:
                raise ValueError("来源限制访问 HTTP 403")
            return b"result"

        with (
            patch.object(maturities, "CATEGORIES", ("cp_543",)),
            patch.object(maturities, "prior", return_value=base),
            patch.object(maturities, "publish_update") as save,
            patch.object(maturities, "clearing_list", return_value=items),
            patch.object(maturities, "from_clearing", return_value=partial),
        ):
            *_, stats = maturities.collect_clearing(detail, today="2026-12-29")
            self.assertEqual(stats, {"done": 0, "total": 1})
            self.assertEqual(save.call_args.kwargs["until"], base["until"])
            self.assertEqual(save.call_args.args[2], [partial])
        with (
            patch.object(maturities, "CATEGORIES", ("cp_543",)),
            patch.object(maturities, "prior", return_value=base),
            patch.object(maturities, "publish_update") as save,
            patch.object(maturities, "clearing_list", return_value=items[:1]),
            patch.object(maturities, "from_clearing", side_effect=ValueError("待核")),
        ):
            *_, stats = maturities.collect_clearing(detail, today="2026-12-29")
            self.assertEqual(stats["done"], 0)
            self.assertEqual(save.call_args.kwargs["until"], base["until"])
