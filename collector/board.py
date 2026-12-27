"""National Equities Exchange and Quotations public disclosure register.

These are candidates for checking a fund's involvement. Only reviewed rows
with an issuer's actual result may be added to the investment counter.
"""

import datetime as dt
import json
import re
import time

from .base import START, TODAY, check, clean, grab
from .recovery import retry

HOST = "https://www.neeq.com.cn"
INDEX = HOST + "/disclosure/announcement.html"
ENDPOINT = HOST + "/disclosureInfoController/companyAnnouncement.do"
# “股票定向发行认购提前结束暨认购结果公告” places a phrase between
# the issuance and the result. Search the result itself, then verify its title.
KEYWORDS = ("认购结果", "定向发行情况报告", "定向发行说明书")
REGION = re.compile(
    "陕西|西安|咸阳|宝鸡|铜川|渭南|延安|榆林|汉中|安康|商洛|杨凌|西咸|陕投|陕财|陕金|陕煤|陕建|陕国投|西高投|中科创星"
)
FILE = r"[a-zA-Z0-9_]{12,48}"


def query(keyword, page, start=START, end=TODAY):
    data = {
        "noticeType[]": "5",
        "disclosureType[]": "5",
        "disclosureSubtype[]": "",
        "page": page,
        "companyCd": "",
        "isNewThree": "1",
        "keyword": keyword,
        "xxfcbj[]": "3",
        "hyType[]": "",
        "needFields[]": [
            "companyCd",
            "companyName",
            "disclosureTitle",
            "disclosurePostTitle",
            "destFilePath",
            "publishDate",
            "xxfcbj",
            "destFilePath",
            "fileExt",
            "xxzrlx",
        ],
        "siteId": "1",
        "sortfield": "xxssdq",
        "sorttype": "asc",
        "startTime": start,
        "endTime": end,
    }
    cb = "jQuery_" + str(time.time_ns() // 1_000_000)
    raw = grab(
        ENDPOINT, headers={"Referer": INDEX}, params={"callback": cb}, data=data, tries=1, timeout=(7, 21)
    )
    response = raw.decode("utf-8").strip()
    # Parse the returned array as data. Never run a JSONP response.
    rows = json.loads(response[response.index("[") : response.rindex("]") + 1])
    info = rows[0]["listInfo"]
    check(info["number"] == page and 0 <= info["totalPages"] <= 300, "股转系统页码异常")
    return info


def trusted(record):
    ident, stock, date, title, url, word = record
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or not START <= date <= TODAY:
        return False
    return bool(
        re.fullmatch(r"\d{6}\.NQ", stock)
        and word in (*KEYWORDS, "发行认购结果")
        and word in title
        and re.fullmatch("n" + FILE, ident)
        and url == HOST + "/disclosure/" + date[:4] + "/" + date + "/" + ident[1:] + ".pdf"
    )


def search(keyword, start=START, end=TODAY):
    info = retry(query, keyword, 0, start, end)
    total, count = info["totalElements"], info["totalPages"]
    by_id = {}
    for page in range(count):
        if page:
            info = retry(query, keyword, page, start, end)
        check(info["totalElements"] == total and info["totalPages"] == count, "股转公告分页期间发生变化")
        for row in info["content"]:
            path = row["destFilePath"]
            date = dt.date.fromisoformat(row["publishDate"]).isoformat()
            ident = "n" + path.rsplit("/", 1)[-1].split(".")[0]
            title = re.sub(r"^\[[^]]+\]", "", clean(row["disclosureTitle"]))
            entry = [ident, row["companyCd"] + ".NQ", date, title, HOST + path, keyword]
            check(start <= date <= end and trusted(entry), "挂牌公司公告身份不符")
            check(ident not in by_id, "股转目录跨页重复")
            by_id[ident] = entry
    check(len(by_id) == total, "股转公告缺页")
    return list(by_id.values())


def queue():
    all_docs = {}
    for word in KEYWORDS:
        docs = search(word)
        print("挂牌公司公告", word, len(docs), flush=True)
        for entry in docs:
            key = entry[0]
            check(key not in all_docs or all_docs[key][:5] == entry[:5], "股转公告名称冲突")
            all_docs.setdefault(key, entry)
    check(all_docs, "未取得年度定向发行目录")
    return list(all_docs.values())


def text_layers(page):
    """Column breaks can separate a full legal name between two rows."""
    import unicodedata

    raw = page.get_text("text", sort=False)[:26000]
    ordered = page.get_text("text", sort=True)[:26000]
    # Preserve digits and suffixes, including numbered products. This step
    # is for a private reading list, never direct attribution on the site.
    compact = unicodedata.normalize("NFKC", raw)
    return raw + "\n|\n" + ordered, bool(REGION.search(re.sub(r"\s+", "", compact)))
