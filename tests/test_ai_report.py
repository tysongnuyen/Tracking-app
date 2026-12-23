"""Kiểm tra báo cáo TypeSafe bằng dữ liệu mẫu và phản hồi giả lập, không gửi API."""
import json
import multiprocessing
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from backend.ai_report import CATEGORIES, classification_targets, summarize
from backend.tracking_core import Store
from backend.typesafe_client import MODEL, TypeSafeClassifier, make_request, validate_answer


def answer(choice="work_study", confidence=0.8):
    return dict(type="choice", choice=choice, confidence=confidence,
                probabilities={key: 1.0 if key == choice else 0.0 for key in CATEGORIES})


def response(body):
    return dict(model=MODEL, answers={key: answer() for key in body["questions"]},
                usage=dict(input_tokens=100, output_tokens=20))


class ReportDataTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="tracking-ai-test-")
        self.store = Store(Path(self.directory.name) / "test.sqlite3")
        self.day = "2026-12-09"

    def tearDown(self):
        self.store.close()
        self.directory.cleanup()

    def app(self, name, seconds, day=None, kind="app", background=0):
        self.store.db.execute("INSERT INTO daily(day,kind,name,screen,background) VALUES(?,?,?,?,?)",
                              (day or self.day, kind, name, seconds, background))
        self.store.db.commit()

    def web(self, browser, name, seconds, day=None):
        self.store.db.execute("INSERT INTO browser_daily(day,browser,name,screen) VALUES(?,?,?,?)",
                              (day or self.day, browser, name, seconds))
        self.store.db.commit()

    def test_websites_replace_browser_time_and_background_is_excluded(self):
        self.app("code.exe", 100)
        self.app("chrome.exe", 200)
        self.app("youtube.com", 150, kind="web")
        self.app("game.exe", 0, background=300)
        self.web("chrome.exe", "youtube.com", 150)
        snapshot = self.store.activity_report(self.day, self.day)
        self.assertEqual(snapshot["total_seconds"], 300)
        self.assertEqual(sum(item["seconds"] for item in snapshot["items"]), 250)
        self.assertEqual(snapshot["missing_seconds"], 50)
        self.assertEqual({item["name"] for item in snapshot["items"]}, {"code.exe", "youtube.com"})

    def test_web_overcount_is_clamped_per_browser_per_day(self):
        self.app("chrome.exe", 100)
        self.web("chrome.exe", "a.example", 80)
        self.web("chrome.exe", "b.example", 80)
        snapshot = self.store.activity_report(self.day, self.day)
        self.assertEqual([item["seconds"] for item in snapshot["items"]], [50, 50])
        self.assertEqual(snapshot["missing_seconds"], 0)

    def test_two_browsers_one_domain_need_one_classification(self):
        self.app("chrome.exe", 100)
        self.app("msedge.exe", 40)
        self.web("chrome.exe", "facebook.com", 100)
        self.web("msedge.exe", "facebook.com", 40)
        snapshot = self.store.activity_report(self.day, self.day)
        targets = classification_targets(snapshot["items"])
        self.assertEqual(len(targets), 1)
        groups = summarize(snapshot, {("web", "facebook.com"): answer("social_media")})
        self.assertEqual(groups["social_media"]["seconds"], 140)
        self.assertEqual(groups["social_media"]["percent"], 100)
        self.assertEqual(len(groups["social_media"]["items"]), 2)

    def test_range_includes_both_ends_and_excludes_outside_dates(self):
        self.app("code.exe", 10, day="2026-12-08")
        self.app("code.exe", 20)
        self.app("code.exe", 30, day="2026-12-10")
        snapshot = self.store.activity_report("2026-12-08", "2026-12-09")
        self.assertEqual(snapshot["total_seconds"], 30)
        self.assertEqual(len(snapshot["items"]), 1)

    def test_pending_unflushed_time_is_included(self):
        self.store.pending[(self.day, "app", "code.exe")] = [12.5, 0, 0, 0, 0, 0, 0]
        snapshot = self.store.activity_report(self.day, self.day)
        self.assertEqual(snapshot["items"][0]["seconds"], 12.5)

    def test_invalid_range_is_rejected(self):
        for start, end in (("2026-12-10", self.day), ("2026-10-01", self.day)):
            with self.assertRaises(ValueError):
                self.store.activity_report(start, end)

    def test_gui_report_snapshot_is_served_over_the_real_pipe(self):
        from runtime.ui_host import DashboardHost
        self.app("code.exe", 90)
        collector = SimpleNamespace(sampler=SimpleNamespace(excluded_pids={12345}))
        host = DashboardHost(self.store, collector, SimpleNamespace())
        parent, child = multiprocessing.Pipe()
        server = threading.Thread(target=host._serve, args=(child, 12345), daemon=True)
        server.start()
        try:
            parent.send(("activity_report", (self.day, self.day)))
            self.assertTrue(parent.poll(2))
            ok, payload = parent.recv()
            self.assertTrue(ok)
            self.assertEqual(payload["total_seconds"], 90)
            self.assertEqual(payload["items"][0]["name"], "code.exe")
        finally:
            parent.close()
            server.join(2)
        self.assertFalse(server.is_alive())


class TypeSafeClientTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="typesafe-cache-test-")
        self.path = Path(self.directory.name) / "cache.json"
        self.client = TypeSafeClassifier(self.path)
        self.targets = [dict(kind="app", name="code.exe", display_name="Visual Studio Code")]

    def tearDown(self):
        self.directory.cleanup()

    def test_request_uses_three_exact_categories_and_id_per_target(self):
        targets = self.targets + [dict(kind="web", name="youtube.com", display_name="youtube.com")]
        body = make_request(targets)
        self.assertEqual(set(body), {"model", "state", "questions"})
        self.assertEqual(set(body["questions"]), {"item_0", "item_1"})
        for question in body["questions"].values():
            self.assertEqual(question["type"], "choice")
            self.assertEqual(set(question["criteria"]), set(CATEGORIES))
        self.assertNotIn("seconds", json.dumps(body))

    def test_success_persists_cache_and_next_run_uses_zero_requests_without_key(self):
        self.client._post = Mock(side_effect=lambda body, key: response(body))
        answers, stats = self.client.classify(self.targets, "test-key")
        self.assertEqual(answers[("app", "code.exe")]["choice"], "work_study")
        self.assertEqual(stats["calls"], 1)
        self.assertEqual(stats["input_tokens"], 100)
        self.assertNotIn("test-key", self.path.read_text(encoding="utf-8"))
        reloaded = TypeSafeClassifier(self.path)
        reloaded._post = Mock(side_effect=AssertionError("Unexpected network request"))
        _, cached_stats = reloaded.classify(self.targets, "")
        self.assertEqual(cached_stats["calls"], 0)
        self.assertEqual(cached_stats["cached"], 1)

    def test_batch_twenty_targets_per_request(self):
        targets = [dict(kind="web", name=f"site-{i}.example", display_name=f"site-{i}.example") for i in range(21)]
        self.client._post = Mock(side_effect=lambda body, key: response(body))
        _, stats = self.client.classify(targets, "test-key")
        self.assertEqual(self.client.planned_calls(targets), 0)
        self.assertEqual([len(call.args[0]["questions"]) for call in self.client._post.call_args_list], [20, 1])
        self.assertEqual(stats["calls"], 2)

    def test_max_probability_wins_even_with_a_tiny_lead(self):
        for high, low in ((0.4500001, 0.4499999), (0.8, 0.1)):
            with self.subTest(high=high):
                result = response(make_request(self.targets))
                result["answers"]["item_0"]["probabilities"] = {
                    "work_study": low, "entertainment": high, "social_media": 0.1}
                self.client.cache.clear()
                self.client._post = Mock(return_value=result)
                answers, _ = self.client.classify(self.targets, "test-key")
                self.assertEqual(answers[("app", "code.exe")]["choice"], "entertainment")

    def test_exact_tie_uses_first_maximum(self):
        item = answer()
        item["probabilities"] = {"social_media": 0.45, "work_study": 0.45, "entertainment": 0.1}
        self.assertEqual(validate_answer(item)["choice"], "social_media")

    def test_old_cache_uses_max_without_calling_api(self):
        from backend.typesafe_client import _cache_key
        item = answer()
        item["probabilities"] = {"work_study": 0.4499999, "entertainment": 0.1, "social_media": 0.4500001}
        self.path.write_text(json.dumps({_cache_key(self.targets[0]): item}), encoding="utf-8")
        client = TypeSafeClassifier(self.path)
        answers, stats = client.classify(self.targets, "")
        self.assertEqual(answers[("app", "code.exe")]["choice"], "social_media")
        self.assertEqual(stats["calls"], 0)

    def test_report_keeps_cached_answer_when_cache_evicts_old_entries(self):
        from backend.typesafe_client import _cache_key
        self.client.cache[_cache_key(self.targets[0])] = answer()
        for index in range(1999):
            self.client.cache[f"older-key-{index}"] = answer()
        targets = self.targets + [dict(kind="web", name="new.example", display_name="new.example")]
        self.client._post = Mock(side_effect=lambda body, key: response(body))
        answers, stats = self.client.classify(targets, "test-key")
        self.assertEqual(len(answers), 2)
        self.assertEqual(stats["cached"], 1)
        self.assertLessEqual(len(self.client.cache), 2000)

    def test_auth_error_is_explicit_and_does_not_cache_label(self):
        self.client._post = Mock(side_effect=HTTPError("https://api.typesafe.ai", 401, "Denied", {}, None))
        with self.assertRaisesRegex(RuntimeError, "xác thực"):
            self.client.classify(self.targets, "test-key")
        self.assertEqual(len(self.client.cache), 0)
        self.assertFalse(self.path.exists())

    def test_timeout_does_not_generate_a_fake_label(self):
        self.client._post = Mock(side_effect=URLError("timeout"))
        with self.assertRaisesRegex(RuntimeError, "kết nối"):
            self.client.classify(self.targets, "test-key")
        self.assertEqual(len(self.client.cache), 0)

    def test_429_retries_with_backoff_and_counts_every_request(self):
        error = HTTPError("https://api.typesafe.ai", 429, "Limit", {"Retry-After": "3"}, None)
        self.client._post = Mock(side_effect=[error, response(make_request(self.targets))])
        stop = Mock()
        stop.is_set.return_value = False
        stop.wait.return_value = False
        _, stats = self.client.classify(self.targets, "test-key", cancelled=stop)
        stop.wait.assert_called_once_with(3)
        self.assertEqual(stats["calls"], 2)

    def test_malformed_response_never_commits_a_partial_batch(self):
        targets = self.targets + [dict(kind="web", name="example.com", display_name="example.com")]
        result = response(make_request(targets))
        result["answers"]["item_1"]["choice"] = "new_category"
        self.client._post = Mock(return_value=result)
        with self.assertRaisesRegex(RuntimeError, "hợp lệ"):
            self.client.classify(targets, "test-key")
        self.assertEqual(len(self.client.cache), 0)

    def test_closed_window_cancels_before_any_network(self):
        from backend.typesafe_client import ReportCancelled
        stop = threading.Event()
        stop.set()
        self.client._post = Mock()
        with self.assertRaises(ReportCancelled):
            self.client.classify(self.targets, "test-key", cancelled=stop)
        self.client._post.assert_not_called()

    def test_response_is_read_from_http_and_key_is_header_only(self):
        payload = response(make_request(self.targets))
        stream = Mock()
        stream.__enter__ = Mock(return_value=stream)
        stream.__exit__ = Mock(return_value=False)
        stream.read.return_value = json.dumps(payload).encode()
        self.client._opener.open = Mock(return_value=stream)
        self.client.classify(self.targets, "test-key")
        request = self.client._opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.typesafe.ai/v1/systemone")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        self.assertNotIn(b"test-key", request.data)


if __name__ == "__main__":
    unittest.main()
