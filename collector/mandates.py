"""Identify the service being procured, independently of who is buying it."""

import datetime as dt
import re
from unicodedata import normalize

from .base import check

# The issuer's business, a funding source or a mention of an intermediary is not
# sufficient. Require a securities role and reject tenders for its ancillary work.
AUXILIARY = re.compile(
    r"可行性研究|可研(?:报告|编制|服务)|企业整合|尽(?:职调|调)|评级(?:机构|服务|项目|单位)|"
    r"法律(?:服务|顾问|意见)|律师事务所|律师服务|审计(?:报告|服务|机构|项目)|财务服务|"
    r"(?:资产|股权|价值)评估|会计师事务所|专项咨询|发行见证|印刷|档案整理|宣传片|设计服务|"
    r"(?:办公|营业)[场用]|(?:工程|项目)(?:建设|施工|监理)|物业|保安|电子设备|办公用品|"
    r"系统(?:开发|运维|升级|建设|采购)|平台建设|招标代理(?:机构|服务)|采购代理服务|软件采购|"
    r"消防|装修|绿化|网络安全|施工总承包|造价咨询|法律尽职|代建服务|存款银行|存放银行|"
    r"食堂|餐饮|印制|会务|会计服务|培训服务|办公楼|营销服务|信息技术服务|技术开发|选聘律所|"
    r"承销(?:商|机构)?.{0,6}招标代理|评选代理|顾问评审|审计及评估|信息系统|债券评级|"
    r"塑料|管材|塑胶|防抱死|登报|广告|招标文件编制|档案数字化|数据终端|数据采购|存储设备"
)
DEBT = re.compile(
    r"债券|公司债|企业债|永续债|专项债|私募债|科创债|离岸债|可转债|境外债|美元债|熊猫债|"
    r"债务融资工具|中期票据|短期融资券|超短融|永续票据|债务融资计划|发债|(?<![A-Z])(?:S?CP|PPN|DFI|MTN)(?![A-Z])"
)
PICK = r"选(?:聘|取|择|定|用)|遴选|聘请|招募|招选|比选|征集|确定|采购|招标|入围|申请入库"
STRUCTURED = re.compile(
    r"资产证券化|资产支持(?:证券|票据|专项计划)|房地产抵押贷款支持票据|(?<![A-Z])(?:REITS?|ABS|ABN|CMBS|CMBN)(?![A-Z])"
)
STATUS = (
    ("终止", "终止|取消招标|停止招标|撤销招标|取消采购"),
    ("废标", "废标|流标|招标失败|采购失败"),
    ("暂停", "暂停|中止"),
    ("更正", "更正|变更公告|澄清|延期|补充公告|答疑|更改公告|更正公示|变更公示"),
    ("候选人公示", "候选人|预中标|拟中标|拟成交|拟中选|拟入围"),
    ("中标公示", "中标|成交|中选(?:结果|公告|公示)|入围结果|选聘结果|采购结果|比选结果|遴选结果"),
    ("采购意向", "采购意向|采购计划|招标计划|需求征集|采购需求公示|招标预告|采购预告"),
    ("资格预审", "资格预审公告|资格预审邀请"),
    ("招标公告", "招标公告|采购公告|邀请公告|磋商公告|谈判公告|遴选公告|比选公告|征集公告|选聘公告|询比公告|入库公告"),
)


def bank_only(text):
    """An eligibility restriction is different from a bank winning an open mandate."""
    t = re.sub(r"\s+", "", normalize("NFKC", text))
    selected = re.search(r"本次招标(?:仅)?为(?:服务)?([IVX一二三四五六七八九十\d]+)标(?:项|段)[。；]", t)
    if selected:
        part = r"(?<![IVX一二三四五六七八九十\d])" + selected[1]
        if re.search(part + r"标(?:项|段)为[^。；]{0,90}银行类金融机构[。；]", t):
            return True
    if re.search(r"(?:证券公司|券商)(?:类|标段|入围)|银行.{0,10}(?:证券公司|券商)", t):
        return False
    if re.search(
        r"(?:本项目|本标段|本次招标|投标人|响应人|供应商)[^。；]{0,6}"
        r"(?:仅限|只接受|须为|必须为)(?:境内|国内|国有|商业|政策性)*银行(?!或|及|和|、)",
        t,
    ):
        return True
    return bool(re.search(r"(?:承销商|承销服务)(?:选聘)?[-—(]银行类(?:金融机构)?(?:\)|标段|招标|采购|$)", t))


def service(title):
    t = re.sub(r"\s+", "", normalize("NFKC", title)).upper()
    if not t or AUXILIARY.search(t) or bank_only(t):
        return ""
    role = re.search(
        r"承销|发行券商|受托管理人|计划管理人|管理人选聘|管理机构|财务顾问|融资顾问|主办券商|基金管理人|基金托管|承做机构|发行服务",
        t,
    )
    if STRUCTURED.search(t) and (
        role or re.search(rf"(?:{PICK}).{{0,9}}(?:券商|证券公司)|证券化(?:发行)?服务|REITS?项目发行", t)
    ):
        return "资产证券化"
    if re.search(
        "上市辅导|挂牌推荐|推荐挂牌|主办券商|保荐(?:机构|代表人|人|承销|服务)|IPO辅导|上市保荐|新三板做市",
        t,
    ):
        return "保荐与挂牌"
    if "承销" in t and (DEBT.search(t) or re.search(r"主承销商|承销商(?:选|招)|证券承销", t)):
        return "债券承销" if DEBT.search(t) else "证券承销"
    if re.search(r"(?:证券|股票|股份|股权|增发|配股|IPO|境外上市).{0,12}承销|发行券商", t):
        return "证券承销"
    if DEBT.search(t) and re.search(r"受托管理|债券做市|债券分销|发行(?:机构|服务)|发行人顾问", t):
        return "债券服务"
    if re.search("财务顾问|融资顾问|独立财顾", t) and (
        DEBT.search(t)
        or re.search(
            r"并购|重组|收购|重大资产|资产置换|股权|股份|上市|定增|新三板|资产注入|资本市场|证券|"
            r"交易所|企业改制|增资扩股|混合所有制|混改|可转债|吸收合并|破产重整|债转股|券商",
            t,
        )
    ):
        return "财务顾问"
    if re.search(
        r"(?:基金|资管计划|资产管理计划|证券资产).{0,8}托管|托管券商|券商托管", t
    ) and not re.search(
        "医保基金|保险基金|住宅专项|维修资金|社会救助|住房公积金|救助基金|慈善基金|托管银行|银行托管|托管系统",
        t,
    ):
        return "基金托管"
    if re.search(
        r"证券经纪|证券交易(?:单元|席位|通道|服务)|券商结算|做市商|股份回购(?:服务|券商)|证券账户(?:开立|开户)|融券服务|股票质押式回购|(?:选聘|遴选|选取|选定|入围|招标)(?:合作|服务)?(?:证券公司|券商)|(?:证券公司|券商)(?:遴选|选聘|选取|服务采购)",
        t,
    ):
        return "证券服务"
    return ""


def stage(title, default=""):
    return next((label for label, pattern in STATUS if re.search(pattern, title)), default)


def named_procurement(title):
    """Only join matching full names with an explicit year or lot reference."""
    if not service(title):
        return ""
    text = re.sub(r"\s+", "", normalize("NFKC", title))
    text = re.sub(r"^(?:【[^】]*】|\[[^\]]*\])+", "", text)
    text = re.sub(
        r"(?:中标候选人公示|成交候选人公示|中标结果公示|中标结果公告|成交结果公告|"
        r"中标公示|中标公告|成交公告|采购意向|招标计划|资格预审公告|公开招标公告|"
        r"招标公告|比选公告|采购公告|选聘公告|更正公告|变更公告|终止公告|流标公告|废标公告)$",
        "",
        text,
    )
    # Identical generic names can recur in successive rounds. A bare issuer or year is insufficient.
    m = re.fullmatch(r"(.{3,40}?(?:有限责任公司|股份有限公司|有限公司|集团(?=20\d{2}年)))(.{7,100})", text)
    if not m or not re.search(r"20\d{2}年|[A-Za-z]{2,}[-_]?\d{6,}", m[2]):
        return ""
    if not re.search(r"承销|受托管理|发行券商|财务顾问|主办券商|托管券商|证券服务", m[2]):
        return ""
    return m[1] + " · " + m[2]


# Only the submission deadline is eligible. Never substitute file access,
# registration, clarification or bid opening dates.
CLOSE = re.compile(
    r"(?:(?:提交)?(?:投标|响应)文件(?:的)?(?:提交|递交)?(?:的)?|递交|投标)截止时间(?:为|：|:)?"
    r"(20\d\d)年(\d{1,2})月(\d{1,2})日(\d{1,2})[时:：](\d{1,2})分?"
)
STAMP = r"(20\d\d)年(\d{1,2})月(\d{1,2})日(\d{1,2})[时:：](\d{1,2})分?"
GET_FILE = re.compile(
    r"(?:(?:获取|购买|发售|领取|下载)(?:招标|采购|比选|遴选|招募|选聘|磋商|响应)?(?:文件|标书)?(?:的)?(?:时间|截止时间|时间截止)"
    r"|(?:招标|采购|比选|遴选|选聘|招募|磋商)文件(?:的)?(?:获取|发售|下载|购买)(?:时间|截止时间))"
    r"(?:为|[:：]){0,2}(?:(?:从|自)?20\d\d年\d{1,2}月\d{1,2}日\d{1,2}[时:：]\d{1,2}分?(?:至|到|[-~—]))?"
    + STAMP
)


def normalized_time(text):
    t = re.sub(r"\s+", "", normalize("NFKC", text))
    t = re.sub(r"(20\d\d)[-./](\d\d?)[-./](\d\d)(?=\d\d:)", r"\1年\2月\3日", t)
    t = re.sub(r"(\d{1,2}:\d{2}):00(?:\.0+)?", r"\1", t)
    t = re.sub("投标文件的递交递交截止时间为:", "投标文件递交截止时间:", t)
    return re.sub(
        r"(?:招标|采购)文件的获取\d{1,2}\.\d{1,2}凡有意参加投标者,请于(?=20\d\d年)", "文件获取时间:", t
    )


def obtain_time(text, published):
    """Never use the opening time or the beginning of a sale as the last chance to collect."""
    found = set()
    text = normalized_time(text)
    for m in GET_FILE.finditer(text):
        if not re.search("截止|至|到|—|~|-", m[0]):
            continue
        try:
            stamp = dt.datetime(*map(int, m.groups()))
        except ValueError:
            return None
        if stamp.date().isoformat() >= published:
            found.add((stamp.date().isoformat(), stamp.strftime("%H:%M")))
    return next(iter(found)) if len(found) == 1 else None


def closes(text, published):
    text = normalized_time(text)
    found = set()
    for match in CLOSE.finditer(text):
        before = text[max(0, match.start() - 24) : match.start()]
        if re.search(
            r"(?:获取|下载|购买|发售|领取|报名|答疑|补充资料|资格预审)(?:电子|招标|采购|材料|申请)?(?:文件)?(?:的)?$",
            before,
        ):
            continue
        if match[0].startswith("递交") and not re.search(
            r"(?:投标|响应)文件(?:的)?(?:递交)?[\d.、：:]*$", before
        ):
            continue
        try:
            time = dt.datetime(*map(int, match.groups()))
        except ValueError:
            return None
        found.add((time.date().isoformat(), time.strftime("%H:%M")))
    if len(found) == 1 and next(iter(found))[0] >= published:
        return found.pop()
    return None


def followups(events):
    """Connect a notice to a later public record for the same project and round."""
    projects = {}
    for e in events:
        if e["kind"] == "金融招采" and e.get("story"):
            projects.setdefault(e["story"], []).append(e)
    links = {}
    for rows in projects.values():
        rows.sort(key=lambda x: (x["date"], x["id"]))
        for i, e in enumerate(rows):
            if e["stage"] == "中标公示":
                continue
            target = None
            for nxt in rows[i + 1 :]:
                if nxt["date"] == e["date"]:
                    continue
                if e["stage"] in ("废标", "终止"):
                    if nxt["stage"] == "招标公告":
                        target = nxt
                    break
                if nxt["stage"] == "招标公告":
                    # Reposting the same notice elsewhere does not open a new round.
                    if (
                        nxt["date"] != e["date"]
                        and re.search("二次|重新招标|再次招标", nxt["title"])
                        and not re.search("二次|重新招标|再次招标", e["title"])
                    ):
                        break
                    continue
                if nxt["stage"] != e["stage"]:
                    target = nxt
                if nxt["stage"] == "更正" and nxt.get("dates") and e["stage"] == "招标公告":
                    break
                if nxt["stage"] in ("废标", "终止", "中标公示"):
                    break
            if target:
                links[e["id"]] = [target["id"], target["date"], target["stage"]]
    return links


YANAN = (
    ("申报发行规模不超过【10】亿元", "不超过7年", "年承销费率最高限价为发行规模的【2.6】‰", "余额包销"),
    "拟申报不超过 10 亿元，期限不超过 7 年。采用余额包销，年承销费率上限 2.6‰。",
)
YANAN_CORRECTION = "0061cb217fdeb98c419793885f1a7e1511c1"
# Text fragments below must match the identified primary notice, not a later
# result or an adjacent date on the project page.
OFFERS = {
    "0061e9c9925719c3424a80aebb22ef527239": (
        ("发行阶段总额度累计不超过160亿元", "银行12家、券商4家"),
        "DFI 拟选 4 家券商和 12 家银行。发行阶段累计上限 160 亿元，分期品种、期限和额度另定。",
    ),
    "00610c863a3d50614413aa8165c10d96bb6d": (
        ("发行总额不超5亿元", "期限不超5年", "承销服务"),
        "拟发行 PPN 不超过 5 亿元，期限不超过 5 年。采购内容为债券承销服务。",
    ),
    "00615905cde386a34c97af755587f2d203cd": (
        ("协助发行人撰写申报材料", "发行后存续期服务"),
        "选聘非公开公司债主承销商。工作包括申报、协调中介和监管沟通、发行及存续期服务。",
    ),
    "00614ac706c2ca174ec0b89f928a20333d4b": YANAN,
    "00612a3cc4926a944bcbab90a116f53f8068": YANAN,
    "0061f16cfaf6f4314eb59e724220c2633c7a": (
        ("发行申请材料的编制", "承销发行本次公司债券"),
        "选聘非公开公司债承销商，负责申报材料、审批沟通及承销发行，协调相关中介机构。",
    ),
    "00610689103c06654ec084d72c3ad5e3c67d": (
        ("发行规模不超10亿元", "期限不超过5年", "最高限价：费率0.25%/年"),
        "拟非公开发行公司债不超过 10 亿元，期限不超过 5 年。年承销费率上限 0.25%。",
    ),
    YANAN_CORRECTION: (
        (
            "2026年5月21日至2026年5月27日",
            "投标文件递交截止时间：2026年6月9日10时00分；”更正为“招投标文件的递交6.1投标文件递交截止时间：2026年6月10日9时00分",
        ),
        "文件获取期改为 5 月 21 日至 27 日。原定 6 月 9 日 10:00 递交，",
    ),
}


def terms(row, text):
    key = row["id"][1:]
    phase = stage(row["title"], row.get("stage", ""))
    revised = re.split(r"更正为|现变更为|现修改为|现延期至|调整为", text)
    notice = revised[-1] if phase == "更正" and len(revised)==2 else text if phase=="招标公告" else ""
    closing = closes(notice, row["date"]) if notice else None
    body = ""
    if key in OFFERS:
        evidence, body = OFFERS[key]
        check(all(s in text for s in evidence), "承销招标条款发生变化")
        if key == YANAN_CORRECTION:
            check(phase == "更正", "更正公告阶段发生变化")
            closing = closes(text.rsplit("更正为", 1)[-1], row["date"])
        check(closing, "递交截止时间需复核")
    obtain = obtain_time(notice if phase != "资格预审" else text, row["date"])
    if obtain and (not closing or obtain <= closing):
        day, hour = obtain
        row["dates"] = [[day, ("更正后" if phase == "更正" else "原公告") + "获取文件截止 " + hour]]
        body += f"文件获取截至 {day} {hour}。"
    if closing:
        day, hour = closing
        corrected = phase == "更正"
        if not obtain or obtain > closing:
            row["dates"] = []
        row["dates"].append([day, ("更正后" if corrected else "原公告") + f"投标截止 {hour}"])
        body += ("投标截止改为" if corrected else "公告列明投标截止为") + f" {day} {hour}。"
    return body
