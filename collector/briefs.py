"""Short reading copy. Source titles, excerpts, identifiers and citations remain immutable."""

import re
from collections import Counter, defaultdict
from decimal import ROUND_HALF_UP, Decimal
from itertools import groupby

from . import custody, mandates
from .base import ROOT, check, digest, read

FIELDS = ("headline", "brief", "briefPage", "bidNext", "storyNext")
EDITS = read(ROOT / "collector/brief_notes.json", {})


def revision():
    # The workflow first tests the last published snapshot. A change to the
    # editorial notes must allow that snapshot as input, then regenerate it.
    files = (
        "briefs.py",
        "brief_notes.json",
        "custody.py",
        "mandates.py",
        "tender_reports.json",
        "issuer_bids.py",
        "bidsources.py",
        "procurement.py",
        "business_reviews.json",
        "operating_reviews.json",
        "debt_reviews.json",
        "acquisition_reviews.json",
        "restructuring.json",
    )
    return digest(*((ROOT / "collector" / name).read_text("utf-8") for name in files))


def signature(e):
    """An editorial note belongs to one exact version of a source record."""
    return digest(e["org"], e["date"], e["title"], e.get("body", ""), e.get("stage", ""), e["links"][0][0])


def when(day):
    return f"{int(day[5:7])} 月 {int(day[8:10])} 日"


def period(text):
    text = text.strip().rstrip("；，,;")
    return text if not text or text[-1] in "。？！】”」" else text + "。"


def product_counts(records):
    """Count a whole filing day at once. Do not use later days of that year."""
    totals, pairs, count = Counter(), Counter(), {}
    by_day = sorted(records, key=lambda e: e["date"])
    for day, seq in groupby(by_day, key=lambda e: e["date"]):
        batch = list(seq)
        for f in batch:
            key = (day[:4], f["org"])
            totals[key] += 1
            if f.get("custodian") and not f.get("pending"):
                pairs[key, f["custodian"]] += 1
        for f in batch:
            key = (day[:4], f["org"])
            count[f["id"]] = (totals[key], pairs[key, f.get("custodian")], f.get("pending", False))
    return count


def filing(e, stats):
    provider = custody.custodian(e)
    founded = re.search(r"成立于\s*(\d{4}-\d\d-\d\d)", e.get("body", ""))
    p = f"编号 {e['number']}。"
    if founded:
        start = when(founded[1]) if founded[1][:4] == e["date"][:4] else founded[1]
        p += f"{start}成立，"
    p += f"{when(e['date'])}备案。"
    if stats and stats[2]:
        return p + "托管人待核对。"
    if provider:
        p += f"由{provider}托管。"
    else:
        p += "公示未列明托管人。"
    if stats:
        total, same, _ = stats
        p += f"截至当日，该管理人年内备案 {total} 只"
        p += f"，其中 {same} 只由该机构托管。" if provider else "。"
    elif e["kind"] == "陕西关联备案":
        p += "按陕西关联单列。"
    return p


def application(e):
    # A check of the register is not a new event or the date of the change.
    t = e["title"].split(" · ")
    body = e.get("body", "")
    if len(t) != 2 or t[1] not in ("办理通过", "正在办理", "退回补正", "终止变更", "办理中"):
        return None
    what = t[0].replace(",", "、")
    outcome = {
        "办理通过": "公示显示办理通过，具体生效日期仍需核实。",
        "退回补正": "申请退回补正，实际变更尚未确认。",
        "终止变更": "本次变更申请已终止。",
    }.get(t[1], "公示显示正在办理，实际变更尚未确认。")
    day = re.match(r"(\d{4}-\d\d-\d\d) (?:查见|提交)", body)
    if not day:
        return None
    other = when(day[1]) if day[1][:4] == e["date"][:4] else day[1] + " "
    if e.get("dateType") == "提交日" and "查见" in body:
        intro = f"{when(e['date'])}提交，{other}查询。"
    elif "提交" in body:
        intro = f"{other}提交，{when(e['date'])}查询。"
    else:
        return None
    return what, intro + outcome


def portfolio(e):
    if e.get("recordDate") and e.get("shares"):
        units = "无限售条件股份" if e.get("unrestricted") else "股份"
        # Leave the original product, account and evidence in the full view.
        return f"{e['recordDate']} 股东名册列示{units} {e['shares']:,} 股。持股数仅代表该时点。"
    if not e.get("allocation") or not e.get("shares"):
        return ""
    issue = e.get("ipo", {})
    price = issue.get("priceFen") or e.get("priceFen")
    fee = f"每股 {price / 100:.2f} 元，" if price else ""
    amount = f"{float(e['allocation']):,.2f}"
    note = f"{fee}获配金额 {amount} 元。"
    if issue:
        if issue.get("restricted") is not None and issue.get("tradable") is not None:
            note += f"其中限售 {issue['restricted']:,} 股，无限售 {issue['tradable']:,} 股。"
        else:
            note += f"初配表第 {issue['row']} 行可核对。"
    return note


def bid(e):
    title, stage = e["title"], e["stage"]
    actor = re.sub(r"^(?:【.*?】|\[.*?\])+", "", title)
    actor = re.split(
        r"(?:有限责任公司|股份有限公司|有限公司|集团有限公司|集团)(?=\d{4}年|交易商协会|发行|银行间|面向|公司债|公开|非公开)",
        actor,
        maxsplit=1,
    )[0]
    actor = re.sub("陕西省西咸新区", "西咸新区", actor)
    if e.get("story") and " · " in e["story"]:
        actor = e["story"].split(" · ")[0]
    elif len(actor) > 21:
        actor = ""
    if actor == title:
        actor = ""
    subject = next(
        (
            label
            for pattern, label in (
                ("TDFI", "TDFI 承销"),
                ("合格承销商库", "债券承销商入库"),
                ("DFI|统一注册发行", "DFI 承销"),
                ("PPN|非公开定向", "PPN 承销"),
                ("可续期公司债", "可续期公司债承销"),
                ("海外债|美元债", "境外债承销"),
                ("非公开发行公司债|非公开公司债", "非公开公司债承销"),
                ("公开发行公司债", "公开公司债承销"),
                ("公司债", "公司债承销"),
            )
            if e["service"] == "债券承销" and re.search(pattern, title)
        ),
        e["service"],
    )
    if e["service"] == "资产证券化":
        if "ABN" in title:
            subject = "ABN 主承销"
        elif "类REITs" in title and "销售机构" in title:
            subject = "类 REITs 计划管理与销售"
    if re.search("二次|第二次", title):
        subject += "（二次）"
    heading = f"{actor} · {subject}" if actor else title
    if e["level"] not in ("历史目录", "官方目录") and e.get("body"):
        return heading, e["body"].split("\n", 1)[0]
    # Avoid invented amounts, providers or a claim that registration is open.
    scope = next(
        (
            s
            for key, s in (
                ("主承销商和联席主承销商", "选聘主承销商和联席主承销商"),
                ("主承销", "选聘主承销商"),
                ("发行券商", "选聘发行券商"),
                ("承销", "采购承销服务"),
            )
            if key in title
        ),
        "采购" + e["service"] + "服务",
    )
    follow = {
        "中标公示": "已发布结果，目录未列明中标机构和费率。",
        "候选人公示": "目前这份公告列示候选人，最终承销机构以结果公告为准。"
        if "承销" in title
        else "本次仅公示候选人，入选结果待核。",
        "更正": "本次发布更正，文件获取与递交期限需按更正公告核对。",
        "废标": "该轮招标未成功，应另查后续招标公告。",
        "终止": "本轮采购已终止，原公告的投标时间不再适用。",
        "暂停": "本轮采购暂停，后续安排以最新公告为准。",
        "采购意向": "本次披露采购计划，正式选聘条件和获取文件日期有待公告。",
        "资格预审": "已发布资格预审，先核对申请材料、截止时间和标段。",
        "招标公告": "当前目录未列投标截止时间，需查原公告及后续变更。",
    }.get(stage, "本次为选聘信息，进度及递交期限以原文为准。")
    return heading, scope + "。" + follow


def directory(e):
    title = e["title"]
    # A title may be tentative or carry a negative. Avoid inferring completion.
    note = "目前仅核对标题，具体条款待原文确认。"
    if e["kind"] == "IPO进展":
        note = "本条为项目审核信息更新。发行安排和上市日期以交易所公告为准。"
    elif e["kind"] == "合作签约" and "框架" in title:
        note = "标题涉及框架协议，签署范围、具体出资及执行进度待核实。"
    elif e["kind"] == "项目进展":
        note = "目前仅核对项目标题。建设范围及资金安排待原文确认。"
    elif e["kind"] in ("并购重组", "资产交易", "股权转让"):
        note = "目前仅核对交易标题。作价、审批和交割情况需对照原文。"
    return f"{e['source']}于 {when(e['date'])}发布。{note}"


def compact_money(number, unit):
    """Only for CNY financial tables. Preserve the sign and mark any rounding."""
    value = Decimal(number.replace(",", "")) * (10000 if unit == "万元" else 1)
    if abs(value) < 10000:
        return f"{value:,} 元"
    factor, label = (100000000, "亿元") if abs(value) >= 100000000 else (10000, "万元")
    scaled = value / factor
    rounded = scaled.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return ("约 " if rounded != scaled else "") + f"{rounded:,} {label}"


TOTALS = re.compile(
    r"(主要财务数据|业绩快报)（(本报告期|首列)），(营业总?收入) ([+-]?[\d,]+(?:\.\d+)?) (元|万元)"
    r"(?:，归母净利润 ([+-]?[\d,]+(?:\.\d+)?) (元|万元))?。"
)


def table_note(e, text):
    if e["kind"] not in ("定期报告", "业绩快报"):
        return ""
    table = TOTALS.fullmatch(text)
    if not table:
        return ""
    _, scope, item, income, unit, profit, punit = table.groups()
    intro = "本报告期" if scope == "本报告期" else "按原表首列，"
    note = f"{intro}{item} {compact_money(income, unit)}。"
    if profit:
        loss = profit.startswith("-") and Decimal(profit.replace(",", "")) < 0
        label = "归母净亏损" if loss else "归母净利润"
        note += f"{label} {compact_money(profit.lstrip('-') if loss else profit, punit)}。"
    return note.replace(" 约 ", "约 ")


def as_prose(e, text):
    table = table_note(e, text)
    if table:
        return table
    if e["kind"] == "权益分派" and text.startswith("公告安排为") and e.get("dates"):
        dates = e["dates"]
        if text == "公告安排为" + "、".join(f"{day} {event}" for day, event in dates) + "。":
            return "。".join(f"{event}为 {day}" for day, event in dates) + "。"
    if e["kind"] == "分红方案" and text.startswith("利润分配方案列示，"):
        return "本次方案" + text.removeprefix("利润分配方案列示，")
    if text.startswith("“") and text.endswith("”") and text[1:-1].count("“") == text[1:-1].count("”"):
        text = text[1:-1]
        # Normalize layout artifacts only in the short copy. Preserve commas within numbers.
        text = re.sub(r"(?<!\d),|,(?!\d)", "，", text)
        text = re.sub(
            r"^([（(][一二三四五六七八九0-9]{1,2}[）)]|[一二三四五六七八九0-9]{1,2}[、.])?(?:投资额度及期限|现金管理额度及期限|本次现金管理的?基本情况|投资金额及期限)[:：]?(?=公司|本公司|拟)",
            "",
            text,
        )
        text = re.sub(
            r"^[^，。；]{2,38}?(?:股份有限公司|有限责任公司)[(（]以下简称[“「]公司[”」][)）](?=于|拟|将|已|近日)",
            "公司",
            text,
        )
    return text


def without_byline(e, text, issuer):
    # Only remove information already printed next to the row. Preserve
    # meeting dates, third-party attributions and the underlying source.
    if not issuer or e.get("level") != "往期核读":
        return text
    year, month, day = map(int, e["date"].split("-"))
    date = rf"{year}年0?{month}月0?{day}日"
    for name in (issuer.get("full"), issuer.get("name")):
        if not name:
            continue
        key = (
            re.escape(name.translate(str.maketrans("（）", "()")))
            .replace(r"\(", "[（(]")
            .replace(r"\)", "[）)]")
        )
        prefix = re.match(rf"^{key}于?{date}(?:公告|披露)(?:称|显示)?[，,：:] *", text)
        if prefix and len(text) - prefix.end() >= 18:
            return text[prefix.end() :]
    return text


QUALIFIER = re.compile(
    r"尚未|不代表|并非|待核|未披露|可能|仍需|不等于|是否|未完成|未收到|终止|中止|待.{0,16}审议|"
    r"未见|未确认|暂未|仍待|待审批|待批准|待股东会|[需须]经|尚[需须待]|未实际|不确定|未支付|"
    r"未生效|拟于|未获|未达成|未签|未到账|未实施|未通过|未能|不构成|无法确定"
)


def short_text(e, issuer=None):
    text = e.get("body", "").strip()
    stage = e.get("stage", "").strip()
    if not text:
        if stage:
            return period(stage)
        return directory(e)
    if e.get("level") == "正文摘录":
        text = as_prose(e, text)
    text = without_byline(e, text, issuer)
    # Keep original quotations intact in the expanded view. Never cut inside a
    # sentence or separate an amount from its condition or negative.
    if len(text) <= 84:
        return period(text)
    parts = [p for p in re.split(r"(?<=。)(?![”’」])", text) if p]
    if len(parts) <= 1:
        return period(text)

    def score(p):
        return 3 * bool(re.search(r"\d\s*(?:亿|万|元|[%％‰]|股|份|日|年|个月)", p)) + 2 * bool(
            re.search("到账|回款|已完成|持股|转让|付款|实际|登记|实施|通过|批准|兑付|归还|生效|交割", p)
        )

    # A sentence referring to a preceding one needs that context. Start with
    # the subject and retain qualifications in source order.
    keep = {0}
    keep.update(i for i, p in enumerate(parts) if QUALIFIER.search(p))
    for i in sorted(range(1, len(parts)), key=lambda j: -score(parts[j])):
        if len(keep) >= 3:
            break
        if sum(len(parts[j]) for j in keep | {i}) <= 95:
            keep.add(i)
    candidate = "".join(parts[j] for j in sorted(keep))
    if candidate.count("“") != candidate.count("”") or candidate.count("（") != candidate.count("）"):
        return period(text)
    return period(candidate)


def compose(e, counts, issuer=None):
    note = EDITS.get(e["id"])
    if note and note[0] == signature(e):
        return {"headline": note[1], "brief": note[2], **({"briefPage": note[3]} if len(note) > 3 else {})}
    if e["kind"] in ("产品备案", "陕西关联备案"):
        return {"brief": filing(e, counts.get(e["id"]))}
    if e["kind"] == "金融招采":
        heading, copy = bid(e)
        return {"headline": heading, "brief": copy}
    if e["kind"] in ("申请公示", "变更申请"):
        result = application(e)
        if result:
            return {"headline": result[0], "brief": result[1]}
    if e.get("shares") and (copy := portfolio(e)):
        return {"brief": copy}
    return {"brief": short_text(e, issuer)}


def fields(row, counts, issuer=None):
    copy = compose(row, counts, issuer)
    return {
        k: v
        for k, v in copy.items()
        if k == "briefPage"
        or (k == "headline" and v != row["title"])
        or (k == "brief" and v != row.get("body"))
    }


def story_label(e):
    """Short labels for verified steps only. Avoid truncating a qualified statement."""
    stage = e.get("stage", "")
    if e["kind"] == "权益分派":
        return "分派实施公告"
    if e["kind"] == "变更办理状态":
        return "办理状态"
    if e["kind"] in ("申请公示", "定期报告", "业绩快报", "业绩公告", "持股披露", "产品备案"):
        return e["kind"] + ("更新" if stage.endswith("更新") else "")
    if stage and len(stage) <= 10 and not re.search(r"[:：。！；，]", stage):
        return stage
    return e["kind"]


def story_links(events):
    """Use the same explicit timelines as the detail view, never name similarity."""
    groups = defaultdict(list)
    for e in events:
        story = e.get("story")
        if not story or " · " not in story or e["kind"] == "金融招采":
            continue
        groups[e["org"], story].append(e)
    out = {}
    for group in groups.values():
        following = []
        # With two disclosures on the same day the timeline is the safe entry.
        for _, batch in groupby(
            sorted(group, key=lambda e: e["date"], reverse=True), key=lambda e: e["date"]
        ):
            rows = list(batch)
            if len(following) == 1:
                future = following[0]
                for row in rows:
                    if row["kind"] in ("现金管理", "上市公司人事", "持股披露"):
                        continue
                    if future["kind"] == "现金管理" or future["level"].endswith(("目录", "公告标题")):
                        continue
                    out[row["id"]] = [future["id"], future["date"], story_label(future)]
            following = rows
    return out


def validate_saved(events):
    by_id = {e["id"]: e for e in events}
    for row in events:
        for name in ("brief", "headline"):
            if name in row:
                check(isinstance(row[name], str) and row[name].strip(), "业务要点缺少文字 " + row["id"])
        if "briefPage" in row:
            check(
                type(row["briefPage"]) is int
                and 0 < row["briefPage"] <= 800
                and ".pdf" in row["links"][0][0].lower(),
                "核对页码无效",
            )
        if "bidNext" in row:
            key, date, stage = row["bidNext"]
            target = by_id.get(key)
            check(
                target
                and row["kind"] == target["kind"] == "金融招采"
                and row.get("story")
                and row["story"] == target.get("story")
                and row["date"] < date == target["date"]
                and stage == target["stage"],
                "招标关联错误 " + row["id"],
            )
        if "storyNext" in row:
            key, date, label = row["storyNext"]
            other = by_id.get(key)
            check(
                other
                and row["org"] == other["org"]
                and row.get("story")
                and row["story"] == other.get("story")
                and row["date"] < date == other["date"]
                and label == story_label(other)
                and row["kind"] != "金融招采",
                "业务后续进展不符 " + row["id"],
            )
        check(bool(row.get("brief") or row.get("body")), "动态缺少要点 " + row["id"])


def prepare(events, register, orgs=None, *, verify=False):
    counts = product_counts(register)
    later = mandates.followups(events)
    updates = story_links(events)
    for row in events:
        target = fields(row, counts, (orgs or {}).get(row["org"]))
        if row["id"] in later:
            target["bidNext"] = later[row["id"]]
        if row["id"] in updates:
            target["storyNext"] = updates[row["id"]]
        if verify:
            actual = {key: row[key] for key in FIELDS if key in row}
            check(actual == target, "业务要点与本次原始记录不符 " + row["id"])
        else:
            for field in FIELDS:
                row.pop(field, None)
            row.update(target)
    validate_saved(events)
