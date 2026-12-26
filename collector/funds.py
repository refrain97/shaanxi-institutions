"""AMAC province union, registration-number reconciliation and fund filings."""

import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

from .base import (
    AMAC,
    DATA,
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
    soup,
    status,
    write,
)

MANAGER = AMAC + "res/pof/manager/"
FUND = AMAC + "res/pof/fund/"
TYPES = {"私募证券投资基金管理人": "sec", "私募股权、创业投资基金管理人": "pe"}
LABEL = {"sec": "证券私募", "pe": "股权创投"}
SEED = read(ROOT / "collector/baseline.json")["sec"]


def paged(path, body, request=get_json):
    found = {}
    total = None
    for i in range(100):
        j = request(
            AMAC + "api/pof/" + path, params={"page": i, "size": 100}, json=body, timeout=(7, 16)
        )
        check(
            isinstance(j, dict) and j.get("number") == i and isinstance(j.get("content"), list),
            "公示分页结构异常",
        )
        n = j.get("totalElements")
        check(isinstance(n, int) and n >= 0 and (total is None or n == total), "分页总数变化")
        total = n
        for item in j["content"]:
            mid = str(item.get("id") or "")
            check(mid.isdigit() and mid not in found, "公示编号缺失或跨页重复")
            found[mid] = item
        if (
            j.get("last") is True
            and j.get("totalPages") == i + 1
            or (total == 0 and j.get("totalPages") == 0)
        ):
            check(len(found) == total, "实际条目与总数不同")
            return list(found.values())
        check(len(j["content"]) and n > len(found), "分页未抵达终点")
    raise ValueError("公示列表超长，未确认完整")


def manager(x, scope=None):
    k = TYPES[x["primaryInvestType"]]
    code = x["registerNo"].strip()
    mid = str(x["id"])
    check(re.fullmatch(r"P\d{6,9}", code) and mid.isdigit() and x["managerName"], "无效的管理人身份")
    where = [
        n for n, f in [("注册", "registerProvince"), ("办公", "officeProvince")] if x.get(f) == "陕西省"
    ]
    check(where or scope, "注册或办公地不在陕西")
    item = dict(
        name=x["managerName"].strip(),
        code=code,
        kind=k,
        mid=mid,
        scope="陕西" + "及".join(where) if where else scope,
        src=MANAGER + mid + ".html",
        registered=day(x["registerDate"]) if x.get("registerDate") else "",
        asof=TODAY,
    )
    return item


def reconcile(people, existing, complete):
    """An incomplete scan cannot remove an institution from the watch list."""
    for k, record in existing.items():
        if record["kind"] not in LABEL or k in people:
            continue
        prior = dict(record)
        if complete and not prior.get("stale") and prior["scope"] != "陕西关联":
            prior.update(
                stale=True, scope="历史名单", note="上次在册，本次注册地与办公地名录均未查到。原因待核。"
            )
        people[k] = prior
    return people


def directory():
    people = {}
    reports = []
    sources = {}
    bad = []
    for f, name in [("registerProvince", "陕西注册"), ("officeProvince", "陕西办公")]:
        try:
            raw = paged("manager/query", {f: "陕西省"})
            check(
                len(raw) > 30 and all(x.get(f) == "陕西省" for x in raw), "属地条件未生效或名录异常收缩"
            )
            rows = [manager(x) for x in raw if x.get("primaryInvestType") in TYPES]
            check(len(set(m["code"] for m in rows)) == len(rows), "同一登记编号出现多次")
            check(all(people.get(m["code"], m) == m for m in rows), "不同名录的管理人身份冲突")
            people.update({m["code"]: m for m in rows})
            sources[f] = len(rows)
        except Exception as e:
            bad.append(name + " " + brief(e))
    ok = len(sources) == 2
    # The association publishes broker subsidiaries in a different register.
    existing = {k: m for k, m in read(DATA / "orgs.json", {}).items() if not k.startswith("member")}
    missing = [(k, n, mid, t) for k, n, mid, t in SEED if k not in people]
    old_active = {
        k
        for k, m in existing.items()
        if m["kind"] in LABEL and not m.get("stale") and m.get("scope") != "陕西关联"
    }
    if ok and len(old_active - set(people)) > max(8, len(old_active) // 10):
        bad.append("与上次名录差异过大，保留原池，等候复核。")
        ok = False
    if ok:
        for k, n, mid, t in missing:
            if t != "PF2":
                continue
            try:
                items = paged("manager/query", {"keyword": k})
                item = next(
                    (x for x in items if x.get("registerNo") == k and str(x.get("id")) == mid), None
                )
                if item and t == "PF2" and item["primaryInvestType"] in TYPES:
                    people[k] = manager(item, "陕西关联")
                elif t == "PF2":
                    doc = soup(grab(MANAGER + mid + ".html"))
                    fields = table(doc)
                    check(
                        fields.get("登记编号") == k and fields.get("机构类型") in TYPES,
                        "关联管理人身份未核实",
                    )
                    name = clean(doc.select_one("#complaint2").get_text())
                    check(name, "未返回机构名称")
                    people[k] = dict(
                        name=name,
                        code=k,
                        mid=mid,
                        kind=TYPES[fields["机构类型"]],
                        scope="陕西关联",
                        src=MANAGER + mid + ".html",
                        asof=TODAY,
                    )
            except Exception as e:
                print("历史关联核对", k, brief(e), flush=True)
    reconcile(people, existing, ok)
    for k, n, mid, t in missing:
        if k not in people:
            people[k] = dict(
                name=n,
                code=k,
                kind="sec",
                mid=mid,
                scope="历史名单",
                src=MANAGER + mid + ".html",
                stale=True,
                asof="2026-08-13",
            )
    unresolved = sorted(k for k, m in people.items() if m.get("stale"))
    counts = Counter(x["kind"] for x in people.values() if not x.get("stale"))
    note = "注册地与办公地分别分页，登记编号去重。"
    if ok:
        note += f"注册地 {sources['registerProvince']} 家，办公地 {sources['officeProvince']} 家，含两地重合。"
    else:
        note += "名录本轮不完整，保留上次核对的机构及其资料时点。"
    note += "包含登记核对通过的陕西关联机构。"
    if unresolved:
        note += f"原名单有 {len(unresolved)} 家未在本轮确认，单列历史档案。"
    reports.append(
        status(
            "中基协 · 管理人名录",
            MANAGER + "index.html",
            len(sources) if ok else min(1, len(sources)),
            2,
            note + " ".join(bad),
            count=sum(counts.values()),
            missing=unresolved,
        )
    )
    print("名录", counts, "原名单待核", unresolved, flush=True)
    return people, reports


def table(doc):
    pairs = {}
    for row in doc.select("tr"):
        cols = row.find_all(["td", "th"], recursive=False)
        if len(cols) >= 2:
            label = "".join(cols[0].stripped_strings)
            if len(label) < 35:
                pairs.setdefault(label, clean(" ".join(cols[1].stripped_strings)))
    return pairs


def filing(item, m, start):
    ids = {str(x.get("managerId")) for x in item.get("managersInfo", [])}
    check(
        m["mid"] in ids or (not ids and item.get("managerUrl", "").endswith("/" + m["mid"] + ".html")),
        "产品与管理人编号不符",
    )
    filed = day(item["putOnRecordDate"])
    check(start <= filed <= TODAY, "备案日不在查询范围")
    mid = str(item["id"])
    number = clean(item["fundNo"])
    title = clean(item["fundName"])
    check(mid.isdigit() and title and re.fullmatch("[A-Za-z0-9]{4,12}", number), "基金编号或名称缺失")
    established = day(item["establishDate"]) if item.get("establishDate") else ""
    check(not established or established <= filed, "成立晚于备案")
    custody = clean(item.get("mandatorName"))
    body = ("成立于 " + established + "，" if established else "") + filed + " 备案。"
    if custody and custody not in ["无", "-", "/", "不适用"]:
        body += "公示托管人：" + custody + "。"
    return dict(
        id="f" + mid,
        org=m["code"],
        date=filed,
        kind="产品备案",
        title=title,
        body=body,
        number=number,
        links=[[FUND + mid + ".html", "基金公示 · " + number]],
        source="中基协",
        level="公示字段",
        dateType="备案日",
    )


def filings(m):
    start = cutoff(m["code"], 14)
    items = paged("fund", {"keywordCode": m["code"], "putOnRecordDate": {"from": start, "to": TODAY}})
    return [filing(x, m, start) for x in items]


def safe_application(prior, result):
    """Different CDN nodes sometimes serve different days of the same filing."""
    if prior:
        check(
            result and result["submitted"] >= prior["submitted"],
            "详情缺失或早于已核对的申请，保留原记录",
        )
        same_day = result["submitted"] == prior["submitted"]
        if same_day and prior["state"] in ("办理通过", "终止变更"):
            check(prior["state"] == result["state"], "同日终态存在冲突，保留已核资料")
    return result


def change(m):
    # The record itself remains the canonical public link. The date selects
    # the current day's copy, shared by all refreshes on that day.
    fields = table(soup(grab(m["src"], params={"date": TODAY}, tries=2, timeout=(6, 12))))
    check(
        fields.get("登记编号") == m["code"] and TYPES.get(fields.get("机构类型")) == m["kind"],
        "登记号或类型缺失",
    )
    submit = fields.get("提交时间", "")
    if not submit:
        return {}
    what = fields.get("变更内容", "")
    state = fields.get("状态", "")
    if not what and state == "终止变更":
        what = "变更事项（公示未列明内容）"
    check(
        re.fullmatch(r"20\d\d-\d\d-\d\d", submit)
        and submit <= TODAY
        and 0 < len(what) < 65
        and 0 < len(state) < 20,
        "申请状态字段异常",
    )
    check(not re.search(r"[0-9]{7}|@|[<>]", what + state), "字段待核")
    return dict(submitted=submit, what=what, state=state)


def run():
    people, reports = directory()
    good = {}
    events = []
    previous = read(DATA / "orgs.json", {})
    active = [m for m in people.values() if not m.get("stale")]
    write(WORK / "directory.json", people)
    for task in (filings, change):
        failures = {}
        pending = active
        completed = set()
        streak = 0
        for i in range(0, len(pending), 12):
            if streak >= 10:
                for m in pending[i:]:
                    failures[m["code"]] = "来源连续异常，留待补查"
                break
            with ThreadPoolExecutor(2) as pool:
                jobs = {pool.submit(task, m): m for m in pending[i : i + 12]}
                for job in as_completed(jobs):
                    m = jobs[job]
                    code = m["code"]
                    try:
                        result = job.result()
                        if task == change:
                            result = safe_application(previous.get(code, {}).get("application"), result)
                        if task == filings:
                            events.extend(result)
                            good[code] = TODAY
                        elif result:
                            prior = previous.get(code, {}).get("application")
                            app = dict(result)
                            if prior and {k: prior[k] for k in result} == result:
                                app["seen"] = prior["seen"]
                            else:
                                app["seen"] = TODAY
                            m["application"] = app
                            # A first snapshot is a baseline, never a change.
                            if previous.get(code, {}).get("detailAsOf") and (not prior or app != prior):
                                events.append(
                                    dict(
                                        id="a" + m["mid"] + "-" + TODAY,
                                        org=code,
                                        date=TODAY,
                                        kind="申请公示",
                                        title=app["what"] + " · " + app["state"],
                                        body=app["submitted"]
                                        + " 提交，当前公示状态为“"
                                        + app["state"]
                                        + "”。仅记录申请状态，未推断生效日期。",
                                        source="中基协",
                                        links=[[m["src"], "管理人公示"]],
                                        level="公示字段",
                                        dateType="观察日",
                                    )
                                )
                        if task == change:
                            if not result:
                                m.pop("application", None)
                            m["detailAsOf"] = TODAY
                        completed.add(code)
                        streak = 0
                    except Exception as e:
                        failures[code] = brief(e)
                        streak += 1
            if i % 60 == 0:
                print(
                    task.__name__,
                    i,
                    "完成",
                    len(completed),
                    "异常",
                    len(failures),
                    "累计",
                    len(events),
                    flush=True,
                )
            write(WORK / "fund-progress.json", dict(people=people, events=events, good=good))
        if task == change:
            for code in failures:
                for k in ("application", "detailAsOf"):
                    if k in previous.get(code, {}):
                        people[code][k] = previous[code][k]
        print(task.__name__, len(completed), Counter(failures.values()), flush=True)
        for group in LABEL:
            codes = {m["code"] for m in active if m["kind"] == group}
            query = task == filings
            note = (
                "按登记号逐家核对管理人 ID、备案日、基金编号和分页总数。覆盖公示可查记录，不等于存续或历史全部产品。"
                if query
                else "核对登记号及管理人类型。申请状态按观察日记录，首次读取只建立基线。"
            )
            reports.append(
                status(
                    LABEL[group] + (" · 产品备案" if query else " · 管理人详情"),
                    (FUND if query else MANAGER) + "index.html",
                    len(completed & codes),
                    len(codes),
                    note,
                    missing=sorted(codes - completed),
                )
            )
    write(WORK / "funds.json", dict(at=now(), orgs=people, events=events, reports=reports, good=good))


if __name__ == "__main__":
    run()
