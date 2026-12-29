"""Issuer mandates. A firm's role is evidence for that filing, never the entire issuer."""

import re
import unicodedata
from collections import defaultdict
from .base import DATA, ROOT, WORK, check, read, write, month_rows

# Full legal names are required in machine matches. No guessing from a code, a
# depository, a lending bank, a branch phone, a shareholder or a related firm.
FIRMS = {
    n + "证券股份有限公司"
    for n in (
        "中信 西部 中信建投 国泰海通 国信 中原 广发 中航 国新 粤开 开源 国金 国元 东方 "
        "兴业 光大 招商 东吴 国联民生 申万宏源 中国银河 华泰 东兴 长城 财通 东北 东海 "
        "天风 浙商 首创 国盛 山西 中泰 中银国际 南京 华安 长江 国海 中邮 中山 华西 红塔 "
        "财达 西南 华福 华鑫 国投 国融 华林 东莞 国泰君安 海通 国金 华创 华源"
    ).split()
}
FIRMS.update(
    {
        "中国国际金融股份有限公司",
        "华创证券有限责任公司",
        "华泰联合证券有限责任公司",
        "长江证券承销保荐有限公司",
        "国联民生证券承销保荐有限公司",
        "方正证券承销保荐有限责任公司",
        "申万宏源证券承销保荐有限责任公司",
        "申万宏源证券有限公司",
        "中航证券有限公司",
        "金圆统一证券有限公司",
        "平安证券股份有限公司",
        "民生证券股份有限公司",
        "中泰证券股份有限公司",
        "中德证券有限责任公司",
        "华福证券有限责任公司",
        "国开证券股份有限公司",
        "国投证券股份有限公司",
        "中信证券华南股份有限公司",
        "中国中金财富证券有限公司",
        "中信证券（山东）有限责任公司",
        "东亚前海证券有限责任公司",
        "华金证券股份有限公司",
    }
)
# Other advisers are labelled separately from securities firms, even if the
# legal name happens to include the word 证券.
CONSULTANTS = {"北京博星证券投资顾问有限公司", "深圳市他山企业管理咨询有限公司"}
ROLE = {
    "reorg": "重整财务顾问",
    "ma": "独立财务顾问",
    "follow": "持续督导财务顾问",
    "issue": "保荐及主承销",
    "sponsor": "上市保荐",
    "trustee": "债券受托管理人",
    "exercise": "自主行权主办券商",
    "buyback": "回购开户券商",
    "employee": "员工持股开户券商",
    "block": "询价转让组织券商",
    "consult": "激励财务顾问",
    "rights": "权益变动财务顾问",
    "check": "保荐核查",
    "supervise": "持续督导",
    "opinion": "文件署名机构",
    "pledge": "股东质押式回购对手方",
}
CHECKS = {"check", "supervise", "opinion"}
ACCOUNT = {"buyback", "employee", "exercise"}
CODE = "合作机构"
BOND_SERVICE = re.compile(r"(?:转债|公司债券|可转换公司债券).{0,16}(?:付息|兑付|兑息)")
SIGNED = re.compile(
    "核查意见|核查报告|核查说明|保荐书|财务顾问|督导|专项意见|保荐总结|保荐工作|专项核查|承销.*报告"
)
CANDIDATE = re.compile(
    "期权.{0,30}行权|行权实施|行权条件成就|员工持股.*(?:账户|开户)|股权激励.*(?:开户|行权)|回购.{0,12}(?:证券账户|专户|报告书|方案|实施结果)|回购公司股份|询价转让|重整计划|重大资产(?:出售|购买|重组)|发行股份.{0,9}购买资产|上市公告书|发行结果公告|上市发行公告|变更.*(?:顾问|保荐)|股票质押式回购"
)
EXCLUDE = re.compile(
    "法律意见|律师|评估报告|会计师事务所|独立董事|考核管理办法|反馈意见|审计报告|验资报告|选聘.*招标"
)
NAMES = "(?:" + "|".join(re.escape(s) for s in sorted(FIRMS, key=lambda s: (-len(s), s))) + ")"
PARENS = r"(?:[（(][^）)。]{1,62}[）)])?"
# For a signed verification opinion require both the named deal in the title
# and an explicit self-identification in the same clause of the opening pages.
TRANSACTION = re.compile(r"购买资产|重大资产(?:重组|出售|购买)|资产购买|发行股份.{0,40}购买|购买.{0,51}股权")
ADVISER = re.compile("(" + NAMES + ")" + PARENS + r"(?:作为|担任)([^。;!?]{1,202}?)独立财务顾问")
BRANCH = r"(?:[\u4e00-\u9fa5]{2,18}(?:营业部|分公司))?"
GUARD = re.compile(
    "拟|预计|可能|尚未|未聘|未委托|不再|若|将由|未能|须经|遴选|候选|选聘公告|已终止|原任|前任|不涉及|计划由|计划在|意向|有意|终止聘任"
)
RULES = (
    (
        "trustee",
        r"(?:本期债券|本次债券|公司债券|可转债|可转换公司债券)受托管理人(?:为|系|:)(" + NAMES + r")",
    ),
    (
        "exercise",
        r"(?:已聘请|已委托|委托了|已选定|聘请了)("
        + NAMES
        + ")"
        + PARENS
        + r"(?:担任|作为)(?:本次|本期)?(?:股票期权)?自主行权(?:主办|承办)券商",
    ),
    ("exercise", r"(?:自主行权主办券商|自主行权承办券商)(?:为|系|[：:])(" + NAMES + r")"),
    (
        "buyback",
        r"(?:已在|已通过|近日在|公司在)("
        + NAMES
        + ")"
        + BRANCH
        + r"(?:开立|开设|完成开立)(?:了)?(?:公司|本公司)?(?:股份)?回购(?:贷款)?专用证券账户",
    ),
    (
        "buyback",
        r"回购(?:贷款)?(?:专用证券账户|专户)(?:的)?开户(?:证券公司|券商)(?:为|系|[：:])(" + NAMES + r")",
    ),
    (
        "employee",
        r"员工持股计划(?:已在|已通过|在)("
        + NAMES
        + ")"
        + BRANCH
        + r"(?:开立了?|已开立|完成了?|办理完成).{0,12}证券账户",
    ),
    ("employee", r"员工持股计划(?:证券账户)?(?:的)?开户(?:证券公司|券商)(?:为|系|[：:])(" + NAMES + r")"),
    ("block", r"(?:已委托|由|委托)(" + NAMES + ")" + PARENS + r"组织实施(?:本次|该次)?.{0,25}询价转让"),
    ("reorg", r"(?<!独立)(?:重整)?财务顾问[”“\"]?(?:指|为|[：:])(" + NAMES + r")"),
    ("ma", r"(?:本次交易的)?独立财务顾问[”“\"]?(?:指|为|[：:])(" + NAMES + r")"),
    ("issue", r"(?:保荐人|保荐机构)[（(]主承销商[）)][：:](" + NAMES + r")"),
    ("sponsor", r"上市保荐人[：:](" + NAMES + r")"),
    (
        "pledge",
        r"(?:与|同)("
        + NAMES
        + ")"
        + PARENS
        + r"(?:进行|办理|开展|签署)(?:了|的)?(?:部分股份的)?股票质押式回购交易",
    ),
)
RULES = tuple((role, re.compile(expr)) for role, expr in RULES)


def flat(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def authors(title):
    # Do not match "关于某证券公司的..." or an intermediary mentioned by a third party.
    t = re.sub(r"^[^:：]{1,9}[:：]", "", title)
    prefix = re.split("关于|作为", re.sub(r"\s+", "", t), maxsplit=1)
    if len(prefix) != 2 or not SIGNED.search(prefix[1]):
        return []
    names = re.split("、|和|与|及|联合出具", prefix[0])
    return names if all(n in FIRMS for n in names) else []


def wanted(row):
    t = row[3]
    return (
        row[0].startswith("c")
        and not EXCLUDE.search(t)
        and bool(authors(t) or CANDIDATE.search(t) or BOND_SERVICE.search(t))
    )


def body_roles(title, pages):
    """Emit a full name, an unambiguous function and a physical page only."""
    found = {}
    if EXCLUDE.search(title):
        return []
    is_deal = bool(re.search("股权|购买资产|重组|重大资产|独立财务顾问|资产出售|收购", title))
    people = authors(title)
    for p, raw in enumerate(pages[:16], 1):
        s = flat(raw)
        if "证券" not in s and "中国国际金融" not in s:
            continue
        if people and p <= 4:
            if len(people) == 1 and TRANSACTION.search(title) and "持续督导" not in title:
                for signed in ADVISER.finditer(s):
                    before = re.split(r"[。;!?]", s[max(0, signed.start() - 14) : signed.start()])[-1]
                    if (
                        signed[1] == people[0]
                        and TRANSACTION.search(signed[2])
                        and not GUARD.search(before)
                        and not re.search(
                            "不再|未担任|终止|解除|变更为|另聘|改聘|拟聘|原独立|其他独立|原任|前任|投资人|债权人|及其聘请|证券(?:股份|有限)|律师事务所|另由|改由|受聘于",
                            signed[2],
                        )
                    ):
                        found.setdefault((signed[1], "ma"), p)
            for name in people:
                if name not in s:
                    continue
                # A sponsor issuing a cash-management opinion is not the
                # issuer's cash manager. Preserve the filing's exact capacity.
                first = s.split(name, 1)[1]
                if "独立财务顾问" in title and "独立财务顾问" in s and is_deal and "变更" not in title:
                    found.setdefault((name, "follow" if "持续督导" in title else "ma"), p)
                elif (
                    re.search("保荐书", title)
                    and re.search("保荐(?:机构|人)[(]主承销商[)]", s)
                    and len(people) == 1
                ):
                    found.setdefault((name, "issue"), p)
                elif re.search("持续督导|保荐总结", title) and re.search("持续督导|保荐总结|保荐工作", s):
                    found.setdefault((name, "supervise"), p)
                elif re.search("核查|专项意见", title) and (
                    re.search(r"(?:以下简称|作为|担任).{0,85}?(?:保荐人|保荐机构)", first[:165])
                    or re.search("保荐(?:人|机构)(?:名称)?:" + re.escape(name), s)
                ):
                    found.setdefault((name, "check"), p)
        for role, rule in RULES:
            if role == "trustee" and (not BOND_SERVICE.search(title) or people or "变更" in title):
                continue
            if role == "ma" and (not is_deal or "重整" in title):
                continue
            if role == "reorg" and ("重整" not in title or "独立财务顾问" in title):
                continue
            if role == "exercise" and not re.search("期权|行权", title):
                continue
            if role == "buyback" and (
                "回购" not in title or re.search("股票质押|注销限制性|限制性股票回购", title)
            ):
                continue
            if role == "employee" and "员工持股" not in title:
                continue
            if role == "block" and "询价转让" not in title:
                continue
            if role == "pledge" and "质押" not in title:
                continue
            if role in {"sponsor", "issue"} and not re.search("发行|上市公告书|配售", title):
                continue
            for m in rule.finditer(s):
                front = re.split(r"[。；！？]", s[max(0, m.start() - 15) : m.start()])[-1]
                if GUARD.search(front) or re.search(
                    r"^(?:变更为|更换为|改为|不再|的聘任已终止)", s[m.end() : m.end() + 9]
                ):
                    continue
                if role == "reorg" and re.search("债权人|投资人|股东|管理人聘请|收购人", front):
                    continue
                if role == "trustee" and re.search("原|此前|曾任|前次|候选|变更|更换|上一期", front):
                    continue
                if role in {"issue", "sponsor"} and people and m[1] not in people:
                    continue
                found.setdefault((m[1], "follow" if role == "ma" and "持续督导" in title else role), p)
    result = []
    for (name, role), page in found.items():
        if role == "trustee" and sum(r == role for _, r in found) != 1:
            continue
        if role == "sponsor" and (name, "issue") in found:
            continue
        if role in CHECKS and any(other == name and r not in CHECKS for other, r in found):
            continue
        result.append([role, name, page])
    return sorted(result)


def scan_new(results, current, harvest):
    """Reuse PDFs from the regular reader. Bound extra requests and carry failures forward."""
    old = {d[0]: d for d in month_rows("docs")}
    previous = read(DATA / "partners.json", {})
    retry = previous.get("retry", {})
    fresh = {r[0]: r for r in current}
    todo = {k: r for k, r in fresh.items() if r != old.get(k) and wanted(r)}
    for k in retry:
        d = fresh.get(k, old.get(k))
        if d and wanted(d):
            todo[k] = d
    # An ordinary re-read may also have resolved a historical PDF.
    for k, item in results.items():
        d = fresh.get(k, old.get(k))
        if "service" in item and d and wanted(d):
            todo[k] = d
    ordered = sorted(todo.values(), key=lambda d: (-retry.get(d[0], 0), d[2], d[0]), reverse=True)
    extra = [d + [CODE] for d in ordered if d[0] not in results]
    answers = {**results}
    if extra:
        answers.update(harvest(extra[:24], jobs=2, limit_seconds=70, pause=2))
    hits = {}
    later = {}
    for k, d in todo.items():
        service = answers.get(k, {}).get("service")
        if service is not None:
            if service:
                hits[k] = [d[1], d[2], service]
            continue
        n = retry.get(k, 0) + int(k in answers)
        if n < 4:
            later[k] = n
    write(WORK / "partner-update.json", {"auto": hits, "retry": later})
    print("合作机构复查", len(todo), "新增或重读命中", len(hits), "下次补查", len(later), flush=True)


def category(role, firm):
    if not firm:
        return "open"
    if firm in CONSULTANTS:
        return "advice"
    if role in CHECKS:
        return "review"
    return "mandate"


def subject(role, title):
    if role in CHECKS:
        return {
            "supervise": "持续督导与保荐总结",
            "check": "保荐机构核查意见",
            "opinion": "署名报告与专项意见",
        }[role]
    if role in {"issue", "sponsor"}:
        if "可转" in title:
            return "向不特定对象发行可转换公司债券" if "向不特定对象" in title else "可转换公司债券发行"
        if "首次公开" in title:
            return "首次公开发行股票"
        if "向特定对象" in title:
            return "向特定对象发行股票"
    return title.removeprefix("关于").removesuffix("的公告")


def bundle(docs, board, auto, retry, version=22):
    reviewed = read(ROOT / "collector" / "partner_reviews.json")
    seed = read(ROOT / "collector" / "partner_seed.json")
    rows = []
    known = set()
    by_org = defaultdict(list)
    for r in board:
        by_org[r["org"]].append(r)

    def evidence(code, sid, day, p):
        check(sid in docs and docs[sid][1:3] == [code, day], "合作资料主体或日期不符 " + sid)
        check(type(p) is int and 0 <= p <= 999, "合作资料页码异常 " + sid)
        return [sid, day, p, *docs[sid][3:5]]

    def entry(code, role, firm, label, text, proofs, items):
        check(role in ROLE and proofs and label and text, "合作资料信息不全")
        check((not firm and role in ACCOUNT) or firm in FIRMS | CONSULTANTS, "未核实的机构 " + firm)
        check(len({p[0] for p in proofs}) == len(proofs), "合作资料来源重复")
        rows.append(
            dict(
                org=code,
                role=role,
                firm=firm,
                tier=category(role, firm),
                subject=label,
                summary=text,
                proofs=proofs,
                items=items,
            )
        )

    for rev in reviewed:
        if rev.get("since", 20) > version:
            continue
        code = rev["org"]
        role = rev["role"]
        firm = rev["firm"]
        proofs = [evidence(code, *ref) for ref in rev["proofs"] + rev.get("support", [])]
        check(all(p[2] > 0 for p in proofs), "人工核读缺页码")
        known.update(p[0] for p in proofs)
        # A reviewed story or an explicit node list is required. A company,
        # date or fuzzy title match alone does not link two mandates.
        chosen = set(rev.get("only", []))
        story = rev.get("story")
        items = [r["id"] for r in by_org[code] if r["id"] in chosen or (story and r.get("story") == story)]
        check((not story or items) and chosen <= set(items), "项目节点失配 " + code + " " + rev["subject"])
        entry(code, role, firm, rev["subject"], rev["summary"], proofs, items)

    grouped = defaultdict(list)
    for sid, (code, day, hits) in {**auto, **seed}.items():
        check(hits and sid in docs and wanted(docs[sid]), "合作证据不是候选公告 " + sid)
        if sid in known:
            continue
        for role, firm, p in hits:
            check(firm in FIRMS and role in ROLE and 1 <= p <= 16, "机构自动核读数据错误 " + sid)
            ref = evidence(code, sid, day, p)
            label = subject(role, ref[3])
            grouped[code, role, firm, day[:4], label].append(ref)
        known.add(sid)

    # A title alone is useful for finding the signed filing. It does not
    # establish that the author carried out the underlying transaction.
    for sid, row in docs.items():
        if sid in known or not wanted(row):
            continue
        for firm in authors(row[3]):
            role = "opinion"
            grouped[row[1], role, firm, row[2][:4], subject(role, row[3])].append(
                evidence(row[1], sid, row[2], 0)
            )

    notes = {
        "trustee": "仅确认该期债券的受托管理人，承销关系和后续融资安排需另查。",
        "opinion": "仅据公告标题中的署名归集。实际服务角色需查原文。",
        "supervise": "仅确认文件所涉持续督导或保荐总结，未据此认定承办被核查的业务。",
        "check": "对应保荐机构出具的核查文件，未据此认定开户、交易或产品销售关系。",
        "pledge": "交易主体为上市公司股东或其一致行动人。此项不代表公司回购专户开户关系。",
        "issue": "发行文件列明保荐机构及主承销商，项目进度以该次披露为准。",
    }
    alignment = {
        "exercise": "employees",
        "employee": "employees",
        "buyback": "buyback",
        "reorg": "deals",
        "ma": "deals",
        "block": "shareholders",
        "issue": "equity",
        "sponsor": "equity",
        "pledge": "shareholders",
    }
    for (code, role, firm, year, label), refs in sorted(grouped.items()):
        refs.sort(key=lambda p: (p[1], p[0]), reverse=True)
        keys = {p[0] for p in refs}
        items = [r["id"] for r in by_org[code] if r["id"] in keys and r["lane"] == alignment.get(role)]
        entry(
            code,
            role,
            firm,
            label,
            notes.get(role, "仅对应所列文件明确披露的业务角色，请按页码核对。"),
            refs,
            items,
        )
    check(
        all(sid in docs and wanted(docs[sid]) and type(n) is int and 0 <= n < 4 for sid, n in retry.items()),
        "机构复查队列错误",
    )
    roles = ROLE if version >= 22 else {k: v for k, v in ROLE.items() if k != "trustee"}
    return dict(roles=roles, rows=rows, auto=auto, retry=retry)


def build(docs, board):
    prior = read(DATA / "partners.json", {})
    update = read(WORK / "partner-update.json", {})
    auto = {**prior.get("auto", {}), **update.get("auto", {})}
    for sid in read(ROOT / "collector" / "partner_seed.json"):
        auto.pop(sid, None)
    return bundle(docs, board, auto, update.get("retry", prior.get("retry", {})))


def verify(saved, docs, board, version=22, orgs=None):
    expected = bundle(docs, board, saved["auto"], saved["retry"], version)
    if version >= 23:
        from . import underwriting
        underwriting.attach(expected, read(DATA / "underwriting.json"), orgs)
    check(saved == expected, "项目机构、公告或关联节点错位")
