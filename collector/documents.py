"""Bounded PDF reader. Accept bytes, never fetch links or open embedded files."""

import json
import os
import re
import sys

from . import partners
from .reading import FIN, flat, match, statement_cells


def extract(data, record):
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    sid, code, date, title, url, kind = record
    report = kind in ("定期报告", "业绩公告")
    limit = 48 if report and code.endswith(".HK") else 26 if report else 16
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if pdf.needs_pass or pdf.page_count == 0:
            return {"error": "加密或空白"}
        pages = []
        source_order = []
        for no in range(min(limit, pdf.page_count)):
            page = pdf[no]
            if page.rect.width > 4000 or page.rect.height > 4000:
                break
            text = page.get_text("text", sort=True)[:20000]
            pages.append(text)
            if (kind in ("现金管理", "减持") and no < 10) or (kind in FIN and not code.endswith(".HK")):
                source_order.append(page.get_text("text", sort=False)[:20000])
        anchors = {"私募持股": [], "陕西基金": []}
        for i, txt in enumerate(pages, 1):
            s = flat(txt)
            if re.search(r"私募证券投资基金|证券投资私募基金|私募證券投資基金", s) and not re.search(
                r"公募基金管理|私募基金管理人登记", s
            ):
                anchors["私募持股"].append(i)
            if re.search(
                r"(?:陕西|榆林|西安|咸阳|西咸|秦创原|陕投|陕西省|宝鸡|延安|铜川|杨凌).{0,23}(?:创投|创业投资|股权投资|合伙企业|產業基金|投资基金|创投基金)",
                s,
            ):
                anchors["陕西基金"].append(i)
        result = {"anchors": {k: v for k, v in anchors.items() if v}}
        if partners.wanted(record) and sum(len(flat(p)) for p in pages) >= 100:
            result["service"] = partners.body_roles(title, pages)
        if kind == partners.CODE:
            return result if "service" in result else {"error": "无文本层"}
        if os.environ.get("TABLE_REVIEW") == "1" and kind in FIN:
            # The one-day audit artifact contains numeric rows only, never PDF text.
            result["cells"] = statement_cells(source_order)[:12]
        hit = match(pages, code, title, kind, date, url, source_order=source_order)
        if hit:
            result["reading"] = hit
        else:
            result["error"] = "无文本层" if sum(len(flat(p)) for p in pages) < 100 else "未定位可靠段落"
        return result


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (864 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (23, 25))
    line = sys.stdin.buffer.readline(12000)
    record = json.loads(line)
    data = sys.stdin.buffer.read(48_000_001)
    if len(data) > 48_000_000 or not data.startswith(b"%PDF-"):
        raise ValueError("非公开目录 PDF")
    print(json.dumps(extract(data, record), ensure_ascii=False))
