"""Bounded retries within one collection. Each source retains its own progress."""

import concurrent.futures
import time

import requests

from .base import CollectionExpired, brief, check, previous, window_open

BUGS = (NameError, ImportError, AttributeError, TypeError, AssertionError, UnboundLocalError)


def retryable(exc):
    # Respect explicit denial, captcha or rate limiting. Resume at the next run.
    return (
        window_open()
        and not isinstance(exc, (CollectionExpired, *BUGS))
        and not any(
            token in str(exc)
            for token in ("403", "429", "401 Client Error", "405 Client Error", "验证码", "限制访问")
        )
    )


def retry(fn, *args, delay=5, record=None, **kwargs):
    """Only repeat one failed read, never repeat mutation of a result set."""
    try:
        return fn(*args, **kwargs)
    except BUGS:
        raise
    except Exception as first:
        if not retryable(first):
            raise
        if record is not None:
            record.update(retried=1, recovered=0)
        time.sleep(delay)
    value = fn(*args, **kwargs)
    if record is not None:
        record["recovered"] = 1
    return value


def priority():
    return {
        code
        for r in previous().get("reports", [])
        if r.get("total") != r.get("done")
        for code in r.get("missing", [])
    }


def summary(before, after):
    """Return only public identifiers; never export raw network exceptions."""
    return dict(retried=len(before), recovered=len(set(before) - set(after)))


def failed_then_retry(active, read, *, size=12, delay=7, probe=False):
    """One second pass for missing manager codes, with a circuit breaker per pass."""
    completed, failed, blocked = {}, {}, set()
    queue = list(active)
    attempted = set()
    tried = set()
    for attempt in range(2):
        if not queue or (attempt and not window_open()):
            break
        if attempt:
            time.sleep(delay)
        streak = 0
        # If neither provincial directory responded, try only two independent
        # manager requests before sending the full queue to this endpoint.
        first = min(2, size) if probe else size
        offline = False
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            for start in (0, *range(first, len(queue), size)):
                if offline or streak >= 10:
                    for m in queue[start:]:
                        failed.setdefault(m["code"], "来源连续异常，留待补查")
                    break
                batch = queue[:first] if not start else queue[start : start + size]
                jobs = {pool.submit(read, m): m["code"] for m in batch}
                if attempt:
                    attempted.update(tried.intersection(jobs.values()))
                tried.update(jobs.values())
                disconnected = 0
                for f in concurrent.futures.as_completed(jobs):
                    k = jobs[f]
                    try:
                        value = f.result()
                    except BUGS:
                        raise
                    except Exception as exc:
                        failed[k] = brief(exc)
                        if isinstance(exc, (requests.ConnectionError, requests.Timeout, TimeoutError)):
                            disconnected += 1
                        if not retryable(exc):
                            blocked.add(k)
                        streak += 1
                    else:
                        completed[k] = value
                        failed.pop(k, None)
                        streak = 0
                offline = probe and start == 0 and disconnected == len(jobs)
                if start == 0 or start // 60 != (start - size) // 60:
                    print(
                        "本轮" if not attempt else "补查", len(completed), "待查", len(failed), flush=True
                    )
        queue = [m for m in active if m["code"] in failed and m["code"] not in blocked]
    check(len(completed) + len(failed) == len(active), "管理人任务计数不一致")
    return completed, failed, attempted
