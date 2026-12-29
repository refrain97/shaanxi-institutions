"""Scan unprocessed issuer disclosures in a bounded, read-only draft or at refresh."""

import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlsplit

from . import partners, progress
from .base import (
    ROOT,
    TODAY,
    WORK,
    brief,
    check,
    grab,
    month_rows,
    now,
    previous,
    read,
    write,
)
from .build import BLOCK
from .reading import RULES, UNSAFE, VERSION
from .topics import classify


def trusted(r):
    sid, code, date, title, url, kind = r
    u = urlsplit(url)
    if u.scheme != "https" or u.query or u.fragment or u.username or u.port:
        return False
    if not re.fullmatch(r"[ch]\d{4,18}", sid) or (kind not in RULES and kind != partners.CODE) or not title:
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


def harvest(entries, *, jobs=3, pause=8, checkpoint=False, limit_seconds=None, stats=None):
    """Retry unavailable files once. A valid PDF with ambiguous text needs review."""
    st = time.monotonic()
    answers = {}
    second = set()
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
            # Check the short supplementary deadline before dispatching the
            # next pair of PDFs, even when the run has fewer than 30 files.
            batch = jobs if subset[0][-1] == partners.CODE else 30
            for start in range(0, len(subset), batch):
                if limit_seconds and time.monotonic() - st >= limit_seconds:
                    break
                todo = {pool.submit(fetch_record, r): r for r in subset[start : start + batch]}
                for fut in as_completed(todo):
                    row = todo[fut]
                    result = fut.result()
                    if turn == 0 and result.get("error") in transient:
                        missing.append(row)
                    if turn:
                        second.add(row[0])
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
    if stats is not None:
        stats.update(retried=len(second), recovered=sum("reading" in answers[k] for k in second))
    return answers


def incremental(old_events, old_docs, current, checked, ledger, today, full=False):
    """All new classified files and unresolved historical titles are eligible."""
    previous_docs = {r[0]: r for r in old_docs}
    old = {e["id"]: e for e in old_events}
    used = {
        l[0].lower()
        for e in old.values()
        if e["level"] != "公告标题"
        and e["kind"] not in ("持股披露", "定增获配", "新股网下获配", "资管计划持股")
        for l in e["links"]
    }
    todo = {}
    for key, e in old.items():
        if e["level"] == "公告标题" and key in previous_docs and e["kind"] in RULES:
            todo[key] = previous_docs[key] + [e["kind"]]
    if full:
        # Reapply new topic rules to the saved register even when its PDF URLs
        # have not changed or one exchange is unavailable on this run.
        linked = {
            (r[1], r[2], re.sub(r"\s+", "", r[3]))
            for r in previous_docs.values()
            if r[4].lower() in used or r[0] in old or r[0] in checked
        }
        for key, row in previous_docs.items():
            identity = (row[1], row[2], re.sub(r"\s+", "", row[3]))
            if key in old or key in checked or identity in linked or row[4].lower() in used:
                continue
            topic = classify(row[3])
            if topic in RULES:
                todo[key] = row + [topic]
                linked.add(identity)
    for row in current:
        key, code, posted, title, url = row
        # Prior issuer & day are checked again by build() before publication.
        prior = previous_docs.get(key)
        if row == prior:
            continue
        todo.pop(key, None)
        kind = classify(title)
        if kind not in RULES or (url.lower() in used and not prior):
            continue
        todo[key] = row + [kind]
    ready = [
        r
        for key, r in todo.items()
        if key not in checked and progress.due(ledger.get(key), today, VERSION, full)
    ]
    # Fresh disclosures cannot be starved by a backlog, and a portion is
    # reserved for failed downloads, ordered by the last attempt.
    fresh = sorted(
        (r for r in ready if r[0] not in ledger or ledger[r[0]][0] == progress.UNREAD),
        key=lambda r: (r[2], r[0]),
        reverse=True,
    )
    recheck = sorted(
        (r for r in ready if r[0] in ledger and ledger[r[0]][0] != progress.UNREAD),
        key=lambda r: (ledger[r[0]][0] != progress.UNAVAILABLE, ledger[r[0]][2], r[2]),
    )
    budget = 1600 if full else 100
    prefix = min(len(fresh), budget - min(len(recheck), budget // 4))
    return (fresh[:prefix] + recheck + fresh[prefix:])[:budget]


def persist(results, attempts, prior, candidates, today):
    excerpts = {}
    for key, answer in results.items():
        if "reading" in answer:
            excerpts[key] = validate(answer, candidates[key])["reading"]
    ledger = progress.update(prior, results, today, VERSION)
    write(WORK / "excerpts.json", excerpts)
    retries = sum(1 for sid in results if prior.get(sid, [None, 0])[1] > 0)
    fixed = sum(1 for sid in excerpts if prior.get(sid, [None, 0])[1] > 0)
    write(
        WORK / "reading-log.json",
        dict(
            queue=ledger,
            scanned=len(results),
            found=len(excerpts),
            retried=retries,
            recovered=fixed,
            second=attempts,
        ),
    )
    print("公告正文已读", len(results), "已定位", len(excerpts), "历史补回", fixed, flush=True)


def run():
    full = os.environ.get("ARCHIVE_SCAN") == "1"
    prior = previous().get("reading", {}).get("queue", {})
    checked = set(read(ROOT / "collector/reviewed.json"))
    checked.update(read(ROOT / "collector/supplement.json"))
    checked.update(read(ROOT / "collector/milestones.json"))
    checked.update(read(ROOT / "collector/capital_actions.json"))
    checked.update(read(ROOT / "collector/notice_reviews.json"))
    checked.update(read(ROOT / "collector/financing_reviews.json"))
    checked.update(read(ROOT / "collector/plan_reviews.json"))
    checked.update(read(ROOT / "collector/statement_reviews.json"))
    checked.update(read(ROOT / "collector/business_reviews.json"))
    checked.update(read(ROOT / "collector/partner_events.json"))
    for name in ("operating_reviews.json", "debt_reviews.json", "acquisition_reviews.json"):
        checked.update(read(ROOT / "collector" / name))
    rows = incremental(
        list(month_rows("events")),
        month_rows("docs"),
        read(WORK / "listed.json")["docs"],
        checked,
        prior,
        TODAY,
        full,
    )
    attempts = {}
    results = harvest(rows, jobs=2, limit_seconds=2250 if full else 280, stats=attempts)
    persist(results, attempts, prior, {r[0]: r for r in rows}, TODAY)
    partners.scan_new(results, read(WORK / "listed.json")["docs"], harvest)


def draft():
    if os.environ.get("TABLE_REVIEW") == "1":
        # Revisit published figures too. The regular retry queue deliberately
        # excludes records for which a paragraph has already been found.
        saved = {
            e["id"]: e
            for e in month_rows("events")
            if e["level"] == "正文摘录" and e["kind"] in {"定期报告", "业绩快报"} and e["id"].startswith("c")
        }
        entries = [r + [saved[r[0]]["kind"]] for r in month_rows("docs") if r[0] in saved]
        check(len(entries) == len(saved), "财报数字缺少目录依据")
        results = harvest(entries, jobs=2, limit_seconds=3000)
        # Exclude original texts, filenames and URLs from the review artifact.
        tables = {k: v.get("cells", []) for k, v in results.items()}
        payload = {
            "version": VERSION,
            "base": previous()["at"],
            "at": now(),
            "count": len(entries),
            "tables": tables,
        }
        check(not BLOCK.search(json.dumps(payload, ensure_ascii=False)), "财报数字待复核")
        write(WORK / "review" / "public-readings.json", payload)
        print("财报数字复核", len(entries), "已查", len(results), "可定位", sum(map(bool, tables.values())))
        check(not entries or any(tables.values()), "未定位财报原表")
        return
    if market := os.environ.get("ISSUE_REVIEW"):
        from .references import review

        return review(market=market)
    if os.environ.get("BOARD_PLACEMENTS") == "1":
        from .references import review

        return review(board=True)
    if os.environ.get("FUND_REFERENCES") == "1":
        from .references import review

        return review()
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
