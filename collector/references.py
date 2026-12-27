"""On-demand search for registered fund names in the full text of issuer filings.

Only public identifiers, matching pages and a small fixed set of labels leave the
reader. A mention is not evidence of an investment. This module never publishes.
"""

import json
import re
import subprocess
import sys
import time
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

from .base import (
    DATA,
    ROOT,
    TODAY,
    WORK,
    check,
    clean,
    day,
    digest,
    grab,
    month_rows,
    now,
    previous,
    read,
    write,
)

KINDS = {
    "定期报告",
    "业绩公告",
    "金融投资",
    "并购重组",
    "对外投资",
    "股权增资",
    "资产交易",
    "股权融资",
    "控制权变化",
    "股权与资产划转",
    "减持",
    "增持",
    "股份转让",
    "限售解禁",
    "持股变动",
    "一致行动关系",
}
DETAILS = re.compile(
    "招股说明书|发行情况报告书|股份上市公告书|发行结果暨|募集说明书[（(]注册稿|发行人及保荐机构.*回复|参与设立|私募基金|投资合伙企业"
    r"|前(?:十|10|十[位大])名?.{0,15}股东|股东名册|认购对象|战略配售|股权.{0,18}交割|招股章程"
    r"|产业基金|股权基金|创业投资|入伙|退伙|持股(?:数量|比例)?.{0,14}触及|签订.{0,12}投资协议|转让.{0,28}股份"
)
# Other documents can contain a shareholder register or a fund in an annex.
# These expand the private review queue only. Public event tags still come
# from the issuer disclosure and the separate verification step.
RELATED = re.compile(
    r"关联交易|私募|有限合伙|股权投资|资金占用|关联方|股份冻结|资产重组|重大合同|清偿|控股权|债转股|控股子公司"
    r"|股东名单|投资人|财务资助|权益变动|股份[增变转]|认购|分拆|资产置换|定向发行|基金管理|受益权|财务报表附注"
    r"|基金份额|年报问询函的回复|年度审计报告|年度财务报告|(?:股東|主要股东).{0,12}(?:權益|持股)|關連交易"
    r"|申报稿|详式权益变动|股权激励计划|资产出售|诉讼|重整计划|更换有限合伙人"
)
MORE = {
    "股份质押",
    "股份回购",
    "诉讼仲裁",
    "债务融资",
    "司法处置与冻结",
    "可转债发行",
    "可转债进展",
    "金融服务协议",
    "破产重整",
    "预重整",
    "金融债务逾期",
    "清算注销",
    "股权回购",
    "股份合并",
    "现金管理",
}
EXCLUDE = re.compile(
    "摘要|保荐书|独立财务顾问|审计报告|核查意见|声明|律师|承诺函|会计师|更正说明|提示性公告.*招股"
)
LABELS = (
    "已完成出资",
    "对外投资",
    "新增投资",
    "实缴",
    "认缴",
    "投资款",
    "出资额",
    "出资比例",
    "持股比例",
    "结构化主体",
    "股权转让",
    "获配",
    "股东",
    "关联方",
    "释义",
)
LIMIT = 800


def linked_evidence(events, rows):
    """Link only a checked product and its exact PDF, never a shared name or ticker."""
    pairs = {(r[4], r[5]): r[0] + "/" + r[5] for r in rows}
    linked = defaultdict(dict)
    for event in events:
        if event.get("level") != "原文核读":
            continue
        people = [*event.get("participants", [])]
        if event.get("product"):
            people.append(event["product"])
        for product in people:
            for source in event.get("links", []):
                pair = pairs.get((source[0], product["number"]))
                if not pair or len(source) < 3 or not source[2]:
                    continue
                role = product.get("role") or event.get("productRole") or event.get("stage", "")
                if event.get("recordDate") and event.get("shares"):
                    scope = "无限售" if event.get("unrestricted") else ""
                    role = f"{event['recordDate']} · {scope}{event['shares']:,} 股"
                elif event.get("shares") and event.get("allocation"):
                    role = f"{event['shares']:,} 股 · {event['allocation']} 元"
                item = dict(id=event["id"], kind=event["kind"], role=role, at=event["date"])
                linked[pair][event["id"]] = item
    return {
        pair: sorted(items.values(), key=lambda e: (e["at"], e["id"]), reverse=True)
        for pair, items in linked.items()
    }


def public_index(docs, events, orgs, date, version=11):
    """Rejoin reviewed page numbers to the published directory and verified fund details.

    The index is independent of the event ledger. It is safe to include a mention
    before a fund's eventual filing, provided the UI shows both dates separately.
    """
    from .portfolio import ANCHORS, product, same_manager

    proof = read(ROOT / "collector" / ("fund_mentions.json" if version >= 11 else "fund_mentions_v8.json"))
    filers = {e["number"]: e for e in events if e["kind"] in {"产品备案", "陕西关联备案"}}
    primary = {}
    for event in events:
        if not event.get("reportId") and not event.get("shares"):
            primary.setdefault((event["org"], event["links"][0][0]), event["id"])
    check(
        proof["checked"] <= date and 0 < len(proof["matches"]) <= proof["scanned"] <= proof["pages"],
        "全称检索统计异常",
    )
    funds = {}
    rows = []
    for ident, (fingerprint, matches) in proof["matches"].items():
        check(
            ident in docs and digest(*docs[ident]) == fingerprint and matches, "检索公告目录变化 " + ident
        )
        _, stock, posted, title, url = docs[ident]
        check(posted <= proof["checked"] and orgs[stock]["kind"] == "listed", "公告来源日期或证券错误")
        entry = primary.get((stock, url), "")
        for number, pages in matches.items():
            check(
                pages
                and pages == sorted(set(pages))
                and all(type(p) is int and 0 < p <= LIMIT for p in pages),
                "基金提及页码错误",
            )
            if number not in funds:
                if number in ANCHORS:
                    ref = product(number)
                    check(same_manager(ref, orgs, ("pe", "sec")), "提及产品关联身份不一致")
                else:
                    check(number in filers, "基金公示缺失 " + number)
                    row = filers[number]
                    ref = dict(
                        number=number,
                        name=row["title"],
                        manager=row["org"],
                        filed=row["date"],
                        url=row["links"][0][0],
                    )
                check(ref["filed"] <= date and ref["manager"] in orgs, "基金所属机构未列入目录")
                funds[number] = ref
            rows.append([ident, stock, posted, title, url, number, pages, entry])
    unique = make_index({n: f["name"] for n, f in funds.items()})
    check(len(unique) == len(funds) <= proof["names"], "多个产品共用名称，需另核")
    rows.sort(key=lambda r: (r[2], r[0], r[5]), reverse=True)
    summary = {k: proof[k] for k in ("checked", "scanned", "pages", "names")}
    summary.update(count=len(rows), documents=len(proof["matches"]), products=len(funds))
    out = dict(summary=summary, funds=funds, rows=rows)
    if version >= 11:
        if extra := proof.get("supplement"):
            register = read(ROOT / "collector/supplemental_register.json")
            scanned = set(extra["documents"])
            check(
                scanned
                and len(scanned) == len(extra["documents"])
                and scanned <= set(proof["matches"])
                and scanned == set(register).intersection(proof["matches"])
                and 0 < len(scanned) <= extra["count"] == len(register) < summary["scanned"]
                and 0 <= extra["unclear"] <= extra["ocr"] <= extra["pages"] < summary["pages"]
                and all(digest(*docs[item]) == register[item] for item in register if item in docs)
                and set(register) <= set(docs),
                "补读公告或图像识别统计异常",
            )
            out["images"] = sorted(scanned)
            summary["supplement"] = {k: extra[k] for k in ("count", "pages", "ocr", "unclear")}
        out["evidence"] = linked_evidence(events, rows)
        summary["linked"] = len(out["evidence"])
    return out


def key(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def scan_kind(title):
    from .reading import RULES
    from .topics import classify

    kind = classify(title)
    if kind in KINDS or kind in MORE:
        return kind if kind in RULES else "股权融资"
    if DETAILS.search(title) and not EXCLUDE.search(title):
        return "股权融资"
    if RELATED.search(title) and not re.search(
        "承诺函|签字页|提示性公告.*招股|律师声明|独立董事意见|授权委托书|管理办法|会议通知|议事规则|审计委员会履职",
        title,
    ):
        return "股权融资"
    return ""


def make_index(names):
    """Reject ambiguous names. Require a complete legal name including its suffix."""
    buckets = defaultdict(set)
    for no, name in names.items():
        text = key(name)
        if len(text) >= 8 and re.fullmatch(r"[A-Za-z0-9]{4,12}", no):
            buckets[text].add(no)
    return {s: next(iter(ids)) for s, ids in buckets.items() if len(ids) == 1}


def locate(texts, names):
    """Only a page with a full, unique name can enter the manual review queue."""
    # Group by the first two characters to keep page scanning bounded.
    blocks = defaultdict(dict)
    for name, number in names.items():
        blocks[name[:2]][name] = number
    initials = set(name[0] for name in blocks)
    matched = defaultdict(list)
    seen = chars = 0
    for i, raw in enumerate(texts, 1):
        seen = i
        text = key(raw)
        chars += len(text)
        if not text:
            continue
        positions = {text[n : n + 2] for n, c in enumerate(text) if c in initials}
        for start in sorted(positions & blocks.keys()):
            for name, no in blocks[start].items():
                if name not in text:
                    continue
                # Search terms aid review, never serve as a role or transaction date.
                at = text.index(name)
                nearby = text[max(0, at - 180) : at + len(name) + 180]
                matched[no].append([i, [word for word in LABELS if word in nearby]])
    check(chars >= 100, "无文本层")
    return dict(pages=seen, funds=dict(matched))


def pdf_check(data, names, *, board=False):
    import pymupdf

    from .board import text_layers

    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    with pymupdf.open(stream=data, filetype="pdf") as document:
        check(not document.needs_pass and 0 < document.page_count <= LIMIT, "加密或页数过多")

        regional = []

        def pages():
            for number, p in enumerate(document, 1):
                edge = max(p.rect.width, p.rect.height)
                check(0 < edge <= 6000 and not p.rect.is_empty, "页面尺寸异常")
                if edge <= 4000:
                    text, hit = text_layers(p)
                    if board and hit:
                        regional.append(number)
                    yield text
                    continue
                # A large foldout or scan can have a small or empty text layer.
                # Skip layout sorting for these pages. Never rasterise the sheet.
                yield p.get_text("text", sort=edge <= 4000)[:26000]

        out = locate(pages(), names)
        if board and regional:
            out["regional"] = regional
        return out


def regular_catalog(manager):
    from .funds import FUND, paged

    records = paged("fund", {"keywordCode": manager["code"]})
    refs = {}
    for r in records:
        ids = {str(x.get("managerId")) for x in r.get("managersInfo", [])}
        if manager["mid"] not in ids and (
            ids or not r.get("managerUrl", "").endswith("/" + manager["mid"] + ".html")
        ):
            continue
        code = clean(r.get("fundNo"))
        if not r.get("putOnRecordDate") or not re.fullmatch("[A-Za-z0-9]{4,12}", code):
            continue
        stamp = day(r["putOnRecordDate"])
        if stamp <= TODAY and r.get("fundName") and str(r["id"]).isdigit():
            check(code not in refs, "公示基金编号重复")
            refs[code] = [clean(r["fundName"]), manager["code"], stamp, FUND + str(r["id"]) + ".html"]
    return refs


def catalog():
    from .portfolio import ANCHORS, product
    from .recovery import failed_then_retry

    by_number = {}
    ambiguous = set()

    def add(no, rec):
        prior = by_number.get(no)
        if prior and (key(prior[0]) != key(rec[0]) or prior[1:] != rec[1:]):
            ambiguous.add(no)
        else:
            by_number[no] = rec

    for no, f in ANCHORS.items():
        add(no, [f[0], f[1], f[3], product(no)["url"]])
    for event in month_rows("events"):
        if event["kind"] in {"产品备案", "陕西关联备案"}:
            add(event["number"], [event["title"], event["org"], event["date"], event["links"][0][0]])
    people = [
        m
        for m in read(DATA / "orgs.json").values()
        if m["kind"] in ("pe", "sec") and not m.get("stale") and m["code"].startswith("P")
    ]
    complete, failed, retried = failed_then_retry(people, regular_catalog)
    for group in complete.values():
        for no, record in group.items():
            add(no, record)
    for no in ambiguous:
        by_number.pop(no, None)
    names = make_index({no: entry[0] for no, entry in by_number.items()})
    status = dict(
        managers=len(people),
        done=len(complete),
        failed=sorted(failed),
        retried=len(retried),
        uniqueNames=len(names),
        excluded=len(ambiguous),
    )
    return names, by_number, status


def inspect_doc(document, start, board=False, market=False):
    from .recovery import retryable

    if market:
        from .offerings import trusted
    elif board:
        from .board import trusted
    else:
        from .scan import trusted

    if time.monotonic() - start > 3000:
        return dict(error="下批复核")
    check(trusted(document), "公告链接未通过校验")
    try:
        data = grab(document[4], limit=48_000_000, tries=2, timeout=(8, 25))
        if not data.startswith(b"%PDF-"):
            return dict(error="未取到原文")
        result = subprocess.run(
            [sys.executable, "-m", "collector.references", "--placement" if board or market else "--read"],
            cwd=ROOT,
            input=data,
            check=True,
            timeout=55,
            capture_output=True,
        )
        return json.loads(result.stdout)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        return dict(error=type(exc).__name__, retry=retryable(exc))


def review(*, board=False, market=""):
    """Search long filings on the temporary cloud runner without saving any PDF."""
    start = time.monotonic()
    names, proofs, status = catalog()
    check(names, "暂无可供复核的基金公示")
    write(WORK / "names.json", names)
    if market:
        from . import offerings

        check(market in {"offers", "prospectus"} and not board, "仅能选择一个复核范围")
        docs = offerings.prospectuses() if market == "prospectus" else offerings.queue()
    elif board:
        from .board import queue

        docs = queue()
    else:
        docs = [r + [kind] for r in month_rows("docs") if (kind := scan_kind(r[3]))]
    print("产品及文档", status["uniqueNames"], len(docs), flush=True)
    attempts = 0
    results = {}
    for turn in range(2):
        todo = [r for r in docs if not turn or results.get(r[0], {}).get("retry")]
        if not todo or time.monotonic() - start > 3000:
            break
        if turn:
            attempts = len(todo)
        with ThreadPoolExecutor(2) as pool:
            jobs = {pool.submit(inspect_doc, r, start, board, bool(market)): r[0] for r in todo}
            for i, f in enumerate(as_completed(jobs), 1):
                results[jobs[f]] = f.result()
                if i % 50 == 0:
                    print("复核进度", i, len(todo), flush=True)
    matches = {k: v["funds"] for k, v in results.items() if v.get("funds")}
    missing = {
        r[0]: results.get(r[0], {}).get("error", "未处理")
        for r in docs
        if "pages" not in results.get(r[0], {})
    }
    relevant = {n: proofs[n] for obj in matches.values() for n in obj}
    summary = dict(
        total=len(docs),
        processed=len(docs) - len(missing),
        retried=attempts,
        matched=len(matches),
        pages=sum(v.get("pages", 0) for v in results.values()),
    )
    check(summary["processed"], "未读到公开原文")
    print("年内公告复核", summary, "产品", len(relevant), flush=True)
    out = dict(
        base=previous()["at"],
        at=now(),
        catalog=status,
        summary=summary,
        failed=missing,
        products=relevant,
        matches=matches,
    )
    if board or market:
        out["register"] = docs
        out["regional"] = {k: v["regional"] for k, v in results.items() if v.get("regional")}
        print("含陕西地名或机构简称的公告，仅供复核", len(out["regional"]), flush=True)
    write(WORK / "review/public-readings.json", out)


if __name__ == "__main__":
    if sys.argv[1:] in (["--read"], ["--placement"]):
        if sys.platform.startswith("linux"):
            import resource

            resource.setrlimit(resource.RLIMIT_AS, (864 * 1024 * 1024,) * 2)
            resource.setrlimit(resource.RLIMIT_CPU, (43, 45))
        data = sys.stdin.buffer.read(48_000_001)
        check(len(data) <= 48_000_000 and data.startswith(b"%PDF-"), "非公开公告PDF")
        try:
            print(
                json.dumps(pdf_check(data, read(WORK / "names.json"), board=sys.argv[1] == "--placement"))
            )
        except ValueError:
            print(json.dumps(dict(error="需另核原件")))
