"""Use verified deal identities, not same-day or issuer matches, to join milestones."""

import re

from .base import ROOT, START, check, read
from .incentives import plan_story
from .procurement import license_timeline
from .topics import report_period

MERGER = "西安饮食 · 家和置业与泰晤士"
METHOD = {
    "建设机械 · 蒲洁能化": "股份及现金",
    "天地源 · 房地产开发业务": "现金",
    "北方长龙 · 顺义科技": "现金",
    "标准股份 · 昊友航材 51% 股权收购": "现金",
    "华天科技 · 华羿微电": "股份及现金",
    "陕鼓动力 · 秦风气体": "发行股份",
    "陕西华达 · 华经微电子": "发行股份",
}
MANUAL = {
    "s6cfe0bcf85338c5d": "经发物业 · 收购陕西和美物业全部股权",
    # The meeting covered two different awards. Never attach both results to the same vintage.
    "od0cbbcdb7e9b5df9": "源杰科技 · 2024 年限制性股票激励计划",
    "o1838a53b717991f5": "源杰科技 · 2024 年限制性股票激励计划",
    "od84cbe683c9c8685": "源杰科技 · 2025 年限制性股票激励计划",
    "o6fd533b110f7fd4e": "源杰科技 · 2025 年限制性股票激励计划",
    "o5c1199e4118525e1": "源杰科技 · 2025 年限制性股票激励计划",
    "s1b8ba0f76ae217e0": "华秦科技 · 1 月材料合同与 12 月新签",
    "o94010f5adc21e052": "通源石油 · 阿尔及利亚多相混输泵及淡化盐水注入",
    "o3d174aaf7a1a8851": "爱科赛博 · 2026 年限制性股票激励计划",
    "o54b666c33633b393": "万德股份 · 2026 年限制性股票激励计划",
    "s6c5e1c11da36a68d": "麦科医药-B · 拟采纳 H 股激励计划",
    "o435074641e335885": "西安奕材 · 重庆欣晖 B+ 轮",
    "sdf4486aa3c9e5965": "北元化工 · 募集资金现金管理",
    "s7526864f3557a11e": "科隆新材 · 募集资金定期存款",
    "s26f7811519d5554c": "ST派瑞 · 浦发银行结构性存款",
    "s11079ae05e692e32": "宝钛股份 · 可转债募集资金现金管理",
    "o0f1b79ed63cb55d1": "宝钛股份 · 可转债募集资金现金管理",
    "o4936b84f193c3283": "晨曦航空 · 中国银行结构性存款",
    "o52034e9589ee0feb": "晨曦航空 · 中国银行结构性存款",
    "o71ebf482dc0dce07": "陕西旅游 · 兴业银行结构性存款",
    "ob8ee9ac819289a66": "北化股份 · 募集资金现金管理",
    "o90502a11b054fc09": "光电股份 · 募集资金现金管理",
    "of8cb570812fc137b": "光电股份 · 募集资金现金管理",
    "ob9a592f9cc6d4b2b": "供销大集 · 供销商贸增持计划",
    "s646ec30556c7d772": "供销大集 · 供销商贸增持计划",
    "s65af610ba0390e92": "华秦科技 · 科技创新公司债注册",
    "c1225441561": "中天火箭 · 国华基金等股东持股变化",
    "o93cdafbab496c0b3": "盘龙药业 · 2026 年 8 月回购方案",
    "o53d1990d5061928c": "盘龙药业 · 2026 年 8 月回购方案",
    "se4540353eb2dad9a": "达刚控股 · 2026 年 1 月回购报告书",
    "s12d59615d3b6f152": "陕西旅游 · 2026 年 11 月回购提议",
    "od284f918c1c4d96d": "华秦科技 · 2026 年 10 月回购方案",
    "s66e806b5fb6df91a": "华秦科技 · 2026 年 10 月回购方案",
    "s1bf86afdb0348f66": "爱科赛博 · 2026 年第二期回购",
    "sf42a79d9fed25f86": "爱科赛博 · 2026 年第二期回购",
    "s8931511ecb7b19fb": "爱科赛博 · 2026 年第二期回购",
    "s41221703bf0f4c76": "爱科赛博 · 2026 年第二期回购",
    "s89f08396539bbf7c": "西安奕材 · 2026 年 11 月回购方案",
    "sfa725f390091f380": "同力股份 · 2026 年第二次回购",
    "sda66dd753212ddf4": "同力股份 · 2026 年第二次回购",
    "sfc860fa5f4375443": MERGER,
    "s8540a6e59fbdc06c": MERGER,
    "sca94de4ddff21aae": MERGER,
    "sa9f2282fef0b8fda": MERGER,
    "sf5034b763e2fe3fc": "西安旅游 · 2026 年重整",
    "sf1ffd36c5fdf342b": "西安旅游 · 2026 年重整",
    "sa0c322d1599b38ad": "西安旅游 · 2026 年重整",
    "s44919b7af57a3bf1": "西安旅游 · 2026 年重整",
    "obfcc518d1d717b82": "西安旅游 · 2026 年重整",
    "s1a6125b6ae1d53a2": "西安旅游 · 2026 年重整",
    "o3b47bbb7d7e97de2": "曲江文旅 · 西安雁塔 800 万股司法拍卖",
    "s26975469e75e19b0": "曲江文旅 · 西安雁塔 800 万股司法拍卖",
    "ob10d8e5e77385752": "曲江文旅 · 上海浦东 800 万股拍卖与抵债",
    "scb38bdf5d85e6b73": "曲江文旅 · 上海浦东 800 万股拍卖与抵债",
    "o781e780cf395d17a": "供销大集 · 海南一中院 370,473,232 股司法拍卖",
    "o983b60962244e1f2": "珠海中富 · 出售杭州中富 100% 股权",
    "s93252ccbd4fcfa50": "珠海中富 · 出售杭州中富 100% 股权",
    "c1225449585": "华天科技 · 华羿微电",
    "oa6fe136ebc845446": "达刚控股 · 鼎都地产合作开发合同纠纷",
    "oc6da296925dd2f8a": "环球印务 · 雁塔追偿权案 421 号",
}
LEGAL_NOTICES = {
    "scb38bdf5d85e6b73",
    "s26975469e75e19b0",
    "o781e780cf395d17a",
    "o3b47bbb7d7e97de2",
    "ob10d8e5e77385752",
}
# A disclosure that discusses two lots or case numbers is still one release.
# Surface it beside the other matter, without merging different proceedings.
ALSO_COVERS = {
    "c1224922381": "环球印务 · 雁塔追偿权案 421 号",
    "c1225686802": "环球印务 · 雁塔追偿权案 7843 号",
    "c1225478734": "曲江文旅 · 杭州上城 400 万股冻结与分批处置",
    "c1225566378": "曲江文旅 · 杭州上城 400 万股冻结与分批处置",
    "o3b47bbb7d7e97de2": "曲江文旅 · 西安中马置业债务纠纷",
}
STAGES = {
    "o435074641e335885": "资金交割及工商变更",
    "o71ebf482dc0dce07": "10 月产品到期",
    "o4936b84f193c3283": "9 月认购",
    "o52034e9589ee0feb": "10 月到期",
    "o0f1b79ed63cb55d1": "工商银行存款到期",
    "ob8ee9ac819289a66": "赎回并续购结构性存款",
    "o90502a11b054fc09": "西安子公司存款到期",
    "of8cb570812fc137b": "湖北子公司取回存款",
    "s65af610ba0390e92": "同意注册",
    "c1225441561": "披露简式权益变动报告书",
    "ob10d8e5e77385752": "重新拍卖流拍",
    "scb38bdf5d85e6b73": "司法划转抵债",
    "o3b47bbb7d7e97de2": "竞价结果",
    "s26975469e75e19b0": "剩余股份过户",
    "o781e780cf395d17a": "全部过户",
    "c1225449585": "披露草案修订稿",
    "o983b60962244e1f2": "筹划中",
    "oa6fe136ebc845446": "一审判决",
    "oc6da296925dd2f8a": "一审判决",
}
DATES = {
    "s26f7811519d5554c": [
        ["2027-01-07", "浦发银行 2,000 万元结构性存款到期"],
        ["2027-03-08", "浦发银行 5,000 万元结构性存款到期"],
    ],
    "s646ec30556c7d772": [["2026-12-22", "供销商贸增持计划实施完毕"]],
    "scb38bdf5d85e6b73": [["2026-12-03", "浦东 800 万股司法划转"]],
    "o781e780cf395d17a": [["2026-10-21", "新合作集团剩余 1.2 亿股已完成过户"]],
    "s1a6125b6ae1d53a2": [["2026-12-14", "收到第二笔重整投资人借款"]],
    "sf5034b763e2fe3fc": [["2026-12-15", "出资人组会议股权登记日"], ["2026-12-21", "出资人组会议表决"]],
    "sf1ffd36c5fdf342b": [["2026-12-21", "西安中院批准重整计划"]],
    "s93252ccbd4fcfa50": [["2026-12-28", "杭州中富股权出售修订方案拟提交股东会"]],
    "sa0c322d1599b38ad": [
        ["2026-12-25", "重整转增股权登记日"],
        ["2026-12-28", "公告安排除权除息及新增股份上市"],
    ],
    "c1225504235": [["2026-08-21", "股份过户登记日"]],
    "c1225381513": [["2026-06-18", "北京惠金智创成立日"]],
    "c1225401842": [["2026-06-29", "龙腾半导体增资协议签署日"]],
    "c1225652018": [["2026-11-04", "购买资产新增股份上市日"]],
    "sb7a9545ff83e47e5": [["2026-12-03", "配套募资新增股份上市日"]],
    "s44919b7af57a3bf1": [["2026-12-25", "停牌一天"], ["2026-12-28", "公告安排开市起复牌"]],
    "sd9366fc21a04b5fd": [["2026-12-30", "宝钛转债开始转股"], ["2032-06-23", "公告列示转股期截止日"]],
    "c1225739322": [["2027-12-21", "现金管理授权有效期届满"]],
}

# Same-transaction supporting material. Each document remains searchable in the
# unfiltered register. Never consolidate solely on matching dates and issuers.
EVIDENCE = {
    "c1225395202": ["c1225395188"],
    "c1225441052": ["c1225441062"],
    "c1225001004": ("c1225001008",),
    "c1225092432": ("c1225092439",),
    "c1225458450": ("c1225458454",),
    "c1225652018": ("c1225652022",),
    "c1225680704": ("c1225680703", "c1225680705"),
    "sb7a9545ff83e47e5": ("c1225700388",),
    "c1225171019": ("c1225170969",),
    "m67141f3af586139c": ("c1225366234",),
    "c1225438690": ("c1225438691",),
    "c1225420081": ("c1225420091",),
    "c1225079940": ("c1225079941",),
    "c1225676596": ("c1225676594", "c1225676614"),
    "c1225697743": ("c1225697741", "c1225697742"),
}


FINANCING_FILES = {
    "c1225005708": ("c1225005707",),
    "c1225344175": ("c1225344168", "c1225344172", "c1225344173", "c1225344178"),
    "c1225433303": ("c1225433311", "c1225433307", "c1225433306"),
    "c1225538130": ("c1225538131",),
}


ACTION_FILES = {
    "c1225542741": ("c1225542739", "c1225542740"),
    "c1225079933": ("c1225079934", "c1225079930", "c1225079931"),
    "c1225464376": ("c1225464382", "c1225464346"),
    "c1225551668": ("c1225551669",),
    "c1225384054": ("c1225384056",),
    "c1225399504": ("c1225399500",),
    "c1225590947": ("c1225590946", "c1225590949"),
    "c1225621209": ("c1225621207", "c1225621206"),
}
PLAN_FILES = {
    "c1225205205": ("c1225205180", "c1225206387", "c1225205145"),
}
PLAN_RELATED = {
    "c1225470385": "斯瑞新材 · 2026 年股票期权与限制性股票",
    "c1225413884": "陕鼓动力 · 2021 年限制性股票激励计划",
    "c1225413898": "陕鼓动力 · 2021 年限制性股票激励计划",
    "c1225551713": "陕鼓动力 · 2021 年限制性股票激励计划",
}
SUPPORTING_FILES = EVIDENCE | FINANCING_FILES | ACTION_FILES | PLAN_FILES


def supporting_files(event, docs):
    for key in SUPPORTING_FILES.get(event["id"], ()):
        _, issuer, date, title, url = docs[key]
        check((issuer, date) == (event["org"], event["date"]), "同一事项补充材料不匹配 " + key)
        if not any(x[0].lower() == url.lower() for x in event["links"]):
            label = {
                "c1225205180": "计划摘要",
                "c1225206387": "激励对象名单 · 第 1 页",
                "c1225205145": "目录同名，正文为名单副本 · 第 1 页",
            }.get(key, "同日相关文件")
            event["links"].append([url, title, label])


def verified(docs, orgs):
    checked = {}
    for r in read(ROOT / "collector/projects.json"):
        code = "c" + r["links"][0][0].split("/")[-1].split(".")[0]
        check(
            r["org"] in orgs and r["story"] and r["stage"] and r["id"] not in checked,
            "项目档案或时间线重复",
        )
        if code in docs:
            row = docs[code]
            check(
                (row[1], row[2], row[4]) == (r["org"], r["date"], r["links"][0][0]),
                "项目公告不匹配 " + code,
            )
        else:
            check(r.get("ticker") or r["org"].endswith("HK"), "外部项目缺少证券代码")
        checked[r["id"]] = r
    return checked


def prepare(events, docs, orgs):
    checked = verified(docs, orgs)
    day = {r[4].lower(): r[2] for r in docs.values()}
    older = []
    for e in events:
        if e["id"] in checked:
            continue
        # Replace the outdated duplicated headline from the state company's home page.
        if e["id"] == "r46810cb07ec4fa32" and any(
            x["kind"] == "被投企业融资" and "湃来生物" in x["title"] for x in events
        ):
            continue
        # Sources in one historical paragraph can have different publication dates.
        if e["level"] == "往期核读":
            latest = max(day.get(link[0].lower(), "") for link in e["links"])
            if latest > e["date"]:
                e.update(date=latest, dateType="末次引用披露日")
        older.append(e)
    result = license_timeline(list(checked.values()) + older)
    for event in result:
        supporting_files(event, docs)
    return result


PERIOD = re.compile(
    r"(20\d{2})年?(?:度(?=中期|半年度))?(半年度|半[年]度?|中期|前三季度|第三季度|第一季度|一季度|年度|度)(?=(?:业绩|利润分配|权益分派|分红派息|报告|報告))"
)
PERIOD_TYPES = {
    "业绩预告": "业绩",
    "业绩快报": "业绩",
    "业绩公告": "业绩",
    "定期报告": "业绩",
    "分红方案": "分红",
    "权益分派": "分红",
}


def period_story(row, org):
    # Never merge by disclosure year alone. Dividends and earnings often refer
    # to a prior fiscal year and can be released on the same meeting date.
    if row.get("level") not in ("公告标题", "正文摘录") or row.get("story") or org.get("kind") != "listed":
        return
    family = PERIOD_TYPES.get(row.get("kind"))
    if not family:
        return
    title = re.sub(r"\s+", "", row["title"])
    if re.search("子公司|参股|所投资|重要联营|拟收购|标的公司|参股企业", title):
        return
    report = report_period(title) if row["kind"] in ("定期报告", "业绩公告") else None
    matches = [report] if report else PERIOD.findall(title)
    if len(matches) != 1:
        return
    year, period = matches[0]
    period = {"度": "年度", "半年": "半年度", "中期": "半年度", "一季度": "第一季度"}.get(period, period)
    if int(year) > int(row["date"][:4]):
        return
    row["story"] = org["name"] + "（" + row["org"] + "） · " + year + " " + period + family
    if row["kind"] == "分红方案":
        stage = "调整方案公告" if "调整" in title else "披露分配方案"
    elif row["kind"] == "权益分派":
        stage = "分派实施公告"
    else:
        stage = row["kind"]
    if re.search("更正|修正|修订", title):
        stage += "更新"
    row["stage"] = stage


def connect(row, org):
    period_story(row, org)
    if row.get("kind") == "股权激励":
        if identified := plan_story(row, org["name"]):
            row["story"] = identified
    code = row["org"]
    t = row["title"]
    if row["id"] in MANUAL:
        row["story"] = MANUAL[row["id"]]
    if row["id"] in STAGES:
        row["stage"] = STAGES[row["id"]]
    if row["id"] in LEGAL_NOTICES:
        row["kind"] = "司法处置与冻结"
    if row["id"] in ("oa6fe136ebc845446", "oc6da296925dd2f8a"):
        row["kind"] = "诉讼仲裁"
    if row["id"] in ALSO_COVERS:
        row["alsoCovers"] = ALSO_COVERS[row["id"]]
    if row["id"] in PLAN_RELATED:
        row["alsoCovers"] = PLAN_RELATED[row["id"]]
    if row["id"] == "o3b47bbb7d7e97de2":
        row["links"].sort(key=lambda item: "1225602442" not in item[0])
    if row["id"] in DATES:
        row["dates"] = DATES[row["id"]]
    if (
        code == "2418.HK"
        and row["date"].startswith("2026-12")
        and row["kind"] == "回购"
        and ("回购" in t or "回購" in t)
    ):
        row["story"] = (
            "德银天下 · 2026 年 12 月回购"
            if "德银天下" in org["name"]
            else org["name"] + " · 2026 年 12 月回购"
        )
    if org["kind"] in ("sec", "pe") and row["kind"] != "产品备案":
        if row["kind"] == "变更申请":
            row["story"] = org["name"] + " · " + row["date"] + " 提交的申请"
        match = re.search(r"(\d{1,2})月(\d{1,2})日提交", t + row.get("body", ""))
        if match:
            submitted = f"{row['date'][:4]}-{int(match[1]):02d}-{int(match[2]):02d}"
            if START <= submitted <= row["date"]:
                row["story"] = org["name"] + " · " + submitted + " 提交的申请"
        if row["kind"] == "申请公示":
            submitted = row["body"][:10]
            row["story"] = org["name"] + " · " + submitted + " 提交的申请"
    if row.get("story") in METHOD:
        row["method"] = METHOD[row["story"]]
    return row
