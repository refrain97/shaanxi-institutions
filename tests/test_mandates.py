"""Public securities mandates, archived tenders, and disclosure stages."""

import unittest

from collector import mandates, procurement, regional
from collector.verify import verify_bid_index


def notice(key, day, title, stage=None):
    return dict(
        id=key,
        date=day,
        title=title,
        links=[["https://www.ggzy.gov.cn/" + key, title]],
        kind="金融招采",
        stage=stage or mandates.stage(title),
        level="历史目录",
        source="目录",
        story="同一项目",
    )


class SecuritiesMandates(unittest.TestCase):
    def test_index_keeps_exact_disclosures_in_reverse_order(self):
        first = dict(notice("a", "2026-06-01", "债券承销招标公告"), tags=["tender"])
        second = dict(notice("b", "2026-06-02", "债券承销中标公告"), tags=["tender", "state"])
        other = dict(notice("c", "2026-06-03", "上市公司中标工程"), tags=["listed"])
        events = [first, other, second]
        verify_bid_index([second, first], events)
        verify_bid_index([], [other])
        for invalid in (
            [first],
            [first, second],
            [second, first, other],
            [second, second, first],
            [dict(second, title="另一项目"), first],
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                verify_bid_index(invalid, events)

    def test_role_required_regardless_of_the_purchaser(self):
        for title in [
            "某证券公司交易系统建设招标公告",
            "公开发行债券募集资金用于医院项目施工招标",
            "某集团发行公司债券评级机构遴选公告",
            "地方政府专项债券法律服务招标",
            "公开发行REITs项目资产评估机构比选",
            "公司债承销商招标代理机构采购",
            "选聘证券公司员工食堂供应商",
            "主办券商专项法律顾问采购",
            "融资担保机构选聘审计机构",
            "ABS塑料采购项目",
            "证券公司营业场所装修招标公告",
            "承销商系统运维项目采购公告",
            "高新片区金融服务中心物业招标",
            "办公场所租赁中标通知",
            "某集团并购咨询服务招标",
            "国有企业重组尽职调查招标",
            "银行借款融资顾问招标公告",
            "园区基础设施资产证券化项目可行性研究",
            "产业基金基金托管银行招标",
            "医保基金托管服务",
            "工程中标候选人公示",
            "投资基金合伙份额转让",
            "股权投资咨询服务遴选",
            "某城投发债印刷服务",
        ]:
            with self.subTest(title=title):
                self.assertEqual(mandates.service(title), "")
        self.assertIsNone(regional.state_kind("省属集团中标高速公路工程项目"))
        self.assertIsNone(regional.state_kind("某出版集团图书出版发行"))
        self.assertEqual(regional.state_kind("某集团公司债券承销商招标公告"), "金融招采")

    def test_covered_securities_roles(self):
        for title, category in [
            ("城市发展公司非公开发行公司债主承销商中标公示", "债券承销"),
            ("某机构非公开定向债务融资工具（PPN）承销服务候选人", "债券承销"),
            ("DFI主承销商招标公告", "债券承销"),
            ("2026年度资产证券化发行券商招标公告", "资产证券化"),
            ("产业园公募 Reits 基金管理人选聘", "资产证券化"),
            ("集团应收账款ABS计划管理人采购", "资产证券化"),
            ("上市公司重大资产重组独立财务顾问遴选", "财务顾问"),
            ("上市辅导保荐机构选聘", "保荐与挂牌"),
            ("定向增发股票承销服务招标", "证券承销"),
            ("产业基金托管服务采购", "基金托管"),
            ("债券受托管理人服务采购", "债券服务"),
            ("基金证券交易单元采购", "证券服务"),
            ("新三板主办券商选聘", "保荐与挂牌"),
            ("股份回购券商遴选", "证券服务"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(mandates.service(title), category)

    def test_phase_specificity(self):
        for title, expected in [
            ("中标候选人公示", "候选人公示"),
            ("中标候选人公示更正公告", "更正"),
            ("招标公告终止公告", "终止"),
            ("中标结果公示", "中标公示"),
            ("招标公告延期", "更正"),
            ("二次招标公告", "招标公告"),
            ("选聘失败，流标", "废标"),
            ("承销服务采购拟成交公告", "候选人公示"),
            ("选聘项目", "选聘信息"),
        ]:
            self.assertEqual(mandates.stage(title, "选聘信息"), expected)

    def test_filter_is_applied_on_old_and_new_records(self):
        good = notice("a", "2026-04-01", "产业集团2026年公司债承销服务项目中标结果公示")
        unrelated = notice("b", "2026-04-01", "印刷服务招标")
        news = dict(unrelated, kind="项目进展", level="官方目录", title="中标航空器维修建设项目")
        listed = dict(news, kind="重大合同", level="原文核读")
        book = dict(unrelated, kind="国企动态", title="丛书出版发行")
        self.assertEqual(
            procurement.license_timeline([unrelated, good, listed, news, book]), [good, listed]
        )
        self.assertEqual(good["service"], "债券承销")
        self.assertEqual(good["stage"], "中标公示")

    def test_dates_require_unambiguous_submission_time(self):
        d = "2026-05-08"
        a = "获取招标文件截止时间：2026年5月12日10时00分。开标时间为2026年5月25日12时00分。"
        self.assertIsNone(mandates.closes(a, d))
        b = "投标文件递交截止时间为 2026 年 5 月 24 日 09 时 30 分。"
        self.assertEqual(mandates.closes(a + b + b, d), ("2026-05-24", "09:30"))
        for text in [
            "投标文件递交截止时间为2026年2月31日12:20",
            b + "投标截止时间为2026年5月23日9时30分",
            b.replace("5 月", "4 月"),
            "获取响应文件截止时间为2026年5月25日12:20",
            "报名材料递交截止时间为2026年5月25日12:20",
        ]:
            self.assertIsNone(mandates.closes(text, d))
        changed = notice("gX", d, "债券承销商招标公告更正公告")
        self.assertFalse(mandates.terms(changed, b))
        self.assertNotIn("dates", changed)

    def test_edits_require_current_original_and_close_time(self):
        key = "0061e9c9925719c3424a80aebb22ef527239"
        row = notice("g" + key, "2026-09-01", "榆林能源集团债务融资工具DFI承销商招标公告")
        text = "发行阶段总额度累计不超过160亿元，银行12家、券商4家。"
        deadline = "投标截止时间：2026年09月23日09:30"
        for version in (text, text.replace("160", "61") + deadline):
            with self.assertRaises(ValueError):
                mandates.terms(row, version)
        summary = mandates.terms(row, text + deadline)
        self.assertIn("160 亿元", summary)
        self.assertIn("拟选", summary)
        self.assertEqual(row["dates"], [["2026-09-23", "原公告投标截止 09:30"]])

    def test_previous_source_link_does_not_prevent_reading_a_correction(self):
        key = mandates.YANAN_CORRECTION
        row = notice("g" + key, "2026-05-21", "非公开公司债选聘主承销商更正公告")
        row["level"] = "官方目录"
        row["links"][0][0] = (
            procurement.GG + "information/deal/html/a/610000/0204/20260521/" + key + ".html"
        )
        row["links"].append([procurement.detail_address(row), "原文"])
        calls = []

        def reader(url, **kwargs):
            calls.append(url)
            return (
                '<h4 class="h4_o">' + row["title"] + '</h4><p class="p_o">2026-05-21</p>'
                '<div id="mycontent">获取文件更正为2026年5月21日至2026年5月27日。'
                "原公告“投标文件递交截止时间：2026年6月9日10时00分；”更正为"
                "“招投标文件的递交6.1投标文件递交截止时间：2026年6月10日9时00分；”</div>"
            ).encode()

        seed = {row["id"]: row}
        rows = {}
        result = procurement.details(rows, seed, reader)
        self.assertEqual(result["done"], 2)
        self.assertEqual(len(calls), 1)
        amended = rows[row["id"]]
        self.assertEqual(amended["dates"], [["2026-06-10", "更正后投标截止 09:00"]])
        self.assertEqual(amended["level"], "公示字段")
        self.assertEqual(len(amended["links"]), 2)
        self.assertIn("投标截止改为 2026-06-10 09:00", amended["body"])
        prior = notice("original", "2026-05-20", "非公开公司债选聘主承销商招标公告")
        later = notice("failed", "2026-06-10", "该轮废标公告")
        links = mandates.followups([prior, amended, later])
        self.assertEqual(links[prior["id"]][2], "更正")
        self.assertEqual(links[amended["id"]][2], "废标")
        procurement.details(rows, seed, reader)
        self.assertEqual(len(calls), 1)

    def test_outcomes_are_bound_to_the_correct_round(self):
        notices = [
            notice(str(i), f"2026-06-0{i + 1}", title)
            for i, title in enumerate(
                [
                    "招标公告",
                    "更正公告",
                    "废标公告",
                    "二次招标公告",
                    "二次中标候选人公示",
                    "二次中标结果公示",
                ]
            )
        ]
        other = dict(notices[-1], id="other", story="其他项目", date="2026-06-02")
        after = mandates.followups([other] + notices[::-1])
        self.assertEqual(
            {k: v[0] for k, v in after.items()}, {"0": "2", "1": "2", "2": "3", "3": "5", "4": "5"}
        )
        self.assertEqual(after["0"][2], "废标")
        self.assertFalse(mandates.followups([notices[0], other, notices[3]]))
