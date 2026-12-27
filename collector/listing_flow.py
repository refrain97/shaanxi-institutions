"""Cross-check the row number and application quantity in the regulator's shareholder annex."""

import re
from datetime import date
from urllib.parse import urljoin

from .base import (
    CSRC,
    ROOT,
    START,
    TODAY,
    check,
    clean,
    digest,
    get_json,
    grab,
    read,
    soup,
)
from .local_funds import normalize
from .portfolio import ANCHORS, product, same_manager

ROOT_URL = CSRC + "csrc/c105984/"
PUBLIC = ROOT_URL + "zfxxgk_zdgk.shtml"
QUERY = CSRC + "searchList/6fad680f380e411a96e88dd0a6f3f36a"
BOOK = read(ROOT / "collector/float_register.json")
KIND = "境外上市全流通"
SOURCE = "证监会 · 境外上市备案"
NAMES = {normalize(record[0]): code for code, record in ANCHORS.items()}
SPECIAL = {"7625509": ("2335.HK", "麦科医药 · 香港主板上市")}


def url(key):
    check(re.fullmatch(r"\d{6,10}", key), "境外上市备案文号错误")
    return ROOT_URL + "c" + key + "/content.shtml"


def annex(raw, title, day):
    dom = soup(raw)
    check(dom.title and normalize(title) in normalize(dom.title.get_text()), "境外上市公示标题不符")
    hits = []
    for table in dom.select("table"):
        lines = table.find_all("tr", recursive=False) or table.select("tbody > tr")
        if not lines or normalize(lines[0].get_text()) != "序号股东名称申请全流通股数(股)":
            continue
        for tr in lines[1:]:
            cells = [normalize(td.get_text()) for td in tr.find_all("td", recursive=False)]
            if len(cells) != 3 or not cells[0].isdigit() or cells[1] not in NAMES:
                continue
            code = NAMES[cells[1]]
            if ANCHORS[code][3] > day:
                continue
            check(
                re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d{0,11}", cells[2]), "全流通申请股数格式异常"
            )
            hits.append([code, int(cells[0]), int(cells[2].replace(",", ""))])
    return hits


def relation(number, seq, amount):
    check(
        type(seq) is int and 0 < seq <= 10000 and type(amount) is int and 0 < amount < 1000000000000,
        "股东序号或申请数异常",
    )
    return dict(product(number), role="申报股东", sequence=seq, applicationShares=amount)


def events(register):
    rows = []
    issuers = {}
    for key, entry in register.items():
        company = entry["name"]
        day = entry["date"]
        title = entry["title"]
        check(
            company in title
            and "全流通" in title
            and START <= date.fromisoformat(day).isoformat() <= TODAY,
            "发行人或日期不符",
        )
        org, story = SPECIAL.get(key, ("fo" + digest(company), company + " · 境外上市"))
        if key not in SPECIAL:
            issuers[org] = dict(
                name=company, scope="境外上市备案 · 陕西关联股东", kind="source", src=url(key)
            )
        refs = [relation(*r) for r in entry["records"]]
        links = [[url(key), title, "附件 · 股东名称、申请全流通股数"]]
        links.extend(
            [p["url"], "中基协 · " + p["name"], p["number"] + " · " + p["filed"] + " 备案"] for p in refs
        )
        note = "证监会附件列明各股东申请转换的股数。此处仅列与已核产品全称一致的记录，不代表实际转换、减持或本年新增投资。"
        if key == "7614302":
            links += [
                ["https://www.sxstzb.com/news/507.html", "陕投资本 · 承泰科技赴港备案"],
                ["https://www.sxstzb.com/news/354.html", "陕投资本 · 薪火创新基金的早期投资"],
                ["https://www.sxigc.com/article/17221", "陕投集团 · 投后进展"],
            ]
        rows.append(
            dict(
                id="fc" + key,
                org=org,
                kind=KIND,
                level="公示字段",
                title=title,
                date=day,
                dateType="公示日",
                stage="全流通备案",
                source=SOURCE,
                tags=["ipo", "pe"],
                target=company,
                story=story,
                participants=refs,
                links=links,
                body=note,
            )
        )
    return rows, issuers


def validate(row, orgs):
    parts = row.get("participants", [])
    key = row["id"].removeprefix("fc")
    check(
        parts
        and row["id"] == "fc" + key
        and url(key) == row["links"][0][0]
        and row["source"] == SOURCE
        and row["target"] in row["title"],
        "境外上市申报股东来源异常",
    )
    check(
        len(parts) == len({r["sequence"] for r in parts}) == len({r["number"] for r in parts}),
        "同一公示申请股数重复",
    )
    if key in BOOK:
        v = BOOK[key]
        check(
            v["title"] == row["title"]
            and v["date"] == row["date"]
            and v["records"] == [[r["number"], r["sequence"], r["applicationShares"]] for r in parts],
            "全流通公示数据不一致",
        )
    for ref in parts:
        check(
            ref == relation(ref["number"], ref["sequence"], ref["applicationShares"])
            and same_manager(ref, orgs, ("pe",))
            and ref["filed"] <= row["date"]
            and ref["url"] in {l[0] for l in row["links"]},
            "公示股东与基金不匹配",
        )


def collect(request=get_json, reader=grab):
    records = {}
    seen = set()
    prev = ""
    count = None
    finished = False
    for i in range(1, 65):
        data = request(
            QUERY
            + f"?_isAgg=true&_isJson=true&_pageSize=20&_template=index&_rangeTimeGte=&_channelName=&page={i}",
            headers={"Referer": PUBLIC},
            limit=5900000,
        )
        results = data.get("data") or {}
        total = results.get("total")
        batch = results.get("results")
        check(
            data.get("channelName") == "结果公示"
            and results.get("page") == i
            and isinstance(total, int)
            and (count is None or total == count)
            and batch
            and len(batch) == min(total - len(seen), 20),
            "境外上市公示分页错误",
        )
        count = total
        for item in batch:
            key = str(item["manuscriptId"])
            day = item["publishedTimeStr"][:10]
            check(
                (not prev or day <= prev) and key not in seen and urljoin(PUBLIC, item["url"]) == url(key),
                "境外上市公示顺序或地址变化",
            )
            prev = day
            if day < START:
                finished = True
                break
            seen.add(key)
            title = clean(item["title"])
            if day > TODAY or "全流通" not in title:
                continue
            known = BOOK.get(key)
            flat = normalize(item.get("content") or "")
            if not known and not any(n in flat for n in NAMES):
                continue
            company = re.match(r"关于(.+?股份有限公司)境外发行上市", title)
            if not company:
                check(not known, "已收录发行人标题有变")
                continue
            nums = annex(reader(url(key)), title, day)
            entry = dict(name=company[1], title=title, date=day, records=nums)
            check(not known or entry == known, "全流通申请原文发生变化，待复核")
            if nums:
                records[key] = entry
        if finished or len(seen) == total:
            break
    else:
        raise ValueError("未读至境外上市年初公示")
    check(set(BOOK) <= set(records), "境外上市已核读附件不完整")
    rows, issuers = events(records)
    return (
        rows,
        issuers,
        f"年初起检索 {len(seen)} 份公示，按已核产品全称定位附件，核对 {len(rows)} 家发行人、{sum(len(x['participants']) for x in rows)} 条股东记录。仅计申请股数，未算作本年新增下投。",
    )
