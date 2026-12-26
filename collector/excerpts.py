"""Extract bounded, contiguous source sentences with a page number.

A missing or uncertain passage always falls back to the filing title.
"""

import io
import json
import re
import subprocess
import sys

from .base import ROOT, TODAY, WORK, grab, month_rows, read, shift, write
from .dividends import dividend_info
from .topics import classify

PATTERNS = {
    "股份回购": "累计回购|首次回购|已回购|回购资金总额|实际回购",
    "增持": "累计增持|计划增持|已增持|本次增持",
    "减持": "累计减持|计划减持|本次减持|拟减持|未减持",
    "限售解禁": "本次.*(?:上市流通|解除限售)",
    "股权激励": "本次.*(?:授予|行权|解除限售|注销)",
    "股权融资": "拟向特定对象|拟发行|本次发行|获.*注册|同意.*注册|本次募集",
    "资产交易": "本次交易|拟出售|拟将|拟转让|完成.*登记|已完成",
    "并购重组": "本次交易|拟通过|拟收购|拟购买|已完成|尚需|已签署",
    "现金管理": "本次赎回|本次使用|同意.*使用|拟使用|现金管理额度|尚未收回本金",
    "金融投资": "本次交易|拟参与|拟以|同意.*开展|拟出资",
    "股份转让": "本次转让|本次股份|拟通过|已完成|签署了",
    "控制权变化": "本次变更|已完成|拟将|实际控制人将",
    "重大合同": "已签署|合同金额|公司中标|签订了|收到.*中标",
}
EXCLUDE = re.compile(
    r"保证|虚假记载|重要声明|提请|投资者|理性投资|备查|详情见|详见|以下简称.*以下简称.*以下简称|根据.*规定.*根据|咨询电话|邮箱|@|联系电话|身份证|银行账[户号]|开户行|联系地址|统一社会信用|\d{11}|https?://|\ufffd|比例按|以.*为基数计算|进展情况如下|具体情况如下|签署页|签章页|证券简称|公告编号|^第.{0,5}页|[二三四五六七八九十一]+、|[（(][一二三四五六七八九十\d]+[）)]|[0-9]、|[\uE000-\uF8FF]|[【】]|各位委员|注[：:]|本报告书|披露义务人|大会审议情况|报告期内|附件|董事会认为|相关法律法规"
)


def text_pick(pages, stock, topic):
    key = PATTERNS.get(topic)
    if (
        not key
        or not pages
        or not re.search(r"证券代码[：:]?" + re.escape(stock) + r"(?!\d)", re.sub(r"\s+", "", pages[0]))
    ):
        return
    for p, text in enumerate(pages, 1):
        text = re.sub(r"\s+", "", text)
        for m in re.finditer(r"(?<=[。！？])([^。！？]{22,144}。)", text):
            sentence = m[1]
            if not re.search(key, sentence) or EXCLUDE.search(sentence):
                continue
            if not re.search("股份|元|本次交易|协议|股权|股东|股本|登记|注册|限售", sentence):
                continue
            if re.search(
                r"^[。)）\d、零页]|^[其若当上述这按仅]|本次.*本次.*本次|上述.*上述|均以.*为准", sentence
            ):
                continue
            if not re.search(
                r"\d|获批|尚需|已完成|已签署|已通过|[千百十]万元|尚未|终止|中止|无须|未获", sentence
            ):
                continue
            if sentence.count("（") != sentence.count("）") or sentence.count("《") != sentence.count(
                "》"
            ):
                continue
            if not re.match(r"[\u4e00-\u9fff]", sentence) or len(re.findall("[一-龥]", sentence)) < 16:
                continue
            return p, sentence


def pdf_pages(payload):
    if not payload.startswith(b"%PDF-"):
        return []
    result = subprocess.run(
        [sys.executable, "-m", "collector.excerpts", "--pages"],
        cwd=ROOT,
        input=payload,
        capture_output=True,
        timeout=15,
        check=True,
    )
    return json.loads(result.stdout)


def probe(sid, org, date, title, url):
    kind = classify(title)
    if (kind not in PATTERNS and kind != "权益分派") or not url.startswith(
        "https://static.cninfo.com.cn/finalpage/"
    ):
        return
    payload = grab(url, limit=6_000_000, timeout=(6, 12), tries=1)
    if kind == "权益分派":
        return dividend_info(pdf_pages(payload), org, date, title, url)
    if not payload.startswith(b"%PDF-"):
        return
    r = subprocess.run(
        [sys.executable, "-m", "collector.excerpts", "--read", org[:6], kind],
        cwd=ROOT,
        input=payload,
        capture_output=True,
        timeout=15,
        check=True,
    )
    hit = json.loads(r.stdout)
    if hit:
        p, sentence = hit
        return dict(title=title, body="“" + sentence + "”", links=[[url, title, "第 " + str(p) + " 页"]])


def run():
    docs = read(WORK / "listed.json")["docs"]
    verified = set(read(ROOT / "collector/reviewed.json"))
    used = {
        link[0].lower() for x in month_rows("events") if x["level"] != "公告标题" for link in x["links"]
    }
    todo = sorted(
        [
            r
            for r in docs
            if r[0] not in verified
            and r[2] >= shift(TODAY, -6)
            and r[4].lower() not in used
            and r[0].startswith("c")
            and (classify(r[3]) in PATTERNS or classify(r[3]) == "权益分派")
        ],
        key=lambda r: r[2],
        reverse=True,
    )
    excerpts = {}
    for row in todo[:35]:
        try:
            data = probe(*row)
            if data:
                excerpts[row[0]] = data
        except Exception as err:
            print(row[0], "本次仅留标题", type(err).__name__)
    write(WORK / "excerpts.json", excerpts)
    print("本轮新增页码摘录", len(excerpts), "候选数量", len(todo))


if __name__ == "__main__" and ("--read" in sys.argv or "--pages" in sys.argv):
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (480 * 1024 * 1024,) * 2)
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(sys.stdin.buffer.read()), strict=False)
    pages = [reader.pages[i].extract_text()[:18000] for i in range(min(len(reader.pages), 4))]
    print(
        json.dumps(
            pages if "--pages" in sys.argv else text_pick(pages, sys.argv[-2], sys.argv[-1]),
            ensure_ascii=False,
        )
    )
elif __name__ == "__main__":
    run()
