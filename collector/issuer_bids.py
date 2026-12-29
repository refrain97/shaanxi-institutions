"""Securities notices from issuers. Keep the issuer's record separate from a public reprint."""

import re
from datetime import date, datetime
from urllib.parse import urljoin

from . import mandates
from .base import ROOT, START, TODAY, check, clean, digest, grab, read, soup

SOURCE = "陕西交控e采"
ORIGIN = "https://www.sxjkjcpt.com"
INDEX = ORIGIN + "/portal/list?chnlcode=tender"
AGENCY = "陕西省采购招标公司"
AREA = "西咸新区公共资源交易平台"
PUBLIC = {
    SOURCE: ORIGIN + "/portal/detail?",
    AGENCY: "https://www.sxcgzb.com/portal/notice/detail/id/",
    AREA: "https://ggzyjy.xixianxinqu.gov.cn/jydt/001001/001001017/",
}
REPORTS = read(ROOT / "collector/tender_reports.json")


def reviewed(items=None):
    """One row per dated disclosure. Keep submission and file collection distinct."""
    result = []
    unique = set()
    for entry in REPORTS if items is None else items:
        key, day, title, url = (entry[k] for k in ("id", "date", "title", "url"))
        check(key.startswith("bid-") and key not in unique and url not in unique, "招标记录重复")
        unique.update((key, url))
        host = next((k for k, prefix in PUBLIC.items() if url.startswith(prefix)), None)
        official = entry["source"] in PUBLIC
        check((not official and not host) or host == entry["source"], "招标出处不匹配")
        check(date.fromisoformat(day) and START <= day <= TODAY, "公告日期不符")
        service, stage = mandates.service(title), mandates.stage(title)
        check(service and stage and " · " in entry["story"], "证券服务类别、阶段或项目未核实")
        body = entry["body"]
        if entry.get("detail"):
            body += "\n" + entry["detail"]
        row = dict(
            id=key,
            date=day,
            dateType="平台发布日期" if official else "转载日",
            org="tender",
            tags=["tender"],
            kind="金融招采",
            source=entry["source"],
            level="原文核读" if official else "公开报道",
            title=title,
            service=service,
            stage=stage,
            story=entry["story"],
            body=body,
            links=[
                [url, entry.get("primary", title), "采购平台公示" if official else "公开转载"],
                *entry.get("references", []),
            ],
        )
        dates = []
        previous = day
        for field, label in (("obtain", "原公告获取文件截止"), ("submit", "原公告投标截止")):
            if field not in entry:
                continue
            when = entry[field]
            parsed = datetime.strptime(when, "%Y-%m-%d %H:%M")
            check(
                stage == "招标公告" and parsed.strftime("%Y-%m-%d %H:%M") == when >= previous,
                "招标日期错误",
            )
            dates.append([when[:10], label + " " + when[11:]])
            previous = when
        if entry.get("later"):
            later, label = entry["later"]
            check(day < later <= TODAY and entry.get("references"), "后续披露未核实")
            dates.append([later, label])
        if dates:
            row["dates"] = dates
        result.append(row)
    return result


def merge(events):
    reports = reviewed()
    known = {row["links"][0][0] for row in reports}
    return reports + [
        row
        for row in events
        if not row["id"].startswith("bid-")
        and (row["kind"] != "金融招采" or row["links"][0][0] not in known)
    ]


def offers(page, section, offset=0):
    """Validate each public page. Some results ignore the form's keyword."""
    tree = soup(page)
    entries = tree.select("li[data-href]")
    total = tree.select_one(".page_hint_ptotal")
    size = tree.select_one(".page_hint_psize")
    check(total and size and "陕西交控" in tree.get_text(), "交控采购栏目不可用")
    count = int(total.get_text(strip=True))
    limit = int(size.get_text(strip=True))
    check(count >= offset and limit > 0 and len(entries) == min(limit, count - offset), "交控采购页不完整")
    known = {e["links"][0][0]: e for e in reviewed() if e["source"] == SOURCE}
    for entry in entries:
        heading = entry.select_one("a[title]")
        check(heading, "交控公告缺少标题")
        title = clean(heading["title"])
        if not mandates.service(title):
            continue
        path = entry["data-href"]
        check(
            re.fullmatch(r"/portal/detail\?docid=[\da-f]{32}&chnlcode=" + section + r"&objtype=\w+", path),
            "交控采购原文地址不同",
        )
        url = urljoin(ORIGIN, path)
        # First rendered timestamp is publication, not registration or the public comment period.
        stamp = re.search(r"document\.write\(\s*\(\s*'(\d{4}-\d\d-\d\d) ", str(entry))
        check(stamp and date.fromisoformat(stamp[1]), "交控公告日期待核")
        day = stamp[1]
        if not START <= day <= TODAY:
            continue
        if url in known:
            check(
                known[url]["date"] == day and "TDFI" in title and "ZBRW-2026-003980" in entry.get_text(),
                "交控项目变动",
            )
            yield known[url]
            continue
        yield dict(
            id="jt" + digest(url),
            org="tender",
            date=day,
            dateType="平台发布日期",
            title=title,
            kind="金融招采",
            source=SOURCE,
            stage=mandates.stage(title, "招标公告") if section == "tender" else "结果待核",
            level="官方目录",
            links=[[url, title]],
        )


def transport(fetch=grab):
    rows = {}
    # Include recent unfiltered notices: the portal occasionally ignores a search
    # term or labels an invitation with the service but without “承销”.
    for keyword in ("承销", ""):
        for section in ("tender", "result"):
            visited = set()
            offset = 0
            for page in range(1, 4):
                params = {"chnlcode": section, "pageSize": 100, "pagestr": page, "pageIndex": page}
                if keyword:
                    params["kw"] = keyword
                data = fetch(
                    ORIGIN + "/portal/list", params=params, tries=1, timeout=(6, 12), limit=1800000
                )
                tree = soup(data)
                nodes = tree.select("li[data-href]")
                check(not visited.intersection(n["data-href"] for n in nodes), "交控目录重复")
                visited.update(n["data-href"] for n in nodes)
                for item in offers(data, section, offset):
                    rows[item["id"]] = item
                offset += len(nodes)
                if offset >= int(tree.select_one(".page_hint_ptotal").get_text(strip=True)):
                    break
    return (
        list(rows.values()),
        {},
        "分别查招标、公示的承销检索和最新目录，每组最多三页。已筛除非证券服务。公示栏目未核读的项目不推断中标。",
    )
