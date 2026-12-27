"""Public restructuring notices. Do not export contacts, bank accounts or applicant forms."""

import re
from datetime import date

from .base import ROOT, START, TODAY, check, clean, digest, grab, read, soup

ORIGIN = "https://pccz.court.gov.cn/pcajxxw/"
INDEX = ORIGIN + "pcgg/ggdh?lx=6"
NOTICE = ORIGIN + "pcgg/ggxq?id="
SOURCE = "全国企业破产重整案件信息网"
# The portal searches case-number tokens separately from full place names.
TERMS = "陕 陕西 西安 咸阳 宝鸡 渭南 延安 榆林 汉中 安康 商洛 铜川 杨凌 西咸".split()
REGION = re.compile(r"陕\d{2,4}破|" + "|".join(TERMS[1:]))
FILE = re.compile(r"^[（(]\d{4}[）)]陕\d{2,4}破[申预]?\d+号")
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


def results(phrase, request):
    by_id = {}
    expected = None
    for n in range(1, 51):
        data = request(
            ORIGIN + "pcgg/gglb",
            data=dict(start=START, end=TODAY, cbt=phrase, wslx=6, ajlx="999", pageNum=n),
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
            if not re.fullmatch(r"\d{4}-\d\d-\d\d", day):
                day = ""  # The portal uses relative timestamps on the day of release.
            by_id[hit[1]] = (day, clean(a["title"]), clean(publisher.get_text()))
        if len(by_id) == expected:
            return by_id
    raise ValueError("法院公告翻页未完成")


def detail(data, title, day):
    page = soup(data)
    a = page.select_one("#detail_content #cbt[title]")
    stamp = page.select_one(".detail_top_con")
    check(a and stamp and norm(a["title"]) == norm(FILE.sub("", title)), "法院公告详情标题不符")
    when = re.search(r"公开时间[：:](\d{4}-\d\d-\d\d)", norm(stamp.get_text()))
    check(when and (not day or when[1] == day), "法院公告详情日期不符")
    return when[1]


def collect(request=grab):
    index = {}
    for phrase in TERMS:
        for key, rec in results(phrase, request).items():
            check(key not in index or index[key] == rec, "法院公告跨查询不一致")
            index[key] = rec
    pending = []
    for k, (day, t, pub) in sorted(index.items()):
        stored = KNOWN.get(SECONDARY.get(k, k))
        if stored:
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
        posted = detail(request(identity(k)), t, day)
        pending.append(
            make(
                k,
                posted,
                t,
                party[1],
                "发布公告",
                "法院平台已公示。招募条件和有效期以管理人原文及后续补充公告为准，不据此认定已选定投资人。",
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
