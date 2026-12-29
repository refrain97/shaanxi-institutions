"""Exit non-zero rather than publishing a truncated or unsafe snapshot."""

import datetime as dt
import re
from collections import Counter
from urllib.parse import urlsplit

from . import (
    briefs,
    custody,
    desks,
    partners,
    signals,
    dockets,
    issuer_bids,
    listing_flow,
    mandates,
    maturities,
    opportunities,
    oversight,
    positions,
    progress,
    underwriting,
)
from .base import AMAC, DATA, ROOT, check, data_revisions, month_rows, read, shift
from .build import BLOCK, CHANNELS, ORDER, reviewed, urgency, valid_url
from .incentives import plan_story
from .portfolio import (
    DISCLOSURES,
    FOLLOWUPS,
    REGISTERS,
    check_anchor,
    check_funding,
    report_notes,
)
from .references import public_index
from .tracks import (
    ACTION_FILES,
    ALSO_COVERS,
    EVIDENCE,
    FINANCING_FILES,
    PLAN_FILES,
    PLAN_RELATED,
)


def verify_subscription(row):
    obj = row["subscription"]
    # The two published amounts in the JIUXING result differ by less than a
    # share. Never reconstruct the reported cash from a rounded unit price.
    difference = row.get("differenceFen", 0)
    if "differenceFen" in row:
        check(
            row["id"] == "nqjx0313"
            and row["ticker"] == "874949.NQ"
            and type(difference) is int
            and difference == 2945
            and obj == {"priceFen": 4595, "quantity": 544069, "cashFen": 2500000000}
            and "29.45 元" in row["body"],
            "公告金额差异缺少复核",
        )
    check(
        set(obj) == {"priceFen", "cashFen", "quantity"}
        and all(type(n) is int and 0 < n < 2**53 for n in obj.values())
        and obj["quantity"] * obj["priceFen"] + difference == obj["cashFen"],
        "认购股数、单价和金额不符",
    )
    check(
        row.get("product")
        and not row.get("shares")
        and not row.get("allocation")
        and row.get("source") == "全国股转系统"
        and row["ticker"].endswith(".NQ")
        and (row["kind"], row["stage"])
        in {("认购方案", "修订方案"), ("基金下投", "已缴足认购款"), ("基金下投", "认购完成")},
        "认购计划和实缴需分列",
    )
    if row["kind"] == "基金下投":
        check(
            "认购结果" in row["links"][0][1]
            and any(("缴足" in label or "完成认购" in label) for _, label in row["dates"]),
            "缺少结果公告或缴款日期",
        )


def reviewed_coverage(events, docs, version=14, orgs=None):
    """A selected docket, transaction or source must not silently vanish on refresh."""
    by_id = {r["id"]: r for r in events}
    records = reviewed(docs)
    registers = REGISTERS[: max(0, version - 5)]
    if version >= 19:
        records += reviewed(docs, "business_reviews.json")
    if version >= 20:
        records += reviewed(docs, "partner_events.json")
    if version >= 22:
        records += reviewed(docs, "operating_reviews.json")
    if version >= 23:
        records += reviewed(docs, "debt_reviews.json")
    if version >= 24:
        records += reviewed(docs, "acquisition_reviews.json")
    if version >= 16:
        records += reviewed(docs, "statement_reviews.json")
    if version >= 14:
        records += reviewed(docs, "plan_reviews.json")
        orgs = orgs or read(DATA / "orgs.json")
    if version >= 11:
        records += reviewed(docs, "financing_reviews.json")
    if version >= 9:
        records += reviewed(docs, "notice_reviews.json")
    if version >= 8:
        records += reviewed(docs, "capital_actions.json")
        notes = list(report_notes(docs, version))
        check(
            {e["id"] for e in events if e.get("reportId")} == {e["id"] for e in notes}, "独立投资附注遗漏"
        )
        for note in notes:
            ident = note["id"]
            actual = by_id[ident]
            check(
                all(actual.get(k) == v for k, v in note.items() if k not in {"tags", "links"}),
                "关联基金或附注内容不符 " + ident,
            )
            check(
                set(note["tags"]) <= set(actual["tags"])
                and all(item in actual["links"] for item in note["links"]),
                "报告与公示出处缺失 " + ident,
            )
            check(
                note["reportId"] in by_id and by_id[note["reportId"]]["links"][0][0] == note["links"][0][0],
                "财报主记录丢失 " + ident,
            )
    if version >= 7:
        records += reviewed(docs, "milestones.json")
    if version >= 6:
        records += reviewed(docs, "supplement.json")
        check(
            all(
                "ct" + key in by_id
                for key, v in dockets.KNOWN.items()
                if version >= v.get("sinceVersion", 6)
            ),
            "法院公示遗漏",
        )
        check(
            all(
                "rc" + key in by_id for key, entry in oversight.REGISTER.items() if not entry.get("company")
            ),
            "监管文书遗漏",
        )
        check(all("fc" + key in by_id for key in listing_flow.BOOK), "境外上市备案附件遗漏")
    for index, register in enumerate(registers):
        for item in register["events"]:
            entry = by_id.get(item["id"])
            # A later cross-check can correct a summary without changing its
            # sources or the validation rules for older snapshots.
            expected = item.copy()
            if register is FOLLOWUPS and re.fullmatch(r"[hc]\d+", item["id"]):
                origin = docs.get(item["id"])
                check(
                    origin
                    and origin[1:] == [item["org"], item["date"], item["links"][0][1], item["links"][0][0]],
                    "新增上市进展与公告原始目录不一致",
                )
            for later in registers[index + 1 :]:
                review = later["updates"].get(item["id"], {})
                if "body" in review:
                    check(review["expected"] == item["links"][0][0], "更正与原始文件不符")
                    expected["body"] = review["body"]
            check(
                entry
                and all(
                    entry.get(field) == expected[field]
                    for field in ("date", "org", "title", "kind", "body")
                )
                and all(link in entry["links"] for link in item["links"]),
                "投融资出处或摘要不一致 " + item["id"],
            )
            if version >= 9 and item.get("ticker", "").endswith(".NQ"):
                check(
                    all(
                        entry.get(key) == item.get(key)
                        for key in (
                            "stage",
                            "target",
                            "ticker",
                            "dates",
                            "story",
                            "subscription",
                            "differenceFen",
                "biz",
                            "source",
                        )
                    )
                    and (
                        entry.get("product")
                        or entry.get("participants")
                        or entry["kind"] in ("挂牌融资", "股东名册核对")
                    )
                    and entry["source"] == "全国股转系统",
                    "股转发行结果、日期或关联基金不符",
                )
        for event_id, update in register["updates"].items():
            entry = by_id.get(event_id, {})
            check(
                entry and update["expected"] in entry["links"][0][0],
                "融资原始出处不一致 " + event_id,
            )
            check(
                all(
                    (
                        set(value) <= set(entry.get(field, []))
                        if field in {"related", "tags"}
                        else entry.get(field) == value
                    )
                    for field, value in update.items()
                    if field not in {"links", "expected", "attach", "page"}
                ),
                "历史融资关联不完整 " + event_id,
            )
            if "attach" in update:
                check(
                    entry.get("product", {}).get("number") == update["attach"], "关联公示缺失 " + event_id
                )
            if "page" in update:
                check(entry["links"][0][2:] == [update["page"]], "引用页数变化 " + event_id)
            check(all(link in entry["links"] for link in update.get("links", [])), "融资关联缺少出处")
    for expected in records:
        key = expected["id"]
        actual = by_id.get(key)
        if version >= 14 and expected["kind"] == "股权激励":
            expected["story"] = plan_story(expected, orgs[expected["org"]]["name"])
        check(actual and actual["links"][0] == expected["links"][0], "核读公告或原文页码缺失 " + key)
        if version >= 6:
            check(all(link in actual["links"] for link in expected["links"]), "遗漏配套出处 " + key)
        for register in registers:
            update = register["updates"].get(key, {})
            # An additional issuer can establish that two disclosures concern one transaction.
            if update.get("story"):
                expected["story"] = update["story"]
        check(all(actual.get(k) == v for k, v in expected.items() if k != "links"), "核读字段被覆盖 " + key)
    pending_additions = set(read(ROOT / "collector/supplement.json")) if version < 6 else set()
    files = EVIDENCE | (FINANCING_FILES if version >= 7 else {}) | (ACTION_FILES if version >= 8 else {})
    if version >= 14:
        files |= PLAN_FILES
    for primary, extra in files.items():
        if primary in pending_additions:
            continue
        event = by_id[primary]
        for key in extra:
            _, org, date, _, url = docs[key]
            check(
                key not in by_id
                and (org, date) == (event["org"], event["date"])
                and url.lower() in {x[0].lower() for x in event["links"]},
                "同一事项的配套文件重复或错漏 " + key,
            )
    check(
        {x["id"]: x["alsoCovers"] for x in events if x.get("alsoCovers")}
        == (ALSO_COVERS | (PLAN_RELATED if version >= 14 else {})),
        "跨事项披露与核读记录不一致",
    )


def verify_bid_index(records, events):
    expected = sorted((e for e in events if "tender" in e["tags"]), key=urgency, reverse=True)
    check(records == expected, "证券招标清单与月度公告不一致")


def verify():
    site = ROOT / "site"
    check(
        {p.name for p in site.iterdir()}
        == {
            "index.html",
            "mark.svg",
            "changan.svg",
            "style.css",
            "app.js",
            "desks.js",
            "desks.css",
            "reader.js",
            "reader.css",
            "inbox.js",
            "partners.js",
            "business.css",
            "opportunities.js",
            "gold.css",
            "cover.webp",
            "data",
        },
        "网页目录包含额外文件或缺少资源",
    )
    idx = read(DATA / "index.json")
    orgs = read(DATA / "orgs.json")
    events = list(month_rows("events"))
    docs = list(month_rows("docs"))
    date = idx["today"]
    files = {"orgs.json", "recent.json", "index.json", "editions.json"}
    if idx.get("version", 1) >= 23:
        files.add("underwriting.json")
        underwriting.validate_book(read(DATA / "underwriting.json"), date)
    if idx.get("version", 1) >= 21:
        files.add("maturities.json")
        maturities.validate_book(read(DATA / "maturities.json"), date)
        check(re.fullmatch("[0-9a-f]{16}", idx.get("workRevision", "")), "缺少业务进度版本")
        if idx["workRevision"] == opportunities.revision():
            work = opportunities.indexes(
                events, orgs, read(DATA / "board-listed.json"), read(DATA / "partners.json"), date
            )
            for name, expected in work.items():
                files.add(name)
                check(read(DATA / name) == expected, "业务进度与公开证据不符 " + name)
        else:
            files.add("morning.json")
            files.update(
                name + ".json" for name in idx["revisions"] if re.fullmatch("work-20[0-9]{2}", name)
            )
    if idx.get("version", 1) >= 20:
        files.update({"partners.json", "signals.json", "signal-docs.json"})
        published = read(DATA / "partners.json")
        board = read(DATA / "board-listed.json")["rows"]
        source_rows = {r[0]: r for r in docs}
        partners.verify(published, source_rows, board, idx["version"], orgs)
        signals.verify_signals(read(DATA / "signals.json"), board, date, published["rows"])
        aliases = read(DATA / "signal-docs.json")
        check(
            aliases == signals.document_watch(source_rows, board, events, date, source_rows, aliases["late"]),
            "关键词提醒目录错位",
        )
    if idx.get("version", 1) >= 19:
        for name, expected in desks.indexes(events, orgs, verify=True).items():
            files.add(name)
            check(read(DATA / name) == expected, "业务视图与月度记录不符 " + name)
    if idx.get("version", 1) >= 17:
        files.add("bids.json")
        verify_bid_index(read(DATA / "bids.json"), events)
    if idx.get("version", 1) >= 18 and idx.get("briefRevision") == briefs.revision():
        by_id = {e["id"]: e for e in events}
        for row in issuer_bids.reviewed():
            check(
                all(by_id.get(row["id"], {}).get(k) == v for k, v in row.items() if k != "links")
                and all(link in by_id[row["id"]]["links"] for link in row["links"]),
                "招标核读与来源不符 " + row["id"],
            )
    if idx.get("version", 1) >= 5:
        files.add("custody.json")
        custody.validate(read(DATA / "custody.json"), events, orgs, idx["volumes"], date)
    current_briefs = idx.get("briefRevision") == briefs.revision()
    if idx.get("version", 1) >= 15:
        check(re.fullmatch("[0-9a-f]{16}", idx.get("briefRevision", "")), "缺少业务要点版本")
        if current_briefs:
            briefs.prepare(events, read(DATA / "custody.json"), orgs, verify=True)
        else:
            briefs.validate_saved(events)
    if idx.get("version", 1) >= 8:
        files.add("mentions.json")
        proof = public_index({d[0]: d for d in docs}, events, orgs, date, idx["version"])
        check(
            idx["mentions"] == proof["summary"] and read(DATA / "mentions.json") == proof,
            "原文基金提及索引与核验结果不符",
        )
    if idx.get("version", 1) >= 6:
        progress.verify(idx["reading"], events, orgs, date)
    files.update(f"{k}-{m}.json" for m in idx["months"] for k in ["events", "docs"])
    check(files == {p.name for p in DATA.iterdir()}, "月度文件缺失或包含额外文件")
    if idx.get("version", 1) >= 13:
        check(idx.get("revisions") == data_revisions(DATA), "月度或专题数据与发布索引版本不一致")
    for p in site.rglob("*"):
        check(not p.is_symlink(), "不可发布外部目录")
        if p == site / "cover.webp":
            content = p.read_bytes()
            check(
                content[:4] == b"RIFF"
                and content[8:12] == b"WEBP"
                and len(content) < 600000
                and b"EXIF" not in content,
                "封面非网页图片或含设备元数据",
            )
        elif p.is_file():
            check(not BLOCK.search(p.read_text("utf-8")), "发现需检查的字段 " + p.name)
    for key, v in orgs.items():
        check(re.fullmatch(r"[A-Za-z0-9_.-]+", key) and v["name"], "机构身份")
        check(
            set(v)
            <= {
                "name",
                "kind",
                "scope",
                "src",
                "asof",
                "code",
                "mid",
                "registered",
                "detailAsOf",
                "application",
                "full",
                "alias",
                "stale",
                "note",
            },
            "未授权的机构字段",
        )
        if v.get("src"):
            check(valid_url(v["src"]), "机构来源 " + key)
        if key.startswith("member"):
            check(
                key == "member" + v["mid"]
                and v["kind"] == "pe"
                and re.fullmatch("[A-Z]{2}[0-9]{8,14}", v["code"])
                and v["src"] == AMAC + "res/pof/member/" + v["mid"] + ".html",
                "券商私募子公司身份",
            )
        elif v["kind"] in ("sec", "pe"):
            check(
                key == v["code"]
                and re.fullmatch("P[0-9]+", key)
                and v["src"].endswith("/" + v["mid"] + ".html"),
                "管理人身份",
            )
    check(len({r[0] for r in docs}) == len(docs) == idx["stats"]["docs"], "公告编号或数量异常")
    for i, k, d, t, url in docs:
        check(k in orgs and d <= date and t and valid_url(url), "无效原始公告")
        check(
            (orgs[k]["kind"] == "listed")
            and urlsplit(url).hostname in ("static.cninfo.com.cn", "www1.hkexnews.hk"),
            "非交易所公告",
        )
        check((i[0] == "h" and k.endswith("HK")) or (i[0] == "c" and i[1:] in url), "公告代码和来源不一致")
    check(len({x["id"] for x in events}) == len(events) == idx["stats"]["total"], "动态编号或总数异常")
    for r in events:
        check(
            set(r)
            <= {
                "id",
                "org",
                "date",
                "kind",
                "title",
                "body",
                "level",
                "source",
                "links",
                *briefs.FIELDS,
                "stage",
                "funding",
                "service",
                "story",
                "alsoCovers",
                "tags",
                "number",
                "custodian",
                "dateType",
                "method",
                "steps",
                "ticker",
                "dates",
                "product",
                "productRole",
                "target",
                "related",
                "shares",
                "allocation",
                "priceFen",
                "ipo",
                "plan",
                "recordDate",
                "unrestricted",
                "participants",
                "reportId",
                "subscription",
                "differenceFen",
                "biz",
            },
            "动态异常字段",
        )
        check_anchor(r, orgs, idx.get("version", 1))
        if idx.get("version", 1) >= 12:
            check_funding(r)
        check(all(k in orgs and k != r["org"] for k in r.get("related", [])), "关联机构不存在")
        for when, label in r.get("dates", []):
            check(dt.date.fromisoformat(when) and label, "无效的披露日程")
        if r.get("ticker"):
            if r["ticker"].endswith(".NQ"):
                check(
                    re.fullmatch(r"\d{6}\.NQ", r["ticker"])
                    and r.get("source") == "全国股转系统"
                    and r["links"][0][0].startswith(
                        "https://www.neeq.com.cn/disclosure/" + r["date"][:4] + "/" + r["date"] + "/"
                    )
                    and (
                        "listed" not in r["tags"]
                        or (orgs[r["org"]]["kind"] == "listed" and r["kind"] == "股东名册核对")
                    ),
                    "挂牌公司公告代码或地址错误",
                )
            else:
                check(re.fullmatch(r"\d{4,6}\.(SH|SZ|HK|BJ)", r["ticker"]), "项目证券代码错误")
        if "subscription" in r or "differenceFen" in r:
            verify_subscription(r)
        if "priceFen" in r:
            check(r["kind"] == "定增获配" and r.get("allocation"), "定增发行价分类错误")
        check(r["org"] in orgs and r["date"] <= date and dt.date.fromisoformat(r["date"]), "主体或日期")
        if idx.get("version", 1) >= 15:
            if r["kind"] == "金融招采":
                check(
                    "tender" in r["tags"]
                    and r.get("service")
                    and (not current_briefs or r["service"] == mandates.service(r["title"])),
                    "招采缺少明确证券服务 " + r["id"],
                )
            else:
                check("tender" not in r["tags"] and "service" not in r, "非招采条目混入招标")
        check(
            r["level"] in ORDER and r["title"] and r["tags"] and set(r["tags"]) <= set(CHANNELS),
            "事件或栏目错误",
        )
        check(r["links"] and all(valid_url(x[0]) and len(x) in (2, 3) for x in r["links"]), "来源字段错误")
    for m, counts in idx["months"].items():
        check(re.fullmatch(r"20\d\d-\d\d", m), "月份错误")
        check(
            [sum(x["date"].startswith(m) for x in events), sum(x[2].startswith(m) for x in docs)] == counts,
            "月统计不符",
        )
    recent = read(DATA / "recent.json")
    check(len(recent) == idx["stats"]["recent"], "七日计数错误")
    check(Counter(r["level"] for r in events) == idx["stats"]["levels"], "资料类型计数错误")
    check(Counter(t for r in events for t in r["tags"]) == idx["stats"]["topics"], "栏目计数错误")
    if idx.get("version", 1) >= 4:
        reviewed_coverage(events, {row[0]: row for row in docs}, idx["version"], orgs)
    if idx.get("version", 1) >= 3:
        proof = {r["id"]: r for r in positions.reviewed(orgs, {d[0]: d for d in docs}, idx["version"])}
        seen = {r["id"]: r for r in events if r["kind"] in positions.KINDS or r.get("shares")}
        check(seen.keys() == proof.keys(), "定增、持股来源数量变化")
        for key, r in seen.items():
            check(
                all(
                    r.get(field) == proof[key].get(field)
                    for field in (
                        "shares",
                        "allocation",
                        "priceFen",
                        "ipo",
                        "plan",
                        "recordDate",
                        "unrestricted",
                        "org",
                        "ticker",
                        "date",
                        "product",
                        "links",
                        "kind",
                        "body",
                        "title",
                        "target",
                    )
                ),
                "上市公司原文和持股、获配数据不符",
            )
        rounds = set(DISCLOSURES["rounds"])
        for register in REGISTERS[: max(0, idx["version"] - 5)]:
            rounds.update(register["rounds"])
        check(
            {r["id"] for r in events if r.get("participants") and r["kind"] != listing_flow.KIND} == rounds,
            "项目与参与基金关联缺失",
        )
        products_by_no = {r["number"]: r for r in events if r["kind"] in ("产品备案", "陕西关联备案")}
        for r in events:
            for ref in r.get("participants", []) + ([r["product"]] if r.get("product") else []):
                if ref["filed"] >= "2026-01-01":
                    filing = products_by_no[ref["number"]]
                    check(
                        filing["org"] == ref["manager"]
                        and filing["date"] == ref["filed"]
                        and filing["links"][0][0] == ref["url"],
                        "项目公示与备案未对应",
                    )
    if idx.get("version", 1) >= 2:
        from .build import metrics

        counts = Counter(e["story"] for e in events if e.get("story"))
        stories = {(e["org"], e["story"]) for e in events if e.get("story")}
        for e in events:
            if e.get("alsoCovers"):
                check(
                    e.get("story")
                    and e["story"] != e["alsoCovers"]
                    and (e["org"], e["alsoCovers"]) in stories,
                    "跨事项公告缺少对应主体或独立事项",
                )
        check(
            all((counts.get(e.get("story"), 0) or 1) == e.get("steps", 1) for e in events),
            "时间线未闭合",
        )
        check(metrics(events, orgs) == idx["volumes"], "月历计数不符")
        products = [e for e in events if e["kind"] == "产品备案"]
        extra = [e for e in events if e["kind"] == "陕西关联备案"]
        check(
            all(e["org"].startswith("regional") and e["dateType"] == "备案日" for e in extra),
            "专题产品口径异常",
        )
        check(len({x["number"] for x in products + extra}) == len(products + extra), "协会各栏目产品重复")
        check(len({e["number"] for e in products}) == len(products), "产品备案重复")
        check(
            all(orgs[e["org"]]["kind"] in ("sec", "pe") and e["dateType"] == "备案日" for e in products),
            "产品口径异常",
        )
        check(all(e["kind"] != "基金下投" or "pe" in e["tags"] for e in events), "投资归属异常")
        check(len(events) == sum(1 for e in events if e["date"] >= "2026-01-01"), "起始日异常")
    check(
        recent == sorted([r for r in events if r["date"] >= shift(date, -6)], key=urgency, reverse=True),
        "近七日不是相同事件的投影",
    )
    check(
        all(
            valid_url(url) and urlsplit(url).hostname in ("refrain97.github.io", "github.com")
            for _, _, url in read(DATA / "editions.json")
        ),
        "日报归档入口错误",
    )
    check(
        idx["stats"]["orgs"] == dict(Counter(v["kind"] for v in orgs.values() if not v.get("stale"))),
        "名录计数变化",
    )
    print(
        "已核对机构、事件、原文、月统计、发布范围及七日视图。",
        len(orgs),
        len(events),
        len(docs),
        len(recent),
    )


if __name__ == "__main__":
    verify()
