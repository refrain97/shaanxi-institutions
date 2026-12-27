"""西安科技金融平台 · Reconcile cross-posts before assigning an investment role."""

import re
from datetime import datetime

from .base import CN, START, TODAY, check, clean, digest, get_json

FIN = "https://www.xiancjf.com/"
API = FIN + "dev-api/api/exam/v1/"
NOTICE = FIN + "#/newsDetail?id="
ACTION = re.compile(r"完成.{0,25}(?:融资|转股|投资)|获投|获.{1,18}融资")
FULL = r"((?=[\u4e00-\u9fffA-Za-z0-9（）]{0,22}(?:陕西|西安))[\u4e00-\u9fffA-Za-z0-9（）]{3,34}?(?:有限责任公司|股份有限公司|有限公司))"
NAME = r"(?:（(?:以下简称|简称)[^）]{1,22}）)?"
INVESTED = re.compile(
    r"(西安财金科创天使基金|西安市人才发展基金|西安财金龙门成长基金)(?:近日|已)?完成对"
    + FULL
    + NAME
    + r"(?:的)?(?:[A-Za-z天使0-9+]+轮)?投资"
)
FINANCED = re.compile(
    r"((?:陕西|西安)[\u4e00-\u9fffA-Za-z0-9（）]{2,30}?(?:有限责任公司|股份有限公司|有限公司))"
    + NAME
    + r"(?:顺利|成功|正式|近日|已)?完成[^，。；]{0,21}融资"
)
PROSPECT = re.compile(
    "拟|计划|尚未|尚无|预计|预期|意向|有意|将由|有望|未能|若|待|假设|争取|能否|如果|可能|并未|仍未|有待|未$|将$"
)
# Reviewed in the permanent project register, including equivalent syndications.
# A changed title or detail cannot silently reuse the previous round.
ARCHIVE = {
    "数峰科技完成近千万元Pre-A轮融资": ("2026-01-07", "西安数峰信息科技有限责任公司", "近千万元Pre-A轮"),
    "穹顶医疗完成近亿元A+轮融资": ("2026-05-08", "西安穹顶医疗科技有限公司", "明熙资本领投"),
    "中科光凝完成数千万元融资": (
        "2026-08-18",
        "西安中科光凝科技有限公司",
        "西安西高投繁星投资基金合伙企业（有限合伙）",
    ),
    "唐晶量子完成Pre-IPO轮融资": ("2026-09-03", "西安唐晶量子科技股份有限公司", "外部产业资本"),
    "锐磁电子完成B轮融资": ("2026-09-04", "西安锐磁电子科技有限公司", "市场化基金"),
    "科创天使基金完成对恒辉科源“天使+轮”投资": (
        "2026-10-08",
        "恒辉科源（西安）新能源技术有限公司",
        "西安财金科创天使基金完成对",
    ),
    "秦氢元完成数千万元新一轮融资": (
        "2026-10-10",
        "秦氢元（陕西）能源科技有限公司",
        "上海宝合实业股份独家投资",
    ),
    "高能数造完成B轮融资": ("2026-11-11", "高能数造", "陕西国资平台领投"),
}


def issued(row):
    stamp = datetime.fromisoformat(row["publishDate"].replace("Z", "+00:00"))
    check(stamp.tzinfo, "融资信息发布时间缺时区")
    return stamp.astimezone(CN).date().isoformat()


def archive(request):
    """Iterate the complete catalogue. This list has pinned items and back-dated reposts."""
    limit = 8
    count = None
    seen = set()
    for page in range(1, 81):
        data = request(
            API + "homepageNews/list",
            params=dict(pageNum=page, pageSize=limit, statu=1),
            limit=12500000,
        )
        items = data.get("data") or {}
        rows = items.get("list")
        total = items.get("total")
        check(
            data.get("code") == 200
            and rows
            and isinstance(total, int)
            and (count is None or count == total)
            and items.get("pageNum") == page
            and len(rows) == min(limit, total - len(seen)),
            "西财金服列表示数或页码异常",
        )
        count = total
        for row in rows:
            key = str(row["id"])
            check(key.isdigit() and key not in seen, "融资披露跨页重复")
            seen.add(key)
            if not row.get("publishDate"):
                continue
            day = issued(row)
            title = clean(row["title"])
            if START <= day <= TODAY and ACTION.search(title):
                yield key, day, title
        if len(seen) == total:
            return
    raise ValueError("融资目录超过页数上限")


def identify(day, title, detail, link):
    text = re.sub(r"\s+", "", clean(detail))
    title = re.sub(r"^(?:【创投进行时】[-－]?)|\s+", "", title)
    known = ARCHIVE.get(title)
    if known and day == known[0]:
        check(all(s in text for s in known[1:]), "平台融资披露内容已修改，待复核")
        return None, True
    match = INVESTED.search(text)
    funding = FINANCED.search(text)
    event = match or funding
    if not event:
        return None, False
    phrase = re.split("[。；！？]", text[max(0, event.start() - 24) : event.start()])[-1]
    if PROSPECT.search(phrase) or PROSPECT.search(title) or re.search("拟|计划|尚未|未能|预计", event[0]):
        return None, False
    if match:
        investor, target = match.groups()
        if not re.search("西安|陕西", target) or re.search(
            "公司的|以及|共同|参与|收购|完成|旗下|投资的", target
        ):
            return None, False
        kind, body = (
            "基金下投",
            f"西财金服披露，{investor}完成对{target}的投资。原文按基金简称列示，未指定备案编号。",
        )
    elif funding:
        target = funding[1]
        kind, body = "股权融资", f"西财金服披露{target}的融资进展。本轮出资方尚待核对。"
        if re.search(r"由[^。；]{0,32}基金(?:联合)?投资的" + re.escape(target), text):
            kind, body = "被投企业融资", f"{target}披露后续融资。原有投资关系不代表原股东参与本轮。"
    return dict(
        id="xf" + digest(target, day, title),
        org="xfin",
        date=day,
        kind=kind,
        level="公开报道",
        source="西财金服",
        tags=["ipo", "pe"] if kind != "股权融资" else ["ipo"],
        title=title,
        body=body,
        target=target,
        story=target + " · 股权融资",
        links=[[link, title]],
        dateType="发布日",
    ), False


def financing(request=get_json):
    records = {}
    candidates = {}
    for key, day, title in archive(request):
        # The same release may occur in newsType 1 and 4 under separate IDs.
        candidates.setdefault((day, re.sub(r"\s+", "", title)), key)
    reviewed = 0
    for (day, title), key in candidates.items():
        result = request(API + "news/" + key, limit=12500000)
        data = result.get("data") or {}
        check(
            result.get("code") == 200
            and str(data.get("id")) == key
            and re.sub(r"\s+", "", clean(data.get("title"))) == title
            and data.get("content")
            and issued(data) == day,
            "西财金服详情身份不一致",
        )
        row, done = identify(day, title, data["content"], NOTICE + key)
        reviewed += int(done)
        if row:
            records[row["id"]] = row
    return (
        list(records.values()),
        {},
        (
            f"跨栏目翻至末页，2026 年起复核 {len(candidates)} 则候选原文，{reviewed} 则已并入相关融资或投后记录。"
            "将新增出资、原股东企业的后续融资分开，重复转载只记一次。"
        ),
    )
