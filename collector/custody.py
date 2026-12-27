"""AMAC product-level checks and a small securities register for the custody view."""

import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from .base import DATA, TODAY, check, grab, read, shift, soup
from .funds import FUND, table


def clean_custodian(raw):
    name = (raw or "").strip()
    if name in {"无", "无托管", "无托管人", "-", "--", "/", "不适用", "未托管", "暂未披露", "无（不托管）"}:
        return ""
    check(len(name) <= 90 and not re.search(r"[\n<>@]", name), "公示托管人待复核")
    return name


def custodian(row):
    hit = re.search(r"公示托管人[：:]([^。]+)", row.get("body", ""))
    v = clean_custodian(hit[1] if hit else "")
    if row.get("custodian") is not None:
        source = clean_custodian(row["custodian"])
        check(not v or source == v, "备案和托管字段矛盾")
        return source
    return v


def securities(events, orgs):
    rows = []
    seen = set()
    for event in events:
        org = orgs[event["org"]]
        if event["kind"] != "产品备案" or org["kind"] != "sec":
            continue
        number = event["number"]
        check(number not in seen and event["dateType"] == "备案日", "证券私募产品重复或日期口径不符")
        seen.add(number)
        check(
            re.fullmatch(r"f\d+", event["id"]) and event["links"][0][0] == FUND + event["id"][1:] + ".html",
            "证券私募产品公示地址错误",
        )
        row = {k: event[k] for k in ("id", "org", "number", "title", "date")}
        row["custodian"] = custodian(event)
        rows.append(row)
    return sorted(rows, key=lambda e: (e["date"], e["number"]), reverse=True)


def confirmed(row, org, values):
    fields = {k.rstrip("：: "): str(v).strip() for k, v in values.items()}
    return (
        fields.get("基金名称") == row["title"]
        and fields.get("基金编号") == row["number"]
        and fields.get("备案时间") == row["date"]
        and fields.get("基金管理人名称") == org["name"]
        and fields.get("基金类型") == "私募证券投资基金"
        and "托管人名称" in fields
        and clean_custodian(fields["托管人名称"]) == row["custodian"]
    )


def proof(rows, orgs):
    past = {x["number"]: x for x in read(DATA / "custody.json", [])}
    former = read(DATA / "orgs.json", {})
    for x in rows:
        y = past.get(x["number"], {})
        if (
            y.get("checked")
            and all(y.get(k) == v for k, v in x.items())
            and former.get(x["org"], {}).get("name") == orgs[x["org"]]["name"]
        ):
            x["checked"] = y["checked"]
    pending = [x for x in rows if not x.get("checked")]
    old = sorted(
        (x for x in rows if x.get("checked", "9999") <= shift(TODAY, -45)), key=lambda x: x["checked"]
    )

    def one(row):
        try:
            values = table(soup(grab(FUND + row["id"][1:] + ".html")))
            return confirmed(row, orgs[row["org"]], values)
        except (OSError, KeyError, ValueError):
            return None

    review = pending + old[:5]
    with ThreadPoolExecutor(2) as pool:
        for row, matched in zip(review, pool.map(one, review)):
            if matched:
                row["checked"] = TODAY
            elif matched is False:
                row.pop("checked", None)
                row["pending"] = True
    return rows


def validate(rows, events, orgs, volumes, today):
    wanted = securities(events, orgs)
    check(len(rows) == len(wanted), "托管登记册缺项")
    for x, y in zip(rows, wanted):
        check(
            {k: v for k, v in x.items() if k not in ("checked", "pending")} == y, "托管登记册与逐只公示不符"
        )
        if "checked" in x:
            check(not x.get("pending") and x["date"] <= x["checked"] <= today, "托管复核时间错误")
        if "pending" in x:
            check(x["pending"] is True, "托管复核状态错误")
    by_month = Counter(x["date"][:7] for x in rows)
    check(
        by_month == Counter({m: c["sec"] for m, c in volumes.items() if c.get("sec")}),
        "托管统计口径与月度统计不一致",
    )


def generate(events, orgs):
    rows = proof(securities(events, orgs), orgs)
    print("证券备案托管", len(rows), "产品详情核对", sum("checked" in x for x in rows), flush=True)
    return rows
