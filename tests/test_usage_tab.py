"""Tab TypeSafe dùng dữ liệu giả, không gọi mạng hay thay đổi key người dùng."""
import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from backend import credentials
from backend.typesafe_client import MODEL, CATEGORIES
from frontend.comparison_ui import ComparisonView
from frontend.key_settings import KeySettings


def fake_response(body, key):
    labels = {"code.exe": "work_study", "netflix.com": "entertainment", "facebook.com": "social_media"}
    answers = {}
    for name, target in body["state"].items():
        category = labels[target["name"]]
        answers[name] = dict(type="choice", choice=category, confidence=.9,
                             probabilities={c: float(c == category) for c in CATEGORIES})
    return dict(model=MODEL, answers=answers, usage=dict(input_tokens=50))


class UsageTabTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.configure(bg="#212121")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.root.destroy)
        self.addCleanup(self.root.update_idletasks)
        self.day = "2026-12-11"
        self.period = ("2026-12-08", "2026-12-14")
        self.store = SimpleNamespace(path=Path(self.temp.name)/"db", activity_report=Mock(side_effect=self.snapshot))
        self.view = ComparisonView(self.root, lambda row: None, self.store, lambda: self.day)
        self.view.set_data([], 0, period=self.period)
        self.key = self.enterContext(patch("frontend.ai_report_ui.report_key", return_value="fixture"))
        self.post = self.enterContext(patch("backend.typesafe_client.TypeSafeClassifier._post", side_effect=fake_response))

    def open_tab(self):
        self.view.usage_button.invoke()
        self.tab = self.view.usage

    def snapshot(self, start, end):
        return dict(start_day=start, end_day=end, total_seconds=5400, missing_seconds=300, items=[
            dict(kind="app", name="code.exe", browser="", seconds=3600),
            dict(kind="web", name="facebook.com", browser="chrome.exe", seconds=900),
            dict(kind="web", name="netflix.com", browser="chrome.exe", seconds=600)])

    def wait_for_result(self):
        deadline = time.monotonic()+4
        while self.tab.busy and time.monotonic() < deadline:
            self.root.update()
            time.sleep(.01)
        self.assertFalse(self.tab.busy)
        self.assertIsNone(self.tab.poll_id)

    def test_only_usage_opens_network_and_then_reuses_cache(self):
        self.view.pie_button.invoke()
        self.assertEqual(self.view.mode, "pie")
        self.post.assert_not_called()
        self.key.assert_not_called()
        self.assertFalse(hasattr(self.view, "action"))
        self.open_tab()
        self.assertEqual(self.tab.period, self.period)
        self.assertEqual(len(self.tab.table.rows), 4)
        self.assertEqual(self.tab.chart.groups["unknown"]["seconds"], 5400)
        self.view.usage_button.invoke()
        self.view.pie_button.invoke()
        self.view.usage_button.invoke()
        self.wait_for_result()
        calls = self.store.activity_report.call_count
        for _ in range(10):
            self.view.set_data([], 0, period=self.period)
        self.assertEqual(self.store.activity_report.call_count, calls)
        self.tab.select_range(True)
        self.assertEqual(self.tab.period, (self.day, self.day))
        self.view.pie_button.invoke()
        self.assertFalse(self.tab.winfo_manager())
        self.assertEqual(self.view.mode, "pie")
        self.assertTrue(self.view.search.winfo_manager())
        self.assertFalse(self.view.range_box.winfo_manager())
        self.view.usage_button.invoke()
        self.tab.select_range(False)
        self.assertEqual(self.tab.period, self.period)
        self.post.assert_called_once()
        self.key.assert_called_once()

    def test_search_and_percent_denominator_include_unclassified(self):
        self.open_tab()
        self.wait_for_result()
        self.assertEqual(self.tab.status.get(), "")
        for key, seconds in (("entertainment",600),("work_study",3600),("social_media",900),("unknown",300)):
            self.assertAlmostEqual(self.tab.chart.groups[key]["percent"], 100*seconds/5400)
        self.tab.table.query.set("face")
        self.assertEqual(len(self.tab.table.filtered), 1)
        self.assertAlmostEqual(self.tab.table.filtered[0]["share"], 100*900/5400)
        self.tab.table.query.set("Google Chrome")
        self.assertEqual(len(self.tab.table.filtered), 2)
        self.tab.table.query.set("Làm việc")
        self.assertEqual(len(self.tab.table.filtered), 1)
        self.post.assert_called_once()

    def test_open_again_sends_only_new_names(self):
        self.open_tab()
        self.wait_for_result()
        full = self.snapshot(*self.period)
        full["items"].append(dict(kind="app", name="excel.exe", browser="", seconds=100))
        full["total_seconds"] += 100
        self.store.activity_report.side_effect = lambda a,b: full
        self.post.side_effect = lambda body,key: fake_response({"state":{"item_0":{"name":"code.exe"}}},key)
        self.open_tab()
        self.wait_for_result()
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual([item["name"] for item in self.post.call_args.args[0]["state"].values()], ["excel.exe"])
        self.assertEqual(self.tab.chart.groups["work_study"]["seconds"], 3700)

    def test_rollover_while_waiting_refreshes_new_week(self):
        self.open_tab()
        new = ("2026-12-09", "2026-12-15")
        self.store.activity_report.side_effect = lambda start, end: dict(total_seconds=0, items=[], missing_seconds=0)
        self.view.set_data([], 0, period=new)
        self.wait_for_result()
        self.assertEqual(self.tab.period, new)
        self.assertFalse(self.tab.table.rows)
        self.assertEqual(self.tab.chart.total, 0)
        self.post.assert_called_once()

    def test_category_selection_search_and_sort_are_local(self):
        self.open_tab()
        self.wait_for_result()
        chart, table = self.tab.chart, self.tab.table
        chart.select("social_media")
        self.assertEqual([row["title"] for row in table.filtered], ["facebook.com"])
        self.assertAlmostEqual(table.filtered[0]["share"], 100*900/5400)
        self.assertEqual(chart.total, 5400)
        table.query.set("netflix")
        self.assertFalse(table.filtered)
        table.chip.invoke()
        self.assertEqual(table.filtered[0]["title"], "netflix.com")
        table.query.set("")
        table.sort(SimpleNamespace(x=999))
        self.assertEqual([r["seconds"] for r in table.filtered], [300,600,900,3600])
        chart.select("work_study")
        chart.select("work_study")
        self.assertEqual(len(table.filtered), 4)
        chart.select("unknown")
        self.assertEqual(table.filtered[0]["seconds"], 300)
        self.tab.select_range(True)
        self.assertIsNone(chart.selected)
        self.assertIsNone(table.category)
        self.post.assert_called_once()

    def test_ring_hit_positions_and_hover_are_independent_of_filter(self):
        self.open_tab()
        self.wait_for_result()
        self.root.attributes("-alpha", 0)
        self.root.geometry("960x650")
        self.view.pack(fill="both",expand=True)
        self.root.deiconify()
        self.root.update_idletasks()
        chart, table = self.tab.chart, self.tab.table
        self.assertIsNone(chart.at(chart.cx,chart.cy))
        self.assertEqual(chart.at(chart.cx+.4*chart.size,chart.cy), "work_study")
        for key, y in chart.centers.copy().items():
            self.assertEqual(chart.at(chart.left+8,y),key)
            chart.highlight(key)
            self.assertEqual(len(table.filtered), 4)
        chart.highlight(None)
        chart.click(SimpleNamespace(x=chart.left+8, y=chart.centers["entertainment"]))
        self.assertEqual(table.filtered[0]["title"], "netflix.com")
        self.assertLessEqual(len(chart.pictures), 5)
        self.post.assert_called_once()

    def test_no_key_and_empty_data(self):
        self.key.return_value = ""
        self.open_tab()
        self.assertIn("Cài đặt", self.tab.status.get())
        self.store.activity_report.side_effect = lambda start, end: dict(total_seconds=0, items=[], missing_seconds=0)
        self.open_tab()
        self.assertFalse(self.tab.table.rows)
        self.assertEqual(self.tab.chart.total, 0)
        self.post.assert_not_called()

    def test_unexpected_key_error_is_shown_instead_of_silent(self):
        """Bản EXE từng thiếu win32timezone nên đọc key lỗi mà không báo gì."""
        self.key.side_effect = ModuleNotFoundError("No module named 'win32timezone'")
        self.open_tab()
        self.assertIn("API key", self.tab.status.get())
        self.assertFalse(self.tab.busy)
        self.assertEqual(len(self.tab.table.rows), 4)
        self.post.assert_not_called()

    def test_network_error_does_not_loop_or_hide_data(self):
        self.post.side_effect = TimeoutError()
        self.open_tab()
        self.wait_for_result()
        for _ in range(5):
            self.view.set_data([], 0, period=self.period)
        self.post.assert_called_once()
        self.assertIn("TypeSafe", self.tab.status.get())
        self.assertEqual(len(self.tab.table.rows), 4)
        self.assertEqual(self.tab.chart.groups["unknown"]["percent"], 100)

    def test_key_settings_are_masked_and_never_prefilled(self):
        with patch.object(credentials, "saved_key", return_value="old"), \
             patch.object(credentials, "save_key") as save, patch.object(credentials, "remove_key") as remove:
            ui = KeySettings(self.root)
            self.assertTrue(ui.entry.cget("show"))
            self.assertEqual(ui.entry.get(), "")
            ui.entry.insert(0, "fixture")
            ui.save()
            save.assert_called_once_with("fixture")
            self.assertEqual(ui.entry.get(), "")
            ui.delete.invoke()
            remove.assert_called_once()

    def test_credentials_import_win32timezone_for_the_packaged_exe(self):
        """CredRead nạp win32timezone ngầm, PyInstaller chỉ thấy khi có import trực tiếp."""
        self.assertTrue(hasattr(credentials, "win32timezone"))

    def test_key_roundtrip_uses_windows_user_scope(self):
        with patch.object(credentials, "win32cred") as vault:
            credentials.save_key("fake")
            payload = vault.CredWrite.call_args.args[0]
            self.assertEqual(payload["Persist"], vault.CRED_PERSIST_LOCAL_MACHINE)
            vault.CredRead.return_value = {"CredentialBlob": b"f\x00a\x00k\x00e\x00"}
            self.assertEqual(credentials.report_key(), "fake")
            for invalid in ("", "two keys", "a\nb", "x"*2561):
                with self.assertRaises(ValueError):
                    credentials.save_key(invalid)
