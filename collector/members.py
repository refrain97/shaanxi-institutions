"""Reconcile the Shaanxi association register and dated manager news with project evidence."""

import re
from datetime import date
from urllib.parse import urljoin

from .base import START, TODAY, check, clean, get_json, grab, shift, soup
from .investments import investment_role
from .portfolio import EXTENSIONS, FOLLOWUPS
from .recovery import retry

ROOT = "https://sxvca.org.cn"
INDEX = ROOT + "/NewsInfoCategory?categoryId=333727%2C333727"
CHANNEL = "陕西省创投协会 · 会员资讯"
PAGE_SIZE = 50
AMC = "https://www.snfamc.com/subordinates/sxjzjjgl/2"
MANAGER = "陕西金资 · 金资基金"
ARCHIVE = {**EXTENSIONS["members"], **FOLLOWUPS["members"]}
FUND_NEWS = {
    "2548": ("2026-04-17", "大普微"),
    "2586": ("2026-06-25", "麦科奥特"),
    "2581": ("2026-07-20", "收益挂钩"),
    "2591": ("2026-08-13", "隆基绿能"),
    "2614": ("2026-09-30", "本末科技"),
}
OWNERS = {
    "中科创星": "casstar",
    "敦成投资": "P1062479",
    "陕文投资本": "P1060158",
    "榆煤基金": "P1069317",
    "西高投": "P1002877",
    "科控投资": "P1072706",
    "龙鼎投资": "P1060453",
    "西部优势资本": "member1710161812104368",
    "西交一八九六": "P1065724",
    "陕西金资基金": "P1061551",
}
NEGATIVE = re.compile(
    "拟|签约|计划|预计|尚未|未能|将于|有望|意向|拟议|待定|获奖|入选|榜单|路演|论坛|赋能|走访|调研|回顾|征集|赛事"
)
ROUND = r"(?:种子轮|天使轮|战略|联合|独家|追加|再次|连续|[Pp]re-[AB][+]?轮|[ABCD][+]?轮)"


def stamp(value):
    check(
        isinstance(value, str) and re.fullmatch(r"20\d\d-\d\d-\d\d", value) and value <= TODAY,
        "资讯日期不完整",
    )
    return date.fromisoformat(value).isoformat()


def page(number):
    return get_json(
        ROOT + "/Designer/Common/GetData",
        data=dict(
            dataType="news",
            key="",
            pageIndex=number,
            pageSize=PAGE_SIZE,
            selectCategory="333727,333727",
            selectId="",
            dateFormater="yyyy-MM-dd",
            orderByField="createtime",
            orderByType="desc",
            templateId="0",
            postData="",
            es="false",
            setTop="true",
        ),
        headers={"Referer": INDEX, "X-Requested-With": "XMLHttpRequest"},
        timeout=(12, 25),
        tries=1,
    )


def index_rows(fetch):
    out = {}
    total = limit = None
    for n in range(100):
        rec = fetch(n)
        check(isinstance(rec, dict) and rec.get("IsSuccess") is True, "创投协会目录响应无效")
        size = rec.get("TotalCount")
        if total is None:
            total = size
            # The standard public list uses 8. Accept it if the site caps the
            # requested batch, but never mix page lengths within one crawl.
            limit = rec.get("PageSize")
            check(type(limit) is int and limit in (8, PAGE_SIZE), "创投协会分页大小变化")
        check(
            type(size) is int
            and size > 0
            and size == total
            and n == rec.get("PageIndex")
            and rec.get("PageSize") == limit
            and rec.get("TotalPages") == (size + limit - 1) // limit,
            "创投协会分页变化",
        )
        group = rec.get("Data")
        check(
            isinstance(group, list) and len(group) == min(limit, size - limit * n) and group,
            "创投协会分页不全",
        )
        dates = []
        for entry in group:
            check(isinstance(entry, dict) and entry.get("CategoryName") == "会员资讯", "创投协会栏目变化")
            key = str(entry.get("Id", ""))
            link = entry.get("LinkUrl")
            check(re.fullmatch(r"\d{5,12}", key) and link == f"/newsinfo/{key}.html", "协会来源编号异常")
            d = stamp(entry.get("QTime"))
            dates.append(d)
            if d < START:
                continue
            title = clean(entry.get("Name")).removeprefix("【会员资讯】").strip()
            check(title and len(title) <= 240 and key not in out, "创投协会目录缺项或重复")
            out[key] = (d, title, clean(entry.get("Short")).replace(r"\x26quot;", '"'))
        # Only stop on a complete older page, since a pinned post may have an earlier date.
        if max(dates) < START or (n + 1) * limit >= size:
            return out, n + 1
    raise ValueError("会员资讯未抵达年初")


def match(key, day, title, short):
    """A named issuer or portfolio company alone cannot establish a new investment."""
    if (
        not short
        or NEGATIVE.search(title + short)
        or not re.search(r"完成.{0,26}融资|完成对.{2,55}投资", short)
    ):
        return
    compact = re.sub(r"[\s｜|]", "", title)
    owners = [(name, code) for name, code in OWNERS.items() if compact.startswith(name)]
    if len(owners) != 1:
        return
    owner, org = owners[0]
    project = re.search(r"[「“]([^」”]{2,32})[」”]", title)
    if not project:
        return
    marker = project[1].strip()
    if marker not in short:
        return
    role = investment_role(compact) if owner == "中科创星" else ""
    if not role and re.match(
        re.escape(owner) + ROUND + r"{0,2}(?:投资|完成对|领投|跟投|参投)[「“]", compact
    ):
        role = "基金下投"
    if re.search("已投企业|被投企业|投资企业|轮项目|孵化项目", compact):
        role = "被投企业融资"
    if role not in ("基金下投", "被投企业融资"):
        return
    if role == "基金下投" and re.search(r"拟|拟于|已投|投资企业|被投|此前|原投资方", title):
        return
    text = (
        "会员资讯明确列明投资行为，仅记录机构层面披露。"
        if role == "基金下投"
        else "仅确认被投企业融资，本轮是否继续出资待核。"
    )
    return dict(
        id="av" + key,
        org=org,
        date=day,
        dateType="发布日",
        target=marker,
        title=title,
        kind=role,
        level="公开报道",
        body=text,
        source="陕西省创业投资协会",
        tags=["pe"],
        story=owner + " · " + marker,
        links=[[ROOT + "/newsinfo/" + key + ".html", title], [INDEX, "协会会员资讯", day]],
    )


def collect():
    recovery = {}

    def fetch(n):
        record = {}
        result = retry(page, n, delay=3, record=record)
        for k, v in record.items():
            recovery[k] = recovery.get(k, 0) + v
        return result

    listing, n = index_rows(fetch)
    check(
        all(k in listing and list(listing[k][:2]) == v for k, v in ARCHIVE.items()),
        "协会历史条目或日期有变化，需复核",
    )
    items = []
    for key, (d, title, short) in listing.items():
        if key not in ARCHIVE and (r := match(key, d, title, short)):
            items.append(r)
    return (
        items,
        {},
        f"核对 {n} 页、{len(listing)} 条 2026 年以来的会员资讯。其中 {len(ARCHIVE)} 个标题与日期已逐条对应到项目或补充出处。未列明投资方的融资不计入下投。",
        recovery,
    )


def manager_news():
    archive = {}
    items = []
    for li in soup(grab(AMC)).select("ul.list-unstyled li"):
        link = li.select_one('a[href*="sxjzjjgl/2?id="]')
        if not link:
            continue
        url = urljoin(AMC, link["href"])
        check(re.fullmatch(re.escape(AMC) + r"\?id=[0-9]+", url), "陕西金资目录链接异常")
        sid = url.split("=")[-1]
        field = li.select_one("span")
        check(field and sid not in archive, "陕西金资目录字段变化")
        d = stamp(clean(field.get_text()))
        if d < START:
            continue
        title = clean(link.get_text())
        check(title and len(title) < 220, "陕西金资目录标题无效")
        archive[sid] = (d, title)
        if sid in FUND_NEWS or NEGATIVE.search(title):
            continue
        if re.search("已投企业|投资企业|IPO项目", title) and re.search("上市|登陆|挂牌", title):
            kind = "投后动态"
        elif re.search("完成投资|完成对.+投资|领投|跟投|债转股|完成增资", title):
            kind = "融资线索"
        else:
            continue
        items.append(
            dict(
                id="amc" + sid,
                org="P1061551",
                date=d,
                dateType="发布日",
                kind=kind,
                title=title,
                level="官方目录",
                source="陕西金资",
                tags=["pe", "state"],
                links=[[url, title]],
                body="按金资基金栏目收录，待核实具体产品和参与方式。未计作新增下投。",
            )
        )
    check(archive, "陕西金资未识别有效条目")
    for key, (d, title) in FUND_NEWS.items():
        if key in archive:
            check(archive[key][0] == d and title in archive[key][1], "金资历史出处变化")
    return (
        items,
        {},
        f"金资基金官网当前栏目可见 {len(archive)} 条 2026 年以来动态。与既有项目对应 {len(archive.keys() & FUND_NEWS.keys())} 条。仅列在栏目中的新增资讯暂按线索或投后动态收录。",
    )


def reconcile(events):
    """Merge exact reprints, keeping the manager's link even if the member page was seen first."""
    core = {}
    for e in events:
        if e["org"] != "casstar" or e["source"] not in {"中科创星", "陕西省创业投资协会"}:
            continue
        if e["kind"] not in {"基金下投", "被投企业融资"}:
            continue
        key = (e["kind"], re.sub(r"[\s|｜]", "", e["title"]))
        core.setdefault(key, {}).setdefault(e["source"], []).append(e)
    drop = set()
    for group in core.values():
        primary = group.get("中科创星", [])
        member = group.get("陕西省创业投资协会", [])
        for item in member:
            matches = {
                r["id"] for r in primary if shift(item["date"], -60) <= r["date"] <= shift(item["date"], 60)
            }
            if len(matches) != 1 or item["id"][2:] in ARCHIVE:
                continue
            drop.add(item["id"])
            for r in primary:
                if r["id"] in matches and item["links"][0][0] not in {url[0] for url in r["links"]}:
                    r["links"].append(item["links"][0])
    return [e for e in events if e["id"] not in drop]
