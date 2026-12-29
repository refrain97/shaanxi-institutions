"""One explicit refresh. No daemon, scheduler or local database."""

import os
import time
from concurrent.futures import ThreadPoolExecutor

from . import build, funds, listed, regional, scan, verify
from .base import DATA, TODAY, WORK, brief, check, collection_window, now, previous, read, status, write


def one(module):
    name = module.__name__.split(".")[-1]
    started = time.monotonic()
    try:
        module.run()
    except (NameError, AttributeError, ImportError, TypeError, AssertionError):
        # Broken integration must never be reported as one offline public source.
        raise
    except Exception as exc:
        print("本轮保留旧资料", name, brief(exc), flush=True)
        source = {
            "listed": ("上市公司", "https://www.cninfo.com.cn/"),
            "funds": ("私募管理人", "https://gs.amac.org.cn/"),
            "regional": ("区域栏目", "https://sxgz.shaanxi.gov.cn/"),
        }[name]
        labels = {
            "listed": ("陕西证监局 · 上市名录", "巨潮资讯 · A 股", "披露易 · 港股"),
            "funds": (
                "中基协 · 管理人名录",
                "证券私募 · 产品备案",
                "股权创投 · 产品备案",
                "证券私募 · 管理人详情",
                "股权创投 · 管理人详情",
            ),
        }
        reports = [
            status(r["name"], r["url"], 0, r["total"], "本轮未取得完整结果，沿用前次数据。")
            for r in previous()["reports"]
            if r["name"] in labels.get(name, ())
        ]
        write(
            WORK / (name + ".json"),
            dict(
                at=now(),
                reports=reports or [status(*source, 0, 1, "本轮未取得完整结果，沿用前次数据。")],
                orgs={},
                docs=[],
                events=[],
                good={},
            ),
        )
    finally:
        print("目录采集用时", name, round(time.monotonic() - started, 1), "秒", flush=True)


def run():
    check((DATA / "index.json").exists(), "请先载入 gh-pages 分支的公开数据")
    verify.verify()
    last = previous()
    check(last["today"] <= TODAY, "快照日期晚于当前日期")
    WORK.mkdir(exist_ok=True)
    # Reserve time for the two PDF queues, completeness checks and publishing.
    budget = None if os.environ.get("ARCHIVE_SCAN") == "1" else 40 * 60
    with collection_window(budget), ThreadPoolExecutor(3) as pool:
        list(pool.map(one, [listed, funds, regional]))
    # If both critical public feeds are unavailable, do not advance the site date.
    listed_data = read(WORK / "listed.json")
    fund_data = read(WORK / "funds.json")
    region_data = read(WORK / "regional.json")
    expected = {name for name, _, _ in regional.public_sections()}
    check(expected == {r["name"] for r in region_data["reports"]}, "区域来源状态未逐项生成，保留上次发布")
    check(
        len(listed_data.get("good", {})) > 0 or len(fund_data.get("good", {})) > 0,
        "核心来源均不可用，停止发布",
    )
    scan.run()
    build.build()
    verify.verify()


if __name__ == "__main__":
    run()
