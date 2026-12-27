"""Read current-period transaction evidence before generic narrative snippets.

PDF reading order can differ between an embedded table and nearby text.
Only exact units and labelled rows are accepted. Never infer a paid amount
from an authorised limit, a return rate or a prior-year activity table.
"""

import re
import unicodedata

MONEY = r"(?:\d{1,3}(?:,\d{3})+|\d{1,10})(?:\.\d{1,4})?"
CASH = re.compile("进展|到期|赎回|收回|支取|本次购买")
SETTLED = re.compile("进展|终止|结果|完成|实施完毕|实施情况|届满|期满|时间过半|首次增持")
HISTORY = re.compile(
    r"(?:此前|近|最近|过去|前)(?:12|十二|一二)个?月|(?:12|十二)个月内(?:购买|进行|使用)|"
    r"历史(?:投资|购买|理财)|前期(?:理财|现金管理)情况|累计使用闲置资金情况|前一年度.{0,5}购买"
)
LIMIT = re.compile(
    r"不超过|不低于|不高于|最高额度|上限|计划自|拟.{0,24}(?:购买|减持|增持|回购|使用)|使用额度|将于|计划使用|预计|尚未赎回"
)
NOT_PAID = re.compile(
    r"拟|将于|预计|计划(?:于|收回|赎回|购买|认购|支取)|若|假设|未能|尚未|并未|未曾|没有|可能|如未|无法|预期|假如|承诺|约定于|"
    r"(?:未|可|将|有望|应当|可以)(?:全额|如期|按期|提前)?(?:赎回|收回)|尚需|到期后可"
)
PAID = re.compile(
    rf"(?:赎回|收回)(?:了)?本金(?:合计)?(?:人民币)?(?P<amount>{MONEY})(?P<unit>万元|亿元|元)"
    rf"[,、](?:获得|收到|取得)(?:理财)?收益(?:合计)?(?:为)?(?:人民币)?(?P<income>{MONEY})(?P<currency>万元|亿元|元)(?=[,。;]|$)"
)
TABLE = re.compile(
    r"受托方产品名称关联关系产品类型购买金额\(万元\)起息日到期日"
    r"(?P<end>/赎回日)?预期年化收益率资金来源(?P<income>收益\(万元\))?"
)
ROW = re.compile(
    r"(?P<bank>[一-鿿]{2,8}?银行)(?P<product>[^。:;无]{2,90})无"
    r"(?:固定收益类|保本浮动收益型|存款类|理财产品)"
    r"(?P<amount>(?:\d{1,3}(?:,\d{3})+|\d{1,8})\.\d\d)"
    r"20\d\d\.\d{1,2}\.\d{1,2}(?:20\d\d\.\d{1,2}\.[\d.]+|—)[0-9.%/—~至\-]{0,44}"
    r"(?P<src>募集资金|自有资金)"
)
SELL = re.compile(
    r"股东名称(?P<name>[一-鿿()]{2,42})减持计划首次披露日期20\d\d年\d{1,2}月\d{1,2}日"
    r"减持数量(?P<shares>[\d,]{1,15})股减持期间20\d\d年\d{1,2}月\d{1,2}日.{1,3}20\d\d年\d{1,2}月\d{1,2}日"
    r"减持方式及对应减持数量(?:(?!股东名称)[^。]){1,145}?减持总金额(?P<amount>" + MONEY + r")元"
)
DEPOSIT = re.compile(
    r"受托方(?:名称)?产品名称产品类型(?:产品)?金额\(万元\)起息日到期日预期年化收益率资金来源(?!是否赎回)"
)
DEPOSIT_ROW = re.compile(
    r"(?:[1-9])?(?P<bank>[一-鿿]{2,8}?银行)股份有限公司(?:[一-鿿]{2,9}分行)?"
    r"[^:。;]{2,85}?保本浮动收益型(?:产品)?(?P<amount>(?:\d{1,3}(?:,\d{3})+|\d{1,8})(?:\.\d{2})?)"
    r"20\d{2}(?:\.\d{1,2}\.\d{1,2}|年\d{1,2}月\d{1,2}日)20\d\d[年.][\d.月日%至/~\-]{5,42}"
    r"闲置(?P<src>募集资金|自有资金)"
)


def compact(page):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", page))


def current_scope(pages, kind, title):
    """Keep the narrative fallback out of a historical ledger, also on the next page."""
    if kind != "现金管理" or not CASH.search(title):
        return pages
    isolated = []
    for page in pages:
        current = []
        for line in page:
            if HISTORY.search(compact(line)):
                if current:
                    isolated.append(current)
                return isolated
            current.append(line)
        isolated.append(current)
        if HISTORY.search(compact("".join(page))):
            return isolated[:-1]
    return isolated


def eligible(kind, title, text):
    """A result notice must report a transaction, non-execution or explicit cancellation."""
    text = compact(text)
    if kind == "现金管理" and CASH.search(title):
        return (
            not LIMIT.search(text)
            and not NOT_PAID.search(text)
            and not HISTORY.search(text)
            and bool(
                re.search(
                    r"(?:(?:收回|赎回|支取|投入|购买|存入|认购|办理|在投余额).{0,32}\d(?:万元|亿元|元)|\d(?:万元|亿元|元).{0,18}(?:认购|赎回|购买|存入))",
                    text,
                )
            )
        )
    if kind not in ("增持", "减持") or not SETTLED.search(title):
        return True
    if LIMIT.search(text) or re.search(
        "尚未实施完毕|未完成全部|拟于|计划上限|预披露|原计划|计划披露前|减持前持|增持前持|减持计划实施前|增持计划实施前",
        text,
    ):
        return False
    if re.search(
        r"(?:未(?:实施|进行)(?!完毕)|未" + kind + "|未通过.{0,17}" + kind + "|终止.{0,16}计划)", text
    ):
        return True
    return bool(
        re.search(
            kind
            + r"(?:(?!计划|持有|持股|期间|前总|前其|前该|前.*股本).){0,22}\d(?:万股|股|元|万元|亿元)|首次出售已回购股份[\d,]+股|(?:已完成|实施完毕|已实施).{0,35}\d(?:股|万股|%)",
            text,
        )
    )


def table_amounts(t, carry=""):
    """Only emit complete local tables, with the row's own source and units."""
    out = []
    for m in sorted([*TABLE.finditer(t), *DEPOSIT.finditer(t)], key=lambda z: z.start()):
        purchase = m.re == DEPOSIT
        paid = not purchase and bool(m["income"])
        if not purchase and paid != bool(m["end"]):
            return
        scope = (carry + t[: m.start()])[-40:]
        required = (
            r"(?:购买银行理财产品的基本情况序号|本次.{0,17}进行现金管理的情况)$"
            if purchase
            else "赎回的情况$"
            if paid
            else "购买现金管理产品的情况$"
        )
        if not re.search(required, scope):
            return
        rows = re.split(r"[二三四五六]、|公司与上述|公司本次|注:", t[m.end() :], maxsplit=1)[0]
        if not rows or LIMIT.search(scope) or HISTORY.search(scope):
            return
        pos = 0
        while pos < len(rows):
            part = (DEPOSIT_ROW if purchase else ROW).match(rows, pos)
            if not part or len(out) >= 5:
                return
            pos = part.end()
            chunk = (
                part["bank"]
                + "受托产品（"
                + part["src"]
                + "），"
                + ("赎回" if paid else "认购")
                + " "
                + part["amount"]
                + " 万元"
            )
            if paid:
                income = re.match(MONEY, rows[pos:])
                if not income:
                    return
                pos += len(income[0])
                chunk += "，收益 " + income[0] + " 万元"
            out.append(chunk)
    if out:
        # Equal amounts at the same bank can be two individual contracts.
        return (
            "本页产品表列示，"
            + "。".join(
                (
                    str(out.count(text)) + " 笔" + text.replace("，", "，每笔", 1)
                    if out.count(text) > 1
                    else text
                )
                for text in dict.fromkeys(out)
            )
            + "。"
        )


def read_transactions(pages, kind, title):
    if kind == "现金管理" and CASH.search(title):
        carry = ""
        for n, page in enumerate(pages[:4], 1):
            pieces = HISTORY.split(compact(page), maxsplit=1)
            text = pieces[0]
            table = table_amounts(text, carry)
            carry = text[-40:]
            if table and len(table) <= 190:
                return n, table
            hits = []
            for m in PAID.finditer(text):
                prior = re.split(r"[。;]", text[: m.start()])[-1]
                if NOT_PAID.search(prior + m[0][:3]) or LIMIT.search(prior):
                    continue
                hits.append(
                    "收回本金 "
                    + m["amount"]
                    + " "
                    + m["unit"]
                    + "，收益 "
                    + m["income"]
                    + " "
                    + m["currency"]
                )
            if hits and len("。".join(hits)) <= 165:
                return n, "本页列示，" + "。".join(hits) + "。"
            if len(pieces) > 1:
                break
    if kind == "减持" and SETTLED.search(title):
        choices = []
        for n, page in enumerate(pages[:10], 1):
            details = []
            for p in SELL.finditer(compact(page)):
                if re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)", p["shares"]):
                    name = p["name"].replace("回购专用证券账户", "回购专户")
                    details.append(name + "减持 " + p["shares"] + " 股，金额 " + p["amount"] + " 元")
            if details and len("。".join(details)) <= 165:
                choices.append((len(details), -n, details))
        if choices:
            _, neg, details = max(choices)
            return -neg, "本页减持表列示，" + "。".join(details) + "。"
