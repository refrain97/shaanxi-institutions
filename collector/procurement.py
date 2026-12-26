"""Search the national portal for Shaanxi government listings only."""

import re
import time
from urllib.parse import urljoin

from .base import START, TODAY, check, clean, get_json, previous, shift

GG = "https://www.ggzy.gov.cn/"
SOURCE = GG + "deal/dealList.html"
TERMS = [
    "承销",
    "债务融资工具",
    "资产证券化",
    "基金管理人",
    "证券公司",
    "融资顾问",
    "上市辅导",
    "财务顾问",
    "股权转让",
    "增资扩股",
]
BOND = re.compile(
    "承销|发债|资产证券化|财务顾问|融资顾问|上市辅导|REITs|发行.*债券|债务融资工具|中期票据|证券服务|基金管理人|选聘.*证券公司",
    re.I,
)
ASSET = re.compile(r"股权转让|增资扩股")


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
    elif BOND.search(t):
        tags = ["tender"]
        name = "金融招采"
        subject = "tender"
        msg = "招采阶段以原公告为准，服务采购金额与债券发行规模分别理解。"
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
    start = max(START, shift(prev["time"][:10], -14)) if prev else START
    start = max(start, shift(TODAY, -364))
    for term in TERMS:
        for rec in query(term, start, TODAY):
            rows[rec["id"]] = rec
        time.sleep(1.65)
    note = f"陕西省平台向全国平台汇集的交易信息。按 {len(TERMS)} 类关键词核对公告日期、编号、地域和分页。本次检索起于 {start}。"
    return list(rows.values()), {}, note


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
    return ""


def license_timeline(rows):
    out = []
    index = {}
    for row in sorted(rows, key=lambda r: 0 if r["source"] == "全国公共资源交易平台" else 1):
        if row["kind"] not in ("金融招采", "产权交易"):
            out.append(row)
            continue
        t = row["title"]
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
            group = topic(t)
            if group:
                row["story"] = group
            stage = next(
                (
                    a
                    for a, b in [
                        ("废标", "废标"),
                        ("更正", "更正|变更公告"),
                        ("候选人公示", "候选人"),
                        ("中标公示", "中标.*公示|中标公告|中标结果"),
                        ("招标公告", "招标公告|采购公告"),
                    ]
                    if re.search(b, t)
                ),
                None,
            )
            if stage:
                row["stage"] = stage
        elif row["kind"] == "产权交易":
            base = re.sub("[（(]第.{1,3}次[)）]|[（(]延.{0,12}[)）]", "", t).rstrip(".。")
            if len(base) >= 12:
                row["story"] = base
        out.append(row)
    return out
