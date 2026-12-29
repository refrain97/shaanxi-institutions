"""Search the national portal for Shaanxi government listings only."""

import os
import re
import time
from urllib.parse import urljoin

from . import mandates
from .base import (
    START,
    TODAY,
    check,
    clean,
    get_json,
    grab,
    month_rows,
    previous,
    shift,
    soup,
)
from .recovery import retry

GG = "https://www.ggzy.gov.cn/"
SOURCE = GG + "deal/dealList.html"
TERMS = [
    "承销",
    "债务融资工具",
    "资产证券化",
    "证券公司",
    "主办券商",
    "发行券商",
    "REITs",
    "证券经纪",
    "证券交易单元",
    "受托管理人",
    "做市商",
    "股份回购",
    "托管券商",
    "融资顾问",
    "上市辅导",
    "财务顾问",
    "股权转让",
    "增资扩股",
    "股权",
    "合伙份额",
    "债权",
    "并购",
    "基金托管",
    "资产支持",
    "中期票据",
    "保荐机构",
]
ASSET = re.compile(r"股权(?:公开)?转让|增资扩股|[%％]\s*(?:的)?股权|合伙份额|债权(?:处置|转让)|应收债权")
VERSION = "证券服务招采及产权原文"
BROKERS = {
    "006101b9b91e9046478fb0f9ce227e9a968c": (
        [
            "中信证券股份有限公司",
            "华泰联合证券有限责任公司",
            "国泰海通证券股份有限公司",
            "中国国际金融股份有限公司",
            "银行第十二中标承销商",
        ],
        "DFI 项目中标承销商包括 4 家券商和 12 家银行。券商按公示顺序为中信证券、华泰联合证券、国泰海通证券和中金公司。",
    ),
    "0061a732f3f183df4df181484db6098e40d1": (
        ["中信银行股份有限公司西安分行", "1.19‰"],
        "中标人为中信银行股份有限公司西安分行，年化承销费率为 1.19‰。",
    ),
    "00619065049c21b74b7ba6deceebce30f266": (
        ["西部证券股份有限公司", "0.15%/年"],
        "西部证券股份有限公司中标，公告列示费率为每年 0.15%。",
    ),
    "0061835dfc4ab74b48f98546bf527a9c7bdd": (
        ["五矿证券有限公司", "2.5‰"],
        "二次招标由五矿证券有限公司中标，中标费率为 2.5‰。",
    ),
    "00615fce140d4ec341579aaa7a1a75e4f305": (
        ["东吴证券股份有限公司", "0.19%/年", "西部证券股份有限公司", "0.20%/年"],
        "东吴证券股份有限公司和西部证券股份有限公司中标，年费率分别为 0.19% 和 0.20%。",
    ),
    "00615daee154df314bf0b7ddfe7b1b05d479": (
        ["東方證券（香港）有限公司", "中环国际证券有限公司", "0.28%"],
        "公示中标人为东方证券（香港）有限公司，联合体成员包括中环国际证券有限公司，承销费年化率为 0.28%。",
    ),
}


def attributed(t):
    return bool(re.search("公司|合伙企业|集团|合作社|股份社|企业管理|银行|股权投资基金", t))


def convert(x):
    check(str(x.get("province")) == "610000", "交易平台省份不匹配")
    sid = x["id"]
    d = x["publishTime"]
    t = clean(x["title"]).rstrip(".")
    link = urljoin(GG, x["url"])
    stage = clean(x["informationTypeText"])
    kind = x["businessTypeText"]
    check(
        link.startswith(GG + "information/deal/html/a/610000/")
        and link.endswith("/" + sid + ".html")
        and START <= d <= TODAY,
        "项目来源或日期异常",
    )
    if not 12 <= len(t) < 420 or not stage:
        return
    if kind == "国有产权" and ASSET.search(t) and attributed(t):
        tags = ["state", "deal"]
        name = "产权交易"
        subject = "rights"
        msg = "国有产权公告，阶段以交易平台分类为准。挂牌或结果公告不能单独证明过户与付款。"
    elif service := mandates.service(t):
        tags = ["tender"]
        name = "金融招采"
        subject = "tender"
        stage = mandates.stage(t, stage)
        msg = f"采购内容为{service}。本次披露阶段为{stage}。"
    else:
        return
    return dict(
        id="g" + sid,
        org=subject,
        date=d,
        dateType="发布日",
        title=t,
        stage=stage,
        kind=name,
        links=[[link, t, stage]],
        level="官方目录",
        source="全国公共资源交易平台",
        tags=tags,
        body=msg,
    )


def detail_address(row):
    link = row["links"][0][0]
    check(
        link.startswith(GG + "information/deal/html/a/610000/")
        and link.endswith("/" + row["id"][1:] + ".html"),
        "交易详情地址不符",
    )
    return link.replace("/html/a/610000/", "/html/b/610000/")


def participant_name(raw):
    name = re.sub(r"\s+", "", raw or "")
    return (
        name
        if re.fullmatch(
            r"[\u4e00-\u9fff（）()A-Za-z0-9·]{4,58}(?:公司|集团|律师事务所|合伙企业（有限合伙）|事务所（特殊普通合伙）|银行|分行|支行|合作社|合作总社|管理中心|活动中心)",
            name,
        )
        else ""
    )


def supplement(row, data):
    """Bind a result to its notice id and date. Never combine bid amounts and proceeds."""
    page = soup(data)
    title = page.select_one("h4.h4_o")
    head = page.select_one(".p_o")
    content = page.select_one("#mycontent")
    check(
        title
        and head
        and content
        and clean(title.get_text()).rstrip(".") == row["title"]
        and row["date"] in head.get_text(),
        "全国交易平台详情标题或日期不符",
    )
    text = re.sub(r"\s+", "", content.get_text())
    if row["kind"] == "金融招采" and mandates.bank_only(text):
        row["_bankOnly"] = True
        return
    key = row["id"][1:]
    detail = detail_address(row)
    if (
        key not in BROKERS
        and key not in mandates.OFFERS
        and not any(link[0] == detail for link in row["links"])
    ):
        row["links"].append([detail, "全国平台 · 项目原文", row["stage"]])
    if row["kind"] == "产权交易":
        d = {}
        for tr in content.select(".detail_Table tr"):
            terms = [clean(cell.get_text(" ", strip=True)) for cell in tr.select("th,td")]
            if len(terms) == 2:
                d[terms[0]] = terms[1]
        project = d.get("项目编号", "")
        if (
            not re.fullmatch(r"[A-Za-z\d\-_.（）]{5,51}", project)
            or d.get("项目名称", "").rstrip(".") != row["title"]
        ):
            return
        sellers = d.get("转让方名称", "").split("、")
        seller = (
            "、".join(sellers)
            if 1 <= len(sellers) <= 5 and all(participant_name(name) for name in sellers)
            else ""
        )
        buyer = participant_name(d.get("受让方名称"))
        body = f"项目编号 {project}。"
        if row["stage"] == "挂牌披露" and seller:
            body += f"转让方为{seller}。挂牌不代表已经成交。"
        elif row["stage"] == "交易结果" and buyer:
            body += f"平台列示受让方为{buyer}。"
            amount = re.fullmatch(
                r"((?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*)(?:\.\d{1,4})?元) 人民币", d.get("成交金额", "")
            )
            if amount and not amount[1].startswith("0"):
                body += "成交金额为 " + amount[1] + "。"
        elif row["stage"] == "交易结果" and d.get("受让方名称") == "/" and d.get("成交金额") in ("元", ""):
            body += "交易结果表未列明受让方和成交金额，评估值或账面净值不计作成交金额。"
        else:
            return
    elif key in BROKERS:
        evidence, body = BROKERS[key]
        check("中标" in row["title"] and all(s in text for s in evidence), "中标信息发生变化")
    elif key in mandates.OFFERS or mandates.stage(row["title"]) in {"招标公告", "更正", "资格预审"}:
        body = mandates.terms(row, text)
        if not body:
            return
    else:
        if not re.search("中标(?:结果)?公示|成交结果公示", row["title"]) or "候选" in row["title"]:
            return
        supplier = re.findall(
            r"(?:成交供应商名称|中标人)[：:]([^：:，。,；;]{4,52}?)(?:供应商地址|中标价格)[：:]", text
        )
        price = re.findall(r"(?:中标价格|成交金额)[：:]([\d,.]+(?:万元|元))", text)
        if (
            len(supplier) != 1
            or len(price) != 1
            or not participant_name(supplier[0])
            or not re.fullmatch(r"(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*)(?:\.\d{1,6})?(?:万元|元)", price[0])
        ):
            return
        body = f"服务机构为{supplier[0]}，公示采购金额为 {price[0]}。该金额仅指服务采购。"
    row.update(level="公示字段", body=body)
    if not any(link[0] == detail for link in row["links"]):
        row["links"].append([detail, "全国平台 · 项目原文", row["stage"]])


def query(wd, begin, end, request=get_json):
    results = {}
    ttl = None
    for page in range(1, 51):
        q = dict(
            DEAL_PROVINCE="610000",
            PAGENUMBER=str(page),
            SOURCE_TYPE="1",
            DEAL_TIME="06",
            TIMEBEGIN=begin,
            TIMEEND=end,
            FINDTXT=wd,
        )
        j = request(GG + "information/pubTradingInfo/getTradList", data=q, tries=1)
        check(j.get("code") == 200, "全国交易平台未返回有效目录")
        res = j["data"]
        check(
            isinstance(res["total"], int) and res["total"] >= 0 and (ttl is None or res["total"] == ttl),
            "交易分页总数变化",
        )
        ttl = res["total"]
        check(res["current"] == page and isinstance(res["records"], list), "交易页码异常")
        for x in res["records"]:
            check(begin <= x["publishTime"] <= end and x["id"] not in results, "交易日期或编号异常")
            results[x["id"]] = convert(x)
        if res["pages"] <= page:
            check(len(results) == ttl, "交易分页未完整读取")
            return [r for r in results.values() if r]
        time.sleep(1.3)
    raise ValueError("交易页数超过上限")


def national():
    rows = {}
    prev = next(
        (r for r in previous().get("reports", []) if r["name"] == "全国交易平台 · 陕西" and r["done"]),
        {},
    )
    start = (
        max(START, shift(prev["time"][:10], -14))
        if VERSION in prev.get("note", "") and os.getenv("ARCHIVE_SCAN") != "1"
        else START
    )
    begin = start
    while begin <= TODAY:
        end = min(TODAY, shift(begin, 364))
        for term in TERMS:
            for rec in query(term, begin, end):
                rows[rec["id"]] = rec
            time.sleep(1.65)
        begin = shift(end, 1)
    old = {x["id"]: x for x in month_rows("events") if x["source"] == "全国公共资源交易平台"}
    detail_stats = details(rows, old)
    note = f"陕西省平台向全国平台汇集的交易信息，{VERSION}。按 {len(TERMS)} 类关键词核对公告日期、编号、地域和分页。检索起于 {start}。"
    missed = detail_stats["total"] - detail_stats["done"]
    if missed:
        note += f"其中 {missed} 个详情未取得或不一致，保留目录并待补查。"
    return list(rows.values()), {}, note, detail_stats


def needs_detail(row):
    return row["kind"] == "产权交易" or bool(mandates.service(row["title"]))


def checked_detail(row):
    # Older versions attached the notice URL even when only a directory title
    # was retained. Read these notices once under the new extraction rules.
    if row["level"] == "公示字段":
        return True
    if row["id"][1:] in mandates.OFFERS or row["id"][1:] in BROKERS:
        return False
    return any(link[0] == detail_address(row) for link in row["links"])


def details(rows, old, reader=grab):
    """Revisit unavailable details beyond the rolling window. Ignore unsupported layouts after identity checks."""
    for key, row in old.items():
        if row.get("level") == "官方目录" and needs_detail(row) and not checked_detail(row):
            rows.setdefault(key, row)
    attempts = 1  # The directory itself has completed.
    failed = 0
    stats = dict(retried=0, recovered=0)
    for key, row in rows.items():
        prior = old.get(key)
        if prior and all(prior[f] == row[f] for f in ("title", "date", "stage")):
            if prior["level"] == "公示字段" or (os.getenv("ARCHIVE_SCAN") != "1" and checked_detail(prior)):
                rows[key] = prior
                continue
        if needs_detail(row):
            attempts += 1
            result = {}
            try:
                raw = retry(reader, detail_address(row), tries=1, record=result, delay=2)
                supplement(row, raw)
            except (ValueError, OSError):
                failed += 1
            for field in ("retried", "recovered"):
                stats[field] += result.get(field, 0)
    return dict(done=attempts - failed, total=attempts, **stats)


def compact(t):
    t = re.sub(r"^([【\[].+?[】\]])+|[\[【].*[】\]]$", "", t)
    return re.sub(
        r"[\W_]",
        "",
        t.replace("中标结果公示", "中标公示")
        .replace("中标公告", "中标公示")
        .replace("采购招标公告", "招标公告"),
    )


def topic(t):
    if "东新区投资开发建设有限公司" in t and "主承销商" in t:
        return "延安东新区 · 2026 年公司债主承销商"
    if "榆林能源集团" in t and "债务融资工具" in t:
        return "榆林能源 · DFI 承销商选聘"
    if "榆林市水务集团" in t and "PPN" in t:
        return "榆林水务 · 2026 年 PPN 承销"
    if "杨凌产业发展集团" in t and "2026" in t and "承销" in t:
        return "杨凌产发 · 2026 年债券承销"
    if "空港新城开发建设集团" in t and "2026" in t and "承销" in t:
        return "空港新城 · 2026—2027 年公司债承销"
    if "沣西新城开发建设" in t and "2026" in t and "承销" in t:
        return "沣西新城 · 2026 年非公开发行公司债"
    for term, issuer, debt in (
        ("陕西信用增进投资股份有限公司银行间交易商协会非公开定向发行债务融资工具", "陕西信用增进", "PPN"),
        ("陕西金资2026年面向专业投资者公开发行公司债券", "陕西金资", "公开公司债"),
        ("西安旅游集团有限责任公司2026年可续期公司债券", "西安旅游集团", "可续期公司债"),
        (
            "西安新城城市更新（集团）有限责任公司2026年非公开发行公司债券",
            "西安新城城市更新",
            "非公开公司债",
        ),
        ("咸阳市城市发展集团有限公司面向专业投资者非公开发行公司债券", "咸阳城发", "非公开公司债"),
        ("陕西省铁路集团有限公司2026年非公开发行公司债券", "陕铁集团", "非公开公司债"),
        ("陕铁集团2026年非公开发行公司债券", "陕铁集团", "非公开公司债"),
    ):
        if term in t and "承销" in t:
            return f"{issuer} · 2026 年{debt}承销"
    return ""


def license_timeline(rows):
    out = []
    index = {}
    excluded = {r["id"] for r in rows if r.get("_bankOnly")}
    for row in sorted(rows, key=lambda r: 0 if r["source"] == "全国公共资源交易平台" else 1):
        if row.get("id") in excluded:
            continue
        t = row["title"]
        if row["kind"] == "国企动态" and row["level"] == "历史目录" and "出版发行" in t:
            continue
        if row["kind"] == "金融招采" and not mandates.service(t):
            continue
        if (
            row["kind"] == "项目进展"
            and row["level"] == "官方目录"
            and "中标" in t
            and not mandates.service(t)
        ):
            continue
        if row["kind"] not in ("金融招采", "产权交易"):
            out.append(row)
            continue
        if row["kind"] == "产权交易" and not attributed(t):
            continue
        identity = (row["date"], compact(t))
        if identity in index:
            other = index[identity]
            for link in row["links"]:
                if link[0] not in {a[0] for a in other["links"]}:
                    other["links"].append(link)
            continue
        index[identity] = row
        if row["kind"] == "金融招采":
            row["service"] = mandates.service(t)
            group = topic(t) if row["date"].startswith("2026-") else ""
            if not group and not row.get("story"):
                group = mandates.named_procurement(t)
            if group and not row.get("story"):
                row["story"] = group
            if row.get("stage") != "结果待核":
                row["stage"] = mandates.stage(t, row.get("stage") or "选聘信息")
        elif row["kind"] == "产权交易":
            base = re.sub("[（(]第.{1,3}次[)）]|[（(]延.{0,12}[)）]", "", t).rstrip(".。")
            if len(base) >= 12:
                row["story"] = base
        out.append(row)
    return out
