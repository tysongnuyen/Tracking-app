"""Thời gian sử dụng. Hiện cache trước rồi tự hỏi TypeSafe khi người dùng mở tab."""
from datetime import date
from pathlib import Path
import queue
import threading
import tkinter as tk

from backend.ai_report import classification_targets, summarize, target_key
from backend.credentials import report_key
from backend.typesafe_client import ReportCancelled, TypeSafeClassifier
from frontend.ui_widgets import BG, INK, MUTED
from frontend.usage_widgets import ActivityTable
from frontend.purpose_chart import PurposeChart, PALETTE, SMALL


class UsageReport(tk.Frame):
    def __init__(self, parent, store, range_box, image_provider):
        super().__init__(parent, bg=BG)
        self.store, self.range_box = store, range_box
        self.classifier = TypeSafeClassifier(Path(store.path).parent / "typesafe-label-cache.json")
        self.events = queue.Queue()
        self.cancelled = threading.Event()
        self.busy = self.daily = False
        self.poll_id = self.period = self.week = self.day = None
        self.bind("<Destroy>", self.cleanup)
        self.menu = tk.Menu(self, tearoff=False, bg="#303030", fg=INK, activebackground="#454545",
                            activeforeground=INK, font=("Segoe UI", 10), bd=0)
        self.chart = PurposeChart(self, lambda key: self.table.select_category(key))
        self.chart.pack(fill="x", pady=(0, 16))
        self.bind("<Configure>", self.resize)
        self.status = tk.StringVar(self)
        self.note = tk.Label(self, textvariable=self.status, font=SMALL, bg=BG,
                             anchor="w", justify="left", fg=MUTED, wraplength=820)
        self.table = ActivityTable(self, image_provider, lambda: self.chart.select(None))
        self.table.pack(fill="both", expand=True)

    def resize(self, event):
        height = max(190, min(270, round(event.height*.398)))
        if self.chart.winfo_reqheight() != height:
            self.chart.configure(height=height)

    def message(self, text="", error=False):
        self.status.set(text)
        if text:
            self.note.configure(fg="#F2BB79" if error else MUTED)
            self.note.pack(fill="x", before=self.table, pady=(0, 8))
        else:
            self.note.pack_forget()

    def set_dates(self, week, day, refresh=False):
        """refresh=True khi mở tab hoặc chọn kỳ. Timer chỉ cập nhật ngày, không gọi mạng."""
        if (week, day) == (self.week, self.day) and not refresh:
            return
        self.week, self.day = week, day
        self.day_label = "Monitoring · " + date.fromisoformat(day).strftime("%d/%m/%Y")
        self.range_box.configure(text=self.day_label if self.daily else "7 ngày gần nhất",
                                 width=238 if self.daily else 196)
        if not self.busy and (self.selected_period() != self.period or refresh):
            self.load(allow_api=refresh)

    def open_range(self):
        if not self.week:
            return
        self.menu.delete(0, "end")
        self.menu.add_command(label="7 ngày gần nhất", command=lambda: self.select_range(False))
        self.menu.add_command(label=self.day_label, command=lambda: self.select_range(True))
        self.menu.tk_popup(self.range_box.winfo_rootx(), self.range_box.winfo_rooty()+38)

    def select_range(self, daily):
        if not self.busy:
            self.daily = daily
            self.set_dates(self.week, self.day, refresh=True)

    def selected_period(self):
        return (self.day, self.day) if self.daily else self.week

    def load(self, allow_api):
        """Đọc SQLite qua Pipe ở luồng GUI, luôn hiện cả phần chưa có nhãn."""
        self.period = self.selected_period()
        try:
            snapshot = self.store.activity_report(*self.period)
        except Exception:
            self.render(dict(items=[], total_seconds=0, missing_seconds=0), {})
            self.message("Chưa đọc được số liệu. Mở lại tab để thử lại.", error=True)
            return
        targets = classification_targets(snapshot["items"])
        answers = self.classifier.cached_answers(targets)
        self.render(snapshot, answers)
        if not allow_api or len(answers) == len(targets):
            return
        try:
            key = report_key()
        except RuntimeError as exc:
            self.message(str(exc), error=True)
            return
        except Exception:
            # EXE không có console nên lỗi lạ phải hiện ra, nếu không tab sẽ im lặng bỏ qua.
            self.message("Không đọc được API key đã lưu. Hãy lưu lại key trong Cài đặt.", error=True)
            return
        if not key:
            self.message("Thêm TypeSafe API key trong Cài đặt rồi mở lại tab để phân loại.", error=True)
            return
        self.busy = True
        self.range_box.configure(state="disabled")
        self.message("TypeSafe đang phân loại tên ứng dụng và tên miền mới…")
        threading.Thread(target=self._work, args=(snapshot, targets, key), daemon=True,
                         name="TypeSafeReport").start()
        self.poll_id = self.after(100, self.poll)

    def _work(self, snapshot, targets, key):
        """Luồng mạng chỉ gửi kết quả vào queue, không gọi Tk."""
        try:
            answers, _ = self.classifier.classify(targets, key, self.cancelled)
            self.events.put(("done", (snapshot, answers)))
        except ReportCancelled:
            pass
        except (ValueError, RuntimeError) as exc:
            self.events.put(("error", str(exc)))
        except Exception:
            self.events.put(("error", "Không thể phân loại. Mở lại tab để thử lại."))

    def poll(self):
        """Đợi kết quả khi có yêu cầu. Không trộn kết quả hai kỳ qua nửa đêm."""
        self.poll_id = None
        try:
            kind, data = self.events.get_nowait()
        except queue.Empty:
            if self.busy:
                self.poll_id = self.after(100, self.poll)
            return
        self.busy = False
        self.range_box.configure(state="normal")
        if self.period != self.selected_period():
            self.load(allow_api=False)
        elif kind == "done":
            self.render(*data)
        else:
            # Một batch trước đó có thể đã thành công. Đọc lại những nhãn này.
            self.load(allow_api=False)
            self.message(data, error=True)

    def render(self, snapshot, answers):
        """Mẫu số luôn là tổng focus, kể cả khi một số website chưa có tên miền."""
        items = snapshot["items"]
        total = snapshot["total_seconds"]
        known = [i for i in items if target_key(i) in answers]
        categorized = summarize(dict(snapshot, items=known), answers)
        unknown = max(0, total - sum(g["seconds"] for g in categorized.values()))
        categorized["unknown"] = dict(label="Chưa phân loại", seconds=unknown,
                                       percent=100*unknown/total if total else 0)
        groups = {key: categorized[key] for key in PALETTE}
        self.chart.update_data(groups, total, self.period)
        self.table.set_data(items, answers, snapshot["missing_seconds"], total, groups)
        self.message(self.classifier.cache_warning)

    def cleanup(self, event):
        if event.widget == self:
            self.cancelled.set()
            if self.poll_id is not None:
                self.after_cancel(self.poll_id)
