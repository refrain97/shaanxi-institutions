"""Tie a manager to a product only when the filing and project evidence agree."""

import re
from copy import deepcopy
from datetime import date

from .base import ROOT, START, TODAY, check, clean, digest, grab, read, soup
from .funds import FUND, MANAGER, filing, paged
from .local_funds import MEMBER, SUB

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
DEALS = read(ROOT / "collector/deployments.json")
EXTENSIONS = read(ROOT / "collector/evidence.json")
ISSUERS = read(ROOT / "collector/issuers.json")
PLACEMENTS = read(ROOT / "collector/placements.json")
TRAILS = read(ROOT / "collector/fund_trails.json")
REPORTS = read(ROOT / "collector/report_supplement.json")
FUNDING = read(ROOT / "collector/funding_context.json")
FOLLOWUPS = read(ROOT / "collector/project_followups.json")
REGISTERS = (DEALS, EXTENSIONS, ISSUERS, PLACEMENTS, TRAILS, REPORTS, FUNDING, FOLLOWUPS)
ROUNDS = {}
for _bank in (DISCLOSURES, *REGISTERS):
    for _number, _fund in _bank["funds"].items():
        check(_number not in ANCHORS, "同一产品只保存一份身份")
        ANCHORS[_number] = tuple(_fund)
    check(not set(ROUNDS).intersection(_bank["rounds"]), "重复登记项目")
    ROUNDS.update(_bank["rounds"])


PREVIOUS_ROUNDS = ROUNDS.copy()
for _key, _extras in ISSUERS.get("additional", {}).items():
    _company, _original = ROUNDS[_key]
    check(all(r[1] == "增资前股东" for r in _original + _extras), "增资前股东身份待核对")
    ROUNDS[_key] = [_company, sorted(_original + _extras, key=lambda t: -float(t[2].rstrip("%")))]


ROUNDS_V8 = ROUNDS.copy()
for _key, _extras in REPORTS.get("additional", {}).items():
    _company, _original = ROUNDS[_key]
    check(
        all(r[1] in {orig[1] for orig in _original} and "股东" in r[1] for r in _extras),
        "不得将股东名单扩充为新增投资",
    )
    ROUNDS[_key] = [_company, _original + _extras]


def report_notes(docs, version=13):
    """Retain original earnings cards. Require cited evidence. Distinguish direct issuer disclosures from named funds."""
    notes = ISSUERS.get("notes", {}).copy()
    if version >= 11:
        check(not notes.keys() & REPORTS["notes"].keys(), "重复的报告附注")
        notes.update(REPORTS["notes"])
    if version >= 13:
        check(not notes.keys() & FOLLOWUPS["notes"].keys(), "重复的投资进度披露")
        notes.update(FOLLOWUPS["notes"])
    for ident, data in notes.items():
        doc, stock, date, number, pages, kind, title, body, stage, story, target, *calendar = data
        check(ident.startswith("fn") and doc in docs and doc.startswith(("c", "h")), "投资附注缺少公告目录")
        _, issuer, posted, original, url = docs[doc]
        check(
            [issuer, posted] == [stock, date] and pages and len(calendar) <= 1,
            "投资附注的日期、发行人或页码不符",
        )
        multi = ident in ROUNDS
        if multi:
            check(not number and kind != "基金下投", "多产品附注需单列披露口径")
            manager = ANCHORS[ROUNDS[ident][1][0][0]][1]
        elif number:
            manager = ANCHORS[number][1]
        else:
            check(kind in ("资产交易", "股权转让", "对外投资"), "基金类投资附注须有明确产品")
            manager = issuer
        row = dict(
            id=ident,
            org=manager,
            reportId=doc,
            date=date,
            dateType="披露日",
            title=title,
            body=body,
            kind=kind,
            story=story,
            target=target,
            stage=stage,
            level="原文核读",
            source="披露易" if doc.startswith("h") else "巨潮资讯",
            tags=["listed", "sec" if number in REPORTS["securities"] else "pe"]
            if number or multi
            else ["listed"],
            links=[[url, original, "第 " + pages + " 页"]],
        )
        if number or multi:
            row["related"] = [stock]
        if number:
            assign(row, number)
        if calendar:
            row["dates"] = calendar[0]
        yield row


def checked_disclosures(orgs, docs):
    """Cross-check archival exchange documents against the unfiltered title register."""
    orgs.update(DISCLOSURES["orgs"])
    for register in REGISTERS:
        orgs.update(register["orgs"])
    for register in reversed(REGISTERS):
        yield from deepcopy(register["events"])
    yield from report_notes(docs)
    lookup = {row[4].lower(): row for row in docs.values()}
    for record in DISCLOSURES["events"]:
        if record["source"] == "披露易":
            for link in record["links"]:
                if not link[0].startswith("https://www1.hkexnews.hk/"):
                    continue
                doc = lookup[link[0].lower()]
                check(doc[1:4] == [record["org"], record["date"], link[1]], "港股项目资料不一致")
        yield deepcopy(record)


def product(number):
    name, manager, mid, date, ident = ANCHORS[number]
    path = SUB if number in DEALS["subfunds"] or number in REPORTS["subfunds"] else FUND
    return dict(name=name, number=number, manager=manager, filed=date, url=path + ident + ".html")


def same_manager(ref, orgs, allowed):
    key = ref["manager"]
    mid = ANCHORS[ref["number"]][2]
    org = orgs[key]
    if org["kind"] == "source" and "pe" in allowed:
        directory = (
            MEMBER
            if ref["number"] in DEALS["subfunds"] or ref["number"] in REPORTS["subfunds"]
            else MANAGER
        )
        return key == "regional" + mid and org["src"] == directory + mid + ".html"
    return org["kind"] in allowed and org.get("mid") == mid


def participant(record):
    """Financial tables have a percentage and page. News has only an attributed role."""
    number, role, *detail = record
    ref = product(number)
    if role in ("现金认购", "方案列名", "新增股份持有人"):
        page, *payment = detail
        check(type(page) is int and page > 0, "缺少发行文件页码")
        check(len(payment) == int(role == "现金认购"), "方案与认购结果混淆")
        if not payment:
            return dict(ref, role=role, page=page)
        received = payment[0]
        check(
            set(received) == {"priceFen", "quantity", "cashFen"}
            and all(type(x) is int and 0 < x < 2**53 for x in received.values())
            and received["quantity"] * received["priceFen"] == received["cashFen"],
            "逐只基金认购金额不符",
        )
        return dict(ref, role=role, page=page, subscription=deepcopy(received))
    if role in ("公司控制的结构化主体", "未纳入合并范围的结构化主体", "报告列为其他关联方"):
        check(len(detail) == 1 and type(detail[0]) is int and detail[0] > 0, "基金附注缺少页码")
        return dict(ref, role=role, reportPage=detail[0])
    if role == "交易前股东":
        pct, page, terms = detail
        check(0 < float(pct.rstrip("%")) <= 100 and page > 0, "标的股东表错误")
        # All consideration amounts are in fen. The issuer rounds down separately per counterparty.
        check(
            set(terms) == {"cashFen", "stockFen", "priceFen", "firstShares", "sharePage"}
            and all(type(x) is int and x >= 0 for x in terms.values())
            and terms["priceFen"] > 0
            and terms["sharePage"] > 0
            and terms["firstShares"] == terms["stockFen"] // terms["priceFen"] > 0,
            "重组对价与股份数量不符",
        )
        return dict(ref, role=role, pct=pct, page=page, consideration=deepcopy(terms))
    if len(detail) == 2:
        pct, page = detail
        check(
            0 < float(pct.rstrip("%")) <= 100 and type(page) is int and page > 0,
            "持股比例或页码异常",
        )
        return dict(ref, role=role, pct=pct, page=page)
    check(len(detail) == 1 and role in ("领投", "跟投", "联合投资", "投资", "原投资方"), "投资角色不明确")
    # Keep the name as printed, even when the notice abbreviates the legal form.
    name = detail[0]
    stem = name.removesuffix("基金")
    # The issuer's announcement shortens 苏州工业园区 to 苏州. Match only
    # the checked legal entity. 陕西力拓信新 is the separate QFLP feeder.
    suzhou = (number, name, ref["name"]) == (
        "SATB15",
        "苏州力拓信新股权投资基金",
        "苏州工业园区力拓信新股权投资基金合伙企业（有限合伙）",
    )
    check(suzhou or (len(stem) >= 4 and ref["name"].startswith(stem)), "披露名称与产品不一致")
    return dict(ref, role=role, citedName=name)


def check_funding(row):
    """Preserve the distinction between whole rounds, named investments and earlier reports."""
    actual = row.get("funding")
    update = FUNDING["updates"].get(row["id"], FOLLOWUPS["updates"].get(row["id"], {}))
    expected = update.get("funding")
    check(expected == actual, "融资报道、轮次、角色或总额发生变化")
    if actual is None:
        return
    check(
        row["kind"] == "基金下投"
        and row["target"] == update["target"]
        and bool(actual["investor"] and actual["role"] and actual["round"])
        and all(isinstance(value, str) for value in actual.values())
        and set(actual).issubset({"reported", "investor", "role", "round", "amount", "contribution"})
        and (not actual["contribution"] or actual["contribution"] != actual["amount"]),
        "下投主体、融资轮次或出资金额口径不符",
    )
    if not actual.get("reported"):
        return
    link = update["links"][0]
    check(
        row["org"] == "casstar"
        and not actual["contribution"]
        and row.get("dateType") == "发布日"
        and row["id"] == "p" + digest("star", row["date"], row["title"])
        and "「" + row["target"] + "」" in row["title"]
        and date.fromisoformat(actual["reported"]) <= date.fromisoformat(row["date"])
        and link[2].startswith(actual["reported"])
        and link in row["links"]
        and all(key not in row for key in ("subscription", "participants", "product", "allocation")),
        "机构披露日、原报道或整轮融资口径不符",
    )


def check_anchor(row, orgs, version=13):
    from . import listing_flow

    if row.get("kind") == listing_flow.KIND:
        return listing_flow.validate(row, orgs)
    parts = row.get("participants", [])
    if parts:
        expected = (ROUNDS if version >= 11 else ROUNDS_V8 if version >= 8 else PREVIOUS_ROUNDS).get(
            row["id"]
        )
        check(
            expected and expected[0] == row["target"] and len(parts) == len(expected[1]),
            "融资轮次与来源不一致",
        )
        check(len({x["number"] for x in parts}) == len(parts), "同轮同一产品被重复登记")
        for info, record in zip(parts, expected[1]):
            check(info == participant(record), "基金名称、角色或股东表位置不一致")
            if "subscription" in info:
                check(
                    row["kind"] == "基金下投"
                    and row["source"] == "全国股转系统"
                    and "认购结果" in row["links"][0][1]
                    and not row.get("subscription")
                    and info["manager"] == row["org"],
                    "多只产品认购非同一事项",
                )
            if "consideration" in info:
                check(row["kind"] == "并购重组" and not row.get("shares"), "重组对价混入新投资")
            if "reportPage" in info:
                note_kind = "关联方披露" if info["role"] == "报告列为其他关联方" else "基金份额披露"
                check(row["kind"] == note_kind and row.get("reportId"), "财报附注混入新投资")
            if "citedName" in info:
                check(
                    (info["role"] == "原投资方") == (row["kind"] == "被投企业融资"),
                    "历史投资方与本轮投资方混淆",
                )
                check(info["citedName"] in row["body"], "缺少原文所列产品名称")
            release = row["kind"] == "限售解禁" and info["role"] == "本批解禁占总股本"
            group = "sec" if release and info["number"] in REPORTS["securities"] else "pe"
            check(same_manager(info, orgs, (group,)), "参与产品的管理人不一致")
            if release:
                check(group in row["tags"] and not row.get("shares"), "解禁与成交或产品类别混淆")
            check(
                row["date"] >= info["filed"] and info["url"] in [x[0] for x in row["links"]],
                "本轮备案日或公示不符",
            )
    ref = row.get("product")
    if "productRole" in row:
        check(
            ref
            and REPORTS["updates"].get(row["id"], {}).get("productRole") == row["productRole"]
            and row["kind"] == "并购重组"
            and row.get("target"),
            "历史股东与新增投资混淆",
        )
    if ref is None:
        return
    number = ref["number"]
    check(number in ANCHORS and ref == product(number), "产品档案与备案关联不一致")
    key = ref["manager"]
    if row["kind"] == "上市公司持有基金":
        check(
            row.get("reportId")
            and row.get("related")
            and row["org"] == key
            and row["target"] == ref["name"]
            and not row.get("shares")
            and (number in REPORTS["securities"]) == (orgs[key]["kind"] == "sec"),
            "上市公司投资基金的方向或产品类别有误",
        )
    allowed = (
        ("sec", "pe")
        if row["kind"] in ("持股披露", "定增获配", "新股网下获配", "资管计划持股", "上市公司持有基金")
        or (row.get("ticker", "").endswith(".NQ") and row["kind"] in ("认购方案", "发行终止", "发行进度"))
        else ("pe",)
    )
    check(same_manager(ref, orgs, allowed), "产品管理人身份不一致")
    earlier_note = (
        version >= 11
        and REPORTS["before"].get(row["id"]) == number
        and row["kind"] == "基金份额披露"
        and row.get("reportId") == REPORTS["notes"][row["id"]][0]
        and row["date"] < ref["filed"]
        and ref["name"] in row["body"]
        and "早于" in row["body"]
    )
    check(
        (row["date"] >= ref["filed"] or earlier_note) and ref["url"] in [x[0] for x in row["links"]],
        "缺少基金公示或披露日期早于备案",
    )
    if row["kind"] == "基金下投":
        check(row["org"] == key and ref["name"] in row["body"] and row.get("target"), "下投主体或项目缺失")


def assign(row, number):
    ref = product(number)
    row["product"] = ref
    if not any(x[0] == ref["url"] for x in row["links"]):
        row["links"].append(
            [ref["url"], "中基协 · " + ref["name"], ref["number"] + " · " + ref["filed"] + " 备案"]
        )


def join(row):
    # A ceremony, a fund-unit sale and a receivable sale have distinct meanings.
    links = {
        "gp510249f41efae70b": ("SBJD47", "君盈启睿生物经济"),
        "gpdd0abc987fa9b2fd": ("SATB15", "苏州力拓信新"),
        "g0061cf8c3960d6ba403faadf4900f8e5fb3f": ("SNN909", ANCHORS["SNN909"][0]),
        "g00610e68c39c75e1461ea41d72050b98a853": ("SL7638", ANCHORS["SL7638"][0]),
    }
    if row["id"] in links:
        number, phrase = links[row["id"]]
        check(phrase in row["title"], "公示基金名称有变化")
        assign(row, number)
        row["tags"] = sorted(set(row["tags"]) | {"pe"})
        if number == "SNN909":
            row["related"] = ["000563.SZ"]
    if row["id"] == "g0061afd3192e65274200bbf268282854f437":
        check(row["title"].startswith("陕西金控天使投资管理合伙企业（有限合伙）"), "公示管理人有变化")
        row["related"] = ["P1062449"]
        row["tags"] = sorted(set(row["tags"]) | {"pe"})
    if row["kind"] == "基金下投":
        if row["org"] == "casstar":
            target = re.search("「([^」]+)」", row["title"])
            if target:
                row.setdefault("target", target[1])
        if row["source"] == "陕西科技控股集团":
            target = re.search("完成(.+?)(?:[数百千万元]+|天使|投资)", row["title"])
            if target:
                row.setdefault("target", target[1])
        row.setdefault("story", row.get("target", row["title"]) + " · 股权融资")
    for register in REGISTERS:
        if row["id"] not in register["updates"]:
            continue
        fields = deepcopy(register["updates"][row["id"]])
        check(fields.pop("expected") in row["links"][0][0], "历史融资原始出处变化")
        if register is FUNDING and "funding" in fields and row.get("target") and row["id"] not in ROUNDS:
            check(row["target"] == fields["target"], "同一网址下的标的企业发生变化")
        if register is FUNDING and fields.get("funding", {}).get("reported"):
            check(
                row["date"] == fields["date"] and row.get("target") == fields["target"],
                "投资机构披露或标的发生变化",
            )
        if "page" in fields:
            row["links"][0][2:] = [fields.pop("page")]
        if "attach" in fields:
            assign(row, fields.pop("attach"))
        for link in fields.pop("links", []):
            existing = next((x for x in row["links"] if x[0] == link[0]), None)
            if not existing:
                row["links"].append(link)
            elif existing[2:] == ["同日相关文件"] and len(link) >= 3 and "页" in link[2]:
                existing[2:] = link[2:]
        row.update(fields)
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
    if row["id"] in ROUNDS:
        target, records = ROUNDS[row["id"]]
        row["target"] = target
        if row["id"] == "c1225401842" and target == "龙腾半导体股份有限公司":
            row["related"] = ["o" + digest(target)]
            row["tags"] = sorted(set(row["tags"]) | {"ipo"})
        if row["id"] == "o1ee498a9fa865aaa":
            check("1225649257" in row["links"][0][0], "武汉项目协议原文变化")
            row.update(story="西安奕材 · 武汉奕材增资", stage="签约并开始交割")
        if row["id"] == "c1225563342" and not any("1225383043" in x[0] for x in row["links"]):
            row["links"].append(
                [
                    "https://static.cninfo.com.cn/finalpage/2026-06-24/1225383043.PDF",
                    "珠海奕源 Pre-A+ 轮协议 · 增资方与持股比例",
                    "第 2–3 页",
                ]
            )
        row["participants"] = []
        for record in records:
            ref = participant(record)
            number = ref["number"]
            row["participants"].append(ref)
            if not any(link[0] == ref["url"] for link in row["links"]):
                row["links"].append(
                    [ref["url"], "中基协 · " + ref["name"], number + " · " + ref["filed"] + " 备案"]
                )
        if row["kind"] == "限售解禁":
            group = {"sec" if f["number"] in REPORTS["securities"] else "pe" for f in row["participants"]}
            row["tags"] = sorted(set(row["tags"]) | group | {"listed"})
        else:
            row["tags"] = sorted(set(row["tags"]) | {"pe"} | ({"ipo"} if "奕材" in row["story"] else set()))
    # This news concerns an investee's later financing. It does not identify
    # the talent fund as the new investor.
    if row["id"] == "r233ede8cd6efa6d5" and row["kind"] == "被投企业融资" and "秦氢元" in row["title"]:
        assign(row, "SZP128")
        row["stage"] = "新一轮融资"
        row["target"] = "秦氢元"
        if not any(x[0] == TALENT for x in row["links"]):
            row["links"].append([TALENT, "西安财金集团 · 基金管理", "市人才发展基金受托管理关系"])
    return row


def jk_document(raw, url, date, title, funds):
    dom = soup(raw)
    text = dom.select_one(".ar_article")
    stamp = dom.select_one(".ll span")
    check(text and stamp and date.replace("-", "/") in stamp.get_text(), "经开金信披露日期待核")
    check(dom.title and title in clean(dom.title.get_text()).replace("\u200b", ""), "文章标题与目录不匹配")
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
