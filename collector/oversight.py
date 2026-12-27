"""Shaanxi regulator's institutional decisions, independent of civil proceedings."""

import re
from datetime import date
from urllib.parse import urljoin

from .base import CSRC, DATA, ROOT, START, TODAY, check, clean, digest, get_json, read

INDEX = CSRC + "shaanxi/c104628/zfxxgk_zdgk.shtml"
CHANNEL = "0c1ba5174e3042619c8a8f399f218e1d"
PUBLIC = CSRC + "searchList/" + CHANNEL
SOURCE = "陕西证监局"
REGISTER = read(ROOT / "collector/oversight.json")
LEVELS = ("监管立案", "监管措施", "监管整改", "行政处罚告知", "行政处罚决定")
RELATIONS = {r["company"]: (k, r) for k, r in REGISTER.items() if r.get("company")}


def link(key, entry):
    check(key.isdigit() and re.fullmatch("c10[0-9]{4}", entry["path"]), "监管文书编号异常")
    return [
        CSRC + f"shaanxi/{entry['path']}/c{key}/content.shtml",
        entry["title"],
        "陕西证监局 · " + entry["date"] + " 发布",
    ]


def references(doc):
    return [link(*RELATIONS[doc])] if doc in RELATIONS else []


def decisions(data, orgs):
    other = {}
    rows = []
    lookup = {
        x.get("full", x["name"]): k for k, x in orgs.items() if x["kind"] in ("pe", "sec", "ipo", "state")
    }
    for key, entry in data.items():
        if entry.get("company"):
            continue
        day = entry["date"]
        check(START <= date.fromisoformat(day).isoformat() <= TODAY, "监管文书日期越界")
        target = entry["name"]
        oid = lookup.get(target)
        stage = entry["stage"]
        if not oid:
            oid = "rc" + digest(target)
            other.setdefault(
                oid,
                dict(
                    name=target, kind="source", src=link(key, entry)[0], scope="陕西证监局公开文书涉及机构"
                ),
            )
        summary = entry.get("summary", "文书列明监管对象和措施，具体事项以原文为准。")
        title = target + "收到" + stage if stage != "监管谈话" else target + "被采取监管谈话措施"
        if stage == "责令改正":
            title = target + "被责令改正"
        rows.append(
            dict(
                id="rc" + key,
                org=oid,
                date=day,
                dateType="公开日",
                level="原文核读" if entry.get("summary") else "公示字段",
                source=SOURCE,
                tags=["risk"],
                title=title,
                body=summary,
                stage=stage,
                target=target,
                links=[link(key, entry)],
                kind="行政处罚决定" if stage == "行政处罚决定" else "监管措施",
            )
        )
    return rows, other


def archive(request=get_json):
    result = {}
    count = None
    last = ""
    for n in range(1, 101):
        payload = request(
            PUBLIC
            + f"?_isAgg=true&_isJson=true&_pageSize=20&_template=index&_rangeTimeGte=&_channelName=&page={n}",
            headers={"Referer": INDEX},
            limit=6500000,
            tries=1,
        )
        data = payload.get("data") or {}
        rows = data.get("results")
        total = data.get("total")
        check(
            payload.get("channelName") == "主动公开"
            and data.get("page") == n
            and isinstance(total, int)
            and (count is None or count == total)
            and rows
            and len(rows) == min(20, total - (n - 1) * 20),
            "监管局公开栏目或分页异常",
        )
        count = total
        for r in rows:
            key = str(r["manuscriptId"])
            day = r["publishedTimeStr"][:10]
            check(not last or day <= last, "监管目录时间排序异常")
            last = day
            if day < START:
                return result
            if day > TODAY:
                continue
            uri = urljoin(INDEX, r["url"])
            match = re.fullmatch(
                r"https://www\.csrc\.gov\.cn/shaanxi/(c10\d{4})/c(\d+)/content\.shtml", uri
            )
            check(match and key == match[2], "监管局文号与地址不符")
            # Sector, document type and publication sections often share an identical entry.
            item = dict(date=day, title=clean(r["title"]), path=match[1], content=clean(r.get("content")))
            old = result.get(key)
            check(
                not old or all(item[f] == old[f] for f in ("date", "title", "path")), "监管文书跨栏目不一致"
            )
            result[key] = item
        if n * 20 >= total:
            return result
    raise ValueError("监管目录未能翻至年初")


def new_entity(item):
    t = item["title"]
    hit = re.fullmatch(
        r"关于对(.{3,56}?(?:公司|营业部|事务所（特殊普通合伙）))(?:及[^，。]{1,35}|、[^，。]{1,35})?采取(出具警示函|责令改正|监管谈话)(?:行政监管)?措施的决定",
        t,
    )
    if not hit or hit[1] not in item["content"][:120] or hit[2] not in item["content"]:
        return None
    if re.search(r"原任|时任|员工|人员|涉嫌|董事|高管|从业|负责人|[、，]", hit[1]):
        return None
    return {k: v for k, v in item.items() if k != "content"} | dict(
        name=hit[1], stage=hit[2].removeprefix("出具")
    )


def collect(request=get_json):
    docs = archive(request)
    check(docs, "未取得陕西证监局历史公示")
    checked = {}
    paired = 0
    for key, r in docs.items():
        if key in REGISTER:
            orig = REGISTER[key]
            check(
                all(clean(orig[f]) == r[f] for f in ("title", "path", "date")),
                "监管文书标题、地址或时间变动",
            )
            paired += int(bool(orig.get("company")))
            checked[key] = orig
        else:
            candidate = new_entity(r)
            if candidate:
                checked[key] = candidate
    rows, other = decisions(checked, read(DATA / "orgs.json", {}))
    return (
        rows,
        other,
        f"陕西证监局主动公开栏目按文号去重，2026 年以来核对 {len(docs)} 份公开资料。单列 {len(rows)} 份机构监管文书，另有 {paired} 份与公司公告合并。未将个人文书推定为公司结论。",
    )
