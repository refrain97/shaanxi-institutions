"""Scan unprocessed issuer disclosures in a bounded, read-only draft or at refresh."""

import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
from urllib.parse import urlsplit

from .base import ROOT, WORK, check, previous, month_rows, grab, write, now, brief
from .build import BLOCK
from .reading import RULES, VERSION, UNSAFE


def trusted(r):
    sid, code, date, title, url, kind = r
    u = urlsplit(url)
    if u.scheme != "https" or u.query or u.fragment or u.username or u.port:
        return False
    if not re.fullmatch(r"[ch]\d{4,18}", sid) or not kind in RULES or not title:
        return False
    if code.endswith(".HK"):
        return (
            sid.startswith("h")
            and u.hostname == "www1.hkexnews.hk"
            and u.path.startswith("/listedco/")
            and u.path.lower().endswith(".pdf")
        )
    return (
        sid.startswith("c")
        and u.hostname == "static.cninfo.com.cn"
        and u.path.startswith("/finalpage/")
        and u.path.lower().endswith("/" + sid[1:] + ".pdf")
    )


def validate(info, r):
    x = info["reading"]
    check(x["title"] == r[3] and len(x["links"]) == 1 and x["links"][0][:2] == [r[4], r[3]], "原文身份错位")
    check(re.fullmatch(r"第 [1-9]\d* 页(?: · 分派日期)?", x["links"][0][2]), "出处缺页码")
    check(
        8 <= len(x["body"]) <= 210 and not (UNSAFE.search(x["body"]) or BLOCK.search(x["body"])),
        "摘录内容待核",
    )
    check(set(x) <= {"body", "links", "title", "dates"}, "摘录字段异常")
    return info


def fetch_record(r):
    if not trusted(r):
        return {"error": "需核实格式"}
    try:
        data = grab(r[4], limit=48_000_000, tries=2, timeout=(10, 27))
        if not data.startswith(b"%PDF-"):
            return {"error": "未取到 PDF"}
        cp = subprocess.run(
            [sys.executable, "-m", "collector.documents"],
            cwd=ROOT,
            timeout=32,
            check=True,
            input=json.dumps(r, ensure_ascii=False).encode() + b"\n" + data,
            capture_output=True,
        )
        result = json.loads(cp.stdout)
        return validate(result, r) if "reading" in result else result
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        return {"error": brief(exc) if not isinstance(exc, json.JSONDecodeError) else "解析待复核"}


def queue():
    events = {e["id"]: e for e in month_rows("events")}
    docs = {row[0]: row for row in month_rows("docs")}
    entries = [
        docs[e["id"]] + [e["kind"]]
        for e in events.values()
        if e["level"] == "公告标题" and e["id"] in docs and e["kind"] in RULES
    ]
    return sorted(entries, key=lambda r: (r[2], r[0]), reverse=True)


def harvest(entries, *, jobs=3, pause=8, checkpoint=False, limit_seconds=None):
    """Retry unavailable files once. A valid PDF with ambiguous text needs review."""
    st = time.monotonic()
    answers = {}
    missing = []
    transient = {
        "ConnectionError",
        "ConnectTimeout",
        "ReadTimeout",
        "ChunkedEncodingError",
        "Timeout",
        "SSLError",
        "ProxyError",
        "单次下载超时",
        "未取到 PDF",
        "HTTPError",
        "TimeoutExpired",
    }
    for turn in (0, 1):
        subset = missing if turn else entries
        if not subset:
            break
        if turn:
            time.sleep(pause)
        with ThreadPoolExecutor(jobs) as pool:
            for start in range(0, len(subset), 30):
                if limit_seconds and time.monotonic() - st >= limit_seconds:
                    break
                todo = {pool.submit(fetch_record, r): r for r in subset[start : start + 30]}
                for fut in as_completed(todo):
                    row = todo[fut]
                    result = fut.result()
                    if turn == 0 and result.get("error") in transient:
                        missing.append(row)
                    answers[row[0]] = result
                errors = Counter(r["error"] for r in answers.values() if "error" in r)
                print(
                    "PDF 复查" if turn else "PDF 提取",
                    len(answers),
                    "/",
                    len(entries),
                    "待复核",
                    dict(errors),
                    flush=True,
                )
                if checkpoint:
                    write(WORK / "scan-progress.json", answers)
                if len(answers) >= 30 and sum(errors.get(k, 0) for k in transient) >= len(answers) * 0.88:
                    break
    return answers


def draft():
    entries = queue()
    results = harvest(entries, checkpoint=True, limit_seconds=3000)
    payload = dict(version=VERSION, base=previous()["at"], at=now(), count=len(entries), items=results)
    check(not BLOCK.search(json.dumps(payload, ensure_ascii=False)), "摘录字段需人工核实")
    write(WORK / "review" / "public-readings.json", payload)
    print(
        "候选资料",
        len(entries),
        "已读",
        len(results),
        "可定位",
        sum("reading" in r for r in results.values()),
    )
    check(results or not entries, "未获得可验收的记录")


if __name__ == "__main__":
    draft()
