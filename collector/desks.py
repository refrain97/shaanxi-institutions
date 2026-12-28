"""Small, source-addressable indexes for the three institutional views."""

import re
from decimal import ROUND_HALF_UP, Decimal

from .base import ROOT, check, read

LANES = {
    "shareholders": "股东股份变动",
    "employees": "股权激励与员工持股",
    "buyback": "股份回购及用途",
    "deals": "并购重组",
    "equity": "股权投融资",
    "investing": "金融投资",
    "cash": "理财与现金管理",
    "hedging": "套期保值",
    "orders": "订单与中标",
}
PROJECTS = {"基金下投", "被投企业融资", "机构领投"}
FILINGS = {"产品备案", "陕西关联备案"}
CHANGES = re.compile("变更申请|变更办理状态|人员|申请公示|主体变更|管理人登记")
# The month on the chart is always the publication month. Prices are not
# comparable across currencies or contract types. In each reviewed series an
# integer unit is 0.01 亿元. There is deliberately no cross-series total.
POINTS = read(ROOT / "collector/business_points.json")


def lane(e):
    k, t = e["kind"], e["title"]
    # A loan associated with a repurchase or a workout is not a new
    # acquisition. Check the action being disclosed, not the background.
    if re.search("增持(?:专项)?贷款|(?:申请|获得|新增|收到).{0,18}(?:借款|贷款)", t) and not re.search(
        "回购方案|回购提议|回购(?:贷款)?专用证券账户|增持计划|完成增持|累计增持", t
    ):
        return ""
    if k in {
        "重大合同",
        "项目中标",
        "中标项目签约风险提示",
        "工程合同签订",
        "经营合同",
        "经营合同履行进展",
        "产品中标",
        "重大订单",
    }:
        return "orders"
    if re.search("股权激励|股票期权|员工持股|限制性股票", k) or (
        k in {"限售解禁", "解禁", "股份回购", "回购"}
        and re.search("限制性股票|股票期权|员工持股计划解锁|激励对象", t)
    ):
        return "employees"
    if "股份回购" in k or k == "回购":
        return "buyback"
    if re.search(
        "减持|增持|持股变动|权益变动|一致行动关系|重要股东变化|股份转让|协议转让|大宗交易|限售股份|解除限售|解禁|限售期延长|实控人变动",
        k,
    ):
        return "shareholders"
    if re.search(
        "并购|重大资产|重组|重整|控制权变化|股权转让|股权出售|股权回购|股权收购|股权置换|"
        "资产交易|资产出售|股权与资产划转|吸收合并",
        k,
    ):
        return "deals"
    if re.search("套保|套期保值|对冲", k) or (k == "金融投资" and re.search("套期保值|套保", t)):
        return "hedging"
    if re.search("现金管理|结构性存款|委托理财|购买理财", k):
        return "cash"
    if re.search(
        "金融投资|持有基金|基金份额|基金实缴|基金出资|基金认缴|基金备案进展|基金设立|证券投资|衍生品",
        k,
    ):
        return "investing"
    if k in {
        "股权融资",
        "子公司股权融资暨关联交易进展",
        "向特定对象发行股票",
        "定增",
        "定增再融资",
        "H股发行",
        "一级股权投资",
        "对外股权投资",
        "基金下投",
    }:
        return "equity"
    if k == "再融资" and re.search("增发|定增|配股|发行股份|特定对象发行|H股|发行股票", t):
        return "equity"
    if k in {"股权增资", "增资", "对外投资", "对外投资进展", "对外投资暨关联交易完成", "对外投资补充确认"}:
        facts = t + "。" + e.get("body", "")
        if re.search(
            "全资子公司.{0,15}增资.{1,25}取得.{0,9}%|共同投资|战略投资方|合资设立|参与.{0,12}轮|签署.{0,12}轮投资",
            t,
        ):
            return "equity"
        if re.search(
            "(?:向|设立|设|对|投资新设).{0,5}全资(?:下属|子|孙)|全资.{0,8}子公司|全资设立|持股 ?100%", facts
        ):
            return ""
        if re.search("参与.{0,12}基金|出资.{0,12}基金|投资合伙企业|产业基金", t):
            return "investing"
        if re.search(
            "增资|认购|认缴|获得.{0,10}股权|取得.{0,10}股权|参股|持股|投资入股|股权投资|共同设立|合资项目|表决权为|债转股|出资.{1,14}占.{0,15}%|拟持 ?[0-9]",
            facts,
        ):
            return "equity"
    return ""


def issuer(e, orgs):
    if orgs[e["org"]]["kind"] == "listed":
        return e["org"]
    related = [key for key in e.get("related", []) if orgs[key]["kind"] == "listed"]
    # Do not assign an investment to a company only mentioned by a manager.
    if len(related) == 1 and e["kind"] in {
        "上市公司持有基金",
        "基金份额披露",
        "基金实缴",
        "基金设立",
    }:
        return related[0]


def point_map(groups):
    out = {}
    for group in groups:
        for pos, (key, date, label, value, note, *amount) in enumerate(group["points"]):
            check(
                key not in out and bool(group.get("series")) == bool(amount),
                "业务节点重复或金额缺失 " + key,
            )
            data = {"story": group["story"], "step": label, "metric": value, "note": note, "order": pos}
            if amount:
                check(
                    len(amount) == 1
                    and type(amount[0]) is int
                    and amount[0] > 0
                    and f"{amount[0] / 100:.2f} 亿元" in value,
                    "月度金额与展示不符 " + key,
                )
                data.update(series=group["series"], amount=amount[0])
            out[key] = (group["org"], group["lane"], date, data)
    return out


def order_point(e):
    """Build a monthly strip from an unambiguous current sales/bid amount only.

    Separate each amount basis and tax basis. Old contracts, progress notices
    and limits can still be read but never add to the monthly amount.
    """
    if e.get("level") != "正文摘录" or re.search(
        "履行|进展|框架|修订|更正|终止|补充|变更|解除|合并|累计|暂定|预计|意向|预中标|候选", e["title"]
    ):
        return {}
    match = re.fullmatch(
        r"(订单金额|中标金额|销售合同金额) (约 )?((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,4})?) (亿元|万元|元)(（不含税）|（含税）)?。"
        r"(?:交付及收入确认另看履行进度。|签约和履行进度另看后续披露。)?",
        e.get("body", ""),
    )
    if not match:
        return {}
    label, approx, number, unit, tax = match.groups()
    tax = tax or "（税项未列）"
    scaled = (
        Decimal(number.replace(",", ""))
        * {"亿元": 100, "万元": Decimal("0.01"), "元": Decimal("0.000001")}[unit]
    )
    if scaled < 1:
        return {}
    value = int(scaled.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    # Only extend a manually reconciled series when the scope also matches.
    title = label + tax
    caption = f"按披露月合计{title}，按份取整到百万元，实际执行另看公告。"
    if e["org"] == "688498.SH" and title == "订单金额（不含税）" and "激光器芯片" in e["title"]:
        example = next(g for g in POINTS if g["org"] == e["org"] and g.get("series"))
        title, caption = example["story"], example["series"]
    return {
        "story": title,
        "series": caption,
        "step": label,
        "amount": value,
        "metric": ("约 " if approx or scaled != value else "") + f"{value / 100:.2f} 亿元",
        "note": e["body"],
    }


def point_note(e):
    """Prefer reviewed copy. Otherwise keep whole attributed sentences only."""
    if e.get("brief"):
        return e["brief"]
    source = e.get("body", "").strip()
    if len(source) <= 110:
        return source
    if source.startswith(("“", "「", "《")):
        return ""
    stop = source.rfind("。", 0, 110)
    return source[: stop + 1] if stop > 11 else ""


def case_row(e, company, business, points):
    row = {
        "id": e["id"],
        "org": company,
        "date": e["date"],
        "lane": business,
        "title": e.get("headline") or e["title"],
        "kind": e["kind"],
    }
    if e["id"] in points:
        org, group, date, data = points.pop(e["id"])
        check(
            (org, group, date) == (company, business, e["date"]) and e["level"] != "公告标题",
            "请复核进度节点与披露 " + e["id"],
        )
        row.update(data)
        return row
    # A source story must have a verified identity. Unconnected items are
    # separate even when a company made several announcements on one day.
    story = e.get("story", "")
    if story:
        row["story"] = story
    if e.get("stage") and len(e["stage"]) <= 18:
        row["step"] = e["stage"]
    note = point_note(e)
    if note and note != row["title"]:
        row["note"] = note
    if business == "orders" and not story:
        row.update(order_point(e))
    return row


def project(e):
    row = {k: e[k] for k in ("id", "org", "date", "kind", "target", "stage", "funding", "number") if e.get(k)}
    row["title"] = e.get("headline") or e["title"]
    if e["kind"] in PROJECTS:
        if not row.get("target") and (name := re.search("「([^」]+)」", e["title"])):
            row["target"] = name[1]
        if e["kind"] == "基金下投" and (e.get("product") or e.get("participants")):
            row["matched"] = True
        if e.get("brief"):
            row["note"] = e["brief"]
    return row


def indexes(events, orgs, *, verify=False):
    points = point_map(POINTS)
    cases, projects = [], []
    changes = {"pe": [], "sec": []}
    for e in events:
        tags, k = e["tags"], e["kind"]
        company = issuer(e, orgs) if "listed" in tags else None
        code = lane(e) if company else ""
        if verify:
            check(e.get("biz", "") == code, "业务归类不一致 " + e["id"])
        else:
            e.pop("biz", None)
            if code:
                e["biz"] = code
        if code:
            cases.append(case_row(e, company, code, points))
        if "pe" in tags and (k in PROJECTS or k in FILINGS):
            projects.append(project(e))
        if CHANGES.search(k):
            for tag, updates in changes.items():
                if tag in tags and orgs[e["org"]]["kind"] == tag:
                    updates.append(project(e))
    check(not points, "进度图缺少来源 " + ",".join(points))

    # Keep build and independent verification deterministic across partitions.
    def order(row):
        return (row["date"], row["id"])

    cases.sort(key=order, reverse=True)
    projects.sort(key=order, reverse=True)
    for tag in changes:
        changes[tag] = sorted(changes[tag], key=order, reverse=True)[:10]
    return {
        "board-listed.json": {"lanes": LANES, "rows": cases},
        "board-funds.json": {"changes": changes, "rows": projects},
    }
