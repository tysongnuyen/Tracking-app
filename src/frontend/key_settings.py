"""Đổi hoặc xóa API key mà không đưa key đã lưu vào ô nhập."""
import tkinter as tk
from tkinter import ttk

from backend import credentials
from frontend.ui_widgets import INK, MUTED, SoftButton


class KeySettings(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=parent.cget("bg"))
        tk.Label(self, text="TypeSafe API key", font=("Segoe UI", 10, "bold"),
                 bg=self.cget("bg"), fg=INK).pack(anchor="w")
        row = tk.Frame(self, bg=self.cget("bg"))
        row.pack(fill="x", pady=(5, 4))
        self.entry = ttk.Entry(row, show="●", exportselection=False)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda _: self.save())
        SoftButton(row, "Lưu key", self.save, width=92, height=36, fill="#353535").pack(side="left", padx=8)
        self.delete = SoftButton(row, "Xóa key", self.remove, width=88, height=36)
        self.delete.pack(side="left")
        self.message = tk.Label(self, font=("Segoe UI", 9), bg=self.cget("bg"), fg=MUTED)
        self.message.pack(anchor="w")
        self.refresh()

    def refresh(self):
        try:
            exists = bool(credentials.saved_key())
            self.delete.configure(state="normal" if exists else "disabled")
            self.message.configure(fg=MUTED, text="Đã lưu trong Windows Credential Manager. Nhập key mới để thay thế."
                                   if exists else "Chưa lưu key trên máy. Có thể dùng biến TYPESAFE_API_KEY.")
        except RuntimeError as exc:
            self.message.configure(text=str(exc), fg="#EFB76C")

    def save(self):
        try:
            credentials.save_key(self.entry.get())
            self.entry.delete(0, "end")
            self.refresh()
        except (RuntimeError, ValueError) as exc:
            self.message.configure(text=str(exc), fg="#EFB76C")

    def remove(self):
        try:
            credentials.remove_key()
            self.entry.delete(0, "end")
            self.refresh()
        except RuntimeError as exc:
            self.message.configure(text=str(exc), fg="#EFB76C")
