"""Read declared dividend schedules. A payment day must be explicitly stated."""

import datetime as dt
import re
import unicodedata

SLASH = r"(20\d\d/\d{1,2}/\d{1,2})"
ZH = r"(20\d\d年\d{1,2}月\d{1,2}日)"
# Do not match tables with other columns or a date for the last trading day.
SH_TABLE = re.compile(
    r"股权登记日(?:最后交易日)?除权\(息\)日现金红利发放日(?:A股)?"
    + SLASH
    + r"(?:[—–-]|/)?"
    + SLASH
    + SLASH
    + r"(?!\d)"
)
SZ_TEXT = re.compile(
    r"(?:股权|权益)登记日(?:为|是)?:?"
    + ZH
    + r"[,。;、]?(?:2[.、])?除(?:权除息|权\(息\)|权日\(除息日\)|息|权)日?(?:为|是)?:?"
    + ZH
)
LABELS = ["股权登记日", "除权除息日", "现金红利发放日"]

NEW_SHARES = "新增无限售条件流通股份上市日"
IMPLEMENTATION = r"权益分派(?:方案)?实施|分红派息实施|利润分配(?:及|暨)?(?:资本公积金?转增股本)?实施"


def transfer_table(cash):
    header = r"股权登记日(?:最后交易日)?除权\(息\)日" + NEW_SHARES
    if cash:
        header += "现金红利发放日"
    return re.compile(
        header + r"(?:A股)?" + SLASH + r"(?:[—–-]|/)?" + SLASH * (3 if cash else 2) + r"(?!\d)"
    )


SH_PATTERNS = [
    (SH_TABLE, LABELS),
    (transfer_table(False), LABELS[:2] + [NEW_SHARES]),
    (transfer_table(True), LABELS[:2] + [NEW_SHARES, LABELS[-1]]),
]


def dates_of(match):
    try:
        return [dt.date(*[int(x) for x in re.findall(r"\d+", s)]) for s in match.groups()]
    except ValueError:
        return []


def dividend_info(pages, code, posted, title, url):
    """Require one date tuple, the same issuer and an implementation notice."""
    if not pages or not re.fullmatch(r"\d{6}\.(?:SH|SZ|BJ)", code):
        return
    normalized = [unicodedata.normalize("NFKC", v) for v in pages]
    issuer = r"证\s*券\s*代\s*码\s*:?\s*" + r"\s*".join(code[:6]) + r"(?!\d)"
    if not re.search(issuer, normalized[0]):
        return
    text = [re.sub(r"\s+", "", v) for v in normalized]
    if not re.search(IMPLEMENTATION, text[0][:220]):
        return
    if re.search("取消|终止|暂缓|延期|更正|修订", title):
        return
    parsers = SH_PATTERNS if code.endswith(".SH") else [(SZ_TEXT, LABELS[:2])]
    result = {}
    disclosure = dt.date.fromisoformat(posted)
    for number, page in enumerate(text, 1):
        for parser, labels in parsers:
            for matched in parser.finditer(page):
                dates = dates_of(matched)
                if len(dates) != len(labels):
                    return
                if not (disclosure <= dates[0] < dates[1] <= disclosure + dt.timedelta(days=32)):
                    return
                if not all(dates[1] <= d <= disclosure + dt.timedelta(days=42) for d in dates[2:]):
                    return
                fields = tuple((d.isoformat(), label) for d, label in zip(dates, labels))
                result.setdefault(fields, number)
    if len(result) != 1:
        return
    raw, page = next(iter(result.items()))
    fields = [list(t) for t in raw]
    statement = "公告安排为" + "、".join(d + " " + label for d, label in fields) + "。"
    return dict(
        title=title,
        body=statement,
        links=[[url, title, "第 " + str(page) + " 页 · 分派日期"]],
        dates=fields,
    )
