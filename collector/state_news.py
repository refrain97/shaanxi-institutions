"""Official news pagination. Only follow the publisher's own explicit successor links."""

from __future__ import annotations

import os
import re
from urllib.parse import urljoin, urlsplit

from .base import START, TODAY, check, clean, grab, previous, shift, soup

PAGES = {
    "陕煤集团": ("/index/Lists/index.html?id=14", "/index/Lists/index.html?id=15"),
    "陕投集团": ("/list/jituanyaowen",),
    "陕财投": ("/zxzx/gsdt1.htm",),
    "西安工投": ("/lists/feMfepM31577.html", "/lists/feMfepM31600.html"),
    "长安汇通": ("/lists/14",),
    "陕旅集团": ("/news/tr_10120.htm", "/news/tr_10121.htm"),
    "陕西有色": (
        "/SubModule/List.aspx?ClassId=46&channel_id=2",
        "/SubModule/List.aspx?ClassId=47&channel_id=2",
    ),
}


def dated_links(name, url, idx):
    """Keep directory publication dates, which may differ from dates in the abstract."""
    rules = {
        "长安汇通": (".xinwen-con", 'h2 a[href^="/show/"]', "h1"),
        "西安工投": (".news-con", 'h1 a[href*="/show/"]', "h2"),
        "陕财投": (".tw2-lrtu li", 'a[href*="info/"]', "time"),
        "陕投集团": ('a[href^="/article/"]', None, ".date"),
    }
    top, head, stamp = rules[name]
    for box in idx.select(top):
        link = box.select_one(head) if head else box
        stampnode = box.select_one(stamp)
        if not link or not stampnode:
            continue
        href = urljoin(url, link["href"])
        if urlsplit(href).netloc != urlsplit(url).netloc or not href.startswith("https://"):
            continue
        namebox = link.select_one(".title") if name == "陕投集团" else link.select_one("h3") or link
        if namebox is None:
            continue
        title = clean(namebox.get_text(" ")).replace("\u200b", "")
        yr = stampnode.select_one(".year")
        day = stampnode.select_one(".day")
        when = (
            yr.get_text(strip=True) + "-" + day.get_text(strip=True)
            if yr and day
            else stampnode.get_text(strip=True)
        )
        if title:
            yield title, when, href


def target_day(name):
    if os.getenv("ARCHIVE_SCAN") == "1":
        return START
    report = next((r for r in previous().get("reports", []) if r["name"] == name), {})
    last = (report.get("lastSuccess") or "")[:10]
    return max(START, shift(last, -7)) if START <= last <= TODAY else START


def next_page(name, first, current, doc, n):
    if name == "陕财投":
        for tag in doc.select("a[href]"):
            if tag.get_text(strip=True) not in ("下页", "下一页"):
                continue
            href = urljoin(current, tag["href"])
            root = urljoin(first, "gsdt1/")
            check(re.fullmatch(re.escape(root) + r"[1-9]\d{0,3}\.htm", href), "陕财投页码不匹配")
            if current != first:
                last = int(current.rsplit("/", 1)[1].split(".")[0])
                check(href == root + str(last - 1) + ".htm", "陕财投目录跳页")
            return href
        return None
    if name == "陕西有色":
        expected = first.replace("&channel_id=", f"&page={n}&channel_id=")
    elif name == "陕旅集团":
        expected = first + "?cur_page=" + str(n)
    else:
        expected = first + ("&" if "?" in first else "?") + "page=" + str(n)
    for tag in doc.select("a[href]"):
        if urljoin(current, tag["href"]) == expected:
            return expected
    # A wrong same-page or external URL is not an end-of-list signal.
    for tag in doc.select(".pagination a[href], .page_box a[href]"):
        if tag.get_text(strip=True) in (str(n), "下页", "下一页", "下一页»", "›") and tag["href"] not in (
            "#",
            "javascript:void(0);",
        ):
            raise ValueError("国企目录下一页未通过校验")
    return None


def archive(name, origin, parser, *, begin=None, fetch=grab, checked=None):
    """Incremental reads reach the last good date. Full reviews go back to 2026."""
    cutoff = begin or target_day(name)
    result = {}
    pages = 0
    for path in PAGES[name]:
        first = current = urljoin(origin, path)
        old = set()
        for n in range(1, 91):
            key = (name, cutoff, first, current)
            cached = checked.get(key) if checked is not None else None
            if cached is None:
                doc = soup(fetch(current, tries=1, timeout=(7, 16)))
                links = {
                    href: (title, date)
                    for title, date, href in parser(name, current, doc)
                    if date and date <= TODAY
                }
            else:
                links, nxt = cached
            check(links, "未识别带日期的新闻目录")
            fresh = {k: v for k, v in links.items() if k not in old}
            check(fresh, "国企目录未前进")
            days = sorted(v[1] for v in fresh.values())
            check(n != 1 or days[-1] >= START, "栏目尚无本年度可核日期")
            for k, v in fresh.items():
                check(k not in result or result[k][1] == v[1], "同一国企原文的披露时间冲突")
                if v[1] >= START:
                    result.setdefault(k, v)
            old.update(links)
            pages += 1
            # Ignore an old pinned article. At least half a page must predate the cutoff.
            if cached is None:
                nxt = (
                    None
                    if days[(len(days) - 1) // 2] < cutoff
                    else next_page(name, first, current, doc, n + 1)
                )
                if checked is not None:
                    checked[key] = (links, nxt)
            if not nxt:
                break
            current = nxt
        else:
            raise ValueError("国企栏目需分批复核")
    if checked is not None:
        checked.clear()
    return result, pages
