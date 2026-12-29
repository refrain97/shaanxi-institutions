"""IPO updates, state groups, transfers, scientific financing, financial procurement.
Dated company archives and unpaginated landing pages have different coverage.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial
from urllib.parse import urlencode, urljoin, urlsplit

from . import (
    associated,
    bidsources,
    capital,
    dockets,
    investments,
    issuer_bids,
    listing_flow,
    local_funds,
    mandates,
    maturities,
    members,
    oversight,
    portfolio,
    procurement,
    state_news,
    underwriting,
    university,
)
from .base import (
    CNINFO,
    ROOT,
    START,
    TODAY,
    WORK,
    brief,
    check,
    clean,
    digest,
    get_json,
    grab,
    now,
    read,
    soup,
    status,
    write,
)
from .funds import FUND
from .recovery import BUGS, retry
from .ventures import FIN, financing

SEEDS = read(ROOT / "collector/baseline.json")
SSE = "https://www.sse.com.cn/listing/renewal/ipo/"
SZSE = "https://www.szse.cn/listing/projectdynamic/ipo/"
AMR = "https://snamr.shaanxi.gov.cn/sy/ztzl/cjscgpjz/jyzjz/ajgs/jyzjzjyajgs/"
XF = "https://www.xfimc.com/news?menuId=505d16971dd84b2cb515519f51595514&tab=2"
RES = "https://www.sxggzyjy.cn/"
NEWS = {
    "陕煤集团": ("陕西煤业化工集团有限责任公司", "https://www.shccig.com/index/Lists/index.html?id=14"),
    "陕投集团": ("陕西投资集团有限公司", "https://www.sxigc.com/"),
    "陕财投": ("陕西财金投资管理有限责任公司", "https://www.sxcjtz.cn/"),
    "西安工投": ("西安工业投资集团有限公司", "https://xagytzjt.com/"),
    "西安财金": ("西安财金投资管理有限公司", XF),
    "长安汇通": ("长安汇通集团有限责任公司", "https://www.ca-ht.com/lists/14"),
    "陕西水务": ("陕西水务发展集团有限公司", "https://www.sxswfzjt.com/news/6"),
    "陕旅集团": ("陕西旅游集团有限公司", "https://www.sxtourgroup.com/news/tr_10120.htm"),
    "陕汽集团": ("陕西汽车控股集团有限公司", "https://www.sxqc.com/news/news_center.htm"),
    "陕西地矿": ("陕西地矿集团有限公司", "https://www.sndk.cn/"),
    "陕西国际经贸": ("陕西国际经贸集团有限公司", "https://www.siet.com.cn/"),
    "陕西有色": (
        "陕西有色金属控股集团有限责任公司",
        "https://www.yousergroup.com/SubModule/List.aspx?ClassId=46&channel_id=2",
    ),
    "省国资委": ("陕西省国资委", "https://sxgz.shaanxi.gov.cn/sy/gzyw/"),
    "市国资委": ("西安市国资委", "https://gzw.xa.gov.cn/xwzx/gzdt/1.html"),
}
LOCAL = re.compile("陕西|西安|咸阳|宝鸡|渭南|汉中|铜川|商洛|榆林|安康|杨凌|延安|西咸")
DATE = re.compile(r"20\d\d[-./年]\d{1,2}[-./月]\d{1,2}日?")


def eid(name):
    return "o" + digest(name)


def parse_day(s):
    match = DATE.search(s or "")
    if not match:
        return ""
    bits = [int(v) for v in re.findall(r"\d+", match.group())]
    try:
        return datetime(*bits).date().isoformat()
    except ValueError:
        return ""


def release(org, date, title, kind, source, url, **extra):
    check(START <= date <= TODAY and title and url.startswith("https://"), "日期或来源待核")
    return dict(
        id="r" + digest(org, url, date),
        org=org,
        date=date,
        kind=kind,
        title=title,
        source=source,
        links=[[url, title]],
        **extra,
    )


def ipo_new(exchange):
    rows = []
    if exchange == "上交所":
        data = get_json(
            "https://query.sse.com.cn/statusAction.do",
            params={
                "isPagination": "true",
                "sqlId": "SH_XM_LB",
                "stockAuditNum": "",
                "issuerName": "",
                "province": "陕西",
                "stockAuditStatus": "",
                "stockType": "",
                "auditType": "",
                "startDate": "",
                "endDate": "",
                "issueMarketType": "1,2",
                "bizType": "1",
                "order": "updateDate|desc",
                "pageHelp.pageSize": "100",
                "pageHelp.pageNo": "1",
            },
        )
        check(len(data["result"]) == int(data["pageHelp"]["total"]) > 0, "上交所分页不完整")
        for r in data["result"]:
            name = re.split(r"首次公开发行", r["stockAuditName"])[0]
            date = datetime.strptime(r["updateDate"][:8], "%Y%m%d").date().isoformat()
            link = SSE
            info = "审核项目更新"
            if date < START:
                continue
            check(r.get("uniformCode", "").startswith("9161") or LOCAL.search(name), "上交所属地待确认")
            if r["stockAuditNum"] == "2135" and date == "2026-12-02" and r.get("currStatus") == 2:
                link = "https://static.sse.com.cn/stock/disclosure/announcement/c/202612/002135_20261202_OQV1.pdf"
                info = "科创板项目已问询，更新招股说明书"
            rows.append((name, date, link, info))
    else:
        data = get_json(
            "https://www.szse.cn/api/ras/projectrends/query",
            params={
                "location": "陕西",
                "bizType": "1",
                "pageSize": 100,
                "pageIndex": 0,
                "orderBy": "updtdt|desc",
            },
        )
        check(len(data["data"]) == int(data["totalSize"]) > 0, "深交所分页不完整")
        for r in data["data"]:
            check(r.get("regloc") == "陕西", "注册地与查询不符")
            rows.append(
                (
                    r["cmpnm"],
                    r["updtdt"][:10],
                    SZSE + "detail/index.html?id=" + str(r["prjid"]),
                    r["prjst"],
                )
            )
    events = []
    others = {}
    for name, date, link, stage in rows:
        if not START <= date <= TODAY:
            continue
        key = eid(name)
        others[key] = dict(name=name, kind="ipo", scope="交易所项目", src=link)
        events.append(
            release(
                key,
                date,
                exchange + " IPO · " + stage,
                "IPO进展",
                exchange,
                link,
                level="公示字段",
                dateType="更新日",
            )
        )
    return (
        events,
        others,
        f"按陕西注册地对照 {len(rows)} 个项目，仅收录 2026 年起的更新。每个项目取该次查询的最新状态。",
    )


def cases():
    out = {}
    count = 0
    for n in range(15):
        idx = soup(grab(AMR + ("index_" + str(n) + ".html" if n else "")))
        matches = idx.select("li.list-item a[href]")
        check(matches, "经营者集中目录为空")
        dates = []
        for row in matches:
            t = row.select_one(".text")
            date = parse_day(row.get_text())
            check(t and date, "公示标题或时间待核")
            dates.append(date)
            if not START <= date <= TODAY:
                continue
            count += 1
            title = clean(t.get_text())
            if not LOCAL.search(title):
                continue
            url = urljoin(AMR, row["href"])
            check(url.startswith(AMR), "公示链接不在原栏目")
            out[url] = release(
                "amr",
                date,
                title,
                "经营者集中",
                "陕西省市场监管局",
                url,
                level="官方目录",
                body="进入经营者集中简易案件公示。公示本身不能证明交易已获批准或完成交割。",
            )
        if min(dates) < START:
            break
    else:
        raise ValueError("简易案件分页未抵达年初")
    return (
        list(out.values()),
        {},
        f"回溯 2026 年以来 {n + 1} 页，共检查 {count} 条简易案件公示。仅取标题明确含陕西地名的项目，审批结果另查。",
    )


def state_rows(name, url, idx):
    if name in ("长安汇通", "陕投集团", "陕财投", "西安工投") and urlsplit(url).path != "/":
        for title, stamp, href in state_news.dated_links(name, url, idx):
            yield title, parse_day(stamp), href
        return
    if name == "陕汽集团":
        for tag in idx.select('a[href^="/news/news-detail-"]'):
            d, t = tag.select_one(".time"), tag.select_one(".t")
            if d and t:
                yield clean(t.get_text()), parse_day(d.get_text()), urljoin(url, tag["href"])
        return
    if name == "陕旅集团":
        for tag in idx.select('a[href*="/xwzx/"]'):
            day = tag.select_one("h1")
            parts = tag.select("div p")
            if not day or len(parts) < 2:
                continue
            month = parts[0].get_text(strip=True).strip("[]")
            date = parse_day(month + "-" + day.get_text(strip=True).strip("[]"))
            title = clean(parts[1].get_text())
            href = urljoin(url, tag["href"])
            if date and title and href.startswith("https://www.sxtourgroup.com/xwzx/"):
                yield title, date, href
        return
    if name == "西安财金":
        for tag in idx.select("#newbox1 [onclick]"):
            text = tag["onclick"]
            if not text.startswith("details({"):
                continue
            r = json.loads(text[8:].rstrip(");"))
            yield (
                r["title"],
                parse_day(r["happendTime"]),
                urljoin(url, "/detail?" + urlencode({"postId": r["id"], "menuId": r["menuId"]})),
            )
        return
    if name == "陕煤集团":
        for tag in idx.select('.xinwen-list2 li a[href*="/Article/"]'):
            href = urljoin(url, tag["href"])
            if urlsplit(href).netloc == urlsplit(url).netloc and href.startswith("https://"):
                yield clean(tag.get_text()), parse_day(tag.parent.get_text()), href
        return
    for a in idx.select("a[href]"):
        href = urljoin(url, a["href"])
        if (
            urlsplit(href).hostname != urlsplit(url).hostname
            or not href.startswith("https://")
            or href.split("#")[0] == url
        ):
            continue
        t = clean(a.get("title") or (a.select_one("h3,h2,h4") or a).get_text(" ", strip=True)).replace(
            "\u200b", ""
        )
        t = DATE.sub("", t).strip(" |·-")
        if not 9 <= len(t) <= 104:
            continue
        date = parse_day(a.get_text())
        if not date:
            for p in [a.parent, a.find_parent("li"), a.parent.parent]:
                if not p:
                    continue
                s = clean(p.get_text())
                if len(s) < 330 and len(set(DATE.findall(s))) == 1:
                    date = parse_day(s)
                    break
        if date:
            yield t, date, href


def single_index(name, url):
    if name == "陕汽集团":
        index = soup(
            grab(
                urljoin(url, "/ext/ajax_news.jsp"),
                data={"flag": "news_center1", "catId": "100452"},
                tries=1,
            )
        )
    else:
        index = soup(grab(url, tries=1, timeout=(6, 12)))
    rows = {u: (title, d) for title, d, u in state_rows(name, url, index) if d}
    check(rows, "未识别带日期和链接的栏目")
    return rows


def state_kind(title):
    """Match a specific transaction or milestone. A product launch is not an IPO."""
    if re.search("中标|招标|采购公告|采购意向|采购计划|选聘公告|候选人公示|比选公告|资格预审|遴选公告|询比公告", title):
        return "金融招采" if mandates.service(title) else None
    if re.search(
        "获奖|榜单|荣获|入编|先进|获评|典型案例|培训|宣传|动员|聚焦|表彰|年鉴|学习|党课|讲座|调研|评审公示|招聘|警示|出版发行"
        "|基金中心|纪律|成果展|解读|师带徒|师徒|赞助企业|投资管理工作|专题会|被投企业动态",
        title,
    ):
        return None
    for kind, pattern in (
        ("持股变动", "增持|减持"),
        ("资产交易", "股权转让|收购|并购|资产重组|重组上市|资产转让|资产盘活|破产重整"),
        ("债务融资", "科创债|中期票据|可转债|短期融资券|发债|发行.{0,22}债"),
        (
            "企业融资",
            "增资|完成.{0,16}融资|转股|首发上市|首发过会|公开发行|上市聆讯|敲钟上市|港交所.{0,9}上市|挂牌上市"
            "|股权投资协议|REITs|资产证券化|基金.{0,8}(?:设立|成立|签约|备案|落地|增资)",
        ),
        ("融资路演", "债.{0,6}路演|融资路演"),
        ("合作签约", "签署|签约|签订|达成战略合作|战略合作协议"),
        (
            "项目进展",
            "正式开工|正式投产|项目投运|项目.{0,10}(?:开工|并网|投产)|储能电站并网",
        ),
    ):
        if re.search(pattern, title, re.I):
            return kind
    return None


def state(name, url, *, checked=None):
    if name in state_news.PAGES:
        rows, pages = state_news.archive(name, url, state_rows, checked=checked)
        intro = f"核对 {len(state_news.PAGES[name])} 栏、{pages} 页，共 {len(rows)} 条可定位日期的原文"
    else:
        rows = single_index(name, url)
        intro = f"当期栏目 {len(rows)} 条可识别日期的链接"
    items = []
    for href, (title, d) in rows.items():
        if not START <= d <= TODAY:
            continue
        kind = state_kind(title)
        if not kind:
            continue
        if name == "陕旅集团" and title.endswith(("...", "…")):
            article = soup(grab(href))
            full = clean(article.title.get_text()) if article.title else ""
            if not full.startswith(title.rstrip(".…")):
                continue
            title = re.sub(r"\s*-\s*陕旅集团$", "", full)
            kind = state_kind(title)
            if not kind:
                continue
        subject = NEWS[name][0]
        items.append(release(eid(subject), d, title, kind, name, href, level="官方目录", dateType="发布日"))
    return items, {}, intro + "。仅取资本运作、签约及重点项目标题。"


def tender():
    records = {}
    for keyword in ("承销", "融资顾问", "资产证券化", "上市辅导"):
        payload = dict(
            esdsid="1",
            token="",
            pn=0,
            rn=50,
            sdt="",
            edt="",
            wd=keyword,
            inc_wd="",
            exc_wd="",
            fields="title",
            cnum="001",
            sort='{"webdate":"0"}',
            ssort="title",
            cl=5000,
            cutIngore="title;linkurl",
            terminal="",
            condition=[],
            time=[],
            highlights="title",
            statistics=None,
            unionCondition=None,
            accuracy="",
            noParticiple="1",
            searchRange=[],
            isBusiness="1",
        )
        j = get_json(
            RES + "inteligentsearch_new/rest/esinteligentsearch/getFullTextDataNew",
            json=payload,
            tries=1,
        )
        hits = j["result"]["records"]
        check(isinstance(hits, list), "未返回采购结果")
        for x in hits:
            t = clean(x["title"])
            d = parse_day(x["webdate"])
            url = urljoin(RES, x["linkurl"])
            if not (START <= d <= TODAY and mandates.service(t) and url.startswith(RES)):
                continue
            records[url] = release(
                "tender", d, t, "金融招采", "陕西公共资源交易平台", url, level="官方目录"
            )
    return list(records.values()), {}, "按承销、融资顾问、资产证券化、上市辅导各取最新 50 条。"


def initial_orgs():
    orgs = {}
    for n, area, link in SEEDS["state"]:
        orgs[eid(n)] = dict(name=n, kind="state", scope=area, asof="2026-07-28", src=link)
    for alias, (n, u) in NEWS.items():
        orgs.setdefault(
            eid(n),
            dict(name=n, kind="state" if "国资委" not in n else "source", scope="公开平台", src=u),
        )
        orgs[eid(n)]["alias"] = alias
        if alias == "西安财金":
            orgs[eid(n)].update(
                name="西安财金投资集团有限公司",
                alias="西安财金 · 原西安财金投资管理有限公司",
                asof="2026-10-30",
                src="https://www.xfimc.com/",
            )
        if orgs[eid(n)].get("src", "").startswith("http://"):
            orgs[eid(n)]["src"] = u
    for name in SEEDS["ipo"]["names"]:
        orgs[eid(name)] = dict(
            name=name,
            kind="ipo",
            scope="2026 年后备 A 档",
            asof=SEEDS["ipo"]["date"],
            src=SEEDS["ipo"]["url"],
        )
    for k, n, u in [
        ("amr", "陕西省市场监管局", AMR),
        ("xfin", "西财金服", FIN),
        ("tender", "金融招采", procurement.SOURCE),
        ("rights", "陕西国有产权", procurement.SOURCE),
    ]:
        orgs[k] = dict(name=n, kind="source", src=u, scope="公开目录")
    orgs["casstar"] = dict(kind="source", name="中科创星", scope="陕西关联创投品牌", src=investments.STARS)
    return orgs


def public_sections():
    tasks = [
        ("上交所 · IPO", SSE, lambda: ipo_new("上交所")),
        ("深交所 · IPO", SZSE, lambda: ipo_new("深交所")),
        ("陕西省市场监管局", AMR, cases),
        ("西财金服", FIN, financing),
        ("陕西公共资源交易平台", RES, tender),
        ("全国交易平台 · 陕西", procurement.SOURCE, procurement.national),
        (issuer_bids.SOURCE, issuer_bids.INDEX, issuer_bids.transport),
        (issuer_bids.AGENCY, bidsources.PORTAL + "16.html", bidsources.agency),
        (bidsources.SHAAN, bidsources.PUBLIC_PAGE, bidsources.plans),
        (maturities.CLEARING, maturities.SHC, maturities.collect_clearing),
        (maturities.EXCHANGE, maturities.SSE + "cb/", maturities.collect_exchange),
        (underwriting.SOURCE, underwriting.INDEX, underwriting.collect),
        ("法院公示 · 陕西投资人招募", dockets.INDEX, dockets.collect),
        ("陕西证监局 · 机构监管", oversight.INDEX, oversight.collect),
        (listing_flow.SOURCE, listing_flow.PUBLIC, listing_flow.collect),
        (capital.CAPITAL, capital.PROJECTS, capital.projects),
        (capital.GROUP, capital.ARCHIVE + "gongzuodongtai", capital.group),
        (members.CHANNEL, members.INDEX, members.collect),
        (members.MANAGER, members.AMC, members.manager_news),
        ("中科创星 · 机构资讯", investments.STARS, investments.stars),
        ("省政府投资引导基金", investments.GUIDE, investments.guide),
        ("陕西科控 · 投资动态", investments.KE, investments.tech),
        ("西安经开金信 · 经发资产", portfolio.JK, portfolio.jingkai),
        ("西工大 · 成果转化企业", university.SOURCE, university.collect),
        (associated.TOPIC, CNINFO, associated.scan),
        ("中基协 · 券商私募子公司", local_funds.SUB + "index.html", local_funds.brokers),
        ("中基协 · 陕西关联备案", FUND + "index.html", local_funds.regional),
    ]
    for k, (name, u) in NEWS.items():
        # A job and its one retry share only parsed, validated directory entries.
        tasks.append((k, u, partial(state, k, u, checked={})))
    return tasks


def run():
    orgs = initial_orgs()
    tasks = public_sections()
    reports = []
    events = []
    with ThreadPoolExecutor(5) as pool:
        rechecks = {k: {} for k, _, _ in tasks}
        jobs = [pool.submit(retry, f, record=rechecks[k], delay=9) for k, u, f in tasks]
        for job, (k, u, fn) in zip(jobs, tasks):
            try:
                items, other, note, *extra = job.result()
                detail = extra[0] if extra else {}
                for x, m in other.items():
                    orgs.setdefault(x, m)
                for e in items:
                    if e["org"] == "amr":
                        e["tags"] = ["deal"]
                    if e["kind"] == "企业融资":
                        e["tags"] = ["ipo"]
                    if e["kind"] == "金融招采":
                        e["tags"] = ["tender"]
                    if e["kind"] == "资产交易":
                        e["tags"] = ["deal"]
                    if k in NEWS:
                        e.setdefault("tags", []).append("state")
                events += items
                for key in ("retried", "recovered"):
                    if detail.get(key):
                        rechecks[k][key] = rechecks[k].get(key, 0) + detail[key]
                reports.append(
                    status(k, u, detail.get("done", 1), detail.get("total", 1), note, count=len(items))
                )
            except BUGS:
                raise
            except Exception as e:
                reports.append(status(k, u, 0, 1, "未取得有效结果，沿用已有记录。" + brief(e)))
            reports[-1].update(rechecks[k])
            print(k, reports[-1]["done"], reports[-1].get("count"), reports[-1]["note"][:45], flush=True)
    write(WORK / "regional.json", dict(at=now(), orgs=orgs, events=events, reports=reports))


if __name__ == "__main__":
    run()
