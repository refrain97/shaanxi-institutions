import unittest
from collections import Counter
from unittest.mock import Mock, patch

from collector import base, build, recovery, runtime
from collector.base import START
from collector.funds import safe_application


class Recovery(unittest.TestCase):
    def test_same_public_url_fallback_strips_status_and_respects_denial(self):
        url = "https://www.shccig.com/index/Lists/index.html?id=14"
        http = Mock()
        http.request.side_effect = base.requests.ConnectionError()
        with (
            patch.object(base.thread, "http", http, create=True),
            patch.object(base.subprocess, "run") as other,
            patch.object(base.time, "sleep"),
        ):
            other.return_value = Mock(returncode=0, stdout=b"public HTML200")
            self.assertEqual(base.grab(url, tries=1), b"public HTML")
            self.assertEqual(other.call_args.args[0][-1], url)
            self.assertNotIn("--insecure", other.call_args.args[0])
            for code in [b"403", b"405", b"429", b"401"]:
                other.reset_mock()
                other.return_value = Mock(returncode=22, stdout=code)
                with self.assertRaisesRegex(ValueError, "限制访问"):
                    recovery.retry(lambda: base.grab(url, tries=1), delay=0)
                self.assertEqual(other.call_count, 1)
            for data in (b"redirect302", b"error500", b"200", b"oversized200"):
                other.return_value = Mock(returncode=0, stdout=data)
                with self.assertRaises(base.requests.ConnectionError):
                    base.grab(url, tries=1, limit=5)

    def test_independent_managers(self):
        seen = Counter()

        def request(m):
            key = m["code"]
            seen[key] += 1
            if key == "ok" or key == "back" and seen[key] > 1:
                return key
            if key == "deny":
                raise ValueError("来源限制访问 HTTP 429")
            raise TimeoutError()

        names = ["ok", "back", "deny", "late"]
        good, failed, tried = recovery.failed_then_retry([{"code": k} for k in names], request, delay=0)
        self.assertEqual(set(good), {"ok", "back"})
        self.assertEqual(set(failed), {"deny", "late"})
        self.assertEqual(tried, {"back", "late"})
        self.assertEqual(dict(seen), dict(ok=1, back=2, deny=1, late=2))
        self.assertEqual(recovery.summary(tried, failed), dict(retried=2, recovered=1))

    def test_circuit_and_no_repeat_if_accepted(self):
        orgs = [{"code": str(i)} for i in range(70)]
        fn = Mock(side_effect=TimeoutError())
        ok, bad, extra = recovery.failed_then_retry(orgs, fn, delay=0)
        self.assertFalse(ok)
        self.assertEqual((len(bad), len(extra), fn.call_count), (70, 12, 24))

    def test_programming_error_escapes(self):
        f = Mock(side_effect=AttributeError("bad interface"))
        with self.assertRaises(AttributeError):
            recovery.retry(f, delay=0)
        self.assertEqual(f.call_count, 1)

    def test_retry_change_stale(self):
        fn = Mock(side_effect=[TimeoutError(), ["x"]])
        record = {}
        self.assertEqual(recovery.retry(fn, record=record, delay=0), ["x"])
        self.assertEqual(record, dict(retried=1, recovered=1))
        with self.assertRaises(ValueError):
            safe_application({"submitted": "2026-02-10", "state": "办理通过"}, {"submitted": "2026-01-30"})

    def test_resume_date_and_history(self):
        with patch.object(base, "previous", return_value={"lastGood": {"a": "2026-02-14"}}):
            with patch.dict("os.environ", ARCHIVE_SCAN="0"):
                self.assertEqual(base.cutoff("a"), "2026-02-07")
                self.assertEqual(base.cutoff("new"), START)
            with patch.dict("os.environ", ARCHIVE_SCAN="1"):
                self.assertEqual(base.cutoff("a"), START)

    def test_last_success_persists_after_failure(self):
        new = lambda d, n: dict(name="来源", time="2026-01-0" + str(d), done=n, total=1)
        reports = [new(1, 1)]
        for day in (2, 3):
            reports = build.source_history([new(day, 0)], reports)
        self.assertEqual(reports[0]["since"], "2026-01-02")
        self.assertEqual(reports[0]["misses"], 2)
        self.assertEqual(reports[0]["lastSuccess"], "2026-01-01")
        reset = build.source_history([new(4, 1)], reports)[0]
        self.assertNotIn("misses", reset)
        self.assertEqual(reset["lastSuccess"], "2026-01-04")

    def test_no_publication_if_archive_goes_missing(self):
        x = {"today": START, "reports": [], "stats": {"total": 42}}
        with patch.object(runtime, "month_rows", return_value=[]):
            with self.assertRaises(ValueError):
                runtime.validate_transition(x, x, {"c1"}, set())
            with self.assertRaises(ValueError):
                runtime.validate_transition(x, x, set(), {"prod"})
            with self.assertRaises(ValueError):
                runtime.validate_transition(x, dict(x, stats={"total": 1}), set(), set())
