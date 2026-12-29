"""Extract short, attributable facts from the actual document, never the filename."""

import re
import unicodedata
from decimal import Decimal

from .dividends import dividend_info
from .incentives import EXERCISE, exercise_schedule, guarded, read_incentive
from .transactions import current_scope, eligible, read_transactions, unlock_schedule

VERSION = 13
RULES = {
    "年度投资计划": r"股权投资项目|年度投资总额|股权投资计划|预计投资总额|年度投资计划总额",
    "募投项目进展": r"达到预定可使用状态|建设周期延长|预定可使用日期",
    "项目投资": r"项目总投资|总投资额|投资金额|建设期|投资总额|建成投产|投入生产运营",
    "新增借款披露": r"累计新增借款|借款余额|占上年末净资产",
    "关联借款": r"借款金额|借款利率|期限|借款额度|展期金额|已收到.{0,20}借款|借款.{0,20}万元",
    "应收款清偿": r"收到.{0,24}清偿款|清偿款已全部收回|剩余清偿款|清偿方案",
    "保理业务": r"保理业务|综合授信|保理额度|应收账款",
    "融资租赁": r"融资金额|融资总额|租赁期限|租赁期|售后回租|融资租赁|租金总额",
    "融资授信": r"融资授信|授信额度|融资金额|授信总额",
    "委托贷款": r"委托贷款|委贷|贷款金额|贷款利率|贷款期限",
    "债务豁免": r"豁免.{0,38}债|债务豁免|豁免金额|免除.{0,12}债",
    "资产证券化": r"专项计划|发行规模|认购金额|基础资产|底层资产|资产支持证券|资产证券化|原始权益人",
    "一致行动关系": r"一致行动关系|一致行动人?协议|解除一致行动|不再合并计算",
    "专项贷款": r"专项贷款|并购贷款|贷款金额|授信额度|增持贷款|授信协议",
    "挂牌进展": r"挂牌日期|正式挂牌|公开转让|挂牌并公开|证券简称",
    "承销资格": r"主承销业务|主承销商|承销资格|交易商协会",
    "经营合同": r"合同金额|合同总价|服务费|签订了|合同期限|合同总金额|合同含税",
    "股份合并": r"每手買賣單位|合併股份|股份合併",
    "风险披露": r"涉嫌|挪用|存貨|核查|刑事",
    "工商变更": r"變更|完成.{1,16}登记|法定代表人变更|变更登记手续",
    "监管立案": r"立案告知书|决定对.{0,12}立案|立案调查",
    "监管措施": r"出具警示函|采取责令改正|行政监管措施决定书|采取监管谈话",
    "行政处罚告知": r"行政处罚事先告知书|拟对.{0,32}(?:警告|罚款|处罚)",
    "行政处罚决定": r"行政处罚决定书|处以.{0,20}罚款|没收违法所得",
    "监管整改": r"整改期限|整改措施|落实整改|整改进展",
    "可转债评级": r"主体信用等级|主体长期信用等级|评级展望|评级结果|终止评级|信用评级等级|评级结论",
    "可转债发行": r"初始转股价格为|发行规模为|发行金额为|发行总额为|包销金额为|配售比例|债券代码|上市时间|不超过人民币|募集资金总额|同意注册|审核通过|决定予以受理|终止发行|撤回申请",
    "清算注销": r"清算|注销|登记",
    "股权回购": r"回购|协议|支付|回购款",
    "持股变动": r"持股|股权比例|权益变动",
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
    "债券兑付与付息": r"兑付|兑息|付息|票面利率|本息|计息|摘牌|剩余本金|提前偿还|尚未償還|全數贖回|本金總額",
    "可转债进展": r"转股|赎回|回售|停止交易|未转股|转换为|发行|挂牌",
    "资产交易": r"出售|转让|收购|置换|股权|处置|出让|交易价格|交易对价|转移|出售事項|買賣|轉讓|銷售|出售資產|代價",
    "对外投资": r"出资|设立|投资|合伙|增资|认缴|收购|股权|注册资本",
    "股权增资": r"增资|出资|投资|股权|认缴|持有|注册资本",
    "控制权变化": r"实际控制人|控股股东|一致行动|控制权|表决权|无偿划转",
    "股权与资产划转": r"无偿|划转|转让|工商|权益|过户",
    "金融投资": r"投资|出资|认购|基金份额|期货|衍生品|衍生产品|套期|套保|交易额度|交易金额|合伙|保证金",
    "重大合同": r"中标|订单金额|合同额|合同金额|签订|合同总价|终止|履约|签署",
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
            if re.search(
                "是否提前终止|实施减持□|实施减持√|前次最高|供参考|以质权人|以登记日|自律监管|回购其持有股份的议案|锁定期承诺|"
                "股票质押式回购交易.*(?:委托单|申请表|协议)[。;]|(?:登记通知|解除质押股份告知函|质押登记证明)[》)]?[;。]$|"
                "(?:未|不)在下列期间回购|(?:若|如)通过大宗交易减持",
                t,
            ):
                continue
            t = re.sub(r"^[0-9]{1,2}\\.(?!\\d)", "", t)
            if JUNK.search(t) or UNSAFE.search(t):
                continue
            text = segment(t, pat)
            if not text or not re.search(pat, text) or not re.search("[一-鿿]{2}", text):
                continue
            if not eligible(kind, title, text):
                continue
            if re.search(r"^(?:[,;。，、:)》]|为准|以及|或者|[0-9.,]{1,5}%)", text):
                continue
            if kind == "并购重组" and re.search(r"^…?(?:及|或|和)?\([ivx]{1,6}\)", text, re.I):
                # A list fragment about the circular can otherwise outrank the deal itself.
                continue
            n = QUANT.search(text)
            a = ACTION.search(text)
            if not (n or a):
                continue
            if kind in FIN and (
                not n or re.search(r"[a-zA-Z]{12,}|[A-Za-z]{2,}(?:[0-9.]+%?)?[A-Za-z]{3,}", text)
            ):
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
            if kind == "业绩预告":
                # A prior-year or adjusted-only amount can look like the new forecast.
                if re.search(r"扣除非经常|扣非|上年同期净利润|上年同期[:：]", text) and not re.search(
                    r"预计.{0,38}归属于(?:上市公司股东|母公司所有者|母公司股东)的?净利润", text
                ):
                    continue
                if re.match(r"^(?:归属|净利润|基本每股收益)", text) and not re.search(
                    "预计|預計|预告|本报告期", text
                ):
                    continue
                if re.search(r"净利润|净亏损|应占溢利|淨利潤|淨虧損|應佔溢利", text):
                    val += 8
                if not n or re.search("主要由于|主要由於|同比承压|主要原因", text):
                    val -= 12
            if kind == "股份质押":
                if re.search("未来一年|未来半年|内到期|未来6个月|未来12个月|期限截止", text):
                    continue
                if re.search("本次质押|本次解|本次新增|本次.*办理|本次.*质押后", text):
                    val += 9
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
                "进展|终止|结果|完成|过户|实施情况|届满", title
            ):
                if re.search("不超过|计划自|资金总额|已披露|计划期间|价格区间|资金来源", text):
                    val -= 8
                if re.search(
                    r"(?:合计|累计|通过|实际|截至).{0,45}(?:[增减]持|回购).{0,18}[\d,]+(?:万)?股|尚未(?:开始|实施|进行)|实施完毕",
                    text,
                ):
                    val += 13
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
    r"^(营业总?收入|归属于上市公司股东的净利润|归属于母公司股东的净利润|归属于母公司所有者的净利润|归属于挂牌公司股东的净利润|归属上市公司股东的净利润)(?:\(?(?:人民币)?([千万]?元)\)?)?[:：]?$"
)


def statement_cells(pages):
    """Check financial tables in PDF content order, independently of visual line sorting.

    A PDF may put the upper and lower halves of a money cell above/below
    the baseline for its label. Only join an incomplete, grouped number if
    the next fragment completes its thousands groups and two decimals.
    """
    result = []
    money = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}")
    single = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,4})?%?|不适用|[-—]+")
    carry = ""
    for page, text in enumerate(pages, 1):
        seq = [flat(s).replace("−", "-").replace("–", "-") for s in lines(text)]
        for i, s in enumerate(seq):
            if not s.startswith(("营业", "归属")):
                continue
            # The amount's unit may occupy its own line after a complete label.
            for j in range(min(len(seq), i + 4), i, -1):
                label = TAB_MONEY.fullmatch("".join(seq[i:j]))
                if label:
                    break
            if not label:
                continue
            title = "归母净利润" if label[1].startswith("归属") else label[1]
            context = carry + "".join(seq[max(0, i - 22) : i])
            units = re.findall(r"单位[:：]?(?:人民币)?(万元|千元|元)(?![/元])", context)
            unit = label[2] or (units[-1] if units else "")
            values = []
            while j < len(seq) and len(values) < 7:
                v = seq[j]
                j += 1
                if "," in v and not money.fullmatch(v) and j < len(seq) and money.fullmatch(v + seq[j]):
                    v += seq[j]
                    j += 1
                if not single.fullmatch(v):
                    break
                values.append(v)
            if values:
                result.append([page, title, unit, values])
        carry = "".join(seq[-28:])
    return result


def checked_amount(values):
    """A wrapped cell needs both a comparison value and the matching growth rate."""
    if len(values) < 3 or not all(re.fullmatch(NUM, x) for x in values[:2]):
        return
    if not re.fullmatch(r"[+-]?\d+\.\d{2}%?", values[2]):
        return
    current, prior = (Decimal(x.replace(",", "")) for x in values[:2])
    if prior and abs((current - prior) * 100 / abs(prior) - Decimal(values[2].rstrip("%"))) <= Decimal(
        "0.0051"
    ):
        return values[0]


QUARTER_BREAKDOWN = re.compile(r"分季度(?:主要)?(?:会计|财务|经营)|第一季度.{0,20}第二季度.{0,20}第三季度")


def recover_statement(fields, unit, header, rows):
    """Use only one table with a verified comparison column and a stated unit."""
    if not re.search("主要会计数据|主要财务数据|主要经济指标|本年比上年", header):
        return unit
    if not re.search("本期比上年|本年比上年|本报告期比上年|同比增减", header) or re.search(
        "更正前|修正前|美元|港元|分季度|年初至报告期末", header
    ):
        return unit
    if not rows or rows[0][0] != "营业收入" or rows[0][1] not in ("元", "万元", "千元"):
        return unit
    if unit and unit != rows[0][1]:
        return unit
    for expected, (key, units, values) in zip(("营业收入", "归母净利润"), rows, strict=False):
        if key != expected:
            break
        if units != rows[0][1]:
            break
        if "调整前" in header:
            if "调整后" not in header or len(values) < 4:
                break
            values = [values[0], values[2], values[3]]
        value = checked_amount(values)
        if not value or "," not in value or fields.get(key, value) != value:
            break
        unit = units
        fields[key] = value
    return unit


def fin_data(pages, kind, corrected=False, *, cells=()):
    """Read the current column only. A correction requires explicit paired headers."""
    for p, ls in enumerate(pages, 1):
        fields = {}
        unit = ""
        labels = ""
        for i, raw in enumerate(ls):
            if not re.match(r"^(?:营业|归属)", flat(raw)):
                continue
            context = flat("".join(ls[max(0, i - 23) : i]))
            if QUARTER_BREAKDOWN.search(context):
                continue
            if not re.search(r"主要会计|主要财务|本报告期|本期|本年|20\d\d年|会计数据|主要经济", context):
                continue
            if re.search(
                r"基本每股收益|补充资料|经营情况讨论与分析|分行业|调整原因|同比变动原因|本期发生额|增减变动原因",
                context[-100:],
            ):
                continue
            if "美元" in context[-110:]:
                continue
            units = re.findall(r"单位[:：]?(?:人民币)?(万元|千元|元)(?![/元])", context)
            raw = raw.replace("−", "-").replace("–", "-")
            if not re.search(r"\d", raw) and i + 1 < len(ls):
                raw += " " + ls[i + 1]
            # A later year or a change percentage can be the only intact
            # number on the sorted line. Never skip past a damaged first cell.
            if (
                i
                and re.fullmatch(r"[\d, .+\-−%]+", ls[i - 1])
                and re.search(r"(?:,\d{1,2}|,\d{3}\.?\d?)\s*(?:\s|$)", ls[i - 1])
            ):
                continue
            m = re.search(r"(?<![0-9,.])(" + NUM + r")(?=\s|$)", raw)
            if not m or len(m[1]) < 4:
                continue
            if re.search(r"[\d%]|不适用|[—-]", raw[: m.start()]):
                continue
            amount = m[1]
            correction = re.search(r"(?:修正|更正)前(?:数据)?(?:修正|更正)后", context[-120:])
            if corrected or correction:
                if not correction:
                    continue
                second = re.match(r"\s+(" + NUM + r")(?=\s|$)", raw[m.end() :])
                if not second or len(second[1]) < 4:
                    continue
                amount = second[1]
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
            key = tag[1] if tag[1].startswith("营业") else "归母净利润"
            column = int(bool(corrected or correction))
            candidates = [
                values[column]
                for pg, name, u, values in cells
                if pg == p and name == key and u in ("", current_unit) and len(values) > column
            ]
            if candidates and amount not in candidates:
                continue
            if tag[1].startswith("营业"):
                if fields:
                    break
                labels = context[-150:]
                unit = current_unit
                fields[tag[1]] = amount
            elif fields and "归母净利润" not in fields:
                fields["归母净利润"] = amount
        if kind == "定期报告" and not corrected and cells and "归母净利润" not in fields:
            header = flat("".join(ls)).split("营业收入", 1)[0][-240:]
            if not QUARTER_BREAKDOWN.search(header):
                current = [(key, u, values) for pg, key, u, values in cells if pg == p]
                unit = recover_statement(fields, unit, header, current)
                labels = labels or header
        if fields:
            if "本报告期" in labels and labels.find("本报告期") > labels.find("年初至报告期末") >= 0:
                continue
            lead = "业绩快报" if kind == "业绩快报" else "主要财务数据"
            if re.search(r"(?:修正|更正)前(?:数据)?(?:修正|更正)后", labels):
                lead += "（修正后）"
            else:
                lead += "（本报告期）" if "本报告期" in labels else "（首列）"
            return p, lead + "，" + "，".join(k + " " + v + " " + unit for k, v in fields.items()) + "。"


def hk_data(pages):
    for p, ls in enumerate(pages, 1):
        for i, line in enumerate(ls):
            # Some bilingual pages repeat the same label in the opposite column.
            line = re.sub(r"^Revenue\s+(收入|收益)\s+", r"\1 ", line)
            line = re.sub(r"^Revenue\s+([\d,.\s]+)\s+(收入|收益)$", r"\2 \1", line)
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
            units = re.findall(
                r"(?:人民幣|港幣)(?:百萬|千|萬)?元|(?:百萬|千|萬)?港元|(?:百萬|千|萬)美元", meta
            )
            if not units or len(set(units)) > 1:
                continue
            if not re.search(r"20[12]\d|二零二[五六七]|財務摘要|截至", meta):
                continue
            return p, f"财务报表首列，{rec[1]} {raw[0]} {units[0]}。"


def forecast_text(pages, title):
    """Read a dated forecast in continuous text. No extrapolation from growth or comparatives."""
    title = flat(title)
    period = re.search(r"(20\d{2})年(年度|度|半年度|上半年|第一季度|前三季度|第三季度|一季度)业绩", title)
    if not period or re.search("修正|更正|调整|补充|子公司|参股", title):
        return
    year, term = period.groups()
    actual = {
        "年度": "年?度",
        "度": "年?度",
        "半年度": "(?:半年度|上半年度?)",
        "上半年": "(?:半年度|上半年度?)",
        "第一季度": "第?一季度",
        "一季度": "第?一季度",
    }.get(term, term)
    regex = re.compile(
        year
        + "年"
        + actual
        + r"(?:\(以下简称[“「]?报告期[”」]?\))?(?:将)?(?:实现)?归属于(?:上市公司(?:股东)?|母公司(?:所有者|股东))的?净利润"
        r"(?:(?:将出现亏损|与上年同期相比[,，]将实现扭亏为盈)[,，]实现归属于(?:上市公司(?:股东)?|母公司(?:所有者|股东))的?净利润)?"
        r"(?:为)?(约为?|大约)?(" + NUM + r")(万元|亿元|元)"
        r"(?:(?:至|到|~|—|–)(" + NUM + r")(万元|亿元|元))?(左右)?(?=[,，。；;])"
    )
    values = {}
    for n, ls in enumerate(pages[:2], 1):
        raw = flat("".join(ls)).replace("−", "-")
        for m in regex.finditer(raw):
            before = re.split(r"[;；。]", raw[: m.start()])[-1][-50:]
            if not re.search("预计|预估|测算", before) or re.search(
                "上年同期|去年|扣非|扣除非|修正前|相比", before
            ):
                continue
            approx, amt, unit, other, u2, about = m.groups()
            if u2 and unit != u2:
                continue
            if other:
                amounts = sorted([amt, other], key=lambda x: float(x.replace(",", "")))
                display = f"{amounts[0]} {unit} 至 {amounts[1]} {unit}"
            else:
                display = f"{amt} {unit}"
            label = {"度": "年度", "年度": "年度", "上半年": "半年度", "一季度": "第一季度"}.get(term, term)
            text = f"{year} 年{label.removeprefix('年')}预计归母净利润{'约' if approx or about else ''}为 {display}。"
            values.setdefault(text, n)
    if len(values) == 1:
        value, page = next(iter(values.items()))
        return page, value


def outlook(pages):
    """Read first-period ranges, retaining the explicit profit/loss direction."""
    for p, ls in enumerate(pages[:2], 1):
        for n, header in enumerate(ls):
            if not re.search("本报告期|本期预计", flat(header)) or "上年同期" not in flat(header):
                continue
            front = flat("".join(ls[max(0, n - 3) : n]))
            block = ls[n + 1 : n + 10]
            snippet = re.split(r"扣除非经常|扣除非经|扣非|基本每股收益|二、", flat("".join(block)))[0]
            if not re.search("归属于(?:上市公司|母公司|挂牌公司)", snippet) or "净利润" not in snippet:
                continue
            units = re.findall(r"单位[:：]?(?:人民币)?(万元|亿元|元)(?![/元])", front)
            for j, item in enumerate(block[:6]):
                if re.search("扣除非经|扣非|基本每股收益", item):
                    break
                m = re.search(
                    r"(?:(盈利|亏损)[:]?)?\s*(?<![\d,.])("
                    + NUM
                    + r")\s*(万元|亿元|元)?\s*(?:[~至到—–]|-(?!-))\s*("
                    + NUM
                    + r")\s*(万元|亿元|元)?(?![\d,.%])",
                    item,
                )
                if (
                    not m
                    or "%" in item[: m.start()]
                    or not (m[1] or (j <= 3 and "营业收入" not in snippet))
                ):
                    continue
                if "归属于" not in flat("".join(block[max(j - 3, 0) : j + 4])):
                    continue
                unit = m[5] or m[3] or (units[-1] if units else None)
                if not unit or m[3] and m[5] and m[3] != m[5]:
                    continue
                if m[1] and "-" in (m[2] + m[4]):
                    continue
                if not m[1] and not units and not m[5]:
                    continue
                if not m[1] and re.search(r"上年同期|增长|下降|变化|同比", item[: m.start()]):
                    continue
                if not m[1] and re.search("盈利|亏损", item[: m.start()]):
                    continue
                if m[2] == m[4]:
                    continue
                label = "预计归母净亏损" if m[1] == "亏损" else "预计归母净利润为"
                lo, hi = sorted((m[2], m[4]), key=lambda n: float(n.replace(",", "")))
                return p, f"{label} {lo} {unit} 至 {hi} {unit}。"


def appointments(pages):
    """Only an explicit appointment. Exclude profiles, nominations and proposals."""
    roles = r"(?:副?董事长|副?总经理|董事会秘书|总会计师|财务总监|财务负责人|总法律顾问|总工程师|副?总裁|总经济师|证券事务代表|首席财务官|内部审计负责人)"
    name = r"[\u4e00-\u9fa5·]{2,5}(?:先生|女士)"
    profile = r"(?:\((?:(?:个人)?简历|简介)[^)]{0,15}\))?"
    pattern = re.compile(
        r"(?:同意|(?:公司)?董事会)(聘任|选举)("
        + name
        + "(?:、"
        + name
        + "){0,3})"
        + profile
        + r"(?:担任|为|任)(?:本?公司)?(?:第[一二三四五六七八九十\d]+届董事会)?("
        + roles
        + "(?:[兼、]"
        + roles
        + "){0,3})(?=。|[,;(]|一职|职务|$)"
    )
    for p, ls in enumerate(pages[:3], 1):
        text = flat("".join(ls))
        found = []
        for m in pattern.finditer(text):
            if re.search(
                r"关于|拟|不同意|未同意|反对|提请|建议|推荐|是否|尚需",
                text[max(0, m.start() - 9) : m.start() + 2],
            ):
                continue
            if re.search(r"简历如下|工作经历|任职情况|曾任", text[max(0, m.start() - 45) : m.start()]):
                continue
            if "的议案" in text[m.end() : m.end() + 6]:
                continue
            found.append(m[1] + m[2] + "为" + m[3])
        if found:
            return p, "公告列示，" + "，".join(dict.fromkeys(found[:3])) + "。"


def pledge(pages, title):
    """Use the first dedicated current-action table, never a cumulative holdings table."""
    if re.search(
        r"展期|购回|回购|补充|延期|质押及解除|解除.{0,9}质押.{0,12}(?:质押|再质|融资)|违约", title
    ):
        return
    verb = "解除质押" if re.search("解押|解除|解质", title) else "质押"
    for p, ls in enumerate(pages[:3], 1):
        for ix, line in enumerate(ls):
            if not re.match(r"^合计\s", line):
                continue
            header = flat("".join(ls[max(0, ix - 23) : ix]))
            if re.search(
                "本次质押前|本次质押后|累计质押情况|已质押股份情况|累计质押股份|质押前累计|持股数量|持股数及|未来半年",
                header[-155:],
            ):
                continue
            if not re.search(r"本次(?:股份|部分股份)?(?:质押|解除|解质)|解除质押股数", header):
                continue
            if "解除" in verb and not re.search(r"(?:解除|解质|解押)", header):
                continue
            if "解除" not in verb and re.search("本次解除|解除质押情况|解除质押股数", header):
                continue
            if "万股" in header[-170:]:
                continue
            match = re.fullmatch(
                r"合计\s+[-—/–\s]*((?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d{4,10}))\s+((?:-+|—+|[0-9.]+%?)\s+)([0-9.]+%?)(?:\s+.*)?",
                line,
            )
            if not match:
                continue
            return p, "公告表格列示，本次" + verb + "合计 " + match[1] + " 股。"


def distribution(pages, title):
    """Quote a current payout or an explicit non-distribution, never the title."""
    if re.search(r"子公司|调整|更正|修改|修订|取消|补充|终止", title):
        return
    amount = re.compile(
        r"(?:[ABH]股)?每(?:10|1|一|十)?股(?:派发|派送|派|分派|分配)(?:人民币)?(?:现金红利|现金股利|现金股息|股息|现金)?(?:人民币)?\d+(?:\.\d+)?元(?:\((?:含税|税前)\))?"
    )
    none = re.compile(
        r"不(?:再|再另行)?(?:向(?:全体)?股东)?(?:派发现金[红股]利|(?:进行|实施)(?:现金分红|利润分配|现金股利的分配))"
        r"(?:\(包括现金分红和股票股利分配\))?"
        r"(?:[,、](?:也|亦)?不(?:送红股|进行股票股利的分配|(?:进行|以)(?:资本)?公积金?转增股本)){1,3}"
    )
    options = []
    for n, ls in enumerate(pages[:3], 1):
        text = flat("".join(ls))
        for pattern in (amount, none):
            for m in pattern.finditer(text):
                prefix = re.split(r"[。；;]", text[max(0, m.start() - 66) : m.start()])[-1]
                if re.search(
                    "已按|已向|已于|已派|此前|已实施|累计|上年|去年|前次|截至.*已|实际派发|若本次|假设|例如|过去|报告期内已",
                    prefix,
                ):
                    continue
                if "的公告" in text[m.end() : m.end() + 4]:
                    continue
                score = 5 - n
                if re.search(
                    r"拟(?:向全体股东|按)?$|分配比例:|向全体股东$|预案为:?|方案为:?|公司拟|重要内容提示",
                    prefix,
                ):
                    score += 5
                if re.search("本次|拟", prefix[-20:]):
                    score += 3
                if pattern == none and "不再" in m[0]:
                    score += 6
                phrase = m[0]
                near = re.split(r"[。;]", text[max(0, m.start() - 30) : m.end() + 90])
                segment = next((x for x in near if phrase in x), "")
                bonus = re.search(r"每(?:10|1|一|十)?股(?:以?资本公积金?)?转增\d+(?:\.\d+)?股", segment)
                if bonus:
                    phrase += "，" + bonus[0]
                    score += 4
                options.append((score, -n, -m.start(), phrase))
    if options:
        _, page, _, phrase = max(options)
        return -page, "利润分配方案列示，" + phrase.replace(",", "，").replace("(", "（").replace(
            ")", "）"
        ) + "。"


def repurchase(pages, title):
    if re.search("限制性|注销|出售|处置|股权激励|减持|处理完成|回购义务|回购款", title):
        return
    settled = re.search("实施完毕|完成|结果|期限届满", title)
    progress = re.search("进展|实施情况|首次回购", title)
    if not (settled or progress):
        if pages and "方案" in title and not re.search("调整|终止|补充|变更|更正|取消|修订", title):
            head = re.split(r"一、|相关风险提示|前次回购", flat("".join(pages[0])), 1)[0]
            # Preserve open and closed endpoints as printed, including an exclusive upper bound.
            ranges = re.findall(
                r"(?:资金总额|回购金额)(?:为)?不低于(?:人民币)?(" + NUM + r"(?:亿元|万元|元)\((?:不)?含\))"
                r"(?:且|,)?不超过(?:人民币)?(" + NUM + r"(?:亿元|万元|元)\((?:不)?含\))",
                head,
            )
            caps = re.findall(
                r"回购(?:股份)?价格:不超过(?:人民币)?(" + NUM + r"元/股(?:\((?:不)?含\))?)", head
            )
            if len(ranges) == len(caps) == 1 and not re.search("历史|此前|原方案|前期|上次", head):
                lower, upper = ranges[0]
                if not any(value.startswith("-") for value in (lower, upper, caps[0])):
                    return 1, f"拟回购 {lower} 至 {upper}，价格上限 {caps[0]}。"
        for i, ls in enumerate(pages[:5], 1):
            text = flat("".join(ls))
            amount = re.search(
                r"预计回购金额(" + NUM + r"(?:万元|亿元|元))[~—至-](" + NUM + r"(?:万元|亿元|元))", text
            )
            cap = re.search(r"回购价格上限(?:为|人民币)?(" + NUM + r"元/股)", text)
            if amount and cap:
                return i, f"方案预计回购金额为 {amount[1]} 至 {amount[2]}，价格上限为 {cap[1]}。"
        return
    candidates = []
    for p, ls in enumerate(pages[:4], 1):
        text = flat("".join(ls))
        summary = re.search(
            r"(实际|累计已)回购股数("
            + NUM
            + r"(?:万股|股))\1回购股数占总股本比例("
            + NUM
            + r"%)\1回购金额("
            + NUM
            + r"(?:亿元|万元|元))",
            text,
        )
        if summary:
            return p, f"{summary[1]}回购 {summary[2]}，占总股本的 {summary[3]}，金额为 {summary[4]}。"
        for m in re.finditer(r"截至(?:到)?(20\d{2}年\d{1,2}月\d{1,2}日)([^。;]{4,145})", text):
            line = m[2]
            if re.search(
                r"预计|拟|不超过|如有|计划|上限|股权激励|最高回购数量|(?:控股)?股东通过|未能", line[:40]
            ):
                continue
            if re.search(r"尚未(?:开始|实施|进行|通过|使用|以).{0,27}回购|尚未回购(?:公司)?股份", line):
                body = "公司尚未实施本次股份回购"
            else:
                hit = re.search(
                    r"(?:累计|合计|共计|实际)(?:已|通过集中竞价交易方式)?回购(?:公司|本公司)?(?:股份|股票|股数|股份数量|数量)?(?:为|达|合计|共计)?("
                    + NUM
                    + r")(万股|股)",
                    line,
                )
                if not hit:
                    continue
                body = f"累计回购 {hit[1]} {hit[2]}"
            if settled and not re.search("已完成|已实施完毕|回购方案实施完毕|回购期限届满", line):
                continue
            date = tuple(map(int, re.findall(r"\d+", m[1])))
            candidates.append((date, p, "截至" + m[1] + "，" + body + "。"))
    if candidates:
        _, p, body = max(candidates)
        return p, body


def order_terms(pages, title):
    """Read an explicitly labelled amount. Never turn a framework ceiling into a sale."""
    if re.search("进展|变更|终止|补充|取消|撤销|更正|解除|预中标|候选|拟签|预计|意向|验收", title):
        return
    document = [flat(unicodedata.normalize("NFKC", p)) for p in pages[:4]]
    if not document:
        return
    front = title + document[0]
    if re.search("意向性|预计中标|拟中标|可能中标|累计中标|中标候选", front):
        return
    if re.search("框架|总限额|金额上限", front):
        label = r"(?:合同|协议)(?:总金额上限|总限额)"
        caption = "框架上限"
        comment = "实际采购以订单为准。"
    elif "中标" in title:
        label = r"(?:总中标金额|中标金额)"
        caption = "中标金额"
        comment = "签约和履行进度另看后续披露。"
    elif "订单" in front and re.search(
        "销售订单|收到.{0,24}采购订单|客户.{0,24}订单", front
    ):
        label = "订单金额"
        caption = "订单金额"
        comment = "交付及收入确认另看履行进度。"
    elif re.search("销售合同|重大销售", front):
        label = r"合同(?:总金额|金额|总价)"
        caption = "销售合同金额"
        comment = ""
    elif "经营合同" in title:
        label = "合同含税金额"
        caption = "经营合同含税金额"
        comment = ""
    else:
        return
    pattern = re.compile(
        label
        + r"(?:合计)?[:：]?(?:约为|为|约)?(?:人民币)?(?:约)?("
        + NUM
        + r")(亿元|万元|元)(?:人民币)?(\((?:不含税|含税)\))?(?=[,，。;；•、]|$)"
    )
    hits, totals = {}, {}
    for page, text in enumerate(document, 1):
        for match in pattern.finditer(text):
            if match[1].startswith("-") or re.search(
                "前次|上次|原有|上年|此前|已履行|预计|尚未|原合同|截至|累计|去年|同期|拟签|美元|港元|欧元|折合|先前|既往|往年|原订单|上期|未签约",
                text[max(0, match.start() - 13) : match.start() + 2].split("。")[-1],
            ):
                continue
            if "合计" in match[0]:
                totals.setdefault(match.groups(), (page, match))
            hits.setdefault(match.groups(), (page, match))
    if totals:
        hits = totals
    if len(hits) != 1:
        return
    page, hit = next(iter(hits.values()))
    tax = hit[3].replace("(", "（").replace(")", "）") if hit[3] else ""
    approx = "约 " if "约" in hit[0] else ""
    if caption != "框架上限" and "暂定" in front:
        caption = "暂定" + caption
    return page, f"{caption} {approx}{hit[1]} {hit[2]}{tax}。{comment}"


def structured(pages, kind):
    fields = {
        "债务融资": r"实际发行(?:量|金额|总额|规模)|发行总额|票面利率|发行利率",
        "债券兑付与付息": r"本期债券票面利率|本期债券付息金额|本次兑付本息金额|本次付息金额|票面利率",
        "现金管理": r"投资金额|认购金额|委托理财金额|本次购买金额",
        "股权激励": r"限制行权期(?:间)?|限制行权起止时间|授予价格|股票期权授予数量",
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


def match(pages, code, title, kind, posted, url, *, source_order=None):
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
    schedule = None
    if kind == "股权激励" and EXERCISE.search(title):
        schedule = exercise_schedule(pages[0], title, posted)
        if not schedule:
            return
    elif kind == "限售解禁":
        schedule = unlock_schedule(pages[0], title, posted)
    if schedule:
        body, dates = schedule
        return dict(
            title=title, body=body, links=[[url, title, "第 1 页"]], **({"dates": dates} if dates else {})
        )
    correction = kind == "业绩快报" and bool(re.search(r"修正公告|更正公告", title))
    if kind == "股权激励":
        hit = read_incentive(pages, title, posted)
        if not hit and guarded(title):
            return
    else:
        hit = read_transactions(source_order or pages, kind, title)
    if not hit and kind in FIN and not code.endswith(".HK"):
        cells = statement_cells(source_order or ())
        hit = fin_data(ls, kind, correction, cells=cells)
    if not hit and correction:
        return
    if not hit and kind in FIN and code.endswith(".HK"):
        hit = hk_data(ls)
    if (
        not hit
        and kind == "上市公司人事"
        and not re.search("辞职|辞去|提名(?:非?独立)?董事|离任|拟聘", title)
    ):
        hit = appointments(ls)
    if not hit and kind == "业绩预告":
        hit = forecast_text(ls, title) or outlook(ls)
    if not hit and kind == "股份质押":
        hit = pledge(ls, title)
    if not hit and kind == "分红方案":
        hit = distribution(ls, title)
    if not hit and kind == "股份回购":
        hit = repurchase(ls, title)
    if not hit and kind in {"重大合同", "经营合同"}:
        hit = order_terms(source_order or pages, title)
    if not hit:
        ls = current_scope(ls, kind, title)
        hit = structured(ls, kind)
        if hit and not eligible(kind, title, hit[1]):
            hit = None
    if not hit:
        hit = quote(ls, kind, title, posted)
    if not hit:
        return
    page, body = hit
    return dict(title=title, body=body, links=[[url, title, "第 " + str(page) + " 页"]])
