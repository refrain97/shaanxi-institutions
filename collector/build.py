"""Merge normalized public records. Publishing uses a clean staging directory."""

import json
import re
from collections import Counter, defaultdict
from urllib.parse import unquote, urlsplit

from . import (
    bidsources,
    briefs,
    custody,
    desks,
    partners,
    signals,
    dockets,
    issuer_bids,
    listing_flow,
    maturities,
    members,
    opportunities,
    oversight,
    positions,
    progress,
    underwriting,
)
from .base import (
    DATA,
    ROOT,
    START,
    TODAY,
    WORK,
    check,
    data_revisions,
    month_rows,
    now,
    previous,
    read,
    shift,
    write,
)
from .portfolio import REGISTERS, checked_disclosures, join
from .references import public_index
from .topics import categories, classify
from .tracks import connect, prepare

CHANNELS = ["listed", "sec", "pe", "state", "ipo", "deal", "tender", "risk"]
SITE = ROOT / "site"
BLOCK = re.compile(
    r"(/Users/|file://|localPath|工作底稿|开户优先级|客户分层|机会线索|原始对话|商业机密|[a-z0-9._+-]+@[a-z\d.-]+\.[a-z]{2,}|(?<!\w)1[3-9]\d{9}(?!\w)|gh[pousr]_[A-Za-z0-9]{16,}|github_pat_|[?&](?:token|signature|password|key|access_token)=)",
    re.I,
)
ORDER = [
    "原文核读",
    "前哨核读",
    "往期核读",
    "公示字段",
    "正文摘录",
    "公开报道",
    "官方目录",
    "历史目录",
    "公告标题",
]


def valid_url(url):
    p = urlsplit(url)
    return bool(
        p.scheme in ("http", "https")
        and p.hostname
        and "." in p.hostname
        and not p.username
        and not re.search(r"[<>\x00-\x1f]", url)
        and not BLOCK.search(unquote(url))
    )


def keytext(t):
    return re.sub(r"\W+", "", re.sub(r"^(?:\[.*?\]|【.*?】)+", "", t)).lower()


def urgency(x):
    return (x["date"], -ORDER.index(x["level"]), int("deal" in x["tags"]), x["id"])


def dedup(events, people):
    unique = {}
    urls = {}
    seen = set()
    # One group release may already be quoted in a verified transaction or
    # carry a preserved historical id. Suppress only the new directory stub.
    reviewed_links = {
        link[0]
        for item in events
        if item["level"] in ("原文核读", "公开报道", "往期核读")
        for link in item["links"]
    }
    retained = {item["id"] for item in events if item["level"] != "官方目录"}
    for register in REGISTERS:
        for ident, update in register["updates"].items():
            if ident in retained:
                reviewed_links.add(update["expected"])
                reviewed_links.update(x[0] for x in update.get("links", []))
    for r in sorted(events, key=lambda o: (ORDER.index(o["level"]), o["kind"] == "陕西关联备案")):
        if r["level"] == "官方目录" and "state" in r.get("tags", []) and r["links"][0][0] in reviewed_links:
            continue
        check(r["org"] in people, "未知主体 " + r["org"])
        r["tags"] = categories(r, people[r["org"]])
        check(r["tags"], "缺少栏目 " + r["title"])
        check(r["date"] <= TODAY and r["date"] >= START, "日期超限 " + r["date"])
        check(
            r.get("title") and r["links"] and all(valid_url(s[0]) for s in r["links"]),
            "来源错误 " + r["id"],
        )
        # Do not merge separate proposals sharing one meeting or issuer.
        url = (r["org"], r["links"][0][0].lower())
        identity = (r["org"], r["date"], keytext(r["title"]))
        if r["id"] in unique:
            continue
        if identity in seen:
            continue
        if r["level"] in ["公告标题", "正文摘录", "历史目录"] and url in urls:
            continue
        if r["kind"] in ("产品备案", "陕西关联备案"):
            if r["number"] in seen:
                continue
            seen.add(r["number"])
        seen.add(identity)
        # A separately cited note must not hide its issuer's financial results.
        if not r.get("reportId"):
            urls[url] = r["id"]
        unique[r["id"]] = r
    return sorted(unique.values(), key=urgency, reverse=True)


# Same-day companion filings can establish a meeting date or a verification role.
COMPANIONS = {
    "c1225750898": ("c1225750897", "第 1–2 页"),
    "c1225750778": ("c1225750780", "第 1–2 页"),
    "c1225749494": ("c1225749495", "第 1、3–4 页"),
    "c1225750948": ("c1225750961", "第 1、6 页"),
}


def reviewed(docs, filename="reviewed.json"):
    selected = read(ROOT / "collector" / filename)
    out = []
    for k, (code, d, kind, title, body, stage, page, story, *calendar) in selected.items():
        check(k in docs and docs[k][1:3] == [code, d], "核读来源错误 " + k)
        check(len(calendar) <= 1 and page and stage, "核读进度或页码无效 " + k)
        links = [[docs[k][4], docs[k][3], page], *oversight.references(k)]
        if k in COMPANIONS:
            sid, pages = COMPANIONS[k]
            check(sid in docs and docs[sid][1:3] == [code, d], "配套文件日期或主体不符 " + sid)
            links.append([docs[sid][4], docs[sid][3], pages])
        if k == "c1225751369":
            basis = docs["c1225722023"]
            check(basis[1:3] == [code, "2026-12-12"] and "科技创新债券" in basis[3], "斯瑞科创债方案错位")
            links.append([basis[4], basis[3], "2026-12-12 · 第 1–2 页"])
        if k == "h12468140":
            basis = docs["h12466038"]
            check(
                basis[1:3] == [code, "2026-12-24"]
                and "收購目標公司全部股權" in basis[3]
                and "補充協議" in docs[k][3],
                "经发物业收购标的或补充协议错位",
            )
            links.append([basis[4], basis[3], "2026-12-24 · 第 1、5、18 页"])
        out.append(
            dict(
                id=k,
                org=code,
                kind=kind,
                title=title,
                body=body,
                stage=stage,
                date=d,
                level="原文核读",
                source="披露易" if k.startswith("h") else "巨潮资讯",
                links=links,
                story=story,
                dateType="披露日",
                **({"dates": calendar[0]} if calendar else {}),
            )
        )
    return out


def source_coverage(events, docs, excerpts):
    """Separate an event's own source from background financial references."""
    references = {d[4].lower(): d for d in docs.values()}
    covered = set()
    for event in events:
        if event["kind"] in positions.KINDS or event.get("reportId"):
            continue
        for i, citation in enumerate(event["links"]):
            url = citation[0].lower()
            doc = references.get(url)
            if doc and event["org"] == doc[1]:
                topic = classify(doc[3])
                if i and topic in ("权益分派", "分红方案", "定期报告"):
                    same = (topic == "定期报告" and "定期报告" in event["kind"]) or (
                        topic != "定期报告" and re.search("分红|权益分派|利润分配", event["kind"])
                    )
                    if not same:
                        continue
                if not i and topic == "权益分派" and event["date"] == doc[2]:
                    info = excerpts.get(doc[0], {})
                    if info.get("dates") and info["links"][0][0] == doc[4] and info["title"] == doc[3]:
                        event["dates"] = info["dates"]
                        page = info["links"][0][2]
                        if len(citation) == 2:
                            citation.append(page)
                        elif page not in citation[2]:
                            citation[2] = " · ".join(filter(None, [citation[2], page]))
            covered.add(url)
    return covered


def fund_archive(orgs, events):
    previous = read(ROOT / "collector/fund_history.json")
    for key, why in previous["notes"].items():
        if orgs.get(key, {}).get("stale"):
            orgs[key]["note"] = why
    for key, org in orgs.items():
        if org["kind"] not in ("pe", "sec") or org.get("stale"):
            continue
        if START <= org.get("registered", "") <= TODAY:
            events.append(
                dict(
                    id="reg" + key,
                    org=key,
                    kind="管理人登记",
                    date=org["registered"],
                    title=org["name"] + "完成管理人登记",
                    level="公示字段",
                    source="中基协",
                    dateType="登记日",
                    links=[[org["src"], "管理人公示 · 登记时间"]],
                )
            )
    events.extend(previous["filings"])
    for e in events:
        if e["kind"] != "产品备案":
            continue
        old = previous["alias"].get(e["number"])
        if old and old != e["title"] and old not in e["body"]:
            e["body"] += " 旧版收录名为“" + old + "”。"
        if orgs[e["org"]].get("stale") and "历史名单" not in e["body"]:
            e["body"] += " 按当时的陕西历史名单收录。"


def metrics(events, orgs):
    volume = defaultdict(Counter)
    links = Counter()
    for row in events:
        o = orgs[row["org"]]
        month = volume[row["date"][:7]]
        if row.get("story"):
            links[row["story"]] += 1
        if row["kind"] == "产品备案":
            month[o["kind"]] += 1
            if row["org"].startswith("member"):
                month["broker"] += 1
            if o.get("stale"):
                month[o["kind"] + "History"] += 1
        if row["kind"] == "陕西关联备案":
            month["localProduct"] += 1
        if row["kind"] == "基金下投":
            month["invest"] += 1
        if row["kind"] in positions.KINDS:
            metric = positions.METRICS[row["kind"]]
            month[metric] += 1
            month[o["kind"] + "_" + metric] += 1
        if "listed" in row["tags"]:
            month["listed"] += 1
        if row["kind"] in ("被投企业融资", "投后动态"):
            month["portfolio"] += 1
    for row in events:
        row.pop("steps", None)
        if links.get(row.get("story"), 0) > 1:
            row["steps"] = links[row["story"]]
    return volume


def source_history(reports, previous_reports):
    """Keep the time of the most recent complete read distinct from an attempt."""
    before = {r["name"]: r for r in previous_reports}
    for r in reports:
        old = before.get(r["name"], {})
        if old and old.get("time") == r.get("time") and old == r:
            continue
        if r.get("done") != r.get("total"):
            r["since"] = old.get("since", r["time"]) if old.get("done") != old.get("total") else r["time"]
            r["misses"] = old.get("misses", 0) + 1
        else:
            r.pop("since", None)
            r.pop("misses", None)
        if r["total"] and r["done"] == r["total"]:
            r["lastSuccess"] = r["time"]
        elif old.get("lastSuccess"):
            r["lastSuccess"] = old["lastSuccess"]
        elif old.get("total") and old["done"] == old["total"]:
            r["lastSuccess"] = old["time"]
    return reports


def build():
    base = previous()
    orgs = read(DATA / "orgs.json", {})
    history = read(WORK / "history.json", {})
    orgs.update(history.get("orgs", {}))
    old = list(month_rows("events"))
    events = history.get("events", [])
    docs = {r[0]: r for r in month_rows("docs")}
    old_docs = docs.copy()
    reports = []
    good = base.get("lastGood", {})
    stats = {}
    for name in ("listed", "funds", "regional"):
        data = read(WORK / (name + ".json"))
        check(data["at"][:10] == TODAY, "非本日扫描 " + name)
        orgs.update(data["orgs"])
        events.extend(data.get("events", []))
        reports += data["reports"]
        good.update(data.get("good", {}))
        for row in data.get("docs", []):
            check(row[0] not in docs or docs[row[0]][1:3] == row[1:3], "公告身份变化，待核 " + str(row[:3]))
            docs[row[0]] = row
    # Preserve previously verified facts across title-index refreshes.
    courts = dockets.reviewed()
    orgs.update(dockets.parties(courts))
    events.extend(courts)
    decisions, parties = oversight.decisions(oversight.REGISTER, orgs)
    orgs.update(parties)
    events.extend(decisions)
    events.extend(checked_disclosures(orgs, docs))
    flows, issuers = listing_flow.events(listing_flow.BOOK)
    orgs.update(issuers)
    events.extend(flows)
    events.extend(reviewed(docs))
    events.extend(reviewed(docs, "supplement.json"))
    events.extend(reviewed(docs, "milestones.json"))
    events.extend(reviewed(docs, "capital_actions.json"))
    events.extend(reviewed(docs, "notice_reviews.json"))
    events.extend(reviewed(docs, "financing_reviews.json"))
    events.extend(reviewed(docs, "plan_reviews.json"))
    events.extend(reviewed(docs, "statement_reviews.json"))
    events.extend(reviewed(docs, "business_reviews.json"))
    events.extend(reviewed(docs, "partner_events.json"))
    events.extend(reviewed(docs, "operating_reviews.json"))
    events.extend(reviewed(docs, "debt_reviews.json"))
    events.extend(reviewed(docs, "acquisition_reviews.json"))
    events.extend(positions.reviewed(orgs, docs))
    events.extend(
        [x for x in old if x["level"] not in ("公告标题", "正文摘录") and not x["id"].startswith("pos")]
    )
    fund_archive(orgs, events)
    peers = {v.get("full"): k for k, v in orgs.items() if v.get("full") and v["kind"] == "listed"}
    for key, org in list(orgs.items()):
        if org["kind"] == "ipo" and org["name"] in peers:
            stock = peers[org["name"]]
            for r in events:
                if r["org"] == key:
                    r["org"] = stock
                    r["tags"] = ["ipo"]
            del orgs[key]
    # Display manager applications by submission date, even in the first baseline.
    # Never interpret a submission or a snapshot as an effective change.
    for code, m in orgs.items():
        if m.get("stale"):
            continue
        app = m.get("application")
        if not app or app["submitted"] < START:
            continue
        if any(
            x["org"] == code and x["kind"] != "产品备案" and x["date"] >= app["submitted"] for x in events
        ):
            continue
        events.append(
            dict(
                id="b" + m["mid"] + "-" + app["submitted"],
                org=code,
                date=app["submitted"],
                kind="变更申请",
                dateType="提交日",
                title=app["what"].replace(",", "、") + " · " + app["state"],
                body=app["seen"] + " 查见该状态。以申请提交日归档，未据此认定变更已生效。",
                level="公示字段",
                source="中基协",
                links=[[m["src"], "管理人公示 · 最近一次重大事项变更"]],
            )
        )
    events = prepare(issuer_bids.merge(events), docs, orgs)
    bidsources.enrich(events)
    excerpts = read(WORK / "excerpts.json", {})
    excerpts.update({x["id"]: x for x in old if x["level"] == "正文摘录" and x["id"] not in excerpts})
    cited = source_coverage(events, docs, excerpts)
    for key, org, date, title, url in docs.values():
        check(
            org in orgs and START <= date <= TODAY and valid_url(url) and len(title) <= 800,
            "无效公告 " + key,
        )
        if url.lower() in cited:
            continue
        kind = classify(title)
        if not kind:
            continue
        row = dict(
            id=key,
            org=org,
            date=date,
            title=title,
            kind=kind,
            level="公告标题",
            links=[[url, title]],
            source="披露易" if key.startswith("h") else "巨潮资讯",
        )
        if key in excerpts:
            info = excerpts[key]
            if info["title"] == title and info["links"][0][0] == url:
                row.update(level="正文摘录", body=info["body"], links=info["links"])
                if info.get("dates") and kind in {"权益分派", "股权激励", "限售解禁"}:
                    row.update(dates=info["dates"], dateType="披露日")
        events.append(row)
    rows = dedup(members.reconcile(events), orgs)
    for row in rows:
        connect(join(row), orgs[row["org"]])
        row["tags"] = categories(row, orgs[row["org"]])
    volumes = metrics(rows, orgs)
    check(len(rows) >= 700 and len(docs) >= 9000 and len(orgs) >= 400, "异常收缩，保留上一次发布")
    bymonth = defaultdict(list)
    raw = defaultdict(list)
    counts = Counter()
    recent = []
    monthcounts = {}
    for e in rows:
        bymonth[e["date"][:7]].append(e)
        if e["date"] >= shift(TODAY, -6):
            recent.append(e)
        counts.update(e["tags"])
    for d in sorted(docs.values(), key=lambda r: (r[2], r[0]), reverse=True):
        raw[d[2][:7]].append(d)
    stats = dict(
        total=len(rows),
        orgs=dict(Counter(m["kind"] for m in orgs.values() if not m.get("stale"))),
        archive=sum(1 for m in orgs.values() if m.get("stale")),
        docs=len(docs),
        recent=len(recent),
        topics=counts,
        levels=dict(Counter(r["level"] for r in rows)),
    )
    for k in sorted(set(bymonth) | set(raw), reverse=True):
        monthcounts[k] = [len(bymonth[k]), len(raw[k])]
    stamp = now()
    source_history(reports, base.get("reports", []))
    reading = read(WORK / "reading-log.json", base.get("reading", {}))
    ledger = progress.ledger(rows, reading.get("queue", {}), orgs)
    mentions = public_index(docs, rows, orgs, TODAY)
    products = custody.generate(rows, orgs)
    briefs.prepare(rows, products, orgs)
    boards = desks.indexes(rows, orgs)
    boards["maturities.json"] = maturities.build(TODAY)
    boards["underwriting.json"] = underwriting.build(TODAY)
    boards["partners.json"] = partners.build(docs, boards["board-listed.json"]["rows"])
    underwriting.attach(boards["partners.json"], boards["underwriting.json"], orgs)
    boards.update(opportunities.indexes(rows, orgs, boards["board-listed.json"], boards["partners.json"], TODAY))
    boards["signal-docs.json"] = signals.document_watch(
        docs,
        boards["board-listed.json"]["rows"],
        rows,
        TODAY,
        old_docs,
        read(DATA / "signal-docs.json", {}).get("late", {}),
    )
    boards["signals.json"] = signals.compile_signals(
        boards["board-listed.json"]["rows"],
        TODAY,
        read(DATA / "signals.json", []),
        read(DATA / "board-listed.json", {}).get("rows", []) if base.get("version", 1) < 20 else (),
        boards["partners.json"]["rows"],
    )
    idx = dict(
        version=24,
        workRevision=opportunities.revision(),
        briefRevision=briefs.revision(),
        mentions=mentions["summary"],
        reading=ledger,
        at=stamp,
        today=TODAY,
        stats=stats,
        months=monthcounts,
        volumes=volumes,
        lastGood=good,
        reports=reports,
    )
    for key in ("runs", "maintenance"):
        if key in base:
            idx[key] = base[key]
    bundle = {
        **boards,
        "index.json": idx,
        "mentions.json": mentions,
        "custody.json": products,
        "orgs.json": orgs,
        "recent.json": recent,
        "bids.json": [e for e in rows if "tender" in e["tags"]],
        "editions.json": read(DATA / "editions.json"),
    }
    for k in monthcounts:
        bundle["events-" + k + ".json"] = bymonth[k]
        bundle["docs-" + k + ".json"] = raw[k]
    for name, obj in bundle.items():
        hit = BLOCK.search(json.dumps(obj, ensure_ascii=False))
        check(not hit, "请核对发布字段 " + name + " " + (hit.group()[:5] if hit else ""))
    for name, obj in bundle.items():
        if name != "index.json":
            write(DATA / name, obj)
    idx["revisions"] = data_revisions(DATA)
    write(DATA / "index.json", idx)
    print("发布数据", json.dumps(stats, ensure_ascii=False))
    print("目录索引", len(docs), "近七日", len(recent), "数据文件", len(bundle))


if __name__ == "__main__":
    build()
