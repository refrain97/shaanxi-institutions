"""Conservative rules for routing titles. Never infer execution from a plan."""

import re

from .base import clean
from .dividends import IMPLEMENTATION
from .oversight import LEVELS

SECONDARY = re.compile(
    "法律意[见見]|律师|核查意[见見]|专项说明|鉴证|评估报告|审计报告|补充意见|自查|独立财务顾问|独立董事|会[议議]资料|会议决议|[股董]东会通知|章程|管理制度|董事会声明|问询函回复|股东大会通告|股東大會通告|股東特別大會|中介机构|风险提示性公告|内幕知情|交易自查|对照表|验资报告|募集说明书|发行保荐|可行性分析|专项报告|承诺函|备查文件|摘要|摊薄|章程|特别说明|适当性|最近三年|股东会的通知|董事会的通知|董事會會議|股本證券變動月報表"
)
GROUPS = [
    (
        "并购重组",
        "重大资[产產]重组|重[组組]预案|发行股份.{0,9}购买资产|吸收合并|并购重组|重大资产购[买入]|收[购購].{0,27}(股权|股權|股份|资产|資產|控制权)|重整(计划|进展|投资|转增)|筹划控制权|变更控制权",
    ),
    (
        "资产交易",
        "重大资产出售|转让.{0,32}(股权|控股权|子公司|合伙份额)|出售.{0,30}(股[权權]|附属公司|资产|全部股份)|资产置换|资产出售|产权转让|国有股权无偿划转",
    ),
    (
        "股权融资",
        "向特定对象发行|境外上市股份|发行境外上市|发行H股|首次公开发行|配[售股].{0,8}股份|定向增发|向特定投资者发行",
    ),
    ("持股变动", "权益(?:变动|被动稀释)触及.{1,20}刻度|权益变动达到.{1,12}整数倍"),
    ("股份转让", "询价转让|协议转让|大宗交易|简式权益变动报告书|详式权益变动报告书|权益变动.{0,9}提示"),
    ("减持", "减持|減持"),
    ("增持", "增持"),
    (
        "股份回购",
        "回[购購]股份|回[购購]公司|回[购購]方案|股份回[购購]|以集中竞价交易方式回[购購]|回[购購]进展|回[购購]报告书",
    ),
    ("限售解禁", "限售股.{0,12}上市流通|限制性股票.{0,12}解除限售|解除限售.{0,12}上市流通|解禁上市"),
    ("股权激励", "股权激励|股票期权|限制性股票|员工持股|股份獎勵"),
    ("现金管理", "现金管理|委托理财|购买理财产品|闲置.{0,10}理财|结构性存款"),
    (
        "金融投资",
        "参与.{0,9}(股权投资基金|产业基金|设立基金|投资基金)|认购.{0,16}(基金|合伙企业)|证券投资业务|期货和衍生品|金融衍生品|开展证券投资|开展外汇衍生|套期保值|外汇套保",
    ),
    ("一致行动关系", "解除一致行动关系|一致行动关系.{0,8}(变动|解除)"),
    ("控制权变化", "实际控制人.{0,20}(变更|变动)|控股股东变更"),
    (
        "重大合同",
        (
            r"签订重大合同|重大项目中标|重大合同进展|签署重大合同|中标重大项目|"
            r"(?:收到|取得|签署|签订|获得)(?:公司)?(?:日常经营)?重大(?:销售|采购)?订单|"
            r"签订(?:公司)?日常经营(?:重大)?(?:销售)?(?:框架)?(?:合同|协议)|"
            r"产品中标公告|项目中标(?:通知书|暨|的公告)|(?:收到|取得)(?:项目)?中标通知书|"
            r"中标项目的进展|日常(?:经营|销售)合同(?:的|公告)|续签产品销售合同"
        ),
    ),
]
SUPPORT = re.compile(
    r"关注公告|受托管理事务报告|资信评级|保荐书|保荐总结|审核问询函.{0,7}回复|回复报告|问询函的回复|问询函之回复|问询回复|落实函.{0,6}(回复|说明)|会计师事务所|"
    r"核查(报告|结论)|核查及确认意见|核查及确认|鉴证(结论|报告)|专项意见|投资者说明会|审核意见|考核委员会|考核管理办法|实施考核|"
    r"合规性.{0,10}意见|前次募集资金|募集资金投资项目(延期|结项)|募集资金专户|股票发行过程|询价转让.{0,20}核查|"
    r"证券(股份)?有限公司关于.{2,43}(意见|报告|说明|核查|评估|验证)|法律顾问|更正会计差错|法律文件|补充核查|修订说明|"
    r"资金理财管理办法|股份管理制度|专项审计|会计师.{0,20}回复|上市公司并购重组财务顾问|可行性研究|招股说明书提示性公告"
)


def report_period(title):
    """Return an explicit reporting year and period, without using the filing date."""
    text = re.sub(r"[\s_]", "", title)
    text = text.translate(str.maketrans("〇零一二三四五六七八九", "00123456789"))
    quarter = re.search(
        r"(20\d\d)(?:年度?)?第?([13])季度报告(?:全文)?(?:[（(](?:更新后|更正后|修订[版稿后]|修正[版稿]|更正版)[)）])?$",
        text,
    )
    if quarter:
        return quarter[1], ("第一季度" if quarter[2] == "1" else "第三季度")
    main = re.search(
        r"(20\d\d)年?(半年度|年度)(?:报告|報告)(?:全文)?"
        r"(?:[（(](?:更新后|更正后|修订[版稿后]|修正[版稿]|更正版)[)）]|20\d\d[.]\d\d[.]\d\d)?$",
        text,
    )
    if main:
        return main[1], main[2]
    midterm = re.fullmatch(r"(20\d\d)年?中期报告", text)
    if midterm:
        return midterm[1], "半年度"
    # In some Hong Kong titles the financial year is printed after the title.
    hk = re.fullmatch(
        r"(?:截至)?(20\d\d)(?:年(?:度?(?:[0-9十]+月[0-9十]+日止(?:6個月|年度)?(?:之|的)?)?)?)?"
        r"(?:初步|未經審核)?(中期|終期|全年|年度|年報)(?:業績)?(?:報告|公告|公佈)?",
        text,
    )
    if hk and re.search("年報|業績|報告", text):
        return hk[1], ("半年度" if hk[2] == "中期" else "年度")
    reverse = re.fullmatch(r"(年報|中期報告)(20\d\d)", text)
    if reverse:
        return reverse[2], ("半年度" if reverse[1] == "中期報告" else "年度")


def operating(title):
    """Titles of operational events, with forecasts separate from actual reports."""
    if re.search(
        "回复|风险提示|股东大会|股东会|董事会决议|致歉|履职|管理规则|工作细则|说明会|通知函|会议通告|考核方案|独立财务|内控|保荐机构",
        title,
    ):
        return ""
    if re.search(
        "业绩预(?:告|亏|减|增|盈)|业绩(?:扭亏|续亏)公告|盈利預警|盈利警告|正面盈利預告|盈利预警|正面盈利預警",
        title,
    ):
        return "业绩预告"
    if "业绩快报" in title:
        return "业绩快报"
    if report_period(title):
        return "业绩公告" if re.search("業績(?:公告|公佈)?$", title) else "定期报告"
    if re.fullmatch(r"[\u4e00-\u9fff]{2,20}第[一三]季度报告", title):
        return "定期报告"
    if re.search(IMPLEMENTATION + "|派发.{0,12}股息|分派.{0,8}股息|派付.{0,14}股息", title):
        return "权益分派"
    if re.search(
        r"利润分配(?:预案|方案|及公积金|[、及]?资本公积金?转增|现金分红|暨|的公告)|现金分红方案|中期分红(?:安排|方案)|不进行现金分红|权益分派预案",
        title,
    ):
        return "分红方案"
    if re.search(
        "可转债|可转换公司债券|可交换公司债券|融资券|中期票据|公司债券|债务融资工具|资产支持证券|资产支持票据",
        title,
    ):
        if re.search("可转债|可转换公司债券", title) and re.search("转股|赎回|回售|挂牌|停止交易", title):
            return "可转债进展"
        if re.search("兑付|付息|兑息|偿还本金|摘牌|提前清偿", title):
            return "债券兑付与付息"
        if re.search(
            "发行结果|发行情况|完成发行|发行完成|发行公告|发行规模|发行利率|获准注册|注册通知书|取消发行|票面利率|上市公告|发行成功|发行完毕",
            title,
        ):
            return "债务融资"
    if (
        re.search("董事长|董事会秘书|总经理|总裁|财务总监|财务负责人|高级管理人员", title)
        and re.search("辞任|辞职|离任|解聘|选举.{0,6}董事长|聘任|不再担任|变更", title)
        and not re.search("薪酬|保险|津贴|退休金|奖励|持股|限制性|激励|减持|增持|离任管理", title)
    ):
        return "上市公司人事"
    return ""


def issuer_notice(title):
    """Classify only issuer announcements, without assuming the outcome of a dispute or deal."""
    if not re.search(r"公告(?:[（(][^()（）]{1,12}[）)])?$", title) or re.search(
        r"管理(制度|办法)|提案|议事规则|会议通知|董事会决议|股东会决议|不存在.{0,10}(诉讼|质押|冻结|仲裁)|无重大诉讼|不涉及.{0,12}(诉讼|投资|质押)",
        title,
    ):
        return ""
    if re.search(r"诉讼|仲裁|訴訟|撤诉裁定|收到(?:一审|二审)?民事(?:判决书|裁定书)", title):
        return "诉讼仲裁"
    if re.search(
        r"司法(拍卖|冻结|执行|标记|划转|处置|扣划)|轮候冻结|冻结|解冻|"
        r"(?:所持|股东|一致行动人).{0,22}股份.{0,10}拍卖",
        title,
    ):
        return "司法处置与冻结"
    if re.search(
        r"(?:法院|债权人|管理人).{0,18}重整|重整.{0,12}(?:招募|债权申报|管理人|继续经营|借款)|"
        r"被申请破产清算|预重整(?:案件|申请|受理)",
        title,
    ) and not re.search(r"不存在|未涉及|不涉及|无关|无.{0,8}重整计划", title):
        return "破产重整"
    if not re.search("不存在|未发生|无逾期|无担保|未涉及", title):
        if re.search(r"(?:贷款|债务|借款).{0,7}逾期", title):
            return "逾期解除" if re.search("逾期.{0,4}解除", title) else "金融债务逾期"
        if re.search("关于履行担保责任的公告|代偿.{0,12}贷款", title):
            return "担保代偿"
        if re.search("预重整(?:期限|终结|延期|进展)", title):
            return "预重整"
    if re.search(r"(股份|股权|股东).{0,22}质押|质押.{0,15}股份", title):
        return "股份质押"
    if re.search(r"(签订|签署|续签).{0,36}金融(?:业务)?服务(框架)?协议", title):
        return "金融服务协议"
    return ""


def capital_action(title):
    if not re.search(r"公告(?:[（(][^()（）]{1,12}[）)])?$", title) or re.search(
        r"管理(制度|办法)|专项(核查|报告)|管理规则|募集资金投资项目|不涉及.{0,8}投资|未发生.{0,12}投资|无对外投资|不存在.{0,14}投资|关于对外投资的说明|自查|问询函|公告的回复",
        title,
    ):
        return ""
    if re.search(r"股权收购|受让.{0,30}股权|参与竞(?:拍|买).{0,45}股权|购买.{1,40}公司股份及增资", title):
        return "资产交易"
    if re.search(r"关于收购.{2,44}(?:银行|公司)并设立分支机构", title):
        return "并购重组"
    if re.search(r"股权划转|划转.{0,18}股权|(?:股权|股份|资产组).{0,4}无偿划转", title):
        return "股权与资产划转"
    if re.search(
        r"增资扩股|(?:子公司|参股公司|控股企业|联营企业).{0,14}增资|增资.{0,18}(?:子公司|参股公司)|增资入股|引入战略投资|增资.{2,38}有限公司",
        title,
    ):
        return "股权增资"
    if re.search(
        r"共同投资|对外(?:股权)?投资|投资设立|投资参股|合资设立|设立全资子公司|对参股子公司投资|与专业投资机构.{0,8}(?:投资|合伙|设立)|参与.{0,8}设立.{0,18}(?:基金|合伙企业)|认购.{0,14}合伙份额|投资基金.{0,12}进展",
        title,
    ):
        return "对外投资"
    return ""


def funding_notice(title):
    """Promote the issuer's actual borrowing, ownership and project notices.

    Keep mandate, disbursement and settlement neutral until reading the body.
    A change in the denominator alone is not an acquisition or disposal.
    """
    if re.search("破产|重整投资人|重整管理人|仲裁|诉讼|司法冻结|借款逾期|贷款逾期", title):
        return ""
    if re.search(r"^(?:發行於|刊發發售備忘錄).{1,76}到期本金總額.{1,45}優先票據$", title):
        return "债务融资"
    if re.search(
        r"提前全數贖回.{2,15}票據|優先票據的同步提交要約|全數贖回.{1,70}票據.{0,86}上市地位", title
    ):
        return "债券兑付与付息"
    if not re.search(r"公告(?:[（(][^()（）]{1,12}[）)])?$", title) or re.search(
        r"终止筹划|未发生|不涉及|不存在|谣言|未取得|澄清|风险处置预案|管理办法|专项核查|未触及|尚未达到",
        title,
    ):
        return ""
    if re.search(
        r"(?:权益变动|持股比例(?:变动|被动.{0,4})?|持股变动|持股比例因.{1,24})触及.{1,14}整数倍", title
    ) and not re.search("询价转让|协议转让|减持|增持|简式权益变动报告书|详式权益变动报告书", title):
        return "持股变动"
    if re.search(r"(?:获得|取得).{0,18}(?:增持|回购)(?:专项)?贷款承诺[书函]", title):
        return "专项贷款"
    if re.search(r"应收款项清偿计划书|应收(?:账)?款.{0,8}回款进展", title):
        return "应收款清偿"
    if re.search(
        r"(?:对|向)(?:全资|控股|参股)?子公司增资(?:及|暨)提供担保|增加注册资本.{0,16}放弃优先认购权", title
    ):
        return "股权增资"
    if re.search(r"资产重组至.{2,45}公司的关联交易", title):
        return "资产交易"
    if re.search(r"新增借款超过上年末净资产", title):
        return "新增借款披露"
    if re.search(r"委托贷款", title) and not re.search("担保|理财|募集资金", title):
        return "委托贷款"
    if re.search(r"应收账款资产证券化|资产支持专项计划|机构间REIT", title, flags=re.I):
        return "资产证券化"
    if re.search(r"应收账款保理|申请保理业务", title):
        return "保理业务"
    if re.search("融资租赁", title) and not re.search("担保|融资租赁有限公司|融资租赁公司", title):
        return "融资租赁"
    if re.search(r"借款.{0,8}暨关联交易|向(?:控股股东|关联方).{0,12}借款", title) and not re.search(
        "担保|募集资金", title
    ):
        return "关联借款"
    if re.search("豁免.{0,16}(?:债务|借款本金)", title):
        return "债务豁免"
    if re.search(r"自有资产抵押申请融资授信", title):
        return "融资授信"
    if re.search(r"购买非银类理财产品", title):
        return "现金管理"
    if re.search(r"控股子公司项目投资|增加募投项目投资[总额]|投资建设.{0,46}项目", title) and not re.search(
        "对外投资|共同投资|设立|转让|投资协议|增资|基金|投资建设项目管理", title
    ):
        return "项目投资"
    if re.search(r"转债.{0,3}(?:到期兑付|持有比例变动达)|可转换公司债券持有比例变动达", title):
        return "可转债进展"
    if re.search(
        r"拟申请注册发行科技创新公司债券|储架发行公司债券|公司债券.{0,15}在(?:深圳|上海)证券交易所上市"
        r"|公司债券获得(?:中国)?证监会.{0,6}(?:批复|注册)|申请统一注册债务融资工具|年度授权申请债务融资"
        r"|绿色科技创新债券发行结果",
        title,
    ):
        return "债务融资"
    return ""


def classify(title):
    t = re.sub(r"\s+", "", clean(title))
    if not re.search(
        r"近[三五]|最近|未受|不存在|自查|历史|情况说明|申报|保荐|核查意见|解除|撤销|终止|不予处罚", t
    ):
        if re.search(r"(?:收到|关于).{0,68}(?:行政监管措施|责令改正).{0,18}整改报告$", t):
            return "监管整改"
        if re.search(r"收到.{0,55}(?:立案告知书|立案调查通知书).{0,8}公告$", t):
            return "监管立案"
        if re.search(r"收到.{0,55}行政处罚事先告知书.{0,8}公告$", t):
            return "行政处罚告知"
        if re.search(r"收到.{0,55}行政处罚决定书.{0,8}公告$", t):
            return "行政处罚决定"
        if re.search(r"收到.{0,60}(?:警示函|行政监管措施决定书|责令改正监管措施决定).{0,8}公告$", t):
            return "监管措施"
    if re.search("可转换公司债券|转债", t) and "评级" in t and not re.search("机构选聘|招标|议案|概况", t):
        return "可转债评级"
    if SUPPORT.search(t) or re.search(r"减值测试报告的审核报告|业绩承诺.*审核报告$", t):
        return ""
    if re.search(r"^有關主要交易出售目標公司之補充公告", t):
        return "资产交易"
    specific = funding_notice(t) if not SECONDARY.search(t.replace("贷款承诺函", "贷款承诺书")) else ""
    if specific:
        return specific
    if SECONDARY.search(t) or re.search(
        "前十名|前十大|本次交易前|董事会关于|独立董事|监事会|配套融资涉及的关联|财务顾问报告|保荐代表人|募集资金专(户|项账户)|募集资金使用完毕|持续督导|内幕信息|豁免|相关人员买卖|标的公司财务|涉及的资产|财务报表|发行人及|评估说明|合规性说明|发行方案论证|备考财务|报告书附录|审阅报告|专项核查|签字页|激励对象名单|书面确认|收购报告书附表|募集资金置换",
        t,
    ):
        return ""
    if re.search(
        "限售股份?.{0,12}上市流通|解除限售.{0,12}上市流通|股票解除限售公告|解禁上市|发行股份购买资产.{0,10}解除限售",
        t,
    ):
        return "限售解禁"
    if re.search(r"(?:关于|[“「《]).{1,12}转债[”」》]?(?:年度)?(?:付息|兑息|到期兑付)(?:的)?公告$", t):
        return "债券兑付与付息"
    if re.search(r"公开征集.{0,16}转让.{0,12}股份.{0,12}公告$", t) and not re.search("征集投票|征集表决", t):
        return "股份转让"
    if re.search(r"关于(?:调整)?20\d\d年度投资计划的公告$", t):
        return "年度投资计划"
    if re.search(r"募投项目延期(?:的)?公告$", t):
        return "募投项目进展"
    if re.search("首次公开发行", t) and re.search(
        "股份回购|资金管理|专户|注销|部分募集|项目结项|超募资金|投向变更|募投项目|上市流通", t
    ):
        return ""
    if re.search(
        "不(存在|涉及|构成).{0,14}(减持|增持|重大资产重组|股份回购)|无减持计划|未发生.{0,6}(减持|增持)|不存在控制权变更",
        t,
    ):
        return ""
    # Equity incentives can involve repurchases of restricted stock, not market buybacks.
    if re.search("限制性股票|股权激励|员工持股", t):
        return "股权激励"
    if re.search("回购(?:贷款)?专用证券账户", t) and "质押" not in t:
        return "股份回购"
    notice = issuer_notice(t)
    if notice:
        return notice
    if re.search("股权回购(?:款|协议|进展|的公告|暨)", t):
        return "股权回购"
    if re.search("清算注销.{0,7}(?:子公司|参股公司|合伙企业|基金)", t) and not re.search(
        "终止|暂不|制度", t
    ):
        return "清算注销"
    if re.search(r"(?:关于|公司|股东).{0,16}(?:申请并购贷款|继续使用增持贷款)的公告$", t):
        return "专项贷款"
    if re.search("担保|贷款|借款|财务资助|质押|冻结|诉讼|仲裁|日常关联交易", t) and not re.search(
        "重大资产重组|发行股份.{0,10}购买资产", t
    ):
        return ""
    if re.search("减持|增持", t) and not re.search("协议转让|询价转让", t):
        if "减持" in t and "增持" in t:
            return "持股变动"
        return "减持" if "减持" in t else "增持"
    if re.search("向不特定对象发行可转(?:换公司债券|债)", t):
        return "可转债发行"
    if re.search(
        r"須予披露交易收購.{1,60}股權及認購|(?:重大|主要)交易出售目標公司|自願公佈潛在出售資產", t
    ):
        return "资产交易"
    if re.search(r"^(?:[（(]更新[）)])?截至.{5,25}(?:之|的)(?:末期|中期|特別)股息(?:[（(]更新[）)])?$", t):
        return "分红方案"
    if re.search(r"於香港聯合交易所有限公司上市之通告.{0,46}到期本金總額.{0,38}優先票據", t):
        return "债务融资"
    if re.search(r"^建議股份合併及更改每手買賣單位", t):
        return "股份合并"
    if re.search(r"^內幕消息.{0,38}涉嫌挪用", t):
        return "风险披露"
    if re.search(r"签署算力服务合同的公告$", t):
        return "经营合同"
    if re.search(r"子公司.{1,38}完成法定代表人变更并换领营业执照的公告$", t):
        return "工商变更"
    if re.search(r"(?:提前赎回.{2,15}转债的公告|实施权益分派期间.{1,14}暂停转股的提示性公告)$", t):
        return "可转债进展"
    if re.search(
        r"(?:发行.{0,20}(?:科技创新债券|短期融资券|中期票据)|融资券发行|债务融资工具.{0,10}注册申请获准)的公告$",
        t,
    ):
        return "债务融资"
    if re.search(r"全国中小企业股份转让系统正式挂牌的公告$", t):
        return "挂牌进展"
    if re.search(r"续签一致行动人?协议的公告$", t):
        return "一致行动关系"
    if re.search(r"获得非金融企业债务融资工具.{0,12}承销业务资格的公告$", t):
        return "承销资格"
    return next((key for key, p in GROUPS if re.search(p, t)), "") or capital_action(t) or operating(t)


def categories(row, org):
    tags = set(row.get("tags") or [])
    if org["kind"] != "source":
        tags.add(org["kind"])
    if (
        row["kind"] in LEVELS
        or row["kind"] == "风险披露"
        or re.search(
            "司法处置|司法冻结|诉讼|仲裁|破产|重整|重整与清算招募|资产预处置|逾期|担保代偿|应收款清偿|债务豁免",
            row["kind"],
        )
    ):
        tags.add("risk")
    if re.search(
        "并购|重组|重整|股权转让|股权回购|资产出售|资产交易|收购|控制权|经营者集中|资产处置|股权与资产划转",
        row["kind"],
    ):
        tags.add("deal")
    if re.search(
        "IPO|再融资|项目融资|可转债发行|定增|股权融资|境外上市|H股发行|债务融资|可转债进展|资产证券化",
        row["kind"],
    ):
        tags.add("ipo")
    return sorted(tags)
