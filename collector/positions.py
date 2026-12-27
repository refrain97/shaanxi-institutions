"""Issuer disclosures are dated snapshots. Never infer a purchase or current position."""

import datetime as dt
import re
from decimal import Decimal

from .base import ROOT, START, TODAY, check, digest, read
from .portfolio import ANCHORS, assign

FILE = ROOT / "collector/positions.json"
TOPIC = "私募产品 · 持股与获配"
KINDS = {"持股披露", "定增获配"}
CN = "https://static.cninfo.com.cn/finalpage/"
PERIODS = {"03-31": "一季报", "06-30": "半年报", "09-30": "三季报", "12-31": "年报"}


def describe(entry, issuers, orgs, docs):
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
    check(all(x[2] >= posted for x in entry["sources"]), "首份来源应为最早的确认披露")
    issue = entry.get("amount")
    if issue:
        check(
            re.fullmatch(r"\d+\.\d{2}", issue) and Decimal(issue) > 0 and stamp == posted,
            "获配金额或时点错误",
        )
        kind = "定增获配"
        stage = "发行结果"
        title = f"{issuer}披露定增结果，{name}获配 {qty:,} 股"
        body = f"发行结果列示获配金额 {Decimal(issue):,.2f} 元。按发行人披露日收录。"
        check(re.search("发行情况|发行结果|上市公告|新增股份", links[0][1]), "须为发行结果")
    else:
        kind = "持股披露"
        if entry.get("snapshot"):
            stage = "股东名册"
        else:
            check(stamp[5:] in PERIODS, "非期末持股时点")
            stage = stamp[:4] + " 年" + PERIODS[stamp[5:]]
        title = (
            f"{issuer} · {name}列入{stage}股东表"
            if not entry.get("snapshot")
            else f"{issuer}披露股东名册，列有{name}"
        )
        scope = "无限售条件股份" if entry.get("unrestricted") else ""
        body = f"截至 {stamp}，公告股东表列示该产品持有{scope} {qty:,} 股。仅反映该时点，不据此推断买入日期或当前持仓。"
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
    else:
        row["recordDate"] = stamp
        if entry.get("unrestricted"):
            row["unrestricted"] = True
    if code in orgs and orgs[code]["kind"] == "listed":
        row["related"] = [code]
    assign(row, number)
    return row


def reviewed(orgs, docs, version=6):
    info = read(FILE)
    seen = set()
    for s in info["observations"]:
        if s.get("revision", 3) > version:
            continue
        row = describe(s, info["issuers"], orgs, docs)
        check(row["id"] not in seen, "同一产品、公司和时点只保留一次")
        seen.add(row["id"])
        yield row
