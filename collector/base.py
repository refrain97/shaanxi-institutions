"""Small, bounded public-source client. No document cache or local service."""

import datetime as dt
import hashlib
import html
import json
import os
import re
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".work"
DATA = ROOT / "site/data"
CN = dt.timezone(dt.timedelta(hours=8))
TODAY = dt.datetime.now(CN).date().isoformat()
START = "2026-01-01"
AMAC = "https://gs.amac.org.cn/amac-infodisc/"
CNINFO = "https://www.cninfo.com.cn/"
HKEX = "https://www1.hkexnews.hk/"
CSRC = "https://www.csrc.gov.cn/"
thread = threading.local()
lock = threading.Lock()
pace = {}
_collection_end = None


class CollectionExpired(ValueError):
    """Leave incomplete source records pending when the discovery window closes."""


@contextmanager
def collection_window(seconds):
    """One process-wide boundary for all public directory workers in this single run."""
    global _collection_end
    previous_end = _collection_end
    _collection_end = time.monotonic() + seconds if seconds is not None else None
    try:
        yield
    finally:
        _collection_end = previous_end


def window_open(when=None):
    return _collection_end is None or (when if when is not None else time.monotonic()) < _collection_end


def check_window(when=None):
    if not window_open(when):
        raise CollectionExpired("本轮目录采集时间已到，保留旧记录待补查")


def check(cond, message):
    if not cond:
        raise ValueError(message)


def read(path, fallback=None):
    p = Path(path)
    if not p.exists() and fallback is not None:
        return fallback
    return json.loads(p.read_text("utf-8"))


def write(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    temp = p.with_name("." + p.name + ".tmp")
    temp.write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", "utf-8"
    )
    temp.replace(p)


def digest(*parts):
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def data_revisions(folder):
    """Change the public URL only for data files whose contents changed."""
    return {
        p.stem: hashlib.sha256(p.read_bytes()).hexdigest()[:16]
        for p in sorted(folder.glob("*.json"))
        if p.name != "index.json"
    }


def day(ms):
    return dt.datetime.fromtimestamp(ms / 1000, CN).date().isoformat()


def shift(date, n):
    return (dt.date.fromisoformat(date) + dt.timedelta(days=n)).isoformat()


def now():
    return dt.datetime.now(CN).isoformat(timespec="seconds")


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " ", str(s or "")))).strip()


def brief(e):
    return str(e)[:90] if isinstance(e, ValueError) else type(e).__name__


def grab(url, *, limit=4000000, tries=2, timeout=(7, 18), **kw):
    """Throttle per origin, limit transferred bytes and close on malformed content."""
    u = urlsplit(url)
    check(u.scheme == "https" and u.hostname and not u.username, "需要 HTTPS 公开来源")
    if not hasattr(thread, "http"):
        thread.http = requests.Session()
        thread.http.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36"
            }
        )
    headers = kw.pop("headers", {})
    headers.setdefault("Referer", u.scheme + "://" + u.netloc + "/")
    for attempt in range(tries):
        with lock:
            p = max(pace.get(u.hostname, 0), time.monotonic())
            check_window(p)
            # The investment firm's public robots.txt asks for a 10-second interval.
            pace[u.hostname] = p + {"gs.amac.org.cn": 0.48, "www.casstar.com.cn": 10.0}.get(
                u.hostname, 0.32
            )
        time.sleep(max(p - time.monotonic(), 0))
        check_window()
        try:
            method = "POST" if ("json" in kw or "data" in kw) else "GET"
            deadline = time.monotonic() + 40
            with thread.http.request(
                method, url, headers=headers, timeout=timeout, stream=True, **kw
            ) as res:
                if res.status_code in (401, 403, 405, 429):
                    raise ValueError("来源限制访问 HTTP " + str(res.status_code))
                res.raise_for_status()
                check(res.url.startswith("https://"), "拒绝降级连接")
                body = bytearray()
                for chunk in res.iter_content(32768):
                    check(time.monotonic() < deadline, "单次下载超时")
                    check(len(body) + len(chunk) <= limit, "超出单次响应上限")
                    body.extend(chunk)
                return bytes(body)
        except requests.RequestException as e:
            # Same public URL and TLS validation, but with the OS certificate chain.
            if (
                isinstance(e, (requests.ConnectionError, requests.Timeout))
                and method == "GET"
                and not kw
                and attempt + 1 == tries
                and u.hostname
                in {
                    "www.casstar.com.cn",
                    "www.shccig.com",
                    "www.csrc.gov.cn",
                    "sxgz.shaanxi.gov.cn",
                    "gzw.xa.gov.cn",
                    "www.sxggzyjy.cn",
                }
            ):
                check_window()
                out = subprocess.run(
                    [
                        "curl",
                        "--fail",
                        "--silent",
                        "--show-error",
                        "--proto",
                        "=https",
                        "--max-filesize",
                        str(limit),
                        "--connect-timeout",
                        "6",
                        "--max-time",
                        "17",
                        "--header",
                        "Accept-Encoding: identity",
                        "--write-out",
                        "%{http_code}",
                        "--",
                        url,
                    ],
                    timeout=20,
                    capture_output=True,
                )
                code = out.stdout[-3:]
                if code in (b"401", b"403", b"405", b"429"):
                    raise ValueError("来源限制访问 HTTP " + code.decode("ascii")) from e
                if out.returncode == 0 and code == b"200" and 0 < len(out.stdout) - 3 <= limit:
                    return out.stdout[:-3]
            if attempt + 1 == tries or (e.response is not None and e.response.status_code < 500):
                raise
            time.sleep(1.5 * (attempt + 1))


def soup(raw):
    return BeautifulSoup(raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw, "html.parser")


def get_json(url, **args):
    data = grab(url, **args)
    try:
        return json.loads(data)
    except ValueError:
        raise ValueError("来源未返回可解析数据，未计作空结果")


def status(name, url, n, total, note, **more):
    return dict(name=name, url=url, done=n, total=total, note=note, time=now(), **more)


def previous():
    """During a release, the base is the last published snapshot, never raw inputs."""
    return read(DATA / "index.json", {})


def month_rows(prefix):
    for f in sorted(DATA.glob(prefix + "-????-??.json")):
        yield from read(f)


def cutoff(key, gap=7):
    if os.getenv("ARCHIVE_SCAN") == "1":
        return START
    good = previous().get("lastGood", {}).get(key)
    return max(START, shift(good, -gap)) if good and START <= good <= TODAY else START
