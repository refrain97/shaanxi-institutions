"""Watch named Shaanxi deals independently from the main listed pool.

Only a target-specific disclosure is published for an external issuer. The
historical baseline was reviewed separately, covering 991 issuer disclosures.
"""

import re

from .base import ROOT, TODAY, check, grab, previous, read, shift
from .excerpts import pdf_pages
from .listed import cn_rows

TOPIC = "巨潮资讯 · 省外关联交易"
BASELINE = "2026-12-26"
TARGETS = {
    "600683.SH": ("gssh0600683", "西安奇芯光电科技有限公司"),
    "000677.SZ": ("gssz0000677", "西安市群健航空精密制造有限公司"),
    "301275.SZ": ("9900048578", "西安超嗨"),
    "300197.SZ": ("9900016710", "中节能西安启源机电装备有限公司"),
    "300069.SZ": ("9900011368", "西安中科西光航天科技集团有限公司"),
    "300749.SZ": ("9900023767", "西安思丹德信息技术有限公司"),
    "000026.SZ": ("gssz0000026", "陕西长空齿轮有限责任公司"),
    "301232.SZ": ("gfbj0839826", "西安创航精密制造科技有限公司"),
}
ACTION = re.compile("重大资产|资产重组|收购|购买资产|过户|并购|标的资产|股权交割")
IGNORE = re.compile(
    "法律|报告书|摘要|核查|声明|评估报告|审计报告|修订说明|董事会决议|募集说明书|关联方名单|自查|财务|前十名|前十大|交易方案论证"
)


def locate(key, pages):
    if not pages:
        return
    clean = [re.sub(r"\s+", "", s) for s in pages]
    if not re.search(r"证券代码[：:]?" + key[:6] + r"(?!\d)", clean[0]):
        return
    marker = TARGETS[key][1]
    for i, text in enumerate(clean, 1):
        if re.search(
            r"(?:标的(?:资产|公司)|收购|购买|并购|过户|交易标的)[^。；]{0,130}" + re.escape(marker), text
        ) or re.search(re.escape(marker) + r"[^。；]{0,70}(?:的股权|%股权|过户|并购|为交易标的)", text):
            return i


def link(record, prior, pages):
    ref, code, day, title, url = record
    if not ACTION.search(title) or IGNORE.search(title):
        return
    page = locate(code, pages)
    if not page:
        return
    marker = TARGETS[code][1]
    evidence = "第 " + str(page) + " 页"
    item = dict(
        id=ref,
        org=prior["org"],
        ticker=code,
        date=day,
        kind="并购重组",
        level="官方目录",
        source="巨潮资讯",
        title=title,
        dateType="披露日",
        target=marker,
        tags=["deal"],
        body="公告" + evidence + "涉及" + marker + "。按发行人与标的名称检索，具体阶段以原文为准。",
        links=[[url, title, evidence]],
    )
    # Completion of a prior purchase does not prove a later acquisition is
    # part of the same deal. Keep later results visible but separate.
    if (
        prior["stage"] not in ("终止", "工商变更完成", "企业披露完成", "标的已过户")
        and day > prior["date"]
        and re.search("进展|审核|过户|注册|问询|终止|中止", title)
    ):
        item["story"] = prior["story"]
    return item


def scan():
    projects = read(ROOT / "collector/projects.json")
    checked = {r["links"][0][0] for r in projects}
    latest = {
        r["ticker"]: r for r in sorted(projects, key=lambda x: x["date"]) if r.get("ticker") in TARGETS
    }
    check(set(latest) == set(TARGETS), "省外标的与档案不一致")
    prev = next((x for x in previous().get("reports", []) if x["name"] == TOPIC), {})
    last = prev.get("lastSuccess", BASELINE)[:10]
    start = shift(max(last, BASELINE), -7)
    candidates = []
    for exchange in ["SH", "SZ"]:
        batch = [
            dict(code=k, issuer=issuer)
            for k, (issuer, target) in TARGETS.items()
            if k.endswith(exchange)
        ]
        for record in cn_rows(batch, start, TODAY):
            _, code, day, title, url = record
            if url in checked or IGNORE.search(title) or not ACTION.search(title):
                continue
            if day <= BASELINE:
                continue
            candidates.append(record)
    check(len(candidates) <= 32, "省外关联交易候选过多，保留上次核对日期")
    events = []
    for record in candidates:
        pages = pdf_pages(grab(record[4], limit=6_000_000, timeout=(6, 12)))
        check(pages and any(pages), "省外关联交易公告待核")
        item = link(record, latest[record[1]], pages)
        if item:
            events.append(item)
    return (
        events,
        {},
        f"单列 8 家外省发行人。2026 年初至 12 月 26 日核查 991 份标题，后续按代码与标的补查，正文最多读取前 4 页。此次从 {start} 起重查目录，新增候选 {len(candidates)} 份。",
    )
