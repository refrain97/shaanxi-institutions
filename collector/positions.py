"""Issuer disclosures are dated snapshots. Never infer a purchase or current position."""

import datetime as dt
import re
from decimal import Decimal

from .base import ROOT, START, TODAY, check, digest, read
from .portfolio import ANCHORS, assign
from .topics import report_period

FILE = ROOT / "collector/positions.json"
TOPIC = "私募产品 · 持股与获配"
METRICS = {
    "持股披露": "holding",
    "定增获配": "allocation",
    "新股网下获配": "offline",
    "资管计划持股": "managed",
}
KINDS = set(METRICS)
CN = "https://static.cninfo.com.cn/finalpage/"
PERIODS = {"03-31": "一季报", "06-30": "半年报", "09-30": "三季报", "12-31": "年报"}


def describe(entry, issuers, orgs, docs, version=11):
    number, code = entry["fund"], entry["stock"]
    stamp = entry["asOf"]
    qty = entry["shares"]
    check(number in ANCHORS and code in issuers, "机构产品或发行人未核对")
    name, manager, mid, filed, _ = ANCHORS[number]
    check(orgs[manager]["mid"] == mid, "管理人登记与基金公示不匹配")
    issuer = issuers[code]["name"]
    category = orgs[manager]["kind"]
    check(category in ("sec", "pe") and re.fullmatch(r"\d{6}\.(?:SH|SZ|BJ)", code), "持股主体类型错误")
    check(type(qty) is int and 0 < qty < 100_000_000_000, "股数无效")
    links = []
    for doc in entry["sources"]:
        key, symbol, date, title, url, page = doc
        check(
            symbol == code
            and isinstance(page, int)
            and page > 0
            and title
            and START <= date <= TODAY
            and key.startswith("c")
            and key[1:].isdigit()
            and url.startswith(CN)
            and url.lower().endswith("/" + key[1:] + ".pdf"),
            "持股披露来源异常",
        )
        if key in docs:
            check(docs[key] == doc[:5], "股东表来源与巨潮披露不一致")
        end = entry.get("nextPage")
        check(not end or end == page + 1, "股东表续页非相邻页")
        span = f"{page}–{end}" if end else str(page)
        links.append([url, title, "第 " + span + " 页"])
    posted = entry["sources"][0][2]
    check(links and dt.date.fromisoformat(stamp) and filed <= stamp <= posted, "日期早于备案或晚于披露")
    issue = entry.get("amount")
    ipo = entry.get("ipo")
    plan = entry.get("plan")
    check(not (plan and issue) and (not ipo or issue), "持股及配售类型混淆")
    if not ipo:
        check(all(x[2] >= posted for x in entry["sources"]), "首份来源应为最早的确认披露")
    if issue:
        check(
            re.fullmatch(r"\d+\.\d{2}", issue) and Decimal(issue) > 0 and stamp == posted,
            "获配金额或时点错误",
        )
        stage = "发行结果"
        if ipo:
            check(
                len(links) == 3
                and "首次公开发行" in links[0][1]
                and "发行结果" in links[0][1]
                and re.search("网下(?:发行)?初步配售", links[1][1])
                and "发行公告" in links[2][1],
                "缺少网下配售依据",
            )
            check(
                filed <= entry["sources"][2][2] < entry["sources"][1][2] < posted,
                "发行公告、初配与发行结果顺序错误",
            )
            expected = {"row", "priceFen", "abandoned"}
            if version < 10 or "restricted" in ipo or "tradable" in ipo:
                expected |= {"restricted", "tradable"}
            if version >= 10 and ipo.get("abandoned"):
                expected |= {"listPage", "otherShares"}
            check(
                set(ipo) == expected
                and all(type(ipo[k]) is int and ipo[k] >= 0 for k in expected - {"otherShares"}),
                "配售字段错误",
            )
            check(
                ipo["row"] > 0
                and ipo["priceFen"] * qty == Decimal(issue) * 100
                and ("restricted" not in expected or ipo["tradable"] + ipo["restricted"] == qty),
                "获配数量或金额不符",
            )
            note = "发行结果公告确认网下弃购为零"
            if ipo["abandoned"]:
                # Reconcile every defaulting row against the offline total.
                # Do not retain or publish third-party account numbers or names.
                other = ipo.get("otherShares")
                start_page = entry["sources"][0][-1]
                check(
                    isinstance(other, list)
                    and other
                    and all(type(n) is int and n > 0 for n in other)
                    and sum(other) == ipo["abandoned"]
                    and start_page <= ipo["listPage"] <= start_page + 2,
                    "网下弃购明细未核清",
                )
                end_page = ipo["listPage"]
                if end_page != start_page:
                    links[0][2] = f"第 {start_page}–{end_page} 页"
                note = f"发行结果列出网下弃购 {ipo['abandoned']:,} 股，逐项核对后未见本产品"
            limits = (
                f"其中限售 {ipo['restricted']:,} 股，无限售 {ipo['tradable']:,} 股。"
                if "restricted" in ipo
                else ""
            )
            kind = "新股网下获配"
            stage = "网下认购结果"
            title = f"{issuer}网下发行，{name}获配 {qty:,} 股"
            body = (
                f"初配明细第 {ipo['row']} 行列示获配金额 {Decimal(issue):,.2f} 元，每股 {Decimal(ipo['priceFen']) / 100:.2f} 元。"
                f"{limits}{note}，按该公告披露日归档。报价表只作身份核对。"
            )
        else:
            kind = "定增获配"
            title = f"{issuer}披露定增结果，{name}获配 {qty:,} 股"
            body = f"发行结果列示获配金额 {Decimal(issue):,.2f} 元。按发行人披露日收录。"
            if "priceFen" in entry:
                price = entry["priceFen"]
                check(
                    type(price) is int and price > 0 and price * qty == Decimal(issue) * 100,
                    "定增价格、数量和金额不符",
                )
                body = (
                    f"发行价每股 {Decimal(price) / 100:.2f} 元，获配金额 {Decimal(issue):,.2f} 元。"
                    "按发行人首次披露结果的日期收录，后续上市公告不重复计算。"
                )
            check(
                re.search("发行情况|发行结果|上市公告|新增股份", links[0][1])
                and "首次公开发行" not in links[0][1],
                "须为定增发行结果",
            )
    else:
        kind = "持股披露"
        if entry.get("snapshot"):
            if version >= 11:
                check(
                    (code not in orgs or entry["sources"][0][0] in docs)
                    and re.search("前(?:十|10).{0,14}股东|股东名册", links[0][1]),
                    "股东名册须能回查公告原文",
                )
            stage = "股东名册"
        else:
            check(stamp[5:] in PERIODS, "非期末持股时点")
            if version >= 8:
                ends = {"第一季度": "03-31", "半年度": "06-30", "第三季度": "09-30", "年度": "12-31"}
                for _, caption, _ in links:
                    span = report_period(caption.replace("摘要", ""))
                    check(
                        span and stamp == span[0] + "-" + ends.get(span[1], ""), "持股基准日与报告期间不符"
                    )
            stage = stamp[:4] + " 年" + PERIODS[stamp[5:]]
        title = (
            f"{issuer} · {name}列入{stage}股东表"
            if not entry.get("snapshot")
            else f"{issuer}披露股东名册，列有{name}"
        )
        scope = "无限售条件股份" if entry.get("unrestricted") else ""
        body = f"截至 {stamp}，公告股东表列示该产品持有{scope} {qty:,} 股。仅反映该时点，不据此推断买入日期或当前持仓。"
        if plan:
            check(
                plan.endswith("资产管理计划")
                and not entry.get("unrestricted")
                and not entry.get("snapshot"),
                "资管账户口径不明",
            )
            kind = "资管计划持股"
            title = f"{issuer} · {plan}列入{stage}股东表"
            body = f"截至 {stamp}，股东表中含有{name}全称的账户为{plan}，列示持股 {qty:,} 股。按资管计划单列，不作为该基金直接持股或当期买入。"
    row = dict(
        id="pos" + digest(number, code, stamp, kind),
        org=manager,
        ticker=code,
        date=posted,
        kind=kind,
        level="原文核读",
        source="巨潮资讯",
        dateType="披露日",
        title=title,
        body=body,
        stage=stage,
        links=links,
        target=issuer,
        tags=[category],
        story=name + " · " + issuer + "（" + code + "）",
        shares=qty,
    )
    if issue:
        row["allocation"] = issue
        if ipo:
            row["ipo"] = ipo
        elif entry.get("priceFen"):
            row["priceFen"] = entry["priceFen"]
    else:
        row["recordDate"] = stamp
        if plan:
            row["plan"] = plan
            row["story"] = plan + " · " + issuer + "（" + code + "）"
        if entry.get("unrestricted"):
            row["unrestricted"] = True
    if code in orgs and orgs[code]["kind"] == "listed":
        row["related"] = [code]
    assign(row, number)
    return row


def reviewed(orgs, docs, version=11):
    info = read(FILE)
    seen = set()
    for s in info["observations"]:
        if s.get("revision", 3) > version or s.get("retired", 1000) <= version:
            continue
        row = describe(s, info["issuers"], orgs, docs, version)
        check(row["id"] not in seen, "同一产品、公司和时点只保留一次")
        seen.add(row["id"])
        yield row
