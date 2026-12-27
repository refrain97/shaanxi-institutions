"""Optional, non-publishing review of oversized or scanned public filings.

Only exact-name page numbers, a count of OCR attempts and unreadable page
numbers leave the runner. OCR is a review aid, never evidence of an investment.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

import requests

from .base import ROOT, WORK, check, digest, month_rows, now, read, write
from .board import text_layers
from .references import LIMIT, catalog, key, locate
from .scan import trusted

MANIFEST = ROOT / "collector/supplemental_register.json"
MAX_BYTES = 135_000_000


def register(docs, manifest):
    check(0 < len(manifest) <= 120, "需分批复核")
    selected = []
    for ident, reference in manifest.items():
        row = docs[ident]
        check(
            ident == row[0]
            and ident.startswith("c")
            and digest(*row) == reference
            and trusted(row + ["股权融资"])
            and urlparse(row[4]).hostname == "static.cninfo.com.cn",
            "原件目录有变化",
        )
        selected.append(row)
    return selected


def extract_image(page):
    import pymupdf

    edge = max(page.rect.width, page.rect.height)
    scale = min(2.3, 1880 / edge)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY, alpha=False)
    out = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "chi_sim+eng", "--psm", "6"],
        input=pix.tobytes("pnm"),
        timeout=28,
        env={"OMP_THREAD_LIMIT": "1", "PATH": os.environ["PATH"], "LANG": "C.UTF-8"},
        check=True,
        capture_output=True,
    )
    return out.stdout.decode("utf-8")[:24000]


def examine(path, names):
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    with pymupdf.open(path) as document:
        check(document.is_pdf and not document.needs_pass and 0 < len(document) <= LIMIT, "文档类型异常")
        scanned, unclear = [], []

        def pages():
            for n, page in enumerate(document, 1):
                size = max(page.rect.width, page.rect.height)
                if page.rect.is_empty or not 0 < size <= 4000:
                    unclear.append(n)
                    yield ""
                    continue
                raw, _ = text_layers(page)
                if len(key(raw)) < 96:
                    scanned.append(n)
                    try:
                        raw += "\n|\n" + extract_image(page)
                    except (subprocess.SubprocessError, ValueError, RuntimeError):
                        unclear.append(n)
                    if len(key(raw)) < 32 and n not in unclear:
                        unclear.append(n)
                yield raw

        try:
            out = locate(pages(), names)
        except ValueError as exc:
            if str(exc) != "无文本层":
                raise
            out = dict(pages=len(document), funds={}, short=True)
        return dict(**out, ocr=len(scanned), unclear=unclear)


def download(url, path):
    # Only accept a manifest-checked static document. No redirects, no local cache.
    with requests.get(url, stream=True, timeout=(10, 35), allow_redirects=False) as response:
        check(response.status_code == 200, "文件暂不可取")
        check(int(response.headers.get("Content-Length", 0)) <= MAX_BYTES, "原件过大")
        started = time.monotonic()
        with path.open("wb") as fp:
            for part in response.iter_content(65536):
                check(time.monotonic() - started < 180 and fp.tell() + len(part) <= MAX_BYTES, "下载超限")
                if not fp.tell():
                    check(part.startswith(b"%PDF-"), "原件格式异常")
                fp.write(part)


def process(row, started):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "evidence.pdf"
        for attempt in range(2):
            if time.monotonic() - started > 3120:
                return dict(error="待下批")
            try:
                download(row[4], path)
                break
            except (requests.RequestException, OSError, ValueError):
                if attempt:
                    return dict(error="文件重查失败")
                time.sleep(6)
        try:
            output = subprocess.run(
                [sys.executable, "-m", "collector.supplemental", "--doc", str(path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=max(1, min(1080, 3400 - (time.monotonic() - started))),
                check=True,
            )
            return json.loads(output.stdout)
        except (subprocess.SubprocessError, OSError, ValueError):
            return dict(error="需核原件")


def run():
    check(os.environ.get("GITHUB_ACTIONS") == "true", "在临时执行机上复核")
    started = time.monotonic()
    docs = register({row[0]: row for row in month_rows("docs")}, read(MANIFEST))
    names, proofs, status = catalog()
    check(len(names) > 0, "缺少公开产品")
    write(WORK / "names.json", names)
    results = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {pool.submit(process, row, started): row[0] for row in docs}
        for f in as_completed(jobs):
            record = results[jobs[f]] = f.result()
            print(
                len(results),
                jobs[f],
                record.get("pages"),
                record.get("ocr"),
                record.get("error", ""),
                flush=True,
            )
    matches = {k: r["funds"] for k, r in results.items() if r.get("funds")}
    meta = {k: {a: v for a, v in r.items() if a != "funds"} for k, r in results.items()}
    summary = dict(
        total=len(docs),
        processed=sum("pages" in r for r in results.values()),
        matched=len(matches),
        pages=sum(r.get("pages", 0) for r in results.values()),
        ocr=sum(r.get("ocr", 0) for r in results.values()),
        unclear=sum(len(r.get("unclear", [])) for r in results.values()),
    )
    print("大文件与扫描件", summary, flush=True)
    check(summary["pages"], "复核结果为空")
    write(
        WORK / "review/public-readings.json",
        dict(
            at=now(),
            catalog=status,
            summary=summary,
            status=meta,
            matches=matches,
            products={no: proofs[no] for group in matches.values() for no in group},
        ),
    )


if __name__ == "__main__":
    if sys.argv[1:2] == ["--doc"]:
        if sys.platform.startswith("linux"):
            import resource

            resource.setrlimit(resource.RLIMIT_AS, (960 * 1024 * 1024,) * 2)
        print(json.dumps(examine(sys.argv[2], read(WORK / "names.json"))))
    else:
        run()
