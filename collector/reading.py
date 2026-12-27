"""Extract short, attributable facts from the actual document, never the filename."""

import re
import unicodedata
from .dividends import dividend_info

VERSION = 1
RULES = {
    "现金管理": r"额度|现金管理|委托理财|赎回|理财产品|存款|到期收回|预期收益|产品本金|投资金额|购买金额",
    "分红方案": r"每(?:[一十\d.]+)?股|拟派发|分配利润|不.{0,6}(?:分配|派发|分红)|现金红利|分红总额|股利",
    "股份质押": r"办理.{0,8}质押|解除质押|解除股份质押|解除股份质押登记|股票质押|质押股份|股份质押|质押登记|股份.{0,5}质押|解质|补充质押|已质押|质权人|所持.{1,20}股份",
    "上市公司人事": r"聘任|选举|辭任|委任|辞职|离任|辞去|代为履行|解聘|代行|不再担任",
    "股权激励": r"授予|注销|行权|解除限售|归属|激励对象|认购|员工持股|激励计划",
    "业绩预告": r"预计|預期|预告|預計|预估|初步测算|扭亏|盈利|亏损|虧損|歸屬|归属于|淨利潤|淨虧",
    "业绩快报": r"净利润|营业收入|营业总收入|净利潤|同比|归属于",
    "股份回购": r"累计回购|回购.{0,16}股份|尚未回购|回购总额|拟回购|回购金额|回购资金|回购价格|回购.{0,10}比例|回购专用|回購|購回|回购注销",
    "减持": r"减持|減持|大宗交易|竞价交易",
    "增持": r"增持|提升持股|購入|增加持股|買入|购入",
    "股份转让": r"转让|权益变动|过户|转移登记|受让|持股比例|转移|持有.{0,22}股份|协议生效|認購",
    "股权融资": r"发行数量|认购|募集资金|发行价格|发行对象|募集配套|配售|發行|獲配|受理|发行.{0,8}股票|中止|注册|终止|撤回|上市交易|发行.{0,10}股份",
    "债务融资": r"发行规模|发行金额|利率|发行总额|发行期限|发行完毕|发行工作|发行.{0,16}不超过|本期债券|票面|本次发行|实际发行|注册金额|注册额度|取消发行|本期融资券|公司债券",
    "债券兑付与付息": r"兑付|兑息|付息|票面利率|本息|计息|摘牌|剩余本金|提前偿还",
    "可转债进展": r"转股|赎回|回售|停止交易|未转股|转换为|发行|挂牌",
    "资产交易": r"出售|转让|收购|置换|股权|处置|出让|交易价格|交易对价|转移|出售事項|買賣|轉讓|銷售|出售資產|代價",
    "对外投资": r"出资|设立|投资|合伙|增资|认缴|收购|股权|注册资本",
    "股权增资": r"增资|出资|投资|股权|认缴|持有|注册资本",
    "控制权变化": r"实际控制人|控股股东|一致行动|控制权|表决权|无偿划转",
    "股权与资产划转": r"无偿|划转|转让|工商|权益|过户",
    "金融投资": r"投资|出资|认购|基金份额|期货|衍生品|衍生产品|套期|套保|交易额度|交易金额|合伙|保证金",
    "重大合同": r"中标|合同额|合同金额|签订|合同总价|终止|履约|签署",
    "金融服务协议": r"存款|贷款|授信|金额|金融服务|额度|签署|续签|财务公司",
    "并购重组": r"交易价格|标的资产|交易方案|支付现金|发行股份|交易金额|持股|收购|资产重组|重整投资|收購|代價|股權",
    "定期报告": r"营业收入|营业总收入|歸屬|營業收入|营收|收益|收入|毛利|溢利|虧損|净利润|淨利潤|營業額|淨額|全年業績|總額|每股盈利|每股虧損|净利|收益总额",
    "业绩公告": r"营业收入|歸屬|營業收入|收益|收入|毛利|溢利|虧損|净利润|淨利潤|營業額|收益總額|每股盈利|每股虧損",
    "权益分派": r"每.{0,5}股|现金红利|登记日|股息|派发|派付|每股",
    "诉讼仲裁": r"诉讼|仲裁|裁判|裁定|开庭|判决|执行|撤回|调解",
    "司法处置与冻结": r"冻结|解冻|拍卖|竞拍|轮候|裁定|解封|过户",
    "破产重整": r"受理|申请|债权|法院|重整|裁定|批准|执行完毕",
    "限售解禁": r"本次.{0,10}(?:上市流通|限售|解禁)|可上市流通|上市流通日",
}
UNSAFE = re.compile(
    r"保证.{0,14}(真实|真實|内容)|虚假记载|重大遗漏|實性|誤導性|请(?:广大)?投资者|投資者務請|"
    r"备查文件|以[上此]公告|特此公告|服务热线|联系方式|联系电话|传真|电话|邮箱|邮编|证券账户|银行账号|銀行賬戶|账号|开户行|"
    r"身份证|身份證|营业执照|统一社会信用|联系地址|住所[:：]|通讯地址|家庭地址|住址|个人简历|简历如下|"
    r"[\ufffd\ue000-\uf8ff]|https?://|@|\b1[3-9]\d{9}\b|(?<!\d)\d{15,18}(?!\d)|"
    r"签章|签字页|免责声明|並不負責|不負責|申报文件|董事會謹此宣佈|仅供参考|敬请注意|法律顾问|本文件僅|不得视为"
)
JUNK = re.compile(
    r"^(?:目录|释义|目录|目錄|釋義|附录|報告目錄|特别声明|关于.{1,58}的公告$)|"
    r"详见.{0,18}(?:公告|网站)|请参阅|請參閱|如有差异|如果.{0,24}则|不得.{0,26}的情形|"
    r"未被.{0,12}处罚|本公告日.{0,15}董事會成員|日常经营.{0,15}不利影响|不构成.{0,8}承诺|上市规则|自律监管|"
    r"最近(?:三|五)年.{0,15}处罚|遵守.{0,20}规定|不会.{0,20}造成.{0,10}影响|如需|有关法律|风险提示|"
    r"的规定|可查阅|投票表决|表決結果|公司章程|人员简历|^\d+/\d+$|内容详见|^详见|情况如下[:：]?$|以上议案|目的是|(?i:stock code)"
)
ACTION = re.compile(
    r"已(?:经|完成|于|獲|向|与|将|签|辦|办理)|拟(?:于|向|将|以|出|使|用|在|不|投|发|对|增|减|合|转|派)|"
    r"完成|董事会同意|决定|授予|实施|終止|终止|撤销|过户|签订|签署|同意|辞去|辞任|聘任|获悉|"
    r"截至|收到|增持|减持|转让|回购|兑现|派发|解除|已办理|预计|預期|預計|尚未|不再|未实施|未发生|"
    r"取得|不进行|赎回|归属于|同比|增加|減少|下降|达到|支付|增至|持有|受让|受理|中标|获批|达到|簽訂"
)
QUANT = re.compile(
    r"\d(?:[\d,.]*)(?:%|亿元|萬元|万元|万股|亿股|元|笔|股|手|人|份|亿|个|宗|港元|萬港元|千元|萬|百万|百萬|美元|人民币|日元)"
)
STRONG = re.compile(
    r"营业总?收入|歸屬|淨虧損|收益約|淨利潤|淨額為|归属于|预计.{0,15}净利|"
    r"每(?:10|1|十|一)?股|发行规模|发行总额|实际发行|期限为|票面利率|認購價|交易金额|交易价|交易对价|"
    r"中标金额|合同总金额|不超过|不少于|已完成|签订.{0,20}合同|所持|累计|合计|聘任.{0,8}(先生|女士|为)|"
    r"辞去|转让价格|出资额|注册资本|公司总股本|实施完毕|过户登记|本次(?:减持|增持|质押|变动|授予|股权)"
)
FIN = {"定期报告", "业绩公告", "业绩快报"}


def lines(text):
    normalized = unicodedata.normalize("NFKC", text).replace("\x00", "")
    return [re.sub(r"[\t \u3000]+", " ", r).strip() for r in normalized.splitlines() if r.strip()]


def flat(s):
    return re.sub(r"\s+", "", s)


def paragraphs(pars):
    # Preserve line breaks in tables; prose that wraps mid-sentence remains together.
    buf = ""
    for r in pars:
        v = flat(r).strip("•◆●〇◇◎◼▪■ ")
        if not v or re.fullmatch(r"[-—–]?\d{1,4}(?:/\d{1,4})?[-—–]?", v):
            continue
        if re.search(r"^(?:证券代码|股票代码|证券简称|公告编号|债券代码|公司代码)", v):
            buf = ""
            continue
        if re.match(
            r"^(?:[一二三四五六七八九十]{1,3}、|[（(][一二三四五六七八九十]{1,3}[）)]|\d{1,2}[、]|重要内容|重要提示|特别提示)",
            v,
        ):
            buf = ""
            v = re.sub(
                r"^(?:[一二三四五六七八九十]{1,3}、|\([一二三四五六七八九十]{1,3}\)|\d{1,2}[、]|重要内容提示:?|特别提示:?)",
                "",
                v,
            )
        # Multiple independent columns are unsuitable for a prose quotation.
        if len(re.findall(r"\d[\d,]{2,}[.]\d{1,4}", r)) >= 3 or (
            re.search(r"\d{1,3}(?:,\d{3})+", r) and len(re.findall(r" [0-9.-]+%?(?: |$)", r)) >= 2
        ):
            buf = ""
            continue
        if not v:
            continue
        if (
            not buf
            and len(v) < 9
            and not re.search(r"[0-9。,:;“「(]|^(?:截至|公司|本次|根据|股东|现将|拟|董事)", v)
        ):
            continue
        if buf and (
            re.match(r"^[0-9]{1,2}\.(?!\d)", v)
            or re.match(r"^(?:经公司|截至|[●]|公司于|近日|公司拟|本次交易|公司已)", v)
            and len(buf) > 22
            and not re.search(r"[,、(]$", buf)
        ):
            buf = ""
        buf += v
        while m := re.search(r"[。;!?！？]", buf):
            sent = buf[: m.end()].strip("◼▪•")
            buf = buf[m.end() :]
            if sent:
                yield sent
        if len(buf) > 1000:
            buf = ""


def segment(text, pattern):
    orig = text.strip()
    if len(orig) <= 138:
        return orig
    chunks = re.split(r"(?<=,)(?!\d{3}(?:[,.]|元|万|股))", orig)
    candidates = []
    for i in range(len(chunks)):
        s = ""
        for j in range(i, min(len(chunks), i + 5)):
            s += chunks[j]
            if len(s) > 136:
                break
            if re.search(pattern, s) and len(s) >= 20:
                rank = (
                    (1 if i == 0 else 0)
                    + bool(QUANT.search(s)) * 6
                    + len(s) / 45
                    + bool(STRONG.search(s)) * 3
                    + bool(ACTION.search(s)) * 4
                )
                candidates.append((rank, ("…" if i > 0 else "") + s + ("…" if j < len(chunks) - 1 else "")))
    if not candidates:
        return ""
    return max(candidates)[1]


def quote(pages, kind, title="", posted=""):
    pat = RULES.get(kind)
    if not pat:
        return
    best = []
    for p, ls in enumerate(pages, 1):
        for ix, t in enumerate(paragraphs(ls)):
            if not re.search(pat, t) or len(t) < 14 or len(t) > 900:
                continue
            if JUNK.search(t) or UNSAFE.search(t):
                continue
            text = segment(t, pat)
            if not text or not re.search(pat, text) or not re.search("[一-鿿]{2}", text):
                continue
            if re.search(r"^(?:[,;。，、:)》]|为准|以及|或者|[0-9.,]{1,5}%)", text):
                continue
            n = QUANT.search(text)
            a = ACTION.search(text)
            if not (n or a):
                continue
            if kind in FIN and not n:
                continue
            if (
                re.search(r"(?:股份质押|增持|减持|权益变动|限售)", kind)
                and re.search("违法|不存在|处罚", text)
                and not n
            ):
                continue
            if text.count("(") != text.count(")") or text.count("《") != text.count("》"):
                continue
            val = (
                bool(n) * 8
                + bool(a) * 4
                + bool(STRONG.search(text)) * 4
                + min(len(re.findall(pat, text)), 3) * 1.2
            )
            val += min(110, len(text)) / 70 - 0.65 * (p - 1) - ix / 22
            if kind == "上市公司人事" and re.search(r"辞去|聘任.{0,22}为|辞任|委任", text):
                val += 8
            if kind == "分红方案" and re.search(r"每(?:10|1|一|十)?股|不.{0,8}利润分配", text):
                val += 9
            if kind == "现金管理" and re.search(r"本金|使用.{0,12}不超过|赎回|投资金额", text):
                val += 6
            if kind in FIN and re.search(r"营业收入|總收入|總收益|總營業額|淨虧損|毛利|溢利|營業額", text):
                val += 5
            if re.search("…|发行人声明|审议通过了?《|是否|董事會|重要内容|声明|项下|本公司董事会", text):
                val -= 2
            if not n and re.search("议案|不构成|如有|风险|审议程序|不涉及|保证|情况如下", text):
                val -= 6
            if re.search(
                r"(?:指.{1,18}指|股份.{0,10}指|釋義|股本中每股|基本釋義|限定詞|二、|三、|四、|五、|下称.*下称|^.{0,5}公司证券代码|证券代码:|董事会及全体|分配预案说明|股本证券|简历|限售期的规定|关于[^,]{2,30}的公告本)",
                text,
            ):
                continue
            if posted and re.search(r"20[0-9]{2}年", text) and posted[:4] + "年" not in text:
                years = re.findall(r"(20[0-9]{2})年", text)
                if years and max(years) < str(int(posted[:4]) - 1) and kind not in FIN:
                    continue
                val -= 3
            if "转股情况" in title:
                if re.search("转股价格|价格调整|票面金额", text) and not re.search(
                    "累计|已转|未转|转为|转成", text
                ):
                    continue
                if re.search("累计|转为|已转|未转|转股数|转成", text):
                    val += 12
            if kind in ("增持", "减持", "股份回购", "股份转让") and re.search(
                "进展|终止|结果|完成|过户|实施情况", title
            ):
                if re.search(r"拟.{0,28}股|计划.{0,20}不超过|预披露", text) and not re.search(
                    r"终止|过户|尚未|已完成|未实施", text
                ):
                    val -= 15
                if re.search(
                    r"累计|提前终止|过户登记|已完成|未减持|未增持|共计|实施完毕|未实施|未进行", text
                ):
                    val += 8
            if kind in ("资产交易", "对外投资", "股权增资", "并购重组", "控制权变化", "金融投资"):
                if re.search(
                    r"交易对价|价款|价格|出资额|以.{0,12}万元|亿元.{0,13}股权|拟.{0,19}投资|持股比例|拟.{0,20}转让|估值|增资款|代價",
                    text,
                ):
                    val += 9
                if "借款" in text and "借款" not in title:
                    val -= 9
            if re.search(
                r"^(?:第.{1,3}条|有关|[\d.\-]+号|[\d]+[,、][^0-9]|票面|表内|如|(^.{0,12}》))", text
            ):
                val -= 6
            if re.search(
                r"《.{0,70}》\(公告编号|发行市盈率|市盈率|\d{4}年\d{1,2}月\d{1,2}日.{0,12}披露了|历史沿革",
                text,
            ):
                val -= 7
            if val > 5:
                best.append((val, p, text))
    if best:
        _, p, text = max(best)
        return p, "“" + text + "”"


NUM = r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,4})?"
TAB_MONEY = re.compile(
    r"^(营业总?收入|归属于上市公司股东的净利润|归属于母公司股东的净利润|归属于母公司所有者的净利润|归属于挂牌公司股东的净利润|归属上市公司股东的净利润)(?:\(?(?:人民币)?(万?元)\)?)?[:：]?$"
)


def fin_data(pages, kind):
    """Tables have several years. Only consume a separated first numeric cell."""
    for p, ls in enumerate(pages, 1):
        fields = {}
        unit = ""
        labels = ""
        for i, raw in enumerate(ls):
            if not re.match(r"^(?:营业|归属)", flat(raw)):
                continue
            context = flat("".join(ls[max(0, i - 23) : i]))
            if not re.search(r"主要会计|主要财务|本报告期|本期|本年|20\d\d年|会计数据|主要经济", context):
                continue
            if re.search(
                r"基本每股收益|补充资料|经营情况讨论与分析|分行业|调整原因|同比变动原因|本期发生额|增减变动原因",
                context[-100:],
            ):
                continue
            if "美元" in context[-110:]:
                continue
            units = re.findall(r"单位[:：]?(?:人民币)?(万元|元)(?![/元])", context)
            raw = raw.replace("−", "-").replace("–", "-")
            if not re.search(r"\d", raw) and i + 1 < len(ls):
                raw += " " + ls[i + 1]
            m = re.search(r"(?<![0-9,.])(" + NUM + r")(?=\s|$)", raw)
            if not m or len(m[1]) < 4:
                continue
            amount = m[1]
            label = flat(raw[: m.start()])
            if not TAB_MONEY.fullmatch(label):
                for tail in ls[i + 1 : i + 3]:
                    if TAB_MONEY.fullmatch(label + flat(tail)):
                        label += flat(tail)
                        break
            tag = TAB_MONEY.fullmatch(label)
            if not tag:
                continue
            current_unit = tag[2] or (units[-1] if units else None)
            if not current_unit or unit and unit != current_unit:
                continue
            if tag[1].startswith("营业"):
                if fields:
                    break
                labels = context[-150:]
                unit = current_unit
                fields[tag[1]] = amount
            elif fields and "归母净利润" not in fields:
                fields["归母净利润"] = amount
        if fields:
            if "本报告期" in labels and labels.find("本报告期") > labels.find("年初至报告期末") >= 0:
                continue
            lead = "业绩快报" if kind == "业绩快报" else "主要财务数据"
            lead += "（本报告期）" if "本报告期" in labels else "（首列）"
            return p, lead + "，" + "，".join(k + " " + v + " " + unit for k, v in fields.items()) + "。"


def hk_data(pages):
    for p, ls in enumerate(pages, 1):
        for i, line in enumerate(ls):
            rec = re.fullmatch(
                r"(收入|收益|總收入|營業額|營業收入|總收益|毛利|本期溢利|本期虧損)\s+(.+)", line
            )
            if not rec:
                continue
            raw = rec[2].split()
            if len(raw) < 2:
                continue
            if len(raw) > 2 and re.fullmatch(r"[0-9]{1,2}[A-Z]?", raw[0]):
                raw.pop(0)
            if not all(re.fullmatch(NUM, v) and len(v) >= 4 for v in raw[:2]):
                continue
            meta = flat("".join(ls[max(0, i - 8) : i]))
            units = re.findall(r"人民幣(?:百萬|千|萬)?元|(?:百萬|千|萬)?港元|(?:百萬|千|萬)美元", meta)
            if not units or len(set(units)) > 1:
                continue
            if not re.search(r"20[12]\d|二零二[五六七]|財務摘要|截至", meta):
                continue
            return p, f"财务报表首列，{rec[1]} {raw[0]} {units[0]}。"


def structured(pages, kind):
    fields = {
        "债务融资": r"实际发行(?:量|金额|总额|规模)|发行总额|票面利率|发行利率",
        "债券兑付与付息": r"本期债券票面利率|本期债券付息金额|本次兑付本息金额|本次付息金额|票面利率",
        "现金管理": r"投资金额|认购金额|委托理财金额|本次购买金额",
        "股权激励": r"限制行权期(?:间)?|限制行权起止时间|授予价格|股票期权授予数量",
        "股份回购": r"回购股份数量|累计回购股份|回购价格上限|回购资金总额|拟回购金额",
    }.get(kind)
    if fields:
        for n, ls in enumerate(pages[:4], 1):
            found = {}
            for line in ls:
                for m in re.finditer(
                    "("
                    + fields
                    + r")(?:为|:)?((?:不超过|不高于|人民币)?"
                    + NUM
                    + r"(?:亿元|万元|元/股|元|%|股|万份|万股|亿股|份))",
                    flat(line),
                ):
                    if m[1] in found and found[m[1]] != m[2]:
                        return
                    found[m[1]] = m[2]
            if found and (kind == "债务融资" or len(found) > 1):
                return n, "公告列示，" + "，".join(k + " " + v for k, v in found.items()) + "。"
    if kind == "股权激励":
        for n, ls in enumerate(pages[:4], 1):
            m = re.search(
                r"(?:本次)?限制行权(?:期|期间|时间)(?:为|:|自)?(20\d\d年\d+月\d+日.{0,21}(?:至|到)20\d\d年\d+月\d+日)",
                flat("".join(ls)),
            )
            if m:
                return n, "限制行权期为 " + m[1] + "。"


def match(pages, code, title, kind, posted, url):
    if not pages or not any(pages) or not RULES.get(kind):
        return
    ls = [lines(page) for page in pages]
    front = flat(" ".join(pages[:3]))
    if not re.search(r"[\u3400-\u9fff]{2}", front):
        return
    if code.endswith(".HK"):
        found = re.findall(r"(?:股份代號|股份編號|股票代號|股份代码)[:：]?0*(\d{1,5})(?![0-9])", front)
    else:
        found = re.findall(
            r"(?:证券代码|股票代码|公司代码|证券代碼|股票简称.{1,12}股票代码)[:：]?(\d{6})(?!\d)", front
        )
    if found and int(code.split(".")[0]) not in {int(n) for n in found}:
        return
    if kind == "权益分派":
        info = dividend_info(pages[:4], code, posted, title, url)
        if info:
            return info
    hit = fin_data(ls, kind) if kind in FIN and not code.endswith(".HK") else None
    if not hit and kind in FIN and code.endswith(".HK"):
        hit = hk_data(ls)
    if not hit:
        hit = structured(ls, kind)
    if not hit:
        hit = quote(ls, kind, title, posted)
    if not hit:
        return
    page, body = hit
    return dict(title=title, body=body, links=[[url, title, "第 " + str(page) + " 页"]])
