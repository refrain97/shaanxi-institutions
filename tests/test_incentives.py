"""Current terms, price changes and the distinction between grants and actual registrations."""

import unittest
from collections import Counter
from copy import deepcopy

from collector.base import ROOT, month_rows, previous, read
from collector.incentives import plan_story, read_incentive
from collector.reading import match
from collector.scan import validate
from collector.tracks import supporting_files

DISCLOSED = "2026-11-25"
URL = "https://static.cninfo.com.cn/finalpage/2026-11-25/1001234567.PDF"
ADJUST = "关于调整2023年股票期权激励计划行权价格的公告"
GRANT = "关于向2026年限制性股票激励计划激励对象授予限制性股票的公告"


def extract(title, *pages):
    row = ["c1001234567", "600000.SH", DISCLOSED, title, URL, "股权激励"]
    data = match(list(pages), row[1], title, row[-1], DISCLOSED, URL)
    if data:
        validate({"reading": data}, row)
    return data


class Reading(unittest.TestCase):
    def test_exercise_keeps_current_tranche_and_actual_window(self):
        title = "关于股票期权预留第二个行权期自主行权实施公告"
        head = "重要内容提示：股票期权拟行权数量：1,200,000 份。行权有效期从2026年12月31日开始。"
        period = "本次行权实际可行权期限为2027年1月4日-2028年12月29日。"
        old = "一、激励计划批准情况。预留授予部分为318万份股票期权，行权价格为每股12.80元。"
        result = extract(title, head + period + old)
        self.assertIn("拟行权数量为 1,200,000份", result["body"])
        self.assertNotIn("318", result["body"])
        self.assertNotIn("12.80", result["body"])
        self.assertEqual([d for d, _ in result["dates"]], ["2027-01-04", "2028-12-29"])
        self.assertNotIn("dates", extract(title, head + old))
        for invalid in (
            old,
            head + head,
            head + period * 2,
            head + period.replace("1月4", "2月30"),
            head + period.replace("2028", "2026"),
            head.replace("拟行权", "前次拟行权"),
        ):
            self.assertIsNone(extract(title, invalid))
        self.assertIsNone(extract(title.replace("公告", "更正公告"), head + period))

    def test_earlier_price_is_never_the_current_adjustment(self):
        earlier = "一、本次激励计划审批程序。股票期权行权价格调整为9.78元/股。"
        self.assertIsNone(extract(ADJUST, earlier))
        data = extract(
            ADJUST,
            earlier,
            "二、行权价格调整说明。2、调整结果",
            "本次期权行权价格为P=P0-V=9.70-0.03988=9.66元/股。",
        )
        self.assertIn("9.66元/股", data["body"])
        self.assertNotIn("9.78", data["body"])
        self.assertEqual(data["links"][0][-1], "第 3 页")

    def test_two_plan_prices_are_assigned_to_their_own_years(self):
        title = "关于调整2023年股票期权激励计划、2026年股票期权与限制性股票激励计划股票期权行权价格的公告"
        first = "调整结果如下：(1)2023年股票期权激励计划的行权价格为P=P0-V=9.66-0.04=9.62元/股。"
        second = "(2)2026年股票期权与限制性股票激励计划的行权价格为P=P0-V=40.01-0.04=39.97元/股。"
        self.assertIsNone(extract(title, first))
        data = extract(title, first + second)
        self.assertIn("2023年计划行权价调整为 9.62元/股", data["body"])
        self.assertIn("2026年计划行权价调整为 39.97元/股", data["body"])
        self.assertIsNone(extract(title, first + second.replace("2026年", "2024年")))

    def test_conflicting_outcomes_need_review(self):
        source = "本次调整后行权价格为P=P0-V=9.66-0.04=9.62元/股。"
        self.assertIsNone(extract(ADJUST, source + source.replace("9.62", "8.55")))
        self.assertIsNone(extract(ADJUST.replace("调整", "拟调整"), source))

    def test_current_award_quantity_and_price_keep_units(self):
        title = "关于调整2024年限制性股票激励计划授予价格及授予数量的公告"
        data = extract(
            title,
            "重要内容提示：授予价格由 44.26 元/股 调整为 30.57 元/股。限制性股票授予数量由251.6953万股调整为364.4548万股。",
        )
        self.assertIn("30.57元/股", data["body"])
        self.assertIn("364.4548万股", data["body"])
        self.assertIsNone(extract(title, "特别提示：授予价格由44.26元/股调整为30.57元/份。"))
        self.assertIsNone(extract(title, "特别提示：拟将授予价格由44.26元/股调整为30.57元/股。"))
        self.assertIsNone(extract(title, "特别提示：行权价格由44.26元/股调整为30.57元/股。"))

    def test_account_discards_all_identifiers(self):
        title = "关于2026年员工持股计划证券账户开户完成的公告"
        sample = "账户名称：某公司员工持股计划，账户号码：A000000000，开户时间：2026年5月27日。截至本公告披露日，员工持股计划尚未持有公司股票。"
        data = extract(title, sample)
        self.assertEqual(data["body"], "员工持股计划于 2026年5月27日 完成开户。披露时尚未持有公司股票。")
        self.assertIsNone(extract(title, sample.replace("5月27", "2月31")))
        self.assertIsNone(extract(title, sample.replace("5月27", "12月27")))
        self.assertIsNone(extract(title, sample.replace("开户时间", "登记结果")))
        self.assertIsNone(extract(title, sample + "另有开户日期：2026年5月28日。"))
        self.assertIsNone(extract(title.replace("开户完成", "尚未完成开户"), sample))

    def test_ambiguous_quantity_and_bad_dates_are_not_structured(self):
        source = "重要提示：授予日：2026年5月20日，授予数量：20万股。"
        self.assertIsNone(read_incentive([source.replace("5月20日", "2月30日")], GRANT))
        self.assertIsNone(read_incentive([source + "授予数量:900万股"], GRANT))
        self.assertIsNone(read_incentive([source.replace("20万股", "20万")], GRANT))
        self.assertIsNone(read_incentive([source], GRANT.replace("授予限制", "未满足授予条件的限制")))

    def test_first_page_grant_and_registered_results_not_combined(self):
        source = "重要内容提示：限制性股票登记日 2026年8月12日 限制性股票登记数量 657.46 万股 一、本激励计划前期基本情况 拟授予的权益数量为799.04万股。"
        data = extract("关于2026年限制性股票激励计划授予结果的公告", source)
        self.assertIn("657.46万股", data["body"])
        self.assertNotIn("799.04", data["body"])
        self.assertIsNone(
            extract(ADJUST, "证券代码:000001 重要内容提示：行权价格由9.9元/股调整为9.8元/股。")
        )

    def test_plan_identities_are_not_based_on_disclosure_year_alone(self):
        def name(t):
            return plan_story({"kind": "股权激励", "date": DISCLOSED, "links": [[URL, t]]}, "甲公司")

        self.assertEqual(name("2024年限制性股票激励计划授予结果"), "甲公司 · 2024 年限制性股票激励计划")
        self.assertNotEqual(name("2024年资产收购相关限制性股票激励计划"), name("2024年限制性股票激励计划"))
        self.assertNotEqual(name("2024年员工持股计划"), name("2024年股票期权激励计划"))
        self.assertFalse(name("2026年半年报"))
        self.assertFalse(name("关于调整2023年股票期权激励计划、2026年股票期权激励计划的行权价格"))
        self.assertFalse(name("子公司2026年限制性股票激励计划"))
        self.assertFalse(name("2028年股票期权激励计划"))


class Evidence(unittest.TestCase):
    def test_reviewed_dates_have_origins_and_unique_ids(self):
        reg = read(ROOT / "collector/plan_reviews.json")
        self.assertGreaterEqual(len(reg), 132)
        self.assertTrue(all(k.startswith("c") and x[6].startswith("第 ") and x[7] for k, x in reg.items()))
        self.assertGreaterEqual(sum(len(x[8]) for x in reg.values() if len(x) > 8), 62)
        self.assertFalse(set(reg) & set(read(ROOT / "collector/financing_reviews.json")))

    def test_same_filename_is_distinguished_by_body(self):
        ds = {d[0]: d for d in month_rows("docs")}
        r = ds["c1225205205"]
        e = dict(id=r[0], org=r[1], date=r[2], links=[[r[4], r[3]]])
        supporting_files(e, ds)
        supporting_files(e, ds)
        self.assertEqual(len(e["links"]), 4)
        self.assertTrue(any("正文为名单副本" in a[-1] for a in e["links"]))
        ds["c1225205145"] = list(ds["c1225205145"])
        ds["c1225205145"][1] = "wrong"
        with self.assertRaises(ValueError):
            supporting_files(deepcopy(e), ds)

    def test_plan_history_and_actual_size(self):
        if previous()["version"] < 14:
            self.skipTest("older snapshot")
        rows = {e["id"]: e for e in month_rows("events") if e["kind"] == "股权激励"}
        self.assertGreaterEqual(len(rows), 160)
        self.assertEqual(rows["c1225205205"]["story"], rows["c1225314032"]["story"])
        self.assertEqual(rows["c1225471285"]["story"], rows["c1225388845"]["story"])
        self.assertIn("657.46", rows["c1225471285"]["body"])
        self.assertNotEqual(rows["c1225227409"]["story"], rows["c1225227387"]["story"])
        self.assertNotEqual(rows["c1225302540"]["story"], rows["c1225302546"]["story"])
        self.assertEqual(rows["c1225470385"]["alsoCovers"], rows["c1225214738"]["story"])
        self.assertEqual(rows["c1225470385"]["story"], rows["c1224957873"]["story"])
        self.assertIn("9.66", rows["c1224957873"]["body"])
        self.assertNotIn("9.78", rows["c1224957873"]["body"])
        self.assertIn("99 人", rows["c1225314366"]["body"])
        self.assertEqual(rows["c1225314366"]["story"], rows["o636f474318e4c53f"]["story"])
        self.assertEqual(rows["c1225589932"]["story"], rows["o3d174aaf7a1a8851"]["story"])
        self.assertEqual(rows["c1225614575"]["story"], rows["o54b666c33633b393"]["story"])
        self.assertGreaterEqual(len(Counter(e.get("story") for e in rows.values())), 44)
