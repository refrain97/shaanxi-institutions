import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from collector import base, build, listed, recovery, runtime
from collector.base import START
from collector.funds import safe_application


class Recovery(unittest.TestCase):
    def test_slow_source_yields_to_pdf_queue_in_all_workers(self):
        hosts = ["https://one.example.org/", "https://two.example.org/"]
        with (
            patch.object(base, "pace", {}),
            patch.object(base.requests.Session, "request") as network,
            patch.object(base.time, "sleep") as pause,
            base.collection_window(0),
            ThreadPoolExecutor(2) as pool,
        ):
            for result in [pool.submit(recovery.retry, base.grab, url) for url in hosts]:
                with self.assertRaises(base.CollectionExpired):
                    result.result()
            self.assertFalse(base.pace)
            network.assert_not_called()
            pause.assert_not_called()
        base.check_window()
        with base.collection_window(None):
            base.check_window(float("inf"))

    def test_timeout_keeps_successes_and_marks_incomplete_manager(self):
        def lookup(row):
            if row["code"] == "ok":
                return ["已核对"]
            base.check_window()

        with base.collection_window(0):
            done, failed, retried = recovery.failed_then_retry(
                [{"code": "ok"}, {"code": "later"}], lookup, delay=0
            )
        self.assertEqual(done, {"ok": ["已核对"]})
        self.assertIn("保留旧记录", failed["later"])
        self.assertEqual(retried, set())

    def test_missing_issuers_stay_on_the_next_run_without_resplitting_expired_queries(self):
        batch = [{"code": "123.SH"}, {"code": "456.SH"}]
        with (
            base.collection_window(0),
            patch.object(listed, "cn_rows", side_effect=base.CollectionExpired("时间已到")) as request,
        ):
            records, failures = listed.batch_task((batch, START, START))
        self.assertEqual(records, [])
        self.assertEqual(set(failures), {"123.SH", "456.SH"})
        self.assertEqual(request.call_count, 1)
        prior = {"reports": [{"done": 0, "total": 2, "missing": sorted(failures)}]}
        with patch.object(recovery, "previous", return_value=prior):
            self.assertEqual(recovery.priority(), set(failures))

    def test_throttled_request_never_starts_after_deadline(self):
        with (
            patch.object(base, "pace", {"one.example.org": 160}),
            patch.object(base.time, "monotonic", return_value=100),
            patch.object(base.time, "sleep") as pause,
            patch.object(base.requests.Session, "request") as request,
            base.collection_window(60),
        ):
            with self.assertRaises(base.CollectionExpired):
                base.grab("https://one.example.org/")
            pause.assert_not_called()
            request.assert_not_called()
        base.check_window()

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

    def test_disconnected_directory_limits_requests_and_marks_the_rest(self):
        orgs = [{"code": str(i)} for i in range(274)]
        fn = Mock(side_effect=base.requests.ConnectionError())
        good, bad, retried = recovery.failed_then_retry(orgs, fn, delay=0, probe=True)
        self.assertEqual((len(good), len(bad), fn.call_count), (0, 274, 4))
        self.assertEqual(retried, {"0", "1"})

    def test_after_service_recovers_read_every_manager_count_only_actual_retries(self):
        seen = Counter()

        def lookup(m):
            code = m["code"]
            seen[code] += 1
            if code in ("0", "1") and seen[code] == 1:
                raise base.requests.ConnectTimeout()
            return [code]

        orgs = [{"code": str(i)} for i in range(32)]
        good, bad, retried = recovery.failed_then_retry(orgs, lookup, delay=0, probe=True)
        self.assertEqual((len(good), len(bad), sum(seen.values())), (32, 0, 34))
        self.assertEqual(retried, {"0", "1"})
        self.assertEqual(good["31"], ["31"])

    def test_probe_does_not_treat_a_changed_field_as_a_network_outage(self):
        orgs = [{"code": str(i)} for i in range(5)]
        fn = Mock(side_effect=[ValueError("字段待核"), ValueError("分页变化"), [], [], [], [], []])
        good, bad, retried = recovery.failed_then_retry(orgs, fn, delay=0, probe=True)
        self.assertEqual((len(good), len(bad), len(retried)), (5, 0, 2))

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

    def test_morning_refresh_requires_a_fresh_beijing_snapshot(self):
        start = "2027-01-01T06:00:00+08:00"
        end = "2027-01-01T06:10:00+08:00"
        previous = {"at": "2026-12-31T06:12:00+08:00"}
        fresh = {"at": "2027-01-01T06:09:43+08:00", "today": "2027-01-01"}
        runtime.validate_refresh(previous, fresh, start, end)
        runtime.validate_refresh({"at": "2027-01-01T05:59:50+08:00"}, fresh, start, end)
        for wrong in (
            dict(fresh, today="2026-12-31"),
            dict(fresh, at="2027-01-01T05:59:59+08:00"),
            dict(fresh, at="2027-01-01T06:10:01+08:00"),
            dict(fresh, at="2027-01-01T06:02:00+09:00"),
            dict(previous, today="2026-12-31"),
        ):
            with self.subTest(snapshot=wrong), self.assertRaises(ValueError):
                runtime.validate_refresh(previous, wrong, start, end)
        with self.assertRaises(ValueError):
            runtime.validate_refresh(fresh, fresh, start, end)

    def test_no_publication_if_archive_goes_missing(self):
        x = {"today": START, "reports": [], "stats": {"total": 42}}
        with patch.object(runtime, "month_rows", return_value=[]):
            with self.assertRaises(ValueError):
                runtime.validate_transition(x, x, {"c1"}, set())
            with self.assertRaises(ValueError):
                runtime.validate_transition(x, x, set(), {"prod"})
            with self.assertRaises(ValueError):
                runtime.validate_transition(x, dict(x, stats={"total": 1}), set(), set())
