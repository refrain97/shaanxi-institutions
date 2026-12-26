"""Broker subsidiaries and regional partnerships use separate public registers."""

import json
import re
import unicodedata

from .base import (
    AMAC,
    DATA,
    START,
    TODAY,
    check,
    clean,
    day,
    get_json,
    grab,
    read,
    soup,
)
from .funds import MANAGER, filing, paged, table

MEMBER = AMAC + "res/pof/member/"
SUB = AMAC + "res/pof/subfund/"
REGIONS = "陕西 西安 咸阳 西咸 宝鸡 渭南 铜川 汉中 榆林 商洛 安康 延安 杨凌".split()
MEMBERS = {
    "1710161812104368": "西部优势资本投资有限公司",
    "1710111741109222": "开源思创（西安）私募基金管理有限公司",
}
CLASS = "证券公司私募基金子公司（股权、创投）"
AREA = re.compile(r"(?:^|[(])(?:" + "|".join(REGIONS) + r")")
EQUITY = {"股权投资基金", "创业投资基金", "私募股权投资基金", "私募创业投资基金"}


def normalize(name):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", name))


def linked(name):
    text = normalize(name)
    return bool(AREA.search(text) and ("合伙企业" in text or "有限合伙" in text))


def fetch(path, filters, request=get_json):
    """Follow the association's public form and check each page, including zero hits."""
    unique = {}
    total = None
    field = "userTenantId" if path == "pofMember" else "productId"
    body = json.dumps(filters, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    home = "member" if path == "pofMember" else path
    for i in range(40):
        j = request(
            AMAC + "api/pof/" + path,
            params={"page": i, "size": 20},
            data=body,
            headers={
                "Referer": AMAC + "res/pof/" + home + "/index.html",
                "Content-Type": "application/json",
            },
        )
        amount = j.get("totalElements")
        check(
            type(amount) is int
            and amount >= 0
            and (total is None or amount == total)
            and j.get("number") == i
            and isinstance(j.get("content"), list),
            "券商公示分页异常",
        )
        total = amount
        for v in j["content"]:
            identity = str(v.get(field, ""))
            check(identity.isdigit() and identity not in unique, "子公司或产品公示重复")
            unique[identity] = v
        if j.get("last") is True or total == 0:
            check(
                len(unique) == total and j.get("totalPages") == (i + 1 if total else 0),
                "券商公示数量不符",
            )
            return list(unique.values())
        check(j["content"], "券商公示中断")
    raise ValueError("子公司名录超长，人工复核")


def member_record(mid, name):
    people = fetch("pofMember", {"keyword": name})
    info = next((v for v in people if str(v["userTenantId"]) == mid and v["managerName"] == name), {})
    check(info.get("primaryInvestType") == CLASS, "子公司与原机构不符")
    url = MEMBER + mid + ".html"
    fields = table(soup(grab(url)))
    a = normalize(name)
    check(
        normalize(fields.get("基金管理人全称(中文)", "")) in [a, a * 2]
        and fields.get("机构类型") == CLASS,
        "子公司公示名称或类型变化",
    )
    check(all(fields.get(x, "").startswith("陕西") for x in ("注册地址", "办公地址")), "子公司属地变化")
    return dict(
        kind="pe",
        name=name,
        code=info["memberCode"],
        mid=mid,
        registered=fields["登记时间"],
        src=url,
        scope="陕西注册及办公 · 券商私募子公司",
        asof=TODAY,
        note="券商私募子公司，代码为协会会员编码。",
    )


def subproduct(x, org, local):
    code = clean(x["productCode"])
    pid = str(x["productId"])
    registered = day(x["registeredDate"])
    start = day(x["foundDate"]) if x.get("foundDate") else ""
    check(
        pid.isdigit()
        and x["id"] == pid
        and re.fullmatch("[A-Z0-9]{4,12}", code)
        and x["productName"]
        and x.get("fundType") in EQUITY,
        "子公司产品类型或编号缺失",
    )
    check(START <= registered <= TODAY and (not start or start <= registered), "券商备案时间错误")
    source = SUB + pid + ".html"
    custody = clean(x.get("trustee"))
    body = ("成立于 " + start + "，" if start else "") + registered + " 备案。" + x["fundType"] + "。"
    if custody and custody not in ["否", "无", "/", "-"]:
        body += "公示托管人：" + custody + "。"
    row = dict(
        id="sf" + pid,
        org=org,
        number=code,
        date=registered,
        dateType="备案日",
        kind=("产品备案" if local else "陕西关联备案"),
        title=clean(x["productName"]),
        body=body,
        level="公示字段",
        source="中基协",
        tags=["pe"],
        links=[[source, "证券公司私募投资基金公示 · " + code]],
    )
    if code == "SADU83":
        check(
            x["mgrName"] == MEMBERS["1710161812104368"] and registered == "2026-10-09",
            "西部空天备案不一致",
        )
        row["links"].extend(
            [
                ["https://www.sxigc.com/article/20302", "陕投集团 · 西部空天科创基金成功备案"],
                ["https://sxhkcy.com/news/basic?id=1872", "陕航集团 · 基金发起情况"],
            ]
        )
        row["related"] = ["ofbeb9adc98b4fe58"]
        row["tags"].append("state")
    return row


def brokers():
    orgs = {}
    out = []
    for mid, name in MEMBERS.items():
        key = "member" + mid
        orgs[key] = member_record(mid, name)
        rows = fetch("subfund", {"mgrName": name})
        check(
            rows and all(str(r["userTenantId"]) == mid and r["mgrName"] == name for r in rows),
            "子公司产品与管理人不符",
        )
        for r in rows:
            if r.get("registeredDate") and START <= day(r["registeredDate"]) <= TODAY:
                out.append(subproduct(r, key, True))
    return (
        out,
        orgs,
        "按协会证券公司私募基金子公司独立名录补查。2026 年 12 月核对 137 家名录的注册及办公地，持续查询在陕的西部优势资本、开源思创。按股权创投统计。",
    )


def check_product(row, manager, sub):
    raw = table(soup(grab(row["links"][0][0])))
    f = {k.rstrip(":："): v.strip() for k, v in raw.items()}
    keys = (
        ("产品名称", "产品编码", "管理人名称", "备案日期")
        if sub
        else ("基金名称", "基金编号", "基金管理人名称", "备案时间")
    )
    vals = [row["title"], row["number"], manager, row["date"]]
    check(
        all(normalize(f.get(k, "")) == normalize(v) for k, v in zip(keys, vals)),
        "产品详情身份待核对 " + row["number"],
    )
    check(f.get("基金类型") in EQUITY, "产品非股权创投类 " + row["number"])


def regional():
    """Find explicit Shaanxi partnerships. Location in a name alone never changes a manager's base."""
    known = {
        o["mid"]
        for o in read(DATA / "orgs.json").values()
        if o["kind"] in ("sec", "pe") and o.get("mid")
    }
    known.update(MEMBERS)
    orgs = {}
    events = {}
    for term in REGIONS:
        for sub in (False, True):
            rows = (
                fetch("subfund", dict(productName=term))
                if sub
                else paged("fund", {"keyword": term, "putOnRecordDate": {"from": START, "to": TODAY}})
            )
            for x in rows:
                title = x["productName"] if sub else x["fundName"]
                if term not in title or not linked(title):
                    continue
                if sub:
                    if not x.get("registeredDate") or not START <= day(x["registeredDate"]) <= TODAY:
                        continue
                    mid, name = str(x["userTenantId"]), x["mgrName"]
                else:
                    people = x.get("managersInfo") or []
                    if len(people) != 1:
                        continue
                    mid, name = str(people[0]["managerId"]), people[0]["managerName"]
                if mid in known:
                    continue
                check(mid.isdigit() and name, "关联产品管理人缺失")
                org = "regional" + mid
                if sub:
                    r = subproduct(x, org, False)
                else:
                    r = filing(x, dict(code=org, mid=mid), START)
                    r.update(kind="陕西关联备案", tags=["pe"])
                if r["number"] in events:
                    continue
                check_product(r, name, sub)
                r["body"] += "按合伙企业名称中的陕西地名补录，单列于本地管理人备案统计之外。"
                orgs[org] = dict(
                    kind="source",
                    name=name,
                    scope="陕西关联产品管理人",
                    src=(MEMBER if sub else MANAGER) + mid + ".html",
                )
                events[r["number"]] = r
    return (
        list(events.values()),
        orgs,
        "另查 13 个陕西地名，限定合伙企业名称开头或括号中的属地，逐只核对产品类型、管理人、编号和备案日。名称线索不代表投资地点，未计入在陕管理人备案。",
    )
