"""Tie a manager to a product only when the filing and project evidence agree."""

import re

from .base import START, TODAY, check, clean, digest, grab, soup
from .funds import FUND, filing, paged

JK = "https://www.xajkfh.com/c/node_13/index.shtml"
JK_COMPANY = "西安经发资产管理有限公司"
JK_NUMBER = "P1068028"
JK_ID = "1801111012103460"
TALENT = "https://www.xfimc.com/business?menuId=d387417f0cce438483c885bac7d7395c"
# Older filings serve as relationship evidence only. They are outside the year totals.
ANCHORS = {
    "SBBK77": (
        "西安经开民营企业成长基金合伙企业（有限合伙）",
        "P1068028",
        "1801111012103460",
        "2025-09-16",
        "2509161537105759",
    ),
    "SALW26": (
        "西安经发工业创新投资基金合伙企业（有限合伙）",
        "P1068028",
        "1801111012103460",
        "2024-07-11",
        "2407120900101588",
    ),
    "SZP128": (
        "西安市人才发展基金合伙企业（有限合伙）",
        "P1072388",
        "2107011552108284",
        "2023-05-25",
        "2305251735102018",
    ),
}


def product(number):
    name, manager, mid, date, ident = ANCHORS[number]
    return dict(name=name, number=number, manager=manager, filed=date, url=FUND + ident + ".html")


def check_anchor(row, orgs):
    ref = row.get("product")
    if ref is None:
        return
    number = ref["number"]
    check(number in ANCHORS and ref == product(number), "产品档案与备案关联不一致")
    key = ref["manager"]
    check(orgs[key]["kind"] == "pe" and orgs[key]["mid"] == ANCHORS[number][2], "产品管理人身份不一致")
    check(
        row["date"] >= ref["filed"] and ref["url"] in [x[0] for x in row["links"]],
        "缺少基金公示或披露日期早于备案",
    )
    if row["kind"] == "基金下投":
        check(
            row["org"] == key and ref["name"] in row["body"] and row.get("target"), "下投主体或项目缺失"
        )


def assign(row, number):
    ref = product(number)
    row["product"] = ref
    if not any(x[0] == ref["url"] for x in row["links"]):
        row["links"].append(
            [ref["url"], "中基协 · " + ref["name"], ref["number"] + " · " + ref["filed"] + " 备案"]
        )


def join(row):
    # This news concerns an investee's later financing. It does not identify
    # the talent fund as the new investor.
    if row["id"] == "r233ede8cd6efa6d5" and row["kind"] == "被投企业融资" and "秦氢元" in row["title"]:
        assign(row, "SZP128")
        row["target"] = "秦氢元"
        if not any(x[0] == TALENT for x in row["links"]):
            row["links"].append([TALENT, "西安财金集团 · 基金管理", "市人才发展基金受托管理关系"])
    return row


def jk_document(raw, url, date, title, funds):
    dom = soup(raw)
    text = dom.select_one(".ar_article")
    stamp = dom.select_one(".ll span")
    check(text and stamp and date.replace("-", "/") in stamp.get_text(), "经开金信披露日期待核")
    check(
        dom.title and title in clean(dom.title.get_text()).replace("\u200b", ""), "文章标题与目录不匹配"
    )
    article = re.sub(r"\s+", "", text.get_text())
    opening = article.split("。")[0]
    if JK_COMPANY not in opening:
        return
    # Require the complete legal names, a completed action and its named object.
    found = re.search(
        r"完成对([\u4e00-\u9fffA-Za-z0-9（）]{3,38}?(?:有限责任公司|股份有限公司|有限公司))(?:（以下简称“[^”]{1,16}”）)?的投资",
        opening,
    )
    if not found:
        return
    if re.search("拟|计划|尚未|未完成|将于|未能|有望|预计", opening):
        return
    matches = [k for k in funds if k in ANCHORS and ANCHORS[k][0] in opening]
    if len(matches) != 1:
        return
    number = matches[0]
    fund = product(number)
    target = found[1]
    check(fund["manager"] == JK_NUMBER and fund["filed"] <= date, "经发基金发行人与项目不匹配")
    title2 = title.split("：", 1)[-1].strip()
    row = dict(
        id="p" + digest("jingkai", url),
        org=JK_NUMBER,
        kind="基金下投",
        level="公开报道",
        source="西安经开金信",
        date=date,
        dateType="发布日",
        title=title2,
        target=target,
        tags=["pe", "state"],
        body=f"{fund['name']}完成对{target}的投资。按机构披露日归档，原文未列明本次出资金额。",
        links=[[url, title, "机构官网 · 公司动态"]],
        story="经发资产 · " + target,
    )
    assign(row, number)
    return row


def jingkai():
    manager = dict(mid=JK_ID, code=JK_NUMBER)
    funds = set()
    for item in paged("fund", {"keywordCode": JK_NUMBER}):
        if item.get("fundNo") not in ANCHORS:
            continue
        entry = filing(item, manager, "1900-01-01")
        ref = product(entry["number"])
        check(
            (entry["title"], entry["date"], entry["links"][0][0])
            == (ref["name"], ref["filed"], ref["url"]),
            "经发资产产品信息有更新，等待重新核对",
        )
        funds.add(entry["number"])
    check({"SBBK77", "SALW26"} <= funds, "本次未能完整核对两只存量产品")
    url = JK
    items = {}
    seen = set()
    for n in range(1, 20):
        dom = soup(grab(url))
        dates = []
        for a in dom.select('a[href*="/c/20"]'):
            h = a.select_one("h4")
            stamp = a.select_one(".txt h6 font")
            if not h or not stamp:
                continue
            match = re.search(r"20\d\d-\d\d-\d\d", stamp.get_text())
            check(match and match[0] <= TODAY, "经开金信目录日期异常")
            d = match[0]
            dates.append(d)
            title = clean(h.get_text()).replace("\u200b", "").strip()
            link = a["href"]
            if link in seen or d < START:
                continue
            seen.add(link)
            if not re.search("投资|领投|参投", title):
                continue
            check(
                re.fullmatch("https://www[.]xajkfh[.]com/c/" + d[:4] + "/[0-9]+[.]shtml", link),
                "经开金信链接异常",
            )
            record = jk_document(grab(link), link, d, title, funds)
            if record:
                items[link] = record
        check(dates, "经开金信目录异常")
        nxt = dom.select_one(".j_pages a[rel=next]")
        # A pinned older article can precede the current notices on page one.
        if max(dates) < START or not nxt:
            break
        url = nxt.get("href", "")
        check(url == JK.replace(".shtml", f"_{n + 1}.shtml"), "经开金信目录跳页")
    else:
        raise ValueError("经开金信目录没有抵达年初")
    check(len(items) >= 3, "历史下投披露不完整")
    return (
        list(items.values()),
        {},
        f"核对 {n} 页公司动态及协会公示。仅在正文同时列出经发资产、基金全称、被投公司全称和完成投资表述时关联。2026 年前的备案只用于核实关联。",
    )
