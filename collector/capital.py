"""Two dated archive scans for 陕投资本 and 陕投集团, with a rolling overlap after a full pass."""

import os
import re
from datetime import date
from urllib.parse import urljoin, urlsplit

from .base import START, TODAY, check, clean, digest, grab, previous, shift, soup
from .portfolio import DEALS, DISCLOSURES

PARENT = "o" + digest("陕西投资集团有限公司")
PARENT_SITE = "https://www.sxigc.com"
ARCHIVE = PARENT_SITE + "/list/"
GROUP = "陕投集团 · 业务与国资动态"
CAPITAL = "陕投资本 · 项目与公司新闻"
BASE = "https://www.sxstzb.com/news/"
PROJECTS = BASE + "list_11.html"
REVIEWED = {
    link[0]
    for r in [*DISCLOSURES["events"], *DEALS["events"], *DEALS["updates"].values()]
    for link in r.get("links", [])
}
REVIEWED.add(PARENT_SITE + "/article/17221")
GROUP_SECTIONS = {"jituanyaowen": "集团要闻", "gongzuodongtai": "工作动态", "guozizixun": "国资资讯"}
CAPITAL_SECTIONS = {"11": "项目动态", "10": "公司新闻"}
FRESH = re.compile(r"陕投资本成长基金(?:公司)?完成对([^，。；、\s]{2,32})投资[！!]?$")
PLANS = re.compile("拟|计划|意向|尚未|即将|预计|未完成|有望|若完成|未参与|并未|准备投资|目标投资")
PARTNERS = re.compile(r"签署(?:战略)?合作协议|签订.{0,4}合作协议|签约加入|战略合作框架协议")
PROJECT = re.compile("正式开工|建成投产|成功并网|正式投产|项目投运")
FINANCING = re.compile(
    "成功发行|发行.{0,16}(?:债券|票据)|增资扩股|REITs|完成.{0,8}增资|资产证券化|融资租赁.{0,6}落地|保荐.{2,14}登陆|主承销|发行.{0,8}CMBS",
    re.I,
)
SKIP = re.compile("获评|入编|榜单|调研|宣传|典型案例|荣获|座谈|培训|演练|表彰|年鉴|党建|考察|周年|工作会")


def first_day(name, full=False):
    if not full and os.environ.get("ARCHIVE_SCAN") != "1":
        r = next((r for r in previous().get("reports", []) if r["name"] == name), {})
        last = r.get("lastSuccess", "")[:10]
        if START <= last <= TODAY:
            return max(START, shift(last, -14))
    return START


def directory(raw, section, corporate):
    page = soup(raw)
    label = (GROUP_SECTIONS if corporate else CAPITAL_SECTIONS)[section]
    check(page.title and label in page.title.get_text(), "栏目标题有变 " + label)
    results = []
    if corporate:
        for a in page.select('a[href^="/article/"]'):
            date_node = a.select_one(".date")
            if not date_node:
                continue
            title = a.select_one(".title")
            href = a["href"].removesuffix("?alias=" + section)
            check(title and re.fullmatch(r"/article/\d+", href), "陕投集团原文链接有变")
            results.append(
                ("-".join(date_node.stripped_strings), clean(title.get_text()), PARENT_SITE + href)
            )
    else:
        for a in page.select("a[href]"):
            title = a.select_one("h5")
            stamp = a.select_one("span.time")
            if not (title and stamp):
                continue
            link = urlsplit(urljoin(BASE, a["href"]))
            check(
                link.netloc == "www.sxstzb.com"
                and link.scheme in ("https", "http")
                and re.fullmatch(r"/news/\d+\.html", link.path),
                "陕投资本原文链接有变",
            )
            results.append(
                (stamp.get_text(strip=True), clean(title.get_text()), "https://www.sxstzb.com" + link.path)
            )
    check(len(results) == (5 if corporate else 6), "栏目条数变化 " + label)
    return results


def archive(reader, sections, start, corporate):
    seen = {}
    for key in sections:
        last = "9999-12-31"
        current = set()
        for num in range(1, 1001):
            if corporate:
                url = ARCHIVE + key + (f"?page={num}" if num > 1 else "")
            else:
                url = BASE + "list_" + key + (f"-{num}" if num > 1 else "") + ".html"
            lines = directory(reader(url), key, corporate)
            for day, title, href in lines:
                check(
                    date.fromisoformat(day).isoformat() == day
                    and day <= last
                    and title
                    and href not in current,
                    "栏目日期倒序或翻页有变",
                )
                current.add(href)
                last = day
                if start <= day <= TODAY:
                    check(href not in seen or seen[href] == (day, title), "跨栏目同一公示不符")
                    seen[href] = (day, title)
            if last < start:
                break
        else:
            raise ValueError("未回溯至指定起始日")
    return seen


def investment(raw, day, title, href):
    match = FRESH.fullmatch(title)
    if not match or PLANS.search(title):
        return
    page = soup(raw)
    heading = page.select_one(".ar_title h3")
    stamp = page.select_one(".ar_title .time")
    text = page.select_one(".ar_article")
    check(heading and text and stamp and clean(heading.get_text()) == title, "项目动态标题变化")
    parts = stamp.get_text(" ", strip=True).split()
    check(
        len(parts) == 2 and parts[1].replace(".", "-") + "-" + parts[0].zfill(2) == day,
        "项目动态发布日变化",
    )
    section = re.sub(r"\s+", "", text.get_text(strip=True))[:420]
    issuer = match[1]
    if PLANS.search(section[:140]):
        return
    name = re.search(
        r"(?:^|[，。；])(?:近日[，、]?|\d{1,2}月\d{1,2}日[，、]?)?(?:陕投资本成长基金(?:公司)?完成对)?([一-龥a-zA-Z（）0-9]{0,12}"
        + re.escape(issuer)
        + r"[一-龥a-zA-Z（）0-9]{0,18}有限公司)(?:投资|宣布完成|完成|[，。])",
        section,
    )
    if not name:
        return
    target = name[1]
    action = re.search(
        r"本轮(?:融资|投资)?由陕投资本成长基金(?:公司)?(?:独家|联合)?(领投|跟投|投资)", section
    )
    confirmed = (
        "陕投资本成长基金完成对" + target + "投资" in section
        or "陕投资本成长基金公司完成对" + target + "投资" in section
    )
    if not (confirmed or (action and "完成" in section[: action.start()])):
        return
    role = action[1] if action else "投资"
    return dict(
        id="st" + digest(href),
        org="stzb",
        target=target,
        kind="基金下投",
        date=day,
        dateType="发布日",
        stage=role,
        title=title,
        source="陕投资本",
        tags=["pe", "state"],
        level="公开报道",
        related=["P1033981", PARENT],
        body=f"陕投资本成长基金披露对{target}的{role}。按机构发布日归档，未推定出资额、投资日或对应产品。",
        story="陕投资本成长基金 · " + issuer,
        links=[[href, title]],
    )


def projects(reader=grab, full=False):
    start = first_day(CAPITAL, full)
    items = archive(reader, CAPITAL_SECTIONS, start, False)
    rows = []
    pending = 0
    checked = 0
    for href, (day, title) in items.items():
        if not FRESH.fullmatch(title):
            continue
        row = investment(reader(href), day, title, href)
        if href in REVIEWED:
            check(row, "原有项目披露内容需复核")
            checked += 1
        elif row:
            rows.append(row)
        else:
            pending += 1
    return (
        rows,
        {},
        f"自 {start} 检查 {len(items)} 条公司与项目新闻，复核 {checked} 条已归档投资原文，另识别 {len(rows)} 条明确下投。待核对主体 {pending} 条。",
    )


def group(reader=grab, full=False):
    start = first_day(GROUP, full)
    items = archive(reader, GROUP_SECTIONS, start, True)
    rows = []
    for href, (day, title) in items.items():
        if href in REVIEWED or SKIP.search(title) or PLANS.search(title):
            continue
        if FINANCING.search(title):
            kind = "融资与承销"
        elif PARTNERS.search(title):
            kind = "合作签约"
        elif PROJECT.search(title):
            kind = "项目进展"
        elif re.search(r"股权转让|完成收购|吸收合并|完成重组", title):
            kind = "资产交易"
        else:
            continue
        row = dict(
            id="r" + digest(PARENT, href, day),
            org=PARENT,
            source="陕投集团",
            title=title,
            kind=kind,
            date=day,
            dateType="发布日",
            level="官方目录",
            tags=["ipo", "state"] if kind == "融资与承销" else ["state"],
            links=[[href, title]],
        )
        if title.startswith("西部证券"):
            row["related"] = ["002673.SZ"]
        rows.append(row)
    return (
        rows,
        {},
        f"自 {start} 检查集团要闻、工作动态、国资资讯 {len(items)} 条，融资、签约及投产项目按原文地址归档。已核读项目优先。",
    )
