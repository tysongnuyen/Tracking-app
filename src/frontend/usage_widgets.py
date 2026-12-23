"""Biểu đồ mục đích và danh sách chỉ vẽ các dòng đang nhìn thấy."""
import tkinter as tk
from tkinter import font

from frontend.ui_widgets import BG, INK, MUTED, RoundedScrollbar, SearchField, SoftButton, row_card
from frontend.purpose_chart import LINE, MEDIUM, PALETTE, REGULAR, SMALL, elapsed, pct, tint
from shared.dashboard_model import display_name


class ActivityTable(tk.Frame):
    ROW = 52

    def __init__(self, parent, image_provider, clear_category):
        super().__init__(parent, bg=BG)
        self.image_provider = image_provider
        self.rows, self.filtered, self.photos = [], [], []
        self.revision = None
        self.category = self.hovered = None
        self.descending = True
        self.name_font = font.Font(self, family="Segoe UI Semibold", size=-15)
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", pady=(0, 6))
        tk.Label(top, text="Ứng dụng và website", bg=BG, fg=INK,
                 font=("Segoe UI Semibold", -18)).pack(side="left")
        self.count = tk.Label(top, bg=BG, fg=MUTED, font=REGULAR)
        self.count.pack(side="left", padx=(8, 14))
        self.chip = SoftButton(top, "", clear_category, width=172, height=30, radius=15)
        self.chip.itemconfigure(self.chip.text_id, font=("Segoe UI Semibold", -13))
        self.query = tk.StringVar(self)
        SearchField(top, self.query, width=188, height=34).pack(side="right")
        self.heading = tk.Canvas(self, bg=BG, height=34, highlightthickness=0)
        self.heading.pack(fill="x", padx=(0, 14))
        self.heading.bind("<Configure>", self.headers)
        self.heading.bind("<Button-1>", self.sort)
        self.heading.bind("<Motion>", lambda e: self.heading.configure(
            cursor="hand2" if e.x >= self.heading.winfo_width()*.68 else ""))
        self.canvas = tk.Canvas(self, bg=BG, height=1, yscrollincrement=16, highlightthickness=0, takefocus=True)
        self.scroll = RoundedScrollbar(self, self.canvas.yview)
        self.scroll.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.configure(yscrollcommand=self.scrolled)
        self.canvas.bind("<Configure>", lambda _: self.layout())
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-int(e.delta/120)*3, "units"))
        self.canvas.bind("<Motion>", self.motion)
        self.canvas.bind("<Leave>", lambda _: self.motion(None))
        self.canvas.bind("<Escape>", lambda _: clear_category())
        self.canvas.bind("<Button-1>", lambda _: self.canvas.focus_set())
        for key, n, unit in [("Up",-1,"units"),("Down",1,"units"),("Prior",-1,"pages"),("Next",1,"pages")]:
            self.canvas.bind("<"+key+">", lambda _, count=n, units=unit: self.canvas.yview_scroll(count, units))
        self.trace = self.query.trace_add("write", self.filter)
        self.bind("<Destroy>", self.cleanup)

    def cleanup(self, event):
        if event.widget == self:
            self.query.trace_remove("write", self.trace)

    def motion(self, event):
        i = int(self.canvas.canvasy(event.y)//self.ROW) if event else -1
        row = i if 0 <= i < len(self.filtered) else None
        if row != self.hovered:
            self.hovered = row
            self.draw()

    def sort(self, event):
        if event.x >= self.heading.winfo_width()*.68:
            self.descending = not self.descending
            self.headers()
            self.filter()

    def headers(self, event=None):
        w = self.heading.winfo_width()
        self.heading.delete("all")
        for x, title, anchor in ((6, "Tên", "w"), (.34*w, "Mục đích", "w"),
                                  (.83*w, "Thời gian ↓" if self.descending else "Thời gian ↑", "e"), (w-4, "Tỷ lệ", "e")):
            self.heading.create_text(x, 15, text=title, fill=MUTED, font=SMALL, anchor=anchor)
        self.heading.create_line(0, 33, w, 33, fill=LINE)

    def set_data(self, items, answers, missing, total, groups):
        self.groups = groups
        self.rows = []
        for item in items:
            answer = answers.get((item["kind"], item["name"]))
            category = answer["choice"] if answer else "unknown"
            name = display_name(item["name"]) if item["kind"] == "app" else item["name"]
            self.rows.append(dict(item, title=name, subtitle=display_name(item["browser"]),
                                  category=category, group=groups[category]["label"], color=PALETTE[category],
                                  color_dot=False, share=item["seconds"]/total*100 if total else 0))
        if missing > .01:
            self.rows.append(dict(kind="unknown", title="Chưa rõ website", name="", subtitle="",
                                  category="unknown", group="Chưa phân loại", color=PALETTE["unknown"],
                                  seconds=missing, share=missing/total*100 if total else 0))
        self.filter()

    def select_category(self, key):
        self.category = key
        if key:
            color = PALETTE[key]
            self.chip.fill = tint(color,.10)
            self.chip.foreground = color
            self.chip.hover_fill = tint(color,.18)
            self.chip.configure(text=self.groups[key]["label"]+"   ×")
            self.chip.pack(side="left")
        else:
            self.chip.pack_forget()
        self.filter()

    def filter(self, *_):
        """Chỉ lọc danh sách. Tỷ lệ luôn dùng mẫu số của toàn kỳ."""
        q = self.query.get().strip().casefold()
        self.hovered = None
        self.filtered = [row for row in self.rows
                         if (not self.category or row["category"] == self.category)
                         and (not q or any(q in row[k].casefold()
                              for k in ("name", "title", "subtitle", "group")))]
        self.filtered.sort(key=lambda r: r["seconds"], reverse=self.descending)
        self.count.configure(text=f"({len(self.filtered)})")
        self.canvas.yview_moveto(0)
        self.layout()

    def layout(self):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        self.canvas.configure(scrollregion=(0, 0, w, max(h, len(self.filtered)*self.ROW)))
        self.draw()

    def refresh_icons(self, revision):
        if revision != self.revision:
            self.revision = revision
            self.draw()

    def scrolled(self, first, last):
        if (float(first),float(last)) != (self.scroll.first,self.scroll.last):
            self.hovered = None
        self.scroll.set(first, last)
        self.draw()

    def draw(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w < 50:
            return
        c.delete("all")
        self.photos.clear()
        if not self.filtered:
            message = "Không có kết quả." if self.query.get().strip() or self.category else "Chưa ghi nhận thời gian sử dụng."
            c.create_text(w/2, h/2, text=message, fill=MUTED, font=REGULAR)
            return
        first = max(0, int(c.canvasy(0)//self.ROW))
        last = min(len(self.filtered), first+h//self.ROW+2)
        for i in range(first, last):
            row = self.filtered[i]
            y = i*self.ROW+self.ROW/2
            if i == self.hovered:
                row_card(c,0,y-self.ROW/2+2,w,self.ROW-4,fill="#1E2228",outline=None,radius=10)
            elif i:
                c.create_line(0, y-self.ROW/2, w, y-self.ROW/2, fill=LINE)
            if row["kind"] == "app":
                image = self.image_provider(row)
                if image is not None:
                    self.photos.append(image)
                    c.create_image(6, y, image=image, anchor="w")
            else:
                self.site_icon(c, row, y)
            title = row["title"]
            if self.name_font.measure(title) > .34*w-66:
                title = title[:64]
                while title and self.name_font.measure(title+"…") > .34*w-66:
                    title = title[:-1]
                title += "…"
            sub = row["subtitle"]
            c.create_text(44, y-8 if sub else y, text=title, font=self.name_font, fill=INK, anchor="w")
            if sub:
                c.create_text(44, y+10, text=sub, font=SMALL, fill=MUTED, anchor="w")
            x = .34*w
            color = row["color"]
            width = {"work_study": 156, "social_media": 116, "entertainment": 87, "unknown":134}[row["category"]]
            row_card(c, x, y-13, width, 26, fill=tint(color,.095,BG), outline=None, radius=13,
                     background="#1E2228" if self.hovered == i else BG)
            c.create_oval(x+11, y-3, x+17, y+3, fill=color, outline="")
            c.create_text(x+25, y, text=row["group"], font=("Segoe UI Semibold", -14), fill=color, anchor="w")
            c.create_text(w*.83, y, text=elapsed(row["seconds"]), font=MEDIUM, fill=INK, anchor="e")
            c.create_text(w-4, y, text=pct(row["share"]), font=REGULAR, fill=MUTED, anchor="e")

    @staticmethod
    def site_icon(c, row, y):
        """Dùng ký tự nhận diện cục bộ, tránh gửi lịch sử đến dịch vụ tải favicon."""
        name = row["name"]
        if not name:
            c.create_oval(8,y-10,28,y+10,outline=MUTED,width=1.5)
            c.create_oval(14,y-10,22,y+10,outline=MUTED)
            c.create_line(8,y,28,y,fill=MUTED)
        elif name == "youtube.com":
            row_card(c,5,y-9,26,18,fill="#EC2133",outline=None,radius=5)
            c.create_polygon(15,y-5,15,y+5,23,y,fill="white")
        elif name == "facebook.com":
            c.create_oval(6,y-12,30,y+12,fill="#287DF6",outline="")
            c.create_text(18,y+2,text="f",font=("Segoe UI",-23,"bold"),fill="white")
        else:
            bg, fg = {"netflix.com":("#060608","#FF1428"), "docs.google.com":("#4387EE","white")}.get(
                name, ("#303238", INK))
            row_card(c,6,y-12,24,24,fill=bg,outline=None,radius=6)
            if name == "docs.google.com":
                for dy in (-4,0,4):
                    c.create_line(12,y+dy,23 if dy<4 else 20,y+dy,fill=fg,width=1.5)
            else:
                c.create_text(18,y,text=name[0].upper(),font=MEDIUM,fill=fg)
