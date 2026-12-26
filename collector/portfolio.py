"""Tie a manager to a product only when the filing and project evidence agree."""

import re

from .base import ROOT, START, TODAY, check, clean, digest, grab, read, soup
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
for _number, _fund in read(ROOT / "collector/positions.json")["funds"].items():
    check(_number not in ANCHORS or tuple(_fund) == ANCHORS[_number], "产品公示记录冲突")
    ANCHORS[_number] = tuple(_fund)
DISCLOSURES = read(ROOT / "collector/disclosures.json")
for _number, _fund in DISCLOSURES["funds"].items():
    check(_number not in ANCHORS, "同一产品只保存一份身份")
    ANCHORS[_number] = tuple(_fund)


def checked_disclosures(orgs, docs):
    """Cross-check archival exchange documents against the unfiltered title register."""
    orgs.update(DISCLOSURES["orgs"])
    lookup = {row[4].lower(): row for row in docs.values()}
    for record in DISCLOSURES["events"]:
        if record["source"] == "披露易":
            for link in record["links"]:
                if not link[0].startswith("https://www1.hkexnews.hk/"):
                    continue
                doc = lookup[link[0].lower()]
                check(doc[1:4] == [record["org"], record["date"], link[1]], "港股项目资料不一致")
        yield dict(record)


def product(number):
    name, manager, mid, date, ident = ANCHORS[number]
    return dict(name=name, number=number, manager=manager, filed=date, url=FUND + ident + ".html")


def same_manager(ref, orgs, allowed):
    key = ref["manager"]
    mid = ANCHORS[ref["number"]][2]
    org = orgs[key]
    if org["kind"] == "source" and "pe" in allowed:
        return key == "regional" + mid and org["src"].endswith("/" + mid + ".html")
    return org["kind"] in allowed and org.get("mid") == mid


def check_anchor(row, orgs):
    parts = row.get("participants", [])
    if parts:
        expected = DISCLOSURES["rounds"].get(row["id"])
        check(
            expected and expected[0] == row["target"] and len(parts) == len(expected[1]),
            "融资轮次与来源不一致",
        )
        check(len({x["number"] for x in parts}) == len(parts), "同轮同一产品被重复登记")
        for info, (number, role, pct, page) in zip(parts, expected[1]):
            check(info == dict(product(number), role=role, pct=pct, page=page), "基金及股东表位置不一致")
            check(same_manager(info, orgs, ("pe",)), "参与产品的管理人不一致")
            check(
                row["date"] >= info["filed"] and info["url"] in [x[0] for x in row["links"]],
                "本轮备案日或公示不符",
            )
            check(
                0 < float(pct.rstrip("%")) <= 100 and type(page) is int and page > 0,
                "持股比例或页码异常",
            )
    ref = row.get("product")
    if ref is None:
        return
    number = ref["number"]
    check(number in ANCHORS and ref == product(number), "产品档案与备案关联不一致")
    key = ref["manager"]
    allowed = ("sec", "pe") if row["kind"] in ("持股披露", "定增获配") else ("pe",)
    check(same_manager(ref, orgs, allowed), "产品管理人身份不一致")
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
    if row["id"] == "f2603261747104014":
        check(row["number"] == "SBST37" and row["org"] == "P1066106", "西安创星未来公示有变化")
        row.update(story="西安创星未来 · 产品备案及新增入伙", stage="产品备案")
    if row["id"] == "r955d875bc607d5a0" and "先投后股" in row["title"]:
        check("4ba3fb17f13b49c6af8594f750c61f48" in row["links"][0][0], "先投后股来源不符")
        row.update(
            kind="先投后股",
            level="公开报道",
            stage="首批转股",
            body="陕西丝路天图卫星科技有限公司、西安言古科技有限责任公司分别与西安财金先投后股投资合伙企业（有限合伙）签订股权投资协议。按财政资金转股记录，未归入新增私募备案或基金下投。",
        )
        proof = "https://www.xfigc.com/detail?menuId=ae935342266844fcb4d6ddb18e107371&postId=4ba3fb17f13b49c6af8594f750c61f48"
        if not any(item[0] == proof for item in row["links"]):
            row["links"].append([proof, "西安财金集团 · 首批转股企业及受托管理关系"])
    # One row per financing announcement, even when several verified funds participate.
    if row["id"] in DISCLOSURES["rounds"]:
        target, records = DISCLOSURES["rounds"][row["id"]]
        row["target"] = target
        if row["id"] == "c1225401842" and target == "龙腾半导体股份有限公司":
            row["related"] = ["o" + digest(target)]
            row["tags"] = sorted(set(row["tags"]) | {"ipo"})
        if row["id"] == "o1ee498a9fa865aaa":
            check("1225649257" in row["links"][0][0], "武汉项目协议原文变化")
            row.update(story="西安奕材 · 武汉奕材增资", stage="签约并开始交割")
        if row["id"] == "c1225563342":
            row["links"].append(
                [
                    "https://static.cninfo.com.cn/finalpage/2026-06-24/1225383043.PDF",
                    "珠海奕源 Pre-A+ 轮协议 · 增资方与持股比例",
                    "第 2–3 页",
                ]
            )
        row["participants"] = []
        for number, role, pct, page in records:
            ref = product(number)
            row["participants"].append(dict(ref, role=role, pct=pct, page=page))
            if not any(link[0] == ref["url"] for link in row["links"]):
                row["links"].append(
                    [ref["url"], "中基协 · " + ref["name"], number + " · " + ref["filed"] + " 备案"]
                )
        row["tags"] = sorted(set(row["tags"]) | {"pe"} | ({"ipo"} if "奕材" in row["story"] else set()))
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
