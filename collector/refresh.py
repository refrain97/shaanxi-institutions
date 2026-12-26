"""One explicit refresh. No daemon, scheduler or local database."""

from concurrent.futures import ThreadPoolExecutor

from . import build, excerpts, funds, listed, regional, verify
from .base import DATA, TODAY, WORK, brief, check, now, previous, read, status, write


def one(module):
    name = module.__name__.split(".")[-1]
    try:
        module.run()
    except (NameError, AttributeError, ImportError):
        # Broken integration must never be reported as one offline public source.
        raise
    except Exception as exc:
        print("本轮保留旧资料", name, brief(exc), flush=True)
        source = {
            "listed": ("上市公司", "https://www.cninfo.com.cn/"),
            "funds": ("私募管理人", "https://gs.amac.org.cn/"),
            "regional": ("区域栏目", "https://sxgz.shaanxi.gov.cn/"),
        }[name]
        write(
            WORK / (name + ".json"),
            dict(
                at=now(),
                reports=[status(*source, 0, 1, "本轮未取得完整结果，沿用前次数据。")],
                orgs={},
                docs=[],
                events=[],
                good={},
            ),
        )


def run():
    check((DATA / "index.json").exists(), "请先载入 gh-pages 分支的公开数据")
    verify.verify()
    last = previous()
    check(last["today"] <= TODAY, "快照日期晚于当前日期")
    WORK.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, [listed, funds, regional]))
    # If both critical public feeds are unavailable, do not advance the site date.
    listed_data = read(WORK / "listed.json")
    fund_data = read(WORK / "funds.json")
    region_data = read(WORK / "regional.json")
    expected = {name for name, _, _ in regional.public_sections()}
    check(
        expected == {r["name"] for r in region_data["reports"]}, "区域来源状态未逐项生成，保留上次发布"
    )
    check(
        len(listed_data.get("good", {})) > 0 or len(fund_data.get("good", {})) > 0,
        "核心来源均不可用，停止发布",
    )
    excerpts.run()
    build.build()
    verify.verify()


if __name__ == "__main__":
    run()
