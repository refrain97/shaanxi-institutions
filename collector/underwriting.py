"""SSE's Shaanxi project directory. A filing is not an open procurement or a completed issue."""

import re
from datetime import date
from decimal import Decimal

from .base import DATA, ROOT, START, TODAY, WORK, check, clean, get_json, read, shift, write

SOURCE = "上交所 · 陕西债券项目"
INDEX = "https://bond.sse.com.cn/bridge2/information/"
DETAIL = INDEX + "index_detail.shtml?bound_id="
QUERY = "https://query.sse.com.cn/commonSoaQuery.do"
SIZE = 80
TYPES = {"0": "小公募", "5": "小公募", "1": "私募", "6": "私募", "2": "ABS", "3": "大公募", "7": "大公募"}
STATUS = {
    "0": "已申报",
    "1": "已受理",
    "2": "已反馈",
    "3": "已接收反馈意见",
    "4": "通过",
    "5": "未通过",
    "8": "终止",
    "9": "中止",
    "10": "已回复交易所意见",
    "11": "提交注册",
    "12": "注册生效",
}
PAUSED = "承销商/管理人超期中止"
ROLES = {
    "bond": "承销商/管理人",
    "abs": "计划管理人",
    "lead": "牵头主承销商、簿记管理人及受托管理人",
    "joint": "联席主承销商",
}
# This prospectus and the company's subsequent notice refer to the same registration approval.
HUAQIN = "93f7c2c0195247c6b922be16ec317e4f"
PROSPECTUS = (
    "https://static.sse.com.cn/bond/bridge2/disclosure/announcement/c/202611/93f7c2_20261113_4WGY.pdf"
)
SIGNERS = {"中信建投证券股份有限公司": "lead", "中信证券股份有限公司": "joint"}


def validate(row, day):
    check(
        set(row) == {"id", "name", "issuer", "type", "amount", "stage", "accepted", "updated", "firms"},
        "债券项目字段不全",
    )
    check(re.fullmatch("[0-9a-f]{32}", row["id"]), "上交所项目标识无效")
    check(
        row["type"] in TYPES.values() and row["stage"] in [*STATUS.values(), PAUSED],
        "未识别的交易所状态或类别",
    )
    check(
        re.fullmatch(r"\d{1,7}(?:\.\d{1,10})?", row["amount"]) and Decimal(row["amount"]) > 0,
        "拟发行金额待核",
    )
    check(START <= row["updated"] <= day and date.fromisoformat(row["updated"]), "交易所更新日越界")
    if row["accepted"]:
        check(date.fromisoformat(row["accepted"]) and row["accepted"] <= row["updated"], "交易所受理日错位")
    firms = row["firms"]
    check(isinstance(firms, list) and len(firms) == len(set(firms)) <= 80, "承销及管理机构重复")
    for text in (row["name"], row["issuer"], *firms):
        check(2 <= len(text) <= 500 and not re.search(r"[<>\r\n]|https?://", text), "上交所项目文本待核")
    if row["id"] == HUAQIN:
        check(
            row["issuer"] == "陕西华秦科技实业股份有限公司"
            and "科技创新公司债券" in row["name"]
            and Decimal(row["amount"]) == 10
            and set(firms) == SIGNERS.keys(),
            "华秦科创债承销分工需复核",
        )


def parse(row, day):
    required = {
        "BOND_TYPE",
        "AUDIT_STATUS",
        "ACCEPT_DATE",
        "WRITER_NAME",
        "BOND_NUM",
        "AUDIT_NAME",
        "FULL_NAME",
        "PLAN_ISSUE_AMOUNT",
        "PUBLISH_DATE",
    }
    check(isinstance(row, dict) and required.issubset(row), "项目页关键字段缺失")
    check(isinstance(row["BOND_NUM"], str) and isinstance(row["PUBLISH_DATE"], str), "项目编号或更新日无效")
    kind = str(row["BOND_TYPE"])
    status = str(row["AUDIT_STATUS"])
    accepted = clean(row["ACCEPT_DATE"])
    firms = [f.strip() for f in re.split("[,，]", clean(row["WRITER_NAME"])) if f.strip() not in {"", "-"}]
    data = dict(
        id=row["BOND_NUM"],
        name=clean(row["AUDIT_NAME"]),
        issuer=clean(row["FULL_NAME"]),
        type=TYPES.get(kind),
        amount=clean(row["PLAN_ISSUE_AMOUNT"]),
        stage=PAUSED if status == "9" and str(row.get("AUDIT_SUB_STATUS")) == "901" else STATUS.get(status),
        accepted="" if accepted == "-" else accepted,
        updated=row["PUBLISH_DATE"],
        firms=firms,
    )
    validate(data, day)
    return data


def validate_book(book, day):
    check(
        set(book) == {"asof", "rows"} and START <= book["asof"] <= day and date.fromisoformat(book["asof"]),
        "项目目录核对日期异常",
    )
    rows = book["rows"]
    check(rows and len({r["id"] for r in rows}) == len(rows), "上交所陕西项目缺失或重复")
    for row in rows:
        validate(row, book["asof"])


def merge(previous, additions, day):
    existing = {r["id"]: r for r in previous}
    for row in additions:
        old = existing.get(row["id"])
        if old:
            check(
                row["issuer"] == old["issuer"] and row["type"] == old["type"],
                "发行主体或品种变化，需核对项目编号",
            )
            check(row["updated"] >= old["updated"], "上交所进度回退")
            check(not old["firms"] or row["firms"], "承销机构字段为空，需复核")
        existing[row["id"]] = row
    result = {
        "asof": day,
        "rows": sorted(existing.values(), key=lambda r: (r["updated"], r["id"]), reverse=True),
    }
    validate_book(result, day)
    return result


def fetch(request, day, since):
    """Read only this province. Verify pagination before publishing any of the response."""
    collected = {}
    total = None
    last = day
    for number in range(1, 13):
        params = {
            "isPagination": "true",
            "sqlId": "ZQ_XMLB",
            "bond_type": "0,1,2,3,5,6,7",
            "area": "陕西",
            "pageHelp.pageNo": number,
            "pageHelp.pageSize": SIZE,
            "pageHelp.cacheSize": 1,
        }
        result = request(QUERY, params=params, headers={"Referer": INDEX}, tries=1, timeout=(6, 12))
        check(
            isinstance(result, dict)
            and isinstance(result.get("pageHelp"), dict)
            and isinstance(result.get("result"), list),
            "交易所项目目录格式变化",
        )
        meta, rows = result["pageHelp"], result["result"]
        check(all(str(meta.get(key, "")).isdigit() for key in ("total", "pageNo")), "交易所分页信息缺失")
        if total is None:
            total = int(meta.get("total") or 0)
        check(
            total > 0 and int(meta.get("total") or 0) == total and int(meta.get("pageNo") or 0) == number,
            "交易所分页不连续",
        )
        check(len(rows) == min(SIZE, total - (number - 1) * SIZE) and rows, "交易所返回缺页")
        for raw in rows:
            check(isinstance(raw, dict) and isinstance(raw.get("PUBLISH_DATE"), str), "交易所更新日缺失")
            stamp = raw["PUBLISH_DATE"]
            check(date.fromisoformat(stamp) and stamp <= last, "交易所更新日期失序")
            last = stamp
            if stamp < since:
                continue
            item = parse(raw, day)
            check(item["id"] not in collected, "交易所跨页项目重复")
            collected[item["id"]] = item
        if last < since or number * SIZE >= total:
            return list(collected.values())
    raise ValueError("陕西债券项目超出本轮回查范围")


def prior():
    return read(DATA / "underwriting.json", read(ROOT / "collector/underwriting_seed.json"))


def collect(request=get_json, today=TODAY):
    old = prior()
    validate_book(old, today)
    since = max(START, shift(old["asof"], -366))
    updates = fetch(request, today, since)
    # Protect against the public site silently dropping the area filter.
    known = {r["id"] for r in old["rows"] if r["updated"] >= since}
    if known:
        check(
            len(known.intersection(r["id"] for r in updates)) >= len(known) * 0.8,
            "陕西目录与历史重合过少，保留上期",
        )
    book = merge(old["rows"], updates, today)
    write(WORK / "underwriting.json", book)
    return (
        [],
        {},
        f"上交所按陕西地区筛选，回查至 {since}。列示受理及更新日期、拟发行额、承销商或管理人，不按中标或实发统计。",
    )


def build(today):
    latest = read(WORK / "underwriting.json", {})
    book = latest if latest.get("asof") == today else prior()
    validate_book(book, today)
    return book


def assignments(book, orgs):
    """Exact legal names only. A common issuer alone cannot link a proposal to a named deal."""
    listed = {v.get("full"): k for k, v in orgs.items() if v["kind"] == "listed" and v.get("full")}
    result = []
    for row in book["rows"]:
        code = listed.get(row["issuer"])
        if not code:
            continue
        uid = row["id"]
        for firm in row["firms"]:
            role = "abs" if row["type"] == "ABS" else "bond"
            note = "交易所项目页列示的机构，拟发行金额与实际发行额可能不同。"
            links = [["sse-" + uid, row["updated"], 0, row["name"], DETAIL + uid]]
            items = []
            if uid == HUAQIN:
                role = SIGNERS[firm]
                note = "科创公司债注册批复为证监许可〔2026〕3535 号，承销分工见本期募集说明书。"
                links.insert(
                    0, ["prospectus-" + uid, "2026-11-13", 10, row["name"] + "募集说明书", PROSPECTUS]
                )
                items = ["s65af610ba0390e92"]
            result.append(
                dict(
                    org=code,
                    role=role,
                    firm=firm,
                    tier="mandate",
                    subject=row["name"],
                    summary=note,
                    proofs=links,
                    items=items,
                )
            )
    return result


def attach(partners, book, orgs):
    partners["roles"] = {**partners["roles"], **ROLES}
    partners["rows"].extend(assignments(book, orgs))
