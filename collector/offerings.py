"""A-share placements, IPOs and share exchanges. Only create a private review list."""

import datetime as dt
import re

from .base import CNINFO, START, TODAY, check, clean, day, get_json
from .listed import CN, cn_rows

TERMS = ("发行情况报告书", "网下初步配售结果", "发行结果暨", "上市公告书")
PROSPECTUS = ("招股说明书",)


class InconsistentPage(ValueError):
    """A moving search index needs smaller windows, never mixed pages."""


CODE = re.compile(r"(?:[03]\d{5}|6\d{5}|92\d{4})")


def security(code):
    if not CODE.fullmatch(code):
        return None
    exchange = "SH" if code.startswith("6") else "BJ" if code.startswith("92") else "SZ"
    return code + "." + exchange


def type_of(title):
    text = re.sub(r"\s+", "", title)
    if re.search(
        "更新前|提示性|法律意见书|核查报告|证券股份有限公司关于|证券有限公司关于|核查意见|专项意见|摘要|可转换|可转债|优先股|公司债|发行保荐|保荐工作|公告书之|英文版|英文译本|存托凭证|同业存单|资产支持|募集说明书|更正公告|债券|配售对象资格|H股",
        text,
    ):
        return ""
    if "网下" in text and "初步配售结果" in text:
        return "新股配售"
    if re.search(r"招股说明书(?:[（(](?:更正后|更新后|修订稿)[）)])?$", text) and not re.search(
        "意向书|申报稿|上会稿|发行港股|境外|刊发|不再适用", text
    ):
        return "招股说明书"
    if "首次公开发行" in text or "向不特定合格投资者" in text:
        if "上市公告书" in text:
            return "新股上市"
        return ""
    if (
        "发行情况报告书" in text
        or "新增股份上市公告书" in text
        or re.search(
            "发行(?:A?股股票|股票)?结果暨.{0,6}(?:股份|股本)变动|向特定对象发行.{0,4}股票上市公告书", text
        )
    ):
        return "并购换股" if re.search("购买资产|吸收合并|募集配套|换股", text) else "非公开发行"
    return ""


def window(word, start=START, end=TODAY, request=get_json):
    params = dict(
        pageSize=30,
        column="szse",
        tabName="fulltext",
        seDate=start + "~" + end,
        isHLtitle="false",
        searchkey=word,
    )
    total = None
    records = {}
    for num in range(1, 101):
        data = request(CNINFO + "new/hisAnnouncement/query", data=dict(params, pageNum=num))
        n = data.get("totalAnnouncement")
        check(type(n) is int and n >= 0, "跨区域发行公告缺失")
        if total not in (None, n):
            raise InconsistentPage("跨区域发行公告总数变化")
        total = n
        for a in data.get("announcements") or []:
            code = str(a["secCode"])
            ident = str(a["announcementId"])
            stamp = day(a["announcementTime"])
            title = clean(a["announcementTitle"])
            path = a.get("adjunctUrl") or ""
            check(
                title and re.fullmatch(r"\d{4,18}", ident) and start <= stamp <= end,
                "发行文件日期或编号不符",
            )
            if (code, ident) in records:
                raise InconsistentPage("发行文件分页重复")
            records[(code, ident)] = [code, stamp, title, path]
        if data.get("hasMore") is False:
            if len(records) != total:
                raise InconsistentPage("发行公告条数不符")
            return records
        check(data.get("hasMore") is True and data.get("announcements"), "发行公告未到末页")
    raise InconsistentPage("发行公告目录过长")


def pages(word, start=START, end=TODAY, request=get_json):
    begin = dt.date.fromisoformat(start)
    last = dt.date.fromisoformat(end)
    parts = []
    if word in PROSPECTUS:
        while begin <= last:
            finish = min(last, begin + dt.timedelta(days=13))
            parts.append((begin, finish))
            begin = finish + dt.timedelta(days=1)
    else:
        parts.append((begin, last))
    combined = {}
    count = 0
    while parts:
        a, b = parts.pop()
        count += 1
        check(count <= 180, "发行列表需缩短核查范围")
        try:
            batch = window(word, a.isoformat(), b.isoformat(), request)
        except InconsistentPage:
            if a == b:
                raise
            mid = a + (b - a) // 2
            parts.extend([(a, mid), (mid + dt.timedelta(days=1), b)])
            continue
        check(not combined.keys() & batch.keys(), "跨时段重复公告")
        combined.update(batch)
    return combined


def trusted(row):
    if len(row) != 6:
        return False
    sid, stock, when, title, url, kind = row
    return bool(
        re.fullmatch(r"c\d{4,18}", sid)
        and START <= when <= TODAY
        and re.fullmatch(r"202\d-\d\d-\d\d", when)
        and security(stock.split(".")[0]) == stock
        and kind
        and kind == type_of(title)
        and re.fullmatch(re.escape(CN) + r"finalpage/\d{4}-\d\d-\d\d/" + sid[1:] + r"\.(?:pdf|PDF)", url)
    )


def queue(terms=TERMS, fetch=pages):
    docs = {}
    for word in terms:
        items = fetch(word)
        for (code, ident), (_, stamp, title, path) in items.items():
            symbol = security(code)
            kind = type_of(title)
            if not symbol or not kind:
                continue
            if (kind == "招股说明书") != (word in PROSPECTUS):
                continue
            check(
                re.fullmatch(r"finalpage/\d{4}-\d\d-\d\d/" + re.escape(ident) + r"\.pdf", path, re.I),
                "发行文件路径错误",
            )
            row = ["c" + ident, symbol, stamp, title, CN + path, kind]
            check(ident not in docs or docs[ident][2:] == row[2:], "同一公告对应不同文件")
            check(trusted(row), "跨区域文件身份异常")
            docs.setdefault(ident, row)
    return sorted(docs.values(), key=lambda d: (d[2], d[0]), reverse=True)


def prospectuses(fetch=pages, directory=None, lookup=cn_rows):
    """Reconcile the free-text search against actual IPO listings by stock."""
    docs = {r[0]: r for r in queue(PROSPECTUS, fetch)}
    known = {r[1] for r in docs.values()}
    listings = queue(("上市公告书",), fetch)
    missing = {r[1]: r[2] for r in listings if r[5] == "新股上市" and r[1] not in known}
    if missing and directory is None:
        directory = {
            r["code"]: r["orgId"] for r in get_json(CNINFO + "new/data/szse_stock.json")["stockList"]
        }
    for code, finish in sorted(missing.items()):
        issuer = directory.get(code[:6])
        if not issuer:
            continue
        start = max(START, (dt.date.fromisoformat(finish) - dt.timedelta(days=90)).isoformat())
        for r in lookup([dict(code=code, issuer=issuer)], start, finish):
            if type_of(r[3]) == "招股说明书":
                row = r + ["招股说明书"]
                check(r[1] == code and trusted(row), "招股书与发行人不一致")
                docs[r[0]] = row
    return sorted(docs.values(), key=lambda r: (r[2], r[0]), reverse=True)
