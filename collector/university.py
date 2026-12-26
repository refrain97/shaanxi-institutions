"""Commercialisation announcements from Northwestern Polytechnical University."""

import re
from urllib.parse import urljoin

from .base import ROOT, START, TODAY, check, clean, digest, grab, read, soup

HOME = "https://zcgs.nwpu.edu.cn/"
SOURCE = HOME + "cgzh/qyxl/qydt.htm"
CITY = "o" + digest("西安财金投资管理有限公司")
RESERVE = set(read(ROOT / "collector/baseline.json")["ipo"]["names"])
OUKA = "陕西欧卡电子智能科技有限公司"
# A graphic-only announcement is usable for its official title, not its figures.
TITLES = {"26681": ("欧卡智舶完成C轮融资", OUKA)}
VERIFIED = {
    "23051": (
        "西安仿生智芯科技有限公司",
        "西安财金投资管理有限公司",
        "天使轮融资",
        "西安财金为仿生智芯提供天使轮融资，资金用于智能信号链芯片研发、产业化和基础建设。披露未列明具体基金或投资金额。",
        [CITY],
    ),
    "25781": (
        "陕西御风翱翔科技有限责任公司",
        "中科创星、西安财金、川商基金联合投资",
        "数千万元",
        "中科创星、西安财金和川商基金联合投资御风翱翔。首轮融资总额为数千万元，单家机构的出资额未披露。",
        ["casstar", CITY],
    ),
    "23561": (
        OUKA,
        "B+轮融资",
        "近2亿",
        "欧卡智舶披露完成近 2 亿元 B+ 轮融资。本条没有将资金归给特定管理人。",
        [],
    ),
    "26191": (
        "陕西瑞智新能源科技有限公司",
        "Pre-A+轮融资",
        "上海辰耀宜创投资基金",
        "瑞智新能源完成数千万元 Pre-A+ 轮融资，由上海辰耀宜创投资基金独家投资，用于宜兴产业基地建设。按陕西企业融资归档。",
        [],
    ),
}


def reported(ident, title, day, article):
    title = clean(title)
    kind = "股权融资"
    level = "公开报道"
    links = []
    evidence = re.sub(r"\s+", "", article)
    if ident in VERIFIED:
        name, action, value, body, links = VERIFIED[ident]
        check(all(x in evidence for x in [name, action, value]), "校方披露正文与核读依据不符")
        if links:
            kind = "基金下投"
    elif ident in TITLES:
        t, name = TITLES[ident]
        check(title == t, "仅凭标题识别的融资项目发生变化")
        level = "官方目录"
        body = "校方公开栏目列示 C 轮融资。保留原题，未从图片推断金额和出资方。"
    else:
        # Unknown or out-of-province companies require an explicit local legal
        # name in the article. An unnamed investment is not an LP / GP link.
        pattern = (
            r"((?:西安|陕西)[\u4e00-\u9fffA-Za-z0-9（）]{2,26}?(?:有限责任公司|股份有限公司|有限公司))"
        )
        hit = re.search(
            pattern + r"(?:（(?:以下简称|简称)[^）]{1,18}）)?(?:顺利|成功|正式)?完成[^。，；]{1,18}融资",
            evidence[:360],
        )
        if not hit:
            return
        name = hit[1]
        level = "官方目录"
        body = "校方公开栏目披露该企业融资进展。以原文为准，未指定管理人。"
    key = "o" + digest(name)
    url = HOME + "info/1022/" + ident + ".htm"
    item = dict(
        id="n" + ident,
        org=key,
        kind=kind,
        date=day,
        title=title,
        source="西工大资产公司",
        target=name,
        level=level,
        dateType="发布日",
        links=[[url, title]],
        body=body,
        tags=["ipo"],
    )
    if links:
        item.update(
            related=links,
            tags=["ipo", "pe", "state"],
            story=name + " · 首轮融资" if ident == "25781" else name + " · 天使轮融资",
        )
    if name == OUKA:
        item["story"] = "欧卡智舶 · 融资进展"
    return item, name


def collect():
    url = SOURCE
    seen = set()
    orgs = {}
    events = []
    for n in range(1, 55):
        dom = soup(grab(url))
        dates = []
        for a in dom.select('a[href*="/1022/"]'):
            when = a.select_one("time")
            if not when:
                continue
            day = clean(when.get_text())
            check(re.fullmatch(r"20\d\d-\d\d-\d\d", day) and day <= TODAY, "西工大公开日期待核")
            dates.append(day)
            if day < START:
                continue
            title = clean(a.get("title") or a.select_one("h4").get_text(" "))
            if not re.search("完成.{0,18}融资|获得.{0,20}融资|新一轮融资|首轮融资", title):
                continue
            link = urljoin(url, a["href"])
            check(
                re.fullmatch(r"https://zcgs[.]nwpu[.]edu[.]cn/info/1022/\d+[.]htm", link),
                "校方企业动态链接异常",
            )
            ident = link.rsplit("/", 1)[1].split(".")[0]
            if ident in seen:
                continue
            seen.add(ident)
            page = soup(grab(link))
            body = page.select_one("#vsb_content")
            check(
                body
                and title in clean(page.title.get_text(" "))
                and "发布时间：" + day in re.sub(r"\s+", "", page.get_text(" ")),
                "校方发布正文、标题或日期待核",
            )
            row = reported(ident, title, day, clean(body.get_text(" ")))
            if not row:
                continue
            entry, name = row
            events.append(entry)
            if name not in RESERVE:
                orgs[entry["org"]] = dict(
                    name=name, kind="ipo", scope="陕西融资企业", src=link, asof=day
                )
        check(dates, "校方目录未找到带日期的文章")
        more = next((a for a in dom.select("a[href]") if clean(a.get_text()) == "下页"), None)
        if not more or sum(d < START for d in dates) >= 2:
            break
        nxt = urljoin(url, more["href"])
        check(
            nxt != url and re.fullmatch(r"https://zcgs[.]nwpu[.]edu[.]cn/cgzh/qyxl/qydt/\d+[.]htm", nxt),
            "校方目录翻页异常",
        )
        url = nxt
    else:
        raise ValueError("校方目录页数超限")
    check(set(VERIFIED) | set(TITLES) <= seen, "往期校方披露尚未读完")
    return (
        events,
        orgs,
        f"核对校方企业动态 {n} 页，按发布日归档。投资方未明确或仅有外省投资方的，单列为企业融资。",
    )
