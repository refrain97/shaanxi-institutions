"""Delivery dates for the public, read-only listed-company bulletin.

No reader state leaves the browser. An older filing arriving in a later batch
needs a new delivery date, even if its original date is outside the daily feed.
"""

import hashlib
import json
from datetime import date
from .base import check


def services(partners):
    """Only new or changed roles, not each supporting report, reopen a bulletin."""
    result = {}
    for r in partners:
        if r["tier"] in ("mandate", "advice"):
            for sid in r["items"]:
                result.setdefault(sid, set()).add((r["role"], r["firm"]))
    return result


def signature(row, roles=()):
    payload = [
        row.get(k)
        for k in ("org", "date", "lane", "title", "kind", "story", "step", "metric", "note", "amount")
    ]
    if roles:
        payload.append(sorted(roles))
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def compile_signals(rows, today, prior=(), baseline=(), partners=()):
    roles = services(partners)
    cached = {sid: (seen, version) for sid, _, _, _, seen, version in prior}
    existing = {r["id"] for r in baseline}
    results = []
    for r in rows:
        sid, day = r["id"], r["date"]
        ver = signature(r, roles.get(sid))
        seen, prev = cached.get(sid, (None, None))
        if not seen:
            seen = day if (not prior and (not existing or sid in existing)) else today
        elif prev != ver:
            seen = today
        results.append([sid, r["org"], day, r["lane"], max(day, seen), ver])
    return results


def verify_signals(signals, rows, today, partners=()):
    roles = services(partners)
    check(len(rows) == len(signals) == len({s[0] for s in signals}), "提醒数量或唯一性错误")
    for r, s in zip(rows, signals):
        check(
            len(s) == 6
            and s[:4] == [r["id"], r["org"], r["date"], r["lane"]]
            and s[5] == signature(r, roles.get(r["id"])),
            "提醒身份或版本错位 " + r["id"],
        )
        check(s[2] <= s[4] <= today and date.fromisoformat(s[4]).isoformat() == s[4], "提醒收录日无效")


def document_watch(docs, rows, events, today, before, late):
    """Only exceptions to date / ID matching need to travel with the keyword search.

    Titles are already in the per-month catalogue. A reader's keywords never enter this pipeline.
    """
    board = {r["id"]: r["org"] for r in rows}
    primary = {}
    for e in events:
        if e["id"] in board and e.get("links"):
            key = (board[e["id"]], e["links"][0][0].lower())
            primary.setdefault(key, set()).add(e["id"])
    also = {}
    updates = {}
    for sid, row in docs.items():
        _, code, posted, title, url = row
        matches = primary.get((code, url.lower()), set())
        if sid not in board and len(matches) == 1:
            also[sid] = next(iter(matches))
        if before and before.get(sid) != row:
            updates[sid] = [posted[:7], today, hashlib.sha256(json.dumps(row).encode()).hexdigest()[:12]]
        elif sid in late:
            entry = late[sid]
            check(
                entry[0] == posted[:7]
                and posted <= entry[1] <= today
                and entry[2] == hashlib.sha256(json.dumps(row).encode()).hexdigest()[:12],
                "标题提醒收录日或公告版本错位 " + sid,
            )
            updates[sid] = entry
    return {"also": also, "late": updates}
