"""Read current incentive terms. Keep options, shares, proposals and completed awards separate."""

import datetime as dt
import re

from .transactions import compact

N = r"(?:[1-9]\d{0,2}(?:,\d{3})+|0|[1-9]\d{0,11})(?:\.\d{1,8})?"
PRICE = N + r"元/[股份]"
DATE = r"20\d{2}年\d{1,2}月\d{1,2}日"
HISTORY = re.compile(
    r"(?:已履行|历次|前期|此前|上次|前次|原(?:行权|授予)价格|历史调整|审议程序|曾于|历次调整)"
    r"|[一二三四]、.{0,24}?(?:情况|程序|沿革|基本信息|过程|概述|批准)"
)
CHANGE = re.compile(r"调整.{0,65}(?:行权价|授予价)")
ACCOUNT = re.compile("员工持股.*开户")
EXERCISE = re.compile(r"(?<!限制)行权(?:的)?(?:实施|安排)|可行权(?:的)?提示")
PLAN = re.compile(
    r"(?P<edition>20\d\d年(?:度)?|第[一二三四五六七八九十]+期)"
    r"(?P<name>员工持股计划|资产收购相关限制性股票激励计划|股票期权(?:与|及)限制性股票激励计划|"
    r"股票期权激励计划|限制性股票激励计划)"
)
SUMMARY = re.compile("重要(?:内容)?提示[:：]?|特别提示[:：]?")
FORMULA = re.compile(
    r"(?:行权|授予)价(?:格)?(?:调整为|为)?[:=]?"
    r"[PpϝϜ0-9a-zA-Z.×÷*+()＝=/%\-]{0,62}([=≈])(" + PRICE + ")"
)
CHANGE_PAIR = re.compile(r"(?:授予|行权)价(?:格)?:?由(" + PRICE + r")调整(?:为|至)(" + PRICE + r")")
QUANTITY_PAIR = re.compile(
    r"(?:限制性股票|股票期权)(?:授予)?数量:?由("
    + N
    + r"(?:万)?[股份])调整(?:为|至)("
    + N
    + r"(?:万)?[股份])"
)


def guarded(title):
    """An older price or an account number cannot serve as a fallback excerpt."""
    return CHANGE.search(title) or ACCOUNT.search(title)


def exercise_schedule(page, title, posted):
    """An implementation notice contains the entire grant history. Use its labelled summary only."""
    text = compact(page)
    mark = SUMMARY.search(text[:450])
    if not mark or re.search("终止|取消|更正|暂停|补充|变更|延期|限制行权|未成就|调整", title):
        return
    head = re.split(r"一、|已履行|历次|前期|审议程序", text[mark.end() : mark.end() + 680], 1)[0]
    if re.search("上次|前次|原定|尚未|暂缓|预计|取消|暂停|不超过|未达|未满足", head):
        return
    quantities = re.findall(r"(?:股票期权)?(拟|可)行权数量(?:为|:)?(" + N + r"万?份)", head)
    if len(quantities) != 1 or not re.search("[1-9]", quantities[0][1]):
        return
    label, quantity = quantities[0]
    body = f"本次股票期权{label}行权数量为 {quantity}。"
    dates = []
    # An authorisation date or general validity period can precede the actual first trading day.
    actual = r"实际可行权(?:期限|期|时间)"
    windows = re.findall(actual + r"(?:为|:)?自?(" + DATE + r")(?:起)?[-~—至到](" + DATE + r")", head)
    if re.search(actual, head):
        if len(windows) != 1 or len(re.findall(actual, head)) != 1:
            return
        start, end = windows[0]
        try:
            first, last = (dt.datetime.strptime(d, "%Y年%m月%d日").date().isoformat() for d in (start, end))
        except ValueError:
            return
        if first > last or (posted and last < posted):
            return
        body += f"实际可行权期限为 {start} 至 {end}，具体行权日以公告为准。"
        dates = [[first, "实际可行权起始日"], [last, "行权截止"]]
    return body, dates


def plan_story(row, company):
    """Only a unique, explicit named plan on the primary filing identifies a timeline."""
    story = row.get("story", "")
    if row.get("kind") != "股权激励" or (story and not re.fullmatch(r"[0-9a-f]{16}", story)):
        return story
    if not row.get("links") or len(row["links"][0]) < 2:
        return story
    source = compact(row["links"][0][1])
    if re.search("子公司|持股平台|拟收购|修订前|标的公司", source):
        return story
    matches = set(PLAN.findall(source))
    if len(matches) != 1:
        return story
    edition, name = matches.pop()
    if edition[:4].isdigit():
        if edition[:4] > row["date"][:4]:
            return story
        edition = edition[:4] + " 年"
        if name == "股票期权与限制性股票激励计划":
            name = "股票期权与限制性股票"
        if name == "资产收购相关限制性股票激励计划":
            name = "资产收购相关限制性股票"
    return company + " · " + edition + name


def current_price(texts, title):
    kind = "行权价" if "行权价" in title else "授予价"
    if re.search("拟调整|暂缓|取消|更正|撤回|终止", title) or ("行权价" in title and "授予价" in title):
        return
    years = list(dict.fromkeys(re.findall(r"20\d\d年", title)))
    # The first-page decision can report an explicit before-and-after pair.
    front = HISTORY.split(texts[0][:1500], 1)[0]
    pairs = set(CHANGE_PAIR.findall(front))
    if (
        len(pairs) == 1
        and len(years) <= 1
        and re.search("同意|本次调整|调整后|重要内容提示|特别提示", front)
    ):
        old, new = pairs.pop()
        if (
            old[-1] != new[-1]
            or not re.search(kind + r"(?:格)?:?由" + re.escape(old), front)
            or re.search("拟调整|尚未审议|取消调整|暂不调整|预计|拟将|假设|举例|未通过|未获通过", front)
        ):
            return
        out = f"{kind}由 {old} 调整为 {new}"
        quantities = set(QUANTITY_PAIR.findall(front))
        if len(quantities) == 1 and "数量" in title:
            before, after = quantities.pop()
            if before[-1] == after[-1]:
                out += f"，数量由 {before} 调整为 {after}"
        return 1, out + "。"
    # Use only explicit conclusions/calculations in the current adjustment
    # section. Never evaluate PDF-supplied expressions or reprice the award.
    candidates = []
    live = False
    for no, text in enumerate(texts, 1):
        marker = list(
            re.finditer(
                r"调整结果|调整后(?:的)?(?:首次|预留)|行权价格调整说明|(?:二|三)、(?:本次)?调整(?:的)?(?:情况|事由|原因|方法)|本次调整后",
                text,
            )
        )
        if marker:
            first = marker[0].start()
            live = True
        elif live:
            first = 0
        else:
            continue
        fragment = text[first:]
        stop = re.search(
            r"[三四五六]、(?:本次调整对|本次调整的影响|监事会|律师|法律意见|备查文件)|曾于|此前|前次调整",
            fragment,
        )
        if stop:
            fragment = fragment[: stop.start()]
        for m in FORMULA.finditer(fragment):
            if not re.search(r"\d[+\-×÷(]|\d\)", m[0]):
                continue
            prefix = fragment[max(0, m.start() - 86) : m.start()]
            context = re.findall(r"(20\d\d年)(?:股票期权|限制性股票)", prefix)
            year = context[-1] if context else ""
            if (year and years and year not in years) or re.search(
                "假设|举例|历次调整|此前|示例|原方案", prefix
            ):
                continue
            candidates.append((no, year, ("约 " if m[1] == "≈" else "") + m[2]))
        for m in re.finditer(
            r"本次调整后.{0,45}?" + kind + "格由(" + PRICE + r")调整为(" + PRICE + r")", fragment
        ):
            if len(years) <= 1 and m[1][-1] == m[2][-1]:
                candidates.append((no, "", m[2]))
        for m in re.finditer(r"调整后的预留授予价格:(" + PRICE + r")", fragment):
            if len(years) <= 1 and "首次授予价格" not in fragment and "行权价" not in title:
                kind = "预留授予价"
                candidates.append((no, "", m[1]))
        if stop:
            break
    if len(years) > 1:
        origins = {n for n, _, _ in candidates}
        if len(origins) != 1 or {y for _, y, _ in candidates} != set(years):
            return
        prices = {y: {v for _, z, v in candidates if y == z} for y in years}
        if any(len(v) != 1 for v in prices.values()):
            return
        return origins.pop(), "，".join(f"{y}计划{kind}调整为 {prices[y].pop()}" for y in years) + "。"
    if candidates and len({v.removeprefix("约 ") for _, _, v in candidates}) == 1:
        no, _, value = candidates[-1]
        if value.startswith("约 "):
            return no, f"调整后{kind}约为 {value[2:]}。"
        return no, f"调整后{kind}为 {value}。"


def read_incentive(pages, title, posted=""):
    if not pages:
        return
    text = compact(pages[0])
    if ACCOUNT.search(title):
        if not re.search("开户(?:已)?完成|已完成.{0,25}开户", title + text[:600]) or re.search(
            "尚未完成|拟开户|开户失败", title + text[:600]
        ):
            return
        if len(set(re.findall(r"开户(?:日期|时间):(" + DATE + r")", text))) != 1:
            return
        m = re.search(r"开户(?:日期|时间):(" + DATE + r")", text)
        if not m:
            return
        try:
            day = dt.datetime.strptime(m[1], "%Y年%m月%d日").date()
        except ValueError:
            return
        if posted and day.isoformat() > posted:
            return
        body = f"员工持股计划于 {m[1]} 完成开户。"
        if re.search("截至本公告披露日.{0,30}尚未持有公司股票", text):
            body += "披露时尚未持有公司股票。"
        return 1, body
    if CHANGE.search(title):
        return current_price([compact(p) for p in pages[:16]], title)
    mark = SUMMARY.search(text[:450])
    if not mark or re.search("未成就|不符合|终止|草案|调整|更正|补充|回购注销|员工持股", title):
        return
    head = HISTORY.split(text[mark.end() : mark.end() + 500], 1)[0]
    head = re.split(r"一、|现将|公司于20\d\d年|以下简称|根据《", head, maxsplit=1)[0]
    # Preserve labels as printed. Do not combine two tranches or infer a
    # headcount from an amount, and do not convert conditions into delivery.
    facts = {}
    fields = {
        "日期": (
            r"(?:预留|首次)?(?:授予登记完成日|登记完成时间|登记日|授予日)|上市流通日期?|本次归属日",
            DATE,
        ),
        "数量": (
            r"(?:股票期权|限制性股票)?(?:首次|预留)?(?:授予登记|授予|登记|注销|回购|可行权|可解除限售的股份|拟归属股票|归属股票|归属|上市股数)数量|上市股数",
            N + r"万?[股份]",
        ),
        "人数": (r"(?:授予登记|授予|登记|归属股票|符合解除限售条件的激励对象)人数", N + "人"),
        "价格": (r"(?:授予|行权|回购)价格", PRICE),
    }
    for key, (label, value) in fields.items():
        for m in re.finditer("(" + label + r")(?:为|:|是)?(" + value + ")", head):
            if re.search(
                "不超过|上次|原定|原计划|此前|前次|尚未|取消", head[max(0, m.start() - 10) : m.start()]
            ):
                return
            if key == "日期":
                try:
                    dt.datetime.strptime(m[2], "%Y年%m月%d日")
                except ValueError:
                    return
            if key in facts and facts[key] != (m[1], m[2]):
                return
            facts[key] = (m[1], m[2])
    if len(facts) < 2 or "数量" not in facts:
        return
    if ("条件" in title and not re.search("可|拟", facts["数量"][0])) or (
        "登记" in title and "登记" not in str(facts)
    ):
        return
    body = "，".join(k + " " + v for k, v in facts.values()) + "。"
    return 1, body
