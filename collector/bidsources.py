"""Read dated notices and procurement plans on the actual purchasers' and agents' sites."""

import re
from datetime import date
from urllib.parse import urljoin

from . import mandates
from .base import START, TODAY, check, clean, digest, grab, previous, shift, soup
from .issuer_bids import AGENCY, PUBLIC
from .recovery import BUGS, retry

PORTAL = "https://www.sxcgzb.com/portal/notice/index/id/"
SHAAN = "陕投电子招标平台"
ORIGIN = "https://stbid.stdzzb.com"
PLAN = ORIGIN + "/exp/sigc/bidPlanPage.do"
BID = ORIGIN + "/exp/sigc/zbysggPage.do"
OFFER = ORIGIN + "/exp/bidding/sell/signup/toZbggInfo.do?probid="
PUBLIC_PAGE = "https://www.stdzzb.com/index.htm"

# Two official publications identify the same round. Keep the original event IDs and links.
RELATED = {
    "g0061e9c9925719c3424a80aebb22ef527239": ("2026-09-01", "6780", "原招标公告 · 资格和文件获取"),
    "g006101b9b91e9046478fb0f9ce227e9a968c": ("2026-10-12", "6945", "中标承销商及费率表"),
}
WEST = "沣西发展 · 2026 年海外债承销（SHZB2025046）"
# This notice predates the archive. It supplies context, not a 2026 publication.
WEST_FIRST = "https://ggzyjy.xixianxinqu.gov.cn/jydt/001001/001001017/001001017001/20251231/7bd7de4d-3f75-4eba-8840-8bcb75aed6e2.html"


def enrich(events):
    for r in events:
        if r["id"] in RELATED:
            day, code, what = RELATED[r["id"]]
            check(r["date"] == day and "榆林能源集团" in r["title"], "榆林能源项目待核")
            url = PUBLIC[AGENCY] + code + ".html"
            if not any(link[0] == url for link in r["links"]):
                r["links"].append([url, what, "采购代理机构"])
            if code == "6780":
                r["dates"] = [
                    ["2026-09-08", "原公告获取文件截止 17:00"],
                    ["2026-09-23", "原公告投标截止 09:30"],
                ]
        if r["id"] == "g00615daee154df314bf0b7ddfe7b1b05d479":
            check(r["date"] == "2026-01-27" and "沣西发展集团" in r["title"], "沣西项目身份变化")
            r["story"] = WEST


def draft(title, day, source, url, stage):
    check(date.fromisoformat(day).isoformat() == day and START <= day <= TODAY, "公告日期无效")
    return dict(
        id="public" + digest(url),
        date=day,
        org="tender",
        source=source,
        title=title,
        kind="金融招采",
        dateType="平台发布日期",
        stage=stage,
        level="官方目录",
        links=[[url, title, "采购平台"]],
    )


def full_text(e, data):
    """Never substitute the date of opening for a submission deadline."""
    text = mandates.normalized_time(" ".join(soup(data).stripped_strings))
    if mandates.bank_only(text):
        return None
    if e["stage"] in {"招标公告", "资格预审", "更正"}:
        note = mandates.terms(e, text)
        if note:
            e.update(body=note, level="公示字段")
    return e


def agency_list(data):
    tree = soup(data)
    check(tree.title and "陕西省采购招标有限责任公司" in tree.title.get_text(), "代理机构目录缺失")
    records = []
    for a in tree.select('li > a[href*="/portal/notice/detail/"]'):
        title = clean(a.get("title") or a.get_text(strip=True))
        d = a.parent.find("span")
        check(
            d and title and re.fullmatch(r"/portal/notice/detail/id/\d+\.html", a["href"]),
            "代理机构链接变化",
        )
        day = d.get_text(strip=True)
        check(date.fromisoformat(day).isoformat() == day, "代理机构日期变化")
        records.append((day, title, urljoin(PORTAL, a["href"])))
    check(records and len(set(r[2] for r in records)) == len(records), "代理机构目录不完整")
    return records


def agency(fetch=grab):
    prior = next((r for r in previous().get("reports", []) if r["name"] == AGENCY), {})
    mark = prior.get("lastSuccess", prior.get("time", ""))[:10] or TODAY
    since = max(START, min(shift(TODAY, -15), shift(mark, -3)))
    out = []
    failures = 0
    for kind in (16, 17, 18):
        seen = set()
        for number in range(1, 8):
            link = PORTAL + str(kind) + ".html" + (f"?page={number}" if number > 1 else "")
            hits = agency_list(fetch(link, tries=1, timeout=(5, 10)))
            check(not seen.intersection(r[2] for r in hits), "采购招标公告翻页重复")
            for day, title, url in hits:
                seen.add(url)
                if day < since or day > TODAY or not mandates.service(title):
                    continue
                if url in {PUBLIC[AGENCY] + i + ".html" for i in ("6780", "6901", "6945")}:
                    continue
                row = draft(
                    title, day, AGENCY, url, mandates.stage(title, "结果待核" if kind == 17 else "选聘信息")
                )
                try:
                    data = retry(fetch, url, tries=1, timeout=(5, 9), delay=1)
                    text = clean(" ".join(soup(data).stripped_strings))
                    check(title[:10] in text and day in text, "采购标题、日期与详情不一致")
                    row = full_text(row, data)
                except BUGS:
                    raise
                except Exception:
                    failures += 1
                if row:
                    out.append(row)
            if min(r[0] for r in hits) < since or len(hits) < 15:
                break
        else:
            failures += 1
    return (
        out,
        {},
        f"逐页核对招标、中标及其他公告，回查至 {since}，每栏至多七页。新项目另核领标和递交日期。",
        dict(done=3, total=3 + failures),
    )


def plan_list(raw, kind, number=1):
    tree = soup(raw)
    form = tree.select_one("form#gform")
    check(
        form
        and form.get("action") == ("/exp/sigc/bidPlanPage.do" if kind == 0 else "/exp/sigc/zbysggPage.do"),
        "陕投栏目错位",
    )
    items = form.select("ul.stzb_notlist li")
    text = raw.decode("utf-8", "replace")
    total = re.search(r"var totalCount\s*=\s*'(\d+)'", text)
    current = tree.select_one("#pageno")
    check(total and (not current or current.get("value") == str(number)), "陕投未给出当前页")
    expected = int(total[1])
    check(len(items) == min(20, expected - (number - 1) * 20), "陕投公告缺页")
    results = []
    for item in items:
        a = item.select_one("dt a[href]")
        check(a, "陕投无项目入口")
        m = re.fullmatch(r"javascript:toView\('([A-Za-z0-9]{4,42})'\);?", a["href"])
        check(m, "陕投公告路径变化")
        title = clean(a.get_text(strip=True))
        if not mandates.service(title):
            continue
        if not kind:
            url = ORIGIN + "/ggInfo.do?typ=5&pkid=" + m[1]
            d = re.search(r"发布日期[：:]\s*(20\d\d-\d\d-\d\d)", item.get_text())
            check(d, "计划缺少发布日期")
            results.append((title, url, d[1]))
        else:
            results.append((title, OFFER + m[1], ""))
    return results, expected


def plans(fetch=grab):
    out = {}
    failures = 0
    for kind in (0, 1, 2):
        for number in range(1, 4):
            link = (BID + f"?typ={kind}" if number == 1 else BID) if kind else PLAN
            extra = (
                {"data": {"pageNumber": number, "pageSize": 20, **({"typ": kind} if kind else {})}}
                if number > 1
                else {}
            )
            data = fetch(link, tries=1, timeout=(5, 10), **extra)
            hits, count = plan_list(data, kind, number)
            for title, url, day in hits:
                if not kind:
                    if START <= day <= TODAY and day >= shift(TODAY, -180):
                        out[url] = draft(title, day, SHAAN, url, "采购意向")
                    continue
                try:
                    detail = retry(fetch, url, tries=1, timeout=(5, 9), delay=1)
                    text = "".join(soup(detail).stripped_strings)
                    d = re.search(r"发布时间[：:]\s*(20\d\d-\d\d-\d\d)", text)
                    check(d and title[:10] in text, "陕投详情日期或标题待核")
                    if START <= d[1] <= TODAY:
                        entry = full_text(
                            draft(
                                title,
                                d[1],
                                SHAAN,
                                url,
                                mandates.stage(title, "资格预审" if kind == 2 else "招标公告"),
                            ),
                            detail,
                        )
                        if entry:
                            out[url] = entry
                except BUGS:
                    raise
                except Exception:
                    failures += 1
            if number * 20 >= count:
                break
    return (
        list(out.values()),
        {},
        "分别查招标计划、正式公告、资格预审，按发布时间归档，每栏最多六十条。采购计划不表示可以报名。",
        dict(done=3, total=3 + failures),
    )
