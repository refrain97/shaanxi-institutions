"""Small public retry ledger; preserve unresolved ids, never store source documents."""

import re
from collections import Counter

from .base import check, shift

AMBIGUOUS = "段落待核"
UNAVAILABLE = "原文待取"
UNREAD = "等待处理"
NON_TEXT = "影印或加密"
OTHER = "格式待核"
LABELS = {AMBIGUOUS, UNAVAILABLE, UNREAD, NON_TEXT, OTHER}
TRANSIENT = {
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
    "来源限制访问 HTTP 403",
    "来源限制访问 HTTP 429",
}


def reason(message):
    if message in TRANSIENT:
        return UNAVAILABLE
    if message in ("无文本层", "加密或空白"):
        return NON_TEXT
    if message in ("未定位可靠段落", "摘录内容待核"):
        return AMBIGUOUS
    return OTHER


def due(entry, today, version, full=False):
    if not entry or entry[0] == UNREAD or version != entry[3] or full:
        return True
    label, count, last, _ = entry
    days = min(7, 2 ** min(3, count - 1)) if label == UNAVAILABLE else 30
    return last <= shift(today, -days)


def update(prior, results, today, version):
    pending = dict(prior)
    for sid, answer in results.items():
        if "reading" in answer:
            pending.pop(sid, None)
        else:
            previous = pending.get(sid)
            category = reason(answer.get("error"))
            attempts = previous[1] + 1 if previous and previous[0] == category else 1
            pending[sid] = [category, attempts, today, version]
    return pending


def ledger(rows, tentative, orgs):
    title_only = {e["id"] for e in rows if e["level"] == "公告标题"}
    queue = {s: tentative.get(s, [UNREAD, 0, "", 0]) for s in sorted(title_only)}
    # The raw title archive also contains appendices and meeting files. It is
    # distinct from business event cards, which can cite multiple releases.
    listed = Counter(e["level"] for e in rows if orgs[e["org"]]["kind"] == "listed")
    return dict(
        listed=dict(listed),
        queue=queue,
        unresolved=dict(Counter(r[0] for r in queue.values())),
    )


def verify(archive, entries, orgs, today):
    check(archive == ledger(entries, archive["queue"], orgs), "公告核读统计与业务记录不一致")
    for sid, (label, count, day, ver) in archive["queue"].items():
        check(label in LABELS and re.fullmatch(r"[ch]\d{4,18}", sid), "正文待查键值异常")
        if label == UNREAD:
            check(count == 0 and not day and ver == 0, "尚未查询的公告不应有读数")
        else:
            check(
                isinstance(count, int)
                and count > 0
                and isinstance(ver, int)
                and ver > 0
                and shift(day, 0) <= today,
                "正文补查次数或日期异常",
            )
