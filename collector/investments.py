"""Investment announcements and portfolio developments have different meanings."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, urlsplit

import requests

from .base import START, TODAY, check, clean, digest, grab, soup

STARS = "https://www.casstar.com.cn/news-center/"
GUIDE = "https://www.sxcjtz.cn/ydjj1/zxzx/gsdt.htm"
KE = "https://www.sxkjkg.com/Investment.html"
GUIDE_ID = "o" + digest("陕西财金投资管理有限责任公司")
KE_ID = "o" + digest("陕西科技控股集团有限责任公司")
ROLE = "按机构公开发布日归档。未据此推断实际出资日、单笔出资额或具体基金。"


def investment_role(t):
    """Only an explicit action by the investor qualifies as a new investment item."""
    if re.search("荣获|入选|获奖|峰会|榜单|路演|论坛|赋能|签约|对接会|走访|调研", t):
        return ""
    if re.search(
        r"中科创星(?:种子轮|天使轮|Pre-A轮|A轮|B轮|联合|持续|独家|战略|再次|追加|跟随|连续){0,3}(?:领投|跟投|参投|加注|投资(?!企业|机构|项目|组合|案例|团队|基金))[^。]{0,22}「[^」]+」|「[^」]+」获中科创星.{0,18}领投",
        t,
    ):
        return "基金下投"
    if re.search(
        r"中科创星(?:投资企业|.{0,8}轮项目|深度孵化项目)「[^」]+」.{0,18}(?:融资|获投|完成.*轮)", t
    ):
        return "被投企业融资"
    if re.search("中科创星.*(?:投资企业|布局).*?(?:上市|登陆港交所|IPO)", t):
        return "投后动态"
    return ""


def star_page(raw, page):
    idx = soup(raw)
    dates = []
    rows = []
    for a in idx.select("a[href]"):
        h = a.select_one("h2.title")
        if not h:
            continue
        t = clean(h.get_text())
        d = a.select_one("span.time").get_text(strip=True)
        check(re.fullmatch(r"20\d\d-\d\d-\d\d", d) and d <= TODAY, "机构发布日格式变化")
        dates.append(d)
        role = investment_role(t)
        if not role or d < START:
            continue
        doc = urljoin(page, a["href"])
        check(
            doc.startswith("https://")
            and urlsplit(doc).hostname in ["mp.weixin.qq.com", "www.casstar.com.cn"],
            "机构原文链接变化",
        )
        project = re.search("「([^」]+)」", t)
        marker = project[1] if project else ""
        links = [[page, "中科创星官网 · 资讯中心", d + " · " + t]]
        if doc.startswith(("https://mp.weixin.qq.com/s/", "https://www.casstar.com.cn/news/")):
            links.append([doc, "机构原文 · " + t])
        body = ROLE if role == "基金下投" else "记录被投企业后续进展。未据此认定中科创星参与本轮出资。"
        row = dict(
            id="p" + digest("star", d, t),
            org="casstar",
            kind=role,
            level="官方目录",
            source="中科创星",
            date=d,
            dateType="发布日",
            title=t,
            links=links,
            body=body,
            tags=["pe", "ipo"] if role == "被投企业融资" else ["pe"],
        )
        if marker:
            row["story"] = "中科创星 · " + marker
        rows.append(row)
    check(dates, "未识别机构发布日")
    nxt = idx.select_one(".ajax-next a[href]")
    return dates, rows, (urljoin(page, nxt["href"]) if nxt else "")


def stars():
    # The publisher sometimes omits its public YR2 and Root YR-by-X1
    # intermediates. Supply the missing links for this origin alone, keeping
    # hostname, time and trust-chain validation on. These are not root CAs.
    # https://letsencrypt.org/certs/gen-y/int-yr2.pem
    # https://letsencrypt.org/certs/gen-y/root-yr-by-x1.pem
    with TemporaryDirectory() as tmp:
        bundle = Path(tmp) / "issuers.pem"
        ca = Path(requests.certs.where()).read_bytes()
        chain = Path(__file__).with_name("casstar-chain.pem").read_bytes()
        bundle.write_bytes(ca + b"\n" + chain)
        return star_archive(str(bundle))


def star_archive(bundle):
    url = STARS
    records = {}
    cutoff = START
    for n in range(1, 55):
        dates, rows, nxt = star_page(grab(url, verify=bundle, allow_redirects=False), url)
        for r in rows:
            records[r["id"]] = r
        if min(dates) < cutoff or not nxt:
            break
        check(nxt == STARS + "page/" + str(n + 1) + "/", "机构翻页地址不匹配")
        url = nxt
    else:
        raise ValueError("机构列表超出分页限额")
    note = f"追溯至 2026 年初，核对 {n} 页。只在标题明确披露投资、领投等时记为下投。按品牌收录，未分配至具体管理人或产品。"
    orgs = {"casstar": dict(kind="source", name="中科创星", scope="陕西关联创投品牌", src=STARS)}
    return list(records.values()), orgs, note


def guide():
    """Annual archive, including separate portfolio visits and financing news."""
    url = GUIDE
    seen = set()
    rows = []
    for n in range(1, 36):
        index = soup(grab(url))
        dates = []
        for a in index.select('a[href*="/info/"]'):
            h, d = a.find("h3"), a.select_one(".time")
            if not h or not d:
                continue
            day = clean(d.get_text())
            check(re.fullmatch(r"20\d\d-\d\d-\d\d", day) and day <= TODAY, "省引导基金列表日期待核")
            dates.append(day)
            t = clean(h.get_text()).replace("\u200b", "")
            link = urljoin(url, a["href"])
            if day < START or link in seen:
                continue
            check(link.startswith("https://www.sxcjtz.cn/info/"), "省引导基金链接异常")
            seen.add(link)
            if "投后" in t:
                kind = "投后动态"
            elif "被投企业" in t and "融资" in t:
                kind = "被投企业融资"
            elif re.search("子基金.{0,20}(?:完成投资|完成对.*投资|领投|跟投|参投)", t):
                kind = "基金下投"
            else:
                continue
            body = "省引导基金披露的投后跟踪，不计作新增下投。"
            if kind == "被投企业融资":
                body = "被投企业新一轮融资。投资方与本轮出资情况以该次披露为准。"
            if kind == "基金下投":
                body = ROLE
            if "湃来生物" in t and day == "2026-11-17":
                body = "省引导基金披露，子基金三元航科成长基金的被投企业湃来生物完成逾千万元种子轮融资，西安三元资本领投，武汉聚华传新跟投。"
            if "质子汽车" in t and day == "2026-09-01":
                body = "省引导基金举行质子汽车、中科西光专场投融资路演。文中提及的 1.2 亿元及 500 万元为此前投资，未计入本年新增下投。"
            if t.startswith("投后赋能动态】"):
                t = "【" + t
            row = dict(
                id="p" + digest("guide", link),
                org=GUIDE_ID,
                kind=kind,
                level="官方目录",
                source="陕西省政府投资引导基金",
                date=day,
                dateType="发布日",
                title=t,
                links=[[link, t]],
                body=body,
                tags=["pe", "state"],
            )
            if kind == "被投企业融资":
                row["tags"].append("ipo")
            if "秦氢元" in t:
                row["story"] = "秦氢元 · 企业融资与投后进展"
            rows.append(row)
        check(dates, "省引导基金列表结构发生变化")
        more = next((a["href"] for a in index.select("a[href]") if a.get_text(strip=True) == "下页"), "")
        if not more or min(dates) < START:
            break
        nxt = urljoin(url, more)
        check(nxt != url and nxt.startswith(GUIDE[:-4] + "/"), "引导基金分页异常")
        url = nxt
    else:
        raise ValueError("引导基金页数超出限额")
    return (
        rows,
        {},
        f"回溯省引导基金 2026 年公开栏目，共检查 {n} 页。投后走访、路演及所投企业再次融资单列。",
    )


def tech():
    base = soup(grab(KE))
    rows = []
    dates = []
    for a in base.select('a[href*="/news_det"]'):
        t = clean(a.get_text())
        if not t or not re.search("陕西科控投资完成.{1,40}投资", t):
            continue
        link = urljoin(KE, a["href"])
        check(link.startswith("https://www.sxkjkg.com/news_det"), "科控详情地址异常")
        detail = clean(soup(grab(link)).get_text(" "))
        hit = re.search(r"首页\s+(\d{1,2})\s+(20\d\d)\s*-\s*(\d\d)\s+" + re.escape(t[:8]), detail)
        check(hit, "科控投资详情日期异常")
        day = f"{hit[2]}-{hit[3]}-{int(hit[1]):02d}"
        dates.append(day)
        if not START <= day <= TODAY:
            continue
        body = ROLE
        if "晨盛宏远" in t and "铜川基金" in detail and "数百万元" in detail:
            body = "陕西科控投资管理的铜川基金向陕西晨盛宏远新材料有限公司完成数百万元天使轮投资，用于 CT 阳极靶材研发制造、产业化等。"
        elif "麦克斯韦" in t and "榆林基金" in detail and "数百万元" in detail:
            body = "陕西科控投资榆林基金完成数百万元天使轮投资，支持西安交通大学团队推进医疗产品研发和成果转化。"
        rows.append(
            dict(
                id="p" + digest(link),
                org=KE_ID,
                level="公开报道",
                date=day,
                dateType="发布日",
                source="陕西科技控股集团",
                title=t,
                kind="基金下投",
                tags=["pe", "state"],
                body=body,
                links=[[link, t]],
            )
        )
    check(base.select('a[href*="/news_det"]'), "科控投资栏目待复核")
    return rows, {}, "核对科控集团投资动态栏及对应详情。仅纳入明确完成投资的披露，按文中基金简称展示。"
