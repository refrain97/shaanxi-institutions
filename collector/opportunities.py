"""One public business fact per dated source. Personal follow-up stays in the browser."""

import re
from collections import defaultdict

from . import bidsources, desks, maturities
from .base import ROOT, check, digest, shift

# Two reviewed reports describe the same subsidiary, ceiling, tenure and instrument.
RELATED = {
    "sf9142ccc48cbc443": "供销大集 · 北京新合作 7 亿元 CMBS",
    "s10bee8375d7348a3": "供销大集 · 北京新合作 7 亿元 CMBS",
    "sbb429aedcb6f16d6": "隆基绿能 · 隆22转债",
    "s04d047cbdebcd5cf": "斯瑞新材 · 2026 年 8 亿元科创债注册方案",
}
DEBT = re.compile(
    r"公司债|债券|科创债|可转债|可转换公司债|转债|中期票据|短期融资券|超短融|短融|非金融企业债务融资工具|定向债务融资工具|资产证券化|资产支持|(?:CMBS|ABS|ABN|DFI|PPN|REITs?|MTN|SCP)(?![A-Za-z])",
    re.I,
)
PROJECTS = {"基金下投", "被投企业融资", "企业融资", "融资线索", "投后动态"}
PRODUCTS = {"产品备案", "陕西关联备案"}
BID_NAMES = {
    "t829dae306665cb0b": "靖边县朔远产业投资有限公司",
    "tf34eef7689160072": "西安国际港集团有限公司",
    "t7b69c4865eae9d4c": "世园集团",
    "t3439a4adbd8d8a9f": "西安市轨道交通集团有限公司",
    "t24da6da5aa10ed5f": "咸阳市财金投资管理有限公司",
}
LANES = {
    "tender": "证券招采",
    "debt": "债券与资产证券化",
    "refi": "上市与再融资",
    "plans": "投资计划与募投进度",
    "funding": "一级融资与基金下投",
    "product": "私募备案",
    "fund": "基金设立与出资",
    "placing": "认购与配售",
    "rights": "国资产权",
    "court": "重整招募",
    "restruct": "重组与资产处置",
}


def revision():
    return digest(
        *(
            (ROOT / "collector" / name).read_text("utf-8")
            for name in ("opportunities.py", "desks.py", "bidsources.py", "maturities.py")
        )
    )


def lane_for(e, point):
    if point:
        return point["lane"]
    kind = e["kind"]
    tags = set(e["tags"])
    if "tender" in tags:
        return "tender"
    if kind in PRODUCTS:
        return "product"
    if kind in PROJECTS:
        return "funding"
    if kind in {"基金设立", "基金认缴", "基金实缴"}:
        return "fund"
    if kind in {"认购方案", "发行终止", "发行进度", "新股网下获配", "定增获配"}:
        return "placing"
    if kind == "重整与清算招募":
        return "court"
    if kind == "产权交易":
        return "rights"
    if kind in {"年度投资计划", "募投项目进展"}:
        return "plans"
    if kind in {"可转债发行", "可转债进展", "资产证券化"}:
        return "debt"
    if kind in {"债务融资", "再融资", "项目融资", "债券兑付与付息"}:
        if DEBT.search(e["title"] + " " + e.get("story", "") + " " + e.get("stage", "")):
            return "debt"
        if kind in {"债务融资", "债券兑付与付息"}:
            return ""
        if kind == "项目融资" and not re.search(
            "市场化投资机构|募集|发行|股权|引入投资", e.get("body", "") + e["title"]
        ):
            return ""
    if kind in {
        "IPO进展",
        "股票发行",
        "定向发行",
        "挂牌融资",
        "定增",
        "股权融资",
        "项目融资",
        "再融资",
        "定增再融资",
        "境外上市全流通",
        "上市辅导",
        "H股发行",
    }:
        return "refi"
    if "deal" in tags and kind not in {"重整与清算招募", "日常关联交易"}:
        return "restruct"
    return ""


def phase(lane, step, title, kind, body=""):
    """Status is the disclosed business milestone, never inferred client intent."""
    if lane == "tender":
        if step in {"中标公示", "废标", "终止", "流标", "采购结果"}:
            return "closed"
        return "potential" if step in {"采购意向", "选聘信息", "采购计划"} else "live"
    if lane == "product" or kind in {"新股网下获配", "定增获配", "发行终止", "基金实缴"}:
        return "closed"
    if lane == "rights":
        return "closed" if step == "交易结果" else "live"
    if lane == "court":
        return "live"
    text = step + " " + title
    if lane == "plans":
        if kind == "募投项目进展" or re.search("调整通过|无需提交股东会|股东会已审议通过", text + body):
            return "live"
        return "potential"
    if lane == "shareholders" and re.search("终止.{0,16}公开征集.{0,14}转让|公开征集转让.{0,14}终止", text):
        if not re.search("拟终止|尚未终止|未终止|终止风险|可能终止", text):
            return "closed"
    if lane == "funding":
        if re.search("拟投资|拟认购|拟出资|拟增资|拟融资|融资计划|融资需求|意向|待核|线索|计划融资", text):
            return "potential"
        excerpt = text + " " + body[:112]
        if re.search("尚未完成|未完成|尚未交割|未确认出资|尚未实缴|仅签署", excerpt):
            return "live"
        if re.search(
            "已完成|完成.{0,16}(?:融资|增资|交割|募资)|投资落地|已获投|融资落地|融资完成|工商变更完成|入股完成|完成投资|投资完成|已出资|实缴完成|已投|完成工商变更|获(?:得)?[^，。]{1,12}轮融资",
            excerpt,
        ):
            return "closed"
        return "live"

    # A negative, conditional or partial statement cannot close a mandate.
    if re.search(
        "拟终止|拟取消|拟撤回|拟结束|拟完成|拟提前|拟作废|拟注销|尚未完成|还未完成|未完成|未结束|未终止|未届满|待完成|预计完成|计划完成|尚未交割|尚未过户|拟于[^，。]{0,15}结束",
        text,
    ):
        return (
            "live"
            if re.search(
                "进展|审议通过|执行|审计评估|批准|已签|已通过|已受理|累计|实施中|延期|展期|正在|继续推进|首次成交|重新论证",
                text,
            )
            or lane == "employees"
            and "作废" in text
            else "potential"
        )
    if (
        re.search(
            "已终止|终止(?:本次|实施|交易|发行|收购|转让|增持|减持|回购|激励|重大|向)|(?:协议|方案|计划|本次交易|本轮)终止|实施完毕|执行完毕|已结束|不再实施|未获通过|不予注册|撤回申请|取消本次",
            text,
        )
        or step == "终止"
    ):
        return "closed"
    if lane == "employees":
        if re.search(
            "全部.*(?:完毕|注销完成|行权完成|作废完毕)|计划(?:已)?届满|计划实施完成|计划已完成|本期计划结束|计划清算",
            text,
        ):
            return "closed"
        if re.search(
            "行权|解锁|解除限售|授予|登记|调整|作废|注销|归属|过户|分配|解禁|持有人|条件成就", text
        ) and not re.search("筹划|预案|草案|拟采纳", text):
            return "live"
    if lane == "debt" and re.search("付息|兑付|转股|下修|赎回", text):
        if re.search("完成兑付|兑付完成|到期兑付结果|兑付兑息完成|赎回结果|已兑付|本息已付清", text):
            return "closed"
        return "live"
    if re.search(
        "续作|拟继续|仍需|尚需|尚待|尚未|未实施|即将进入|待[^，。； ]{0,9}(?:审|批|签|交割|调整|生效|注册|办理|过户)|等待|待定|先期交割|部分交割|首期转让|分批交割",
        text,
    ):
        return (
            "live"
            if re.search(
                "执行中|通过|已签|获批|审计评估|受理|进展|已赎回|提示|即将进入|延期|展期|实施中|已办理|过户中|已交割|完成交割|已收到|先期交割|部分交割|首期转让",
                text,
            )
            else "potential"
        )
    if lane == "cash" and re.search(
        "赎回并|收回并|赎回后|到期并|购买新|续购|继续购买|滚动购买|并购买|及购买|再投资|续存", text
    ):
        return "live"
    if lane == "cash" and re.search(
        "本金及收益收回|到期赎回|到期收回|已赎回|收回[^，。]{0,14}(?:亿元|万元|本金)|全部收回|全部赎回|收回本金|到期已收回",
        text,
    ):
        return "closed"
    if lane == "shareholders" and re.search("增持|减持|转让|权益变动", text):
        if re.search(
            "减持(?:股份)?结果|增持(?:股份)?结果|增持完成|减持完成|增持结束|减持结束|转让结果|转让完成|集中竞价完成|期限?届满|已经届满|区间届满|计划届满|持期满|完成增持|完成减持|增持计划完成|减持计划完成",
            text,
        ):
            return "closed"
    if re.search(
        "交易结果|完成工商变更|工商变更完成|完成过户|过户完成|完成交割|交割完成|已交割|完成清算|协议履行完毕|注销完成|已清算|发行结果|发行完成|成功发行|完成发行|发行成功|已发行|募集资金到账|发行上市完成|首期发行到账|交易完成|入股完成|股份转让完成|股权转让完成|收款及登记完成|划转完成|完成划转|已完成登记|变更登记完成|股权已过户|减持股份时间届满|配售完成|完成配售|完成竣工验收|完成[^。]{1,10}轮融资|回购完成|回购实施结果|回购股份实施结果|出售完毕|增持计划实施完毕|完成增持计划|完成本次收购|完成本次转让",
        text,
    ):
        return "closed"
    if (
        lane == "shareholders"
        and re.search("解除质押|解除冻结", text)
        and not re.search("再质押|继续质押|部分|又质押|及质押|新增质押", text)
    ):
        return "closed"
    if re.search(
        "审计评估|重新论证|通过|已获|已签|获准|签约|签订|签署|已受理|同意注册|已注册|中标|行权期|进入|进展|已完成|实施中|已实施|首次成交|首次回购|执行中|落地|通过审核|转增登记|候选人|已设立|累计回购|发放|实际出资|上市流通安排|已披露|已办理|已交割|已解禁|全部解禁|完成授予|取得批复",
        text,
    ):
        return "live"
    if re.search("拟|计划|筹划|意向|预案|提议|草案|预披露|额度预计|审议前|征集|预计|准备|建议", text):
        return "potential"
    return "live"


def firm(e, orgs, story, lane, code):
    if lane == "tender":
        return story.split(" · ")[0] if story and " · " in story else BID_NAMES.get(e["id"], e["title"])
    if lane == "funding":
        target = desks.project(e).get("target", "")
        if target:
            return target
    if lane == "rights":
        return re.split(r"\s*(?:[0-9.]+%|增资项目|股权转让)", e["title"])[0] or e["title"]
    if orgs[code]["kind"] == "source" and story and " · " in story:
        return story.split(" · ")[0]
    return orgs[code]["name"]


def appointment_index(partners):
    out = defaultdict(list)
    for p in partners["rows"]:
        if p["tier"] != "mandate":
            continue
        for item in p["items"]:
            out[item].append(p)
        # Debt notices are outside the listed-company transaction board. A trustee applies
        # only to the exact bond notice that explicitly names it.
        if p["role"] == "trustee":
            for sid, *_ in p["proofs"]:
                if sid not in p["items"]:
                    out[sid].append(p)
    return out


def appointments(e, known, roles):
    proofs = []
    for link in known.get(e["id"], []):
        # Do not use next month's advisor to populate an earlier morning edition.
        eligible = [
            r
            for r in link["proofs"]
            if r[1] <= e["date"] and (link["role"] != "trustee" or r[0] == e["id"])
        ]
        if not eligible:
            continue
        code, day, page, title, url = max(eligible, key=lambda d: (bool(d[2]), d[1]))
        proofs.append([roles[link["role"]], link["firm"], day, page, url])
    return sorted(proofs)


def point_for(e, point, lane, orgs, known, roles):
    code = point.get("org", e["org"])
    story = point.get("story") or RELATED.get(e["id"]) or e.get("story", "")
    title = point.get("title") or e.get("headline") or e["title"]
    detail = point.get("note") or e.get("brief") or desks.point_note(e)
    if e["kind"] in PRODUCTS:
        detail = e.get("body") or detail
    step = point.get("step") or e.get("stage", "")
    name = firm(e, orgs, story, lane, code)
    # Named rounds only. A company's announcements on the same day may represent different mandates.
    identity = story or e["id"]
    if lane in {"product", "placing"}:
        identity = e.get("number") or e["id"]
    if lane == "funding":
        identity = name + "|" + identity
    key = digest(code, lane, identity)
    state = phase(lane, step, title, e["kind"], e.get("body", ""))
    item = dict(
        id=e["id"],
        key=key,
        org=code,
        name=name,
        lane=lane,
        kind=e["kind"],
        date=e["date"],
        title=title,
        status=state,
        level=e["level"],
        source=e["source"],
        url=e["links"][0][0],
    )
    if story:
        item["story"] = story
        if identity == story and e["level"] in {"原文核读", "正文摘录", "前哨核读"}:
            # A user can save a disclosure before it is attached to its named project.
            item["unlinkedKey"] = digest(code, lane, e["id"])
    if step and len(step) <= 36:
        item["step"] = step
    if detail and detail != title:
        item["note"] = detail
    if "order" in point:
        item["order"] = point["order"]
    if e.get("dates"):
        item["dates"] = e["dates"]
    if e.get("number"):
        item["number"] = e["number"]
    if roles_for_item := appointments(e, known, roles):
        item["firms"] = roles_for_item
    if e["id"] in {"sf9142ccc48cbc443", "s10bee8375d7348a3"}:
        check(e["org"] == "000564.SZ" and e["date"] >= "2026-12-04", "北京新合作方案错位")
        item["proposed"] = [
            "拟任计划管理人", "申万宏源证券资产管理有限公司",
            "https://static.cninfo.com.cn/finalpage/2026-12-04/1225707031.PDF#page=1",
        ]
    tags = sorted(set(e["tags"]) & {"listed", "sec", "pe", "state", "ipo", "risk", "deal", "tender"})
    if tags:
        item["tags"] = tags
    if story == bidsources.WEST:
        item["opening"] = ["2025-12-31", bidsources.WEST_FIRST, "2026-01-09 09:00", "2026-01-21 09:30"]
    return item


def indexes(events, orgs, board, partners, today):
    pointers = {r["id"]: r for r in board["rows"]}
    known = appointment_index(partners)
    rows = []
    for e in events:
        ref = pointers.get(e["id"], {})
        if lane := lane_for(e, ref):
            rows.append(point_for(e, ref, lane, orgs, known, partners["roles"]))
    check(set(pointers) <= {r["id"] for r in rows}, "遗漏上市公司重点业务")
    rows.sort(key=lambda r: (r["date"], r.get("order", 0), r["id"]), reverse=True)
    files = {f"work-{year}.json": [] for year in sorted({r["date"][:4] for r in rows} | {today[:4]})}
    start = shift(today, -34)
    last = maturities.add_months(today, 6)
    # Include all notices of a tender with an actionable deadline, so that corrections and awards win.
    follow = {r["key"] for r in rows if any(today <= d[0] <= last for d in r.get("dates", []))}
    years = defaultdict(set)
    for r in rows:
        years[r["key"]].add(r["date"][:4])
    # Archive by disclosure year, also carry the context of ongoing cases across New Year.
    for r in rows:
        for year in years[r["key"]]:
            if r["date"][:4] <= year:
                files[f"work-{year}.json"].append(r)
    this_year = files[f"work-{today[:4]}.json"]
    carry = {r["key"] for r in rows if r["date"] >= shift(today, -120)} | follow
    this_year.extend(r for r in rows if r["key"] in carry and today[:4] not in years[r["key"]])
    files["morning.json"] = dict(
        lanes={**board["lanes"], **LANES},
        rows=[r for r in rows if r["date"] >= start or r["key"] in follow],
        start=start,
        latest=max((r["date"] for r in rows), default=today),
    )
    return files
