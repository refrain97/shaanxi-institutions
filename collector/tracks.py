"""Use verified deal identities, not same-day or issuer matches, to join milestones."""

import re

from .base import ROOT, START, check, read
from .procurement import license_timeline
from .topics import report_period

MERGER = "西安饮食 · 家和置业与泰晤士"
METHOD = {"建设机械 · 蒲洁能化": "股份及现金", "天地源 · 房地产开发业务": "现金"}
MANUAL = {
    "sfc860fa5f4375443": MERGER,
    "s8540a6e59fbdc06c": MERGER,
    "sca94de4ddff21aae": MERGER,
    "sa9f2282fef0b8fda": MERGER,
    "sf5034b763e2fe3fc": "西安旅游 · 2026 年重整",
    "sf1ffd36c5fdf342b": "西安旅游 · 2026 年重整",
    "sa0c322d1599b38ad": "西安旅游 · 2026 年重整",
    "s44919b7af57a3bf1": "西安旅游 · 2026 年重整",
    "obfcc518d1d717b82": "西安旅游 · 2026 年重整",
}
DATES = {
    "c1225504235": [["2026-08-21", "股份过户登记日"]],
    "c1225381513": [["2026-06-18", "北京惠金智创成立日"]],
    "c1225401842": [["2026-06-29", "龙腾半导体增资协议签署日"]],
    "c1225652018": [["2026-11-04", "购买资产新增股份上市日"]],
    "sb7a9545ff83e47e5": [["2026-12-03", "配套募资新增股份上市日"]],
    "s44919b7af57a3bf1": [["2026-12-25", "停牌一天"], ["2026-12-28", "公告安排开市起复牌"]],
    "sd9366fc21a04b5fd": [["2026-12-30", "宝钛转债开始转股"], ["2032-06-23", "公告列示转股期截止日"]],
    "c1225739322": [["2027-12-21", "现金管理授权有效期届满"]],
}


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
    return license_timeline(list(checked.values()) + older)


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
    if (
        row.get("level") not in ("公告标题", "正文摘录")
        or row.get("story")
        or org.get("kind") != "listed"
    ):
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
    code = row["org"]
    t = row["title"]
    if row["id"] in MANUAL:
        row["story"] = MANUAL[row["id"]]
    if row["id"] in DATES:
        row["dates"] = DATES[row["id"]]
    if (
        code == "000610.SZ"
        and row["date"].startswith("2026")
        and row["kind"] == "并购重组"
        and "重整" in t
    ):
        row["story"] = "西安旅游 · 2026 年重整"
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
