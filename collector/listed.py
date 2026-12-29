"""Discover announcements by issuer, not by title. Keep a complete citation index."""

import datetime as dt
import io
import json
import re
import time
from .recovery import BUGS, priority, retry, summary
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin
from zipfile import ZipFile

from openpyxl import load_workbook

from .base import (
    CNINFO,
    CSRC,
    DATA,
    HKEX,
    ROOT,
    TODAY,
    WORK,
    brief,
    check,
    clean,
    cutoff,
    day,
    get_json,
    grab,
    now,
    read,
    shift,
    soup,
    status,
    window_open,
    write,
)

JURIS = CSRC + "csrc/c100188/common_list_gd.shtml"
HKS = HKEX + "search/titleSearchServlet.do"
HKSITE = "https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=zh"
CN = "https://static.cninfo.com.cn/"
SEED = read(ROOT / "collector/baseline.json")["listed"]


def roster():
    idx = soup(grab(JURIS))
    page = next(a for a in idx.select("a[href]") if "陕西辖区上市公司基本情况表" in a.get_text())
    url = urljoin(JURIS, page["href"])
    check(url.startswith(CSRC + "shaanxi/"), "辖区名录地址异常")
    m = re.search(r"(20\d\d)年(\d+)月(\d+)日", page.get_text())
    stamp = dt.date(*map(int, m.groups())).isoformat()
    check(stamp <= TODAY, "名录日期超前")
    sheet = soup(grab(url)).select_one('a[href$=".xlsx"]')
    link = urljoin(url, sheet["href"])
    check(link.startswith(CSRC + "shaanxi/"), "名录附件不匹配")
    content = io.BytesIO(grab(link))
    with ZipFile(content) as file:
        check(sum(x.file_size for x in file.infolist()) < 12000000, "名录过大")
    wb = load_workbook(content, read_only=True, data_only=True)
    data = {}
    for r in wb.active.values:
        if re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", str(r[1])):
            check(r[1] not in data and r[2] and r[3], "辖区代码或简称异常")
            data[r[1]] = (r[2].strip(), r[3].strip())
    wb.close()
    check(len(data) >= 70, "辖区名录异常缩减")
    return url, stamp, data


def cn_rows(batch, start, end, request=get_json):
    codes = {m["code"].split(".")[0]: m for m in batch}
    exchange = batch[0]["code"].split(".")[1]
    params = {
        "pageSize": 30,
        "column": {"SH": "sse", "SZ": "szse", "BJ": "bj"}[exchange],
        "tabName": "fulltext",
        "stock": ";".join(k + "," + v["issuer"] for k, v in codes.items()),
        "seDate": start + "~" + end,
        "isHLtitle": "false",
    }
    total = None
    docs = {}
    for page in range(1, 201):
        j = request(CNINFO + "new/hisAnnouncement/query", data={**params, "pageNum": page})
        n = j.get("totalAnnouncement")
        check(isinstance(n, int) and n >= 0 and (total is None or total == n), "公告总数变化")
        total = n
        for item in j.get("announcements") or []:
            code = item["secCode"]
            check(code in codes and item["orgId"] == codes[code]["issuer"], "发行人和代码不匹配")
            date = day(item["announcementTime"])
            title = clean(item["announcementTitle"])
            ref = str(item["announcementId"])
            pathname = item.get("adjunctUrl") or ""
            check(
                re.fullmatch(
                    r"finalpage/\d{4}-\d\d-\d\d/" + re.escape(ref) + r"\.(?:pdf|html?)", pathname, re.I
                ),
                "公告文件地址不一致",
            )
            check(start <= date <= end and title and ref.isdigit(), "披露日期或标题异常")
            key = (code, ref)
            check(key not in docs, "公告分页重复")
            docs[key] = ["c" + ref, codes[code]["code"], date, title, CN + pathname]
        if j.get("hasMore") is False:
            check(len(docs) == total, "页数或条目总数不一致")
            return list(docs.values())
        check(j.get("hasMore") is True and j.get("announcements"), "公告未抵达末页")
    raise ValueError("待拆分目录")


def hk_rows(m, start, end, request=get_json):
    code = m["code"].split(".")[0].zfill(5)
    params = dict(
        sortDir="0",
        sortByOptions="DateTime",
        category="0",
        market="SEHK",
        stockId=m["issuer"],
        documentType="-1",
        fromDate=start.replace("-", ""),
        toDate=end.replace("-", ""),
        title="",
        searchType="1",
        t1code="-2",
        t2Gcode="-2",
        rowRange="500",
        lang="ZH",
    )
    j = request(HKS, params=params)
    if str(j.get("hasNextRow")).lower() == "true":
        check(start != end, "港交所超过单日范围")
        mid = shift(start, (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days // 2)
        return hk_rows(m, start, mid, request) + hk_rows(m, shift(mid, 1), end, request)
    check(str(j.get("hasNextRow")).lower() == "false", "港股未抵达末页")
    docs = {}
    for row in json.loads(j["result"]):
        check(code in re.findall(r"\d{5}", clean(row["STOCK_CODE"])), "港股代码错误")
        date = dt.datetime.strptime(clean(row["DATE_TIME"]), "%d/%m/%Y %H:%M").date().isoformat()
        title = clean(row["TITLE"])
        ref = str(row["NEWS_ID"])
        url = urljoin(HKEX, row["FILE_LINK"])
        check(
            url.startswith(HKEX + "listedco/") and start <= date <= end and title and ref.isdigit(),
            "港股地址、标题或日期异常",
        )
        check(ref not in docs, "港股重复文件编号")
        docs[ref] = ["h" + ref, m["code"], date, title, url]
    check(len(docs) == int(j["recordCnt"]), "港股总数不匹配")
    return list(docs.values())


def batch_task(job):
    batch, start, end = job
    try:
        if batch[0]["code"].endswith(".HK"):
            rows = hk_rows(batch[0], start, end)
        else:
            rows = cn_rows(batch, start, end)
        return rows, {}
    except BUGS:
        raise
    except Exception as err:
        if (
            len(batch) > 1
            and window_open()
            and isinstance(err, (ValueError, KeyError))
            and "限制访问" not in str(err)
        ):
            mid = len(batch) // 2
            a, f = batch_task((batch[:mid], start, end))
            b, g = batch_task((batch[mid:], start, end))
            return a + b, {**f, **g}
        return [], {m["code"]: brief(err) for m in batch}


def run():
    reports = []
    roster_retry = {}
    try:
        url, stamp, local = retry(roster, record=roster_retry)
        reports.append(
            status(
                "陕西证监局 · 上市名录",
                url,
                1,
                1,
                f"名录时点 {stamp}，提取 {len(local)} 个证券代码，另外保留已有的港股和关联企业。",
            )
        )
    except BUGS:
        raise
    except Exception as e:
        local = {}
        reports.append(
            status("陕西证监局 · 上市名录", JURIS, 0, 1, "名录未更新，沿用上次主体。" + brief(e))
        )
    reports[-1].update(roster_retry)
    names = {k: (n, t) for k, n, t in SEED}
    previous = read(DATA / "orgs.json", {})
    for k, v in previous.items():
        if v["kind"] == "listed":
            names.setdefault(k, (v["name"], "L1"))
    for k, (n, full) in local.items():
        names.setdefault(k, (n, "L1"))
    try:
        cn = {
            x["code"]: x
            for x in retry(get_json, CNINFO + "new/data/szse_stock.json")["stockList"]
            if x.get("category") == "A股"
        }
    except Exception:
        cn = {}
    try:
        hk = {
            x["c"]: x
            for x in retry(get_json, HKEX + "ncms/script/eds/activestock_sehk_c.json")
            if "c" in x and "i" in x
        }
    except Exception:
        hk = {}
    orgs = {}
    failures = {}
    groups = defaultdict(list)
    hk_jobs = []
    for code, (name, tier) in names.items():
        key, market = code.split(".")
        ishk = market == "HK"
        master = hk.get(key.zfill(5)) if ishk else cn.get(key)
        m = {
            "name": name,
            "code": code,
            "kind": "listed",
            "scope": {"L1": "陕西辖区", "L2": "陕西总部或办公", "L3": "陕西关联"}[tier],
            "src": HKSITE if ishk else CNINFO,
        }
        if code in local:
            m.update(full=local[code][1], src=url, asof=stamp)
        elif not local and code in previous:
            m.update(previous[code])
        elif tier == "L1":
            m["scope"] = "历期辖区名单"
        orgs[code] = m
        if not master:
            if code in previous:
                for field in ("name", "alias"):
                    if field in previous[code]:
                        m[field] = previous[code][field]
            failures[code] = "无当期证券身份"
            continue
        if not ishk and master["zwjc"] != name:
            m.update(alias=name, name=master["zwjc"])
        m["issuer"] = str(master["i"] if ishk else master["orgId"])
        start = cutoff(code)
        if ishk:
            hk_jobs.append(([m], start, TODAY))
        else:
            groups[(market, start)].append(m)
    jobs = []
    for (market, start), batch in groups.items():
        for index in range(0, len(batch), 8):
            part = batch[index : index + 8]
            split = max(start, shift(TODAY, -31))
            jobs.append((part, split, TODAY))
            if split > start:
                jobs.append((part, start, shift(split, -1)))
    docs = []
    work = hk_jobs + sorted(jobs, key=lambda x: x[-1], reverse=True)
    pending = priority()
    work.sort(key=lambda w: not any(m["code"] in pending for m in w[0]))
    backfill = []
    restricted = set()
    with ThreadPoolExecutor(3) as pool:
        futures = [pool.submit(batch_task, j) for j in work]
        for i, fut in enumerate(as_completed(futures)):
            rows, failed = fut.result()
            docs += rows
            if failed:
                group, begin, end = futures[fut]
                restricted.update(k for k, v in failed.items() if "限制访问" in v)
                retry_group = [
                    m for m in group if m["code"] in failed and "限制访问" not in failed[m["code"]]
                ]
                if retry_group:
                    backfill.append((retry_group, begin, end))
                failures.update(failed)
            if i % 6 == 0:
                print(i + 1, "/", len(work), len(docs), Counter(failures.values()), flush=True)
                write(WORK / "cn-progress.json", dict(orgs=orgs, docs=docs, failed=failures))
    if not window_open():
        backfill.clear()
    attempted = {m["code"] for group, _, _ in backfill for m in group}
    if backfill:
        time.sleep(7)
        # Clear a code only if every missing date window succeeds.
        pending_failures = {}
        with ThreadPoolExecutor(2) as pool:
            for rows, failed in pool.map(batch_task, backfill):
                docs.extend(rows)
                pending_failures.update(failed)
        for code in attempted - restricted:
            failures.pop(code, None)
        failures.update(pending_failures)
    good = {k: TODAY for k in orgs if k not in failures}
    for ishk, label, src in [(False, "巨潮资讯 · A 股", CNINFO), (True, "披露易 · 港股", HKSITE)]:
        keys = {k for k in orgs if k.endswith(".HK") == ishk}
        note = (
            "按证券代码、发行人及披露日核对目录与分页总数。"
            + ("港交所中文目录。" if ishk else "含沪、深、北三市。")
            + "目录记录仅列原题，不等于已核读正文。"
        )
        reports.append(
            status(
                label,
                src,
                len(keys - set(failures)),
                len(keys),
                note,
                missing=sorted(keys & set(failures)),
                **summary(keys & attempted, failures),
            )
        )
    for m in orgs.values():
        m.pop("issuer", None)
    print("done", len(good), len(docs), failures, flush=True)
    write(WORK / "listed.json", dict(at=now(), orgs=orgs, docs=docs, reports=reports, good=good))


if __name__ == "__main__":
    run()
