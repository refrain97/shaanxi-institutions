"""Public restructuring notices. Do not export contacts, bank accounts or applicant forms."""

import re
from datetime import date

from .base import ROOT, START, TODAY, check, clean, digest, grab, read, shift, soup

ORIGIN = "https://pccz.court.gov.cn/pcajxxw/"
INDEX = ORIGIN + "pcgg/ggdh?lx=6"
NOTICE = ORIGIN + "pcgg/ggxq?id="
SOURCE = "全国企业破产重整案件信息网"
# The portal searches case-number tokens separately from full place names.
TERMS = "陕 陕西 西安 咸阳 宝鸡 渭南 延安 榆林 汉中 安康 商洛 铜川 杨凌 西咸".split()
REGION = re.compile(r"陕\d{2,4}破|" + "|".join(TERMS[1:]))
FILE = re.compile(r"^[（(]\d{4}[）)]陕\d{2,4}破[申预]?\d+号")
RELATIVE = re.compile(r"(?:刚刚|刚才|今天(?:\d{1,2}:\d{2})?|\d{1,3}(?:秒|分钟|小时)前)")
KNOWN = read(ROOT / "collector/restructuring.json")
SECONDARY = {v["also"][0]: k for k, v in KNOWN.items() if "also" in v}


def norm(text):
    return re.sub(r"\s", "", clean(text))


def identity(key):
    check(re.fullmatch(r"[a-f0-9A-F]{32}", key), "法院公告编号不完整")
    return NOTICE + key


def make(key, day, title, subject, stage, summary, dates=(), also=None, verified=True):
    check(START <= date.fromisoformat(day).isoformat() <= TODAY, "法院公告日期超界")
    docket = FILE.match(title)
    links = [[identity(key), title]]
    if also:
        links.append([identity(also[0]), also[1]])
    check(subject and subject.split("等")[0] in title and REGION.search(title), "法院公告主体未对应")
    story = subject + " · " + (docket[0] if docket else "预重整招募" if "预重" in title else day + " 招募")
    row = dict(
        id="ct" + key,
        org="ct" + digest(subject),
        date=day,
        kind="资产预处置" if stage == "资产预处置" else "重整与清算招募",
        title=FILE.sub("", title).strip(),
        target=subject,
        story=story,
        stage=stage,
        source=SOURCE,
        body=summary,
        links=links,
        dateType="公开日",
        tags=["risk", "deal"],
        level="原文核读" if verified else "公示字段",
    )
    if dates:
        for when, label in dates:
            check(date.fromisoformat(when).isoformat() >= day and label, "招募日程早于公告")
        row["dates"] = dates
    return row


def reviewed():
    return [
        make(
            k,
            v["date"],
            v["title"],
            v["subject"],
            v["stage"],
            v["summary"],
            v["dates"],
            v.get("also"),
            len(v["dates"]) > 0 or "7 个工作日" in v["summary"],
        )
        for k, v in KNOWN.items()
    ]


def parties(events):
    return {
        e["org"]: dict(name=e["target"], kind="source", scope="法院公示涉及主体", src=e["links"][0][0])
        for e in events
    }


def results(phrase, request, *, start=START, end=TODAY):
    by_id = {}
    expected = None
    for n in range(1, 51):
        data = request(
            ORIGIN + "pcgg/gglb",
            data=dict(start=start, end=end, cbt=phrase, wslx=6, ajlx="999", pageNum=n),
            headers={"Referer": INDEX, "X-Requested-With": "XMLHttpRequest"},
            tries=1,
        )
        page = soup(data)
        counter = page.select_one(".caseList .in_all span")
        check(counter and counter.get_text(strip=True).isdigit(), "法院公告未取得计数")
        total = int(counter.get_text(strip=True))
        check(expected is None or expected == total, "法院招募分页总数变化")
        expected = total
        rows = page.select(".caseList li.clearfix")
        check(len(rows) == min(10, total - len(by_id)), "法院公告分页不完整")
        for li in rows:
            a = li.select_one(".cbt a[title][href]")
            publisher = li.select_one(".center")
            issued = li.select_one(".date")
            check(a and publisher and issued, "法院公告缺少公示字段")
            hit = re.fullmatch(r"pcgg/ggxq\?id=([a-fA-F0-9]{32})", a["href"].strip())
            check(hit and hit[1] not in by_id, "法院公告链接或页码异常")
            day = issued.get_text(strip=True)
            if RELATIVE.fullmatch(norm(day)):
                day = ""
            else:
                check(
                    start <= day <= end and date.fromisoformat(day).isoformat() == day,
                    "法院公告检索日期越界",
                )
            by_id[hit[1]] = (day, clean(a["title"]), clean(publisher.get_text()))
        if len(by_id) == expected:
            return by_id
    raise ValueError("法院公告翻页未完成")


def confirmed_day(phrase, key, expected, request, cache):
    """Confirm relative timestamps with two disjoint official date filters, including at midnight."""
    matched = []
    for day in (TODAY, shift(TODAY, -1)):
        if (phrase, day) not in cache:
            cache[phrase, day] = results(phrase, request, start=day, end=day)
        row = cache[phrase, day].get(key)
        if row:
            check(row[1:] == expected[1:], "法院公告单日检索主体或标题变化")
            matched.append(day)
    check(len(matched) == 1 and matched[0] >= START, "法院相对时间未能单日定位")
    return matched[0]


def detail(data, title, day, *, confirmed=False):
    page = soup(data)
    a = page.select_one("#detail_content #cbt[title]")
    stamp = page.select_one(".detail_top_con")
    check(a and stamp and norm(a["title"]) == norm(FILE.sub("", title)), "法院公告详情标题不符")
    text = norm(stamp.get_text())
    when = re.search(r"公开时间[：:](\d{4}-\d\d-\d\d)", text)
    if (
        not when
        and day
        and confirmed
        and re.search(r"公开时间[：:]" + RELATIVE.pattern + r"(?=公开人|浏览次数|$)", text)
    ):
        return day
    check(when and (not day or when[1] == day) and date.fromisoformat(when[1]), "法院公告详情日期不符")
    return when[1]


def registration(data, posted):
    """Read only the dedicated public field. Never export the rest of the contact block."""
    stamp = soup(data).select_one(".detail_top_con")
    if not stamp:
        return []
    hit = re.search(
        r"报名截止时间[：:](\d{4}-\d\d-\d\d)([01]\d|2[0-3]):([0-5]\d)(?!\d)", norm(stamp.get_text())
    )
    if not hit:
        return []
    check(date.fromisoformat(hit[1]) and hit[1] >= posted, "招募报名时间早于公开日")
    return [[hit[1], f"报名截止 {hit[2]}:{hit[3]}"]]


def collect(request=grab):
    index = {}
    phrases, days = {}, {}
    for phrase in TERMS:
        for key, rec in results(phrase, request).items():
            if key in index:
                old = index[key]
                check(
                    old[1:] == rec[1:] and (not old[0] or not rec[0] or old[0] == rec[0]),
                    "法院公告跨查询不一致",
                )
                if not old[0]:
                    continue
            index[key] = rec
            phrases[key] = phrase
    pending = []
    for k, (day, t, pub) in sorted(index.items()):
        stored = KNOWN.get(SECONDARY.get(k, k))
        if stored:
            if not day:
                day = confirmed_day(phrases[k], k, index[k], request, days)
                raw = request(identity(k))
                detail(raw, t, day, confirmed=True)
                dates = registration(raw, day)
                if stored.get("checkRegistration"):
                    check(dates == stored["dates"][:1], "法院招募截止时间变化，需核对补充公告")
            expected = stored["also"][1] if k in SECONDARY else stored["title"]
            check(
                norm(t) == norm(expected)
                and stored["date"] == day
                and stored["subject"].split("等")[0] in pub,
                "法院历史公告标识变化",
            )
            continue
        if not (REGION.search(t) and re.search("投资人|投资者|资产预处置|预处置资产|招募", t)):
            continue
        party = re.match(
            r"([\u4e00-\u9fff（）A-Za-z]{3,42}?(?:有限公司|有限责任公司|合伙企业|电器厂))", norm(pub)
        )
        if not party or party[1] not in t or "管理人" not in pub:
            continue
        relative = not day
        if relative:
            day = confirmed_day(phrases[k], k, index[k], request, days)
        raw = request(identity(k))
        posted = detail(raw, t, day, confirmed=relative)
        pending.append(
            make(
                k,
                posted,
                t,
                party[1],
                "发布公告",
                "法院平台已公示。招募条件和有效期以管理人原文及后续补充公告为准，不据此认定已选定投资人。",
                dates=registration(raw, posted),
                verified=False,
            )
        )
    baseline = reviewed()
    check(index, "法院来源未找到任何历史记录，待核")
    rows = baseline + pending
    matched = len((set(KNOWN) | set(SECONDARY)) & set(index))
    return (
        rows,
        parties(rows),
        f"按陕西案号和省市名称检索投资人招募栏，翻至末页。检出 {len(index)} 个公示编号，其中与原核读档案匹配 {matched} 个。相同公示保留来源，报名截止不等于招募成功。",
    )
