"""Measure one existing Actions run and keep only small, public audit fields."""

import os
import resource
import sys
import threading
import time
from pathlib import Path

from . import refresh, verify
from .base import DATA, WORK, check, month_rows, now, previous, read, write


def resident_tree(pid, seen=None):
    """Sum resident memory of this command and PDF readers only, in KiB on Linux."""
    seen = set() if seen is None else seen
    if pid in seen:
        return 0
    seen.add(pid)
    root = Path("/proc") / str(pid)
    try:
        val = next(
            (
                int(s.split()[1])
                for s in (root / "status").read_text().splitlines()
                if s.startswith("VmRSS:")
            ),
            0,
        )
    except (OSError, StopIteration):
        return 0
    for child_file in (root / "task").glob("*/children"):
        try:
            children = child_file.read_text().split()
        except OSError:
            continue
        for child in children:
            val += resident_tree(int(child), seen)
    return val


def validate_refresh(before, after, started, finished):
    """All four timestamps use base.now() in Beijing time, with second precision."""
    stamp = after["at"]
    check(
        stamp.endswith("+08:00") and after["today"] == stamp[:10] == finished[:10],
        "刷新日期与北京时间不符，保留上版",
    )
    check(
        before["at"] < stamp and started <= stamp <= finished,
        "未生成本轮新快照，保留上版",
    )


def validate_transition(before, after, documents, filings):
    check(before["today"] <= after["today"], "发布回退")
    check(documents <= {d[0] for d in month_rows("docs")}, "历史公告目录丢失")
    check(
        filings <= {e["number"] for e in month_rows("events") if e["kind"] in ("产品备案", "陕西关联备案")},
        "历史备案丢失",
    )
    check(after["stats"]["total"] >= before["stats"]["total"] * 0.97, "历史动态异常缩减")
    check(len({r["name"] for r in after["reports"]}) == len(after["reports"]), "来源状态重复")


def monthly_bytes(data):
    """Compare the monthly files only. The 7-day view and ancillary registers repeat some rows."""
    return sum(
        file.stat().st_size for prefix in ("events-", "docs-") for file in data.glob(prefix + "*.json")
    )


def record_sizes(data, after, metrics, old_monthly):
    """Measure the validated Pages files, including the bytes of the size fields in index.json."""
    index = data / "index.json"
    other = sum(p.stat().st_size for p in data.glob("*.json") if p != index)
    static = sum(
        p.stat().st_size for p in data.parent.iterdir() if p.is_file() and not p.name.startswith(".")
    )
    metrics.update(monthlyDelta=monthly_bytes(data) - old_monthly, siteBytes=0, dataBytes=0)
    # Only the decimal length of the two positive counters can change this size.
    for _ in range(5):
        write(index, after)
        size = other + index.stat().st_size
        if size == metrics["dataBytes"] and size + static == metrics["siteBytes"]:
            return
        metrics.update(dataBytes=size, siteBytes=size + static)
    raise ValueError("发布包大小未能核实")


def measure(run, mode="refresh"):
    started = now()
    before = previous()
    old_monthly = monthly_bytes(DATA)
    documents = {d[0] for d in month_rows("docs")}
    filings = {e["number"] for e in month_rows("events") if e["kind"] in ("产品备案", "陕西关联备案")}
    t = time.monotonic()
    mem = [0]
    stop = threading.Event()

    def sample():
        while not stop.wait(0.24):
            mem[0] = max(mem[0], resident_tree(os.getpid()))

    sampler = threading.Thread(target=sample, daemon=True)
    sampler.start()
    try:
        run()
        verify.verify()
        after = previous()
        if mode in ("refresh", "history"):
            validate_refresh(before, after, started, now())
        validate_transition(before, after, documents, filings)
    finally:
        stop.set()
        sampler.join()
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        peak /= 1024
    metrics = dict(
        mode=mode,
        seconds=round(time.monotonic() - t, 1),
        rssMiB=round(max(peak, mem[0]) / 1024, 1),
        newDocs=after["stats"]["docs"] - before["stats"]["docs"],
        netEvents=after["stats"]["total"] - before["stats"]["total"],
        retried=sum(r.get("retried", 0) for r in after["reports"]),
        recovered=sum(r.get("recovered", 0) for r in after["reports"]),
        at=after["at"],
    )
    if mode in ("refresh", "history"):
        report = read(WORK / "reading-log.json", {})
        metrics.update(
            scanned=report.get("scanned", 0),
            extracted=report.get("found", 0),
            pending=len(after.get("reading", {}).get("queue", {})),
        )
        for key in ("retried", "recovered"):
            metrics[key] += report.get(key, 0) + report.get("second", {}).get(key, 0)
    rid = os.environ.get("GITHUB_RUN_ID", "")
    if rid.isdigit():
        metrics["run"] = rid
    if mode == "refresh" or mode == "history":
        after["runs"] = ([metrics] + before.get("runs", []))[:14]
    else:
        after["maintenance"] = metrics
        if before.get("runs"):
            after["runs"] = before["runs"]
    for k in ("maintenance",):
        if k in before and k not in after:
            after[k] = before[k]
    record_sizes(DATA, after, metrics, old_monthly)
    print("云端用量", metrics, flush=True)
    missed = [x for x in after["reports"] if x["done"] != x["total"]]
    for x in missed:
        print(f"::warning::{x['name']} 尚未读全，已保留上次结果")
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf8") as out:
            print("### 资料核对", file=out)
            print(
                f"本次运行 {metrics['seconds']} 秒，采集进程峰值 RSS 约 {metrics['rssMiB']} MiB。", file=out
            )
            print(f"公告新增 {metrics['newDocs']}，动态净变动 {metrics['netEvents']:+d}。", file=out)
            print(
                f"网站 {metrics['siteBytes']:,} 字节，含数据 {metrics['dataBytes']:,} 字节。动态和公告月文件净变动 {metrics['monthlyDelta']:+,} 字节。",
                file=out,
            )
            print(f"执行补查 {metrics['retried']} 项，补回 {metrics['recovered']} 项。", file=out)
            if "scanned" in metrics:
                print(
                    f"核查公告 {metrics['scanned']} 份，提取 {metrics['extracted']} 份，待核正文 {metrics['pending']} 份。",
                    file=out,
                )
            print(f"未读全的来源 {len(missed)} 项。", file=out)
            for x in missed:
                print(
                    "-",
                    x["name"],
                    x["done"],
                    "/",
                    x["total"],
                    "最近完整读取",
                    x.get("lastSuccess", "暂无"),
                    file=out,
                )
    verify.verify()
    return metrics


if __name__ == "__main__":
    measure(refresh.run, "history" if os.getenv("ARCHIVE_SCAN") == "1" else "refresh")
