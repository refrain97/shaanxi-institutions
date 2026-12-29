"""Review publicly dated securities. An issue date or maturity is not an RFP."""

import calendar
import re
import time
from datetime import date
from decimal import Decimal
from urllib.parse import urljoin

from .base import (
    DATA,
    ROOT,
    TODAY,
    WORK,
    check,
    clean,
    get_json,
    grab,
    read,
    shift,
    soup,
    write,
)
from .recovery import BUGS, retry

SHC = "https://www.shclearing.com.cn/xxpl/jyltysgg/"
SSE = "https://bond.sse.com.cn/disclosure/info/"
SSE_DIR = SSE + "tb/allBonds.js"
SSE_DETAIL = SSE + "index.shtml?BONDCODE="
SSE_QUERY = "https://query.sse.com.cn/commonQuery.do"
CLEARING = "上海清算所 · 流通要素"
EXCHANGE = "上交所 · 债券要素"
CATEGORIES = ("cp_543", "scp_544", "mtn_542", "qscp_545", "GN_3")
# Abbreviations only generate candidates. Verify against the full obligor.
CANDIDATE = re.compile(
    "陕(?!州)|西安|西咸|秦汉|延长|西高|西投|西港|沣西|沣东|榆林|延安|杨凌|曲江|西部证|西部机|"
    "渭南|汉中|宝鸡|西电|咸阳|西经|长汇|西浐|秦农|浐灞|西金|西城投|西开|宝投|延投|西旅|西发|"
    "西资|西财|西控|西建|西水|秦发|西沣|韩城|神木|秦创|西凤|安康|商洛|铜川|秦川|长安汇通|隆基|高新控股"
)
LOCAL = re.compile(
    r"陕西|西安(?:市|高|城|水|国|经|投|港|旅|金|建|曲|沣|浐|产|铁|航|工|沣|银|大|地|公|咸|陕|博|热|交|西|电|建|中|文|开|创|科)|"
    r"^(?:西安|西咸|宝鸡|咸阳|铜川|渭南|汉中|榆林|延安|商洛|安康市|杨凌|神木市|韩城市|陕煤|陕汽|陕建)"
)
ALIASES = {
    "长安汇通集团有限责任公司",
    "西部证券股份有限公司",
    "西部机场集团有限公司",
    "西北有色金属研究院",
    "西北工业大学",
    "西安银行股份有限公司",
    "隆基绿能科技股份有限公司",
    "中国西电集团有限公司",
    "中国西电电气股份有限公司",
    "长安银行股份有限公司",
}
PERPETUAL = re.compile("可续期|永续|无固定期限|可延续|无到期日|含续期|可展期")
FILE = ROOT / "collector/bond_register.json"


def local(name):
    # Do not misread 山西安… / 广西安… / 江西安… as 西安.
    return name in ALIASES or bool(LOCAL.search(re.sub("江西安|山西安|广西安|黔西安", "", name)))


def add_months(day, months):
    d = date.fromisoformat(day)
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1])).isoformat()


def amount(value):
    # String in 亿, without conversion through a binary float. Never use a current balance here.
    check(isinstance(value, str) and re.fullmatch(r"\d{1,6}(?:\.\d{1,8})?", value), "发行量单位或数字待核")
    check(0 < Decimal(value) < 100000, "发行量异常")
    return format(Decimal(value).normalize(), "f")


def validate(row):
    check(
        set(row) == {"code", "name", "issuer", "issued", "due", "value", "url", "market", "asof"},
        "债券字段异常",
    )
    c = row["code"]
    check(
        local(row["issuer"]) and 4 < len(row["issuer"]) <= 72 and row["name"] and len(row["name"]) <= 88,
        "债券发行人待核",
    )
    check(row["market"] in ("SSE", "SHC"), "债券来源")
    if row["market"] == "SSE":
        check(re.fullmatch(r"\d{6}", c) and row["url"] == SSE_DETAIL + c, "上交所债券索引错位")
    else:
        check(
            re.fullmatch(r"\d{9}", c)
            and re.fullmatch(
                re.escape(SHC) + "(?:" + "|".join(CATEGORIES) + r")/(\d{6})/t\1\d\d_\d+\.html", row["url"]
            ),
            "清算所债券索引错位",
        )
    for k in ("issued", "due", "asof"):
        check(date.fromisoformat(row[k]).isoformat() == row[k], "债券日期错误")
    check(
        row["issued"] < row["due"]
        and row["issued"] <= row["asof"]
        and row["value"] == amount(row["value"]),
        "债券日期或金额异常",
    )
    return row


def from_exchange(record, code, today):
    check(isinstance(record, dict) and record.get("BOND_CODE") == code, "债券代码不同")
    issuer = clean(record.get("ISSUE_OWNER") or "")
    full = clean(record.get("BOND_FULL") or "")
    if not local(issuer) or PERPETUAL.search(full) or not full:
        return None
    start, end = record.get("START_DATE"), record.get("END_DATE")
    if not start or not end or "-" in (start, end):
        return None
    start, end = (date.fromisoformat(s).isoformat() for s in (start, end))
    if start > today or end <= today:
        return None
    value = record.get("ISSUE_VALUE_HM")
    listed = record.get("SSE_TOTAL_AMT")
    if not value or "-" in (value, listed) or not listed or not re.fullmatch(r"\d+(\.\d+)?", listed):
        return None
    if Decimal(listed) <= 0 or not re.fullmatch(r"\d+(\.\d+)?", value) or Decimal(value) <= 0:
        return None
    check(Decimal(listed) <= Decimal(value), "上交所上市量高于发行量")
    if record.get("ISSUE_VALUE") and record["ISSUE_VALUE"] != "-":
        check(
            abs(Decimal(record["ISSUE_VALUE"]) / Decimal(10**8) - Decimal(value)) <= Decimal("0.00005"),
            "发行量单位错位",
        )
    return validate(
        dict(
            market="SSE",
            code=code,
            issuer=issuer,
            name=clean(record.get("BOND_ABBR", "")),
            issued=start,
            due=end,
            value=amount(value),
            url=SSE_DETAIL + code,
            asof=today,
        )
    )


def from_clearing(data, url, title, today):
    tags = soup(data)
    cols = {}
    for tr in tags.select("tr"):
        cells = [clean(t.get_text(strip=True)) for t in tr.select("td")]
        for k, v in zip(cells[::2], cells[1::2]):
            if k in cols and cols[k] != v:
                raise ValueError("流通要素存在多期产品")
            cols[k] = v
    check(
        {
            "产品全称",
            "产品简称",
            "产品代码",
            "发行（创设）机构名称",
            "发行（创设）总额（亿元）",
            "起息日",
            "到期（兑付）日",
        }
        <= cols.keys(),
        "流通要素缺列",
    )
    normalize = lambda t: re.sub(r"[\s（）()]", "", t)
    check(normalize(cols["产品全称"]) in normalize(title), "流通公告标题与产品不符")
    due = cols["到期（兑付）日"]
    issuer = cols["发行（创设）机构名称"]
    if not local(issuer) or PERPETUAL.search(cols["产品全称"]) or due in ("", "-", "无"):
        return None
    if date.fromisoformat(due).isoformat() <= today:
        return None
    return validate(
        dict(
            market="SHC",
            code=cols["产品代码"],
            issuer=issuer,
            name=cols["产品简称"],
            issued=cols["起息日"],
            due=due,
            value=amount(cols["发行（创设）总额（亿元）"]),
            url=url,
            asof=today,
        )
    )


def clearing_list(folder, index, raw):
    check(folder in CATEGORIES, "流通栏目不在范围内")
    doc = soup(raw)
    tag = re.search(r"var page_index = Number\('(\d+)'\)", raw.decode("utf-8", "replace"))
    check(tag and int(tag[1]) == index and "上海清算所" in doc.get_text(), "流通目录页码异常")
    rows = []
    for a in doc.select('a[href*="/t20"]'):
        u = a["href"]
        m = re.fullmatch(r"\./(\d{6})/t(\1\d{2})_\d+\.html", u)
        check(m, "流通要素公告路径变动")
        title = clean(a.get_text(strip=True))
        rows.append((date.fromisoformat(m[2]).isoformat(), title, urljoin(SHC + folder + "/", u)))
    check(rows and len({r[2] for r in rows}) == len(rows), "流通目录为空或存在重复")
    return rows


def exchange_list(raw, today):
    text = raw.decode("utf-8")
    entries = re.findall(r"'(\d{6})':\['([^']+)',_t\[(\d+)\]", text)
    check("getAllBonds" in text and len(entries) > 1000, "上交所目录响应异常")
    return {
        code: name
        for code, name, kind in entries
        if kind in {"3", "5", "9", "10"}
        and CANDIDATE.search(name)
        and not re.search(r"[Yy]|永续", name)
        and (y := re.search(r"(?<!\d)(\d{2})(?!\d)", name))
        and 0 <= int(today[:4]) - 2000 - int(y[1]) <= 10
    }


def prior():
    saved = read(DATA / "maturities.json", {})
    return saved if saved else read(FILE, {"rows": [], "seen": {}, "until": {}})


def publish_update(kind, today, rows, **extra):
    write(WORK / ("bond-" + kind + ".json"), dict(day=today, rows=rows, **extra))


def collect_clearing(fetch=grab, today=TODAY):
    base = prior()
    cursor = dict(base.get("until", {}))
    known = {r["url"] for r in base["rows"]}
    hits = []
    errors = {}
    start = time.monotonic()
    # Walk newest first with overlap. A failed page must not discard earlier hits,
    # advance the category watermark or block the other categories on every run.
    for k in sorted(CATEGORIES, key=lambda k: cursor.get(k, "")):
        low = shift(cursor.get(k, today), -3 if cursor.get(k) else -10)
        found = {}
        visited = set()
        try:
            for n in range(50):
                check(time.monotonic() - start < 130, "流通目录本轮时间用尽")
                src = SHC + k + "/" + (f"index_{n}.html" if n else "")
                records = clearing_list(k, n, retry(fetch, src, tries=1, timeout=(6, 10), delay=1))
                check(not visited.intersection(r[2] for r in records), "流通目录翻页重复")
                visited.update(r[2] for r in records)
                for day, title, url in records:
                    if (
                        low <= day <= today
                        and url not in known
                        and CANDIDATE.search(title)
                        and "流通要素" in title
                    ):
                        found[url] = title
                if min(r[0] for r in records) < low or len(records) < 10:
                    break
            else:
                errors[k] = "目录未读完"
        except BUGS:
            raise
        except Exception:
            errors[k] = "目录待补"
        for url, title in found.items():
            try:
                check(time.monotonic() - start < 150, "流通要素本轮时间用尽")
                detail = retry(fetch, url, tries=1, timeout=(6, 10), delay=1)
                if r := from_clearing(detail, url, title, today):
                    hits.append(r)
                    known.add(url)
            except BUGS:
                raise
            except Exception:
                errors[k] = "要素待核"
        if k not in errors:
            cursor[k] = today
        elif k not in cursor:
            cursor[k] = shift(today, -7)
    publish_update("SHC", today, hits, until=cursor)
    return (
        [],
        {},
        f"按短融、超短融、中票、证券公司短融和绿色债务工具的流通要素核对。新增 {len(hits)} 只。"
        + "、".join(k + v for k, v in errors.items()),
        dict(done=len(CATEGORIES) - len(errors), total=len(CATEGORIES)),
    )


def collect_exchange(fetch=grab, request=get_json, today=TODAY):
    base = prior()
    names = exchange_list(fetch(SSE_DIR, tries=1, limit=6000000, timeout=(6, 17)), today)
    rows = {r["code"]: r for r in base["rows"] if r["market"] == "SSE"}
    seen = {k: v for k, v in base.get("seen", {}).items() if k in names}
    urgent = add_months(today, 6)
    due = sorted(
        (k for k, r in rows.items() if today < r["due"] <= urgent and r["asof"] <= shift(today, -7)),
        key=lambda k: (rows[k]["asof"], rows[k]["due"]),
    )
    fresh = sorted((k for k in names if k not in seen), reverse=True)
    old = sorted(
        (
            k
            for k in names
            if k in seen and seen[k] <= shift(today, -90) and (k not in rows or rows[k]["due"] > today)
        ),
        key=lambda k: seen[k],
    )
    queue = list(dict.fromkeys(due[:8] + fresh[:14] + old[:4]))
    hits = []
    removed = []
    failures = 0
    start = time.monotonic()
    for i, code in enumerate(queue):
        if time.monotonic() - start > 90:
            failures += len(queue) - i
            break
        try:
            answer = retry(
                request,
                SSE_QUERY,
                params={
                    "isPagination": "false",
                    "sqlId": "COMMON_SSEBOND_XXPL_ZQXX_KZHGSZQ_XQ_C",
                    "BOND_CODE": code,
                },
                headers={"Referer": SSE_DETAIL + code},
                tries=1,
                timeout=(5, 10),
                delay=1,
            )
            result = answer.get("result")
            check(isinstance(result, list) and len(result) == 1, "债券详情返回不完整")
            raw = result[0]
            if code in names:
                check(raw.get("BOND_ABBR") == names[code], "债券简称与目录不一致")
            if code in rows:
                check(raw.get("ISSUE_OWNER") == rows[code]["issuer"], "发行主体发生变化")
            check(not raw.get("START_DATE") or raw["START_DATE"] <= today, "起息日前待复查")
            r = from_exchange(raw, code, today)
            if r:
                hits.append(r)
            elif code in rows:
                # A vanished field is not evidence of redemption. Remove a lead
                # before maturity only on affirmative withdrawal from the list.
                if re.fullmatch(r"0(?:\.0+)?", str(result[0].get("SSE_TOTAL_AMT", ""))):
                    removed.append(code)
                else:
                    failures += 1
                    continue
            seen[code] = today
        except BUGS:
            raise
        except Exception:
            failures += 1
    publish_update("SSE", today, hits, seen=seen, removed=removed)
    return (
        [],
        {},
        f"按简称筛候选，再核发行人和到期日。滚动核对，不含可续期债。未查到期前不推断兑付。待初核 {len(set(names) - set(seen))} 个代码。",
        dict(done=len(queue) + 1 - failures, total=len(queue) + 1),
    )


def build(today):
    prev = prior()
    rows = {(r["market"], r["code"]): r for r in prev["rows"]}
    result = dict(seen=prev.get("seen", {}), until=prev.get("until", {}))
    for kind in ("SSE", "SHC"):
        part = read(WORK / ("bond-" + kind + ".json"), {})
        if part.get("day") != today:
            continue
        for r in part["rows"]:
            rows[kind, r["code"]] = r
        for c in part.get("removed", []):
            rows.pop((kind, c), None)
        for k in result:
            if k in part:
                result[k] = part[k]
    result["rows"] = sorted(rows.values(), key=lambda r: (r["due"], r["issuer"], r["code"]))
    validate_book(result, today)
    return result


def validate_book(book, today):
    check(set(book) == {"rows", "seen", "until"} and book["rows"], "债券台账缺失")
    keys = set()
    for r in book["rows"]:
        validate(r)
        key = (r["market"], r["code"])
        check(r["asof"] <= today and key not in keys, "债券代码重复或时间不符")
        keys.add(key)
    check(
        all(
            re.fullmatch(r"\d{6}", k) and date.fromisoformat(v) and v <= today
            for k, v in book["seen"].items()
        ),
        "债券核对日错误",
    )
    check(
        all(k in CATEGORIES and date.fromisoformat(v) and v <= today for k, v in book["until"].items()),
        "流通核对日错误",
    )
