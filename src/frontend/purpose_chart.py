"""Biểu đồ tương tác dùng chính dữ liệu đã tổng hợp, không gọi mạng khi lọc."""
import math
import tkinter as tk
from datetime import date
from functools import lru_cache

from PIL import Image, ImageDraw, ImageTk, ImageColor, ImageFilter

from frontend.ui_widgets import BG, INK, MUTED, row_card

PALETTE = {"work_study": "#61E0BA", "entertainment": "#FFB477",
           "social_media": "#B49BFF", "unknown": "#8592A4"}
PANEL = "#191C21"
LINE = "#2A2E34"
REGULAR = ("Segoe UI", -15)
MEDIUM = ("Segoe UI Semibold", -15)
SMALL = ("Segoe UI", -13)


def pct(value):
    return f"{value:.1f}".removesuffix(".0").replace(".", ",") + "%"


def elapsed(seconds):
    minutes, sec = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    if minutes:
        return f"{minutes}m {sec:02d}s" if sec else f"{minutes}m"
    return f"{sec}s"


def period_text(period):
    first, last = (date.fromisoformat(d) for d in period)
    if first == last:
        return first.strftime("%d/%m/%Y")
    return first.strftime("%d" if first.month == last.month else "%d/%m") + " – " + last.strftime("%d/%m")


def tint(color, amount, base=PANEL):
    return "#" + "".join(f"{round(a*amount+b*(1-amount)):02x}"
                         for a, b in zip(ImageColor.getrgb(color), ImageColor.getrgb(base)))


@lru_cache(maxsize=8)
def category_icon(key, size):
    """Vẽ icon bằng nét đơn, đồng bộ màu với cung tương ứng."""
    color = PALETTE[key]
    image = Image.new("RGBA", (144,144))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((1,1,142,142), 42, fill=tint(color,.12))
    if key == "work_study":
        d.rounded_rectangle((52,36,92,65),9,outline=color,width=6)
        d.rounded_rectangle((33,51,111,103),10,fill=tint(color,.12),outline=color,width=6)
        d.line((34,74,110,74),fill=color,width=6)
        d.line((72,70,72,83),fill=color,width=7)
    elif key == "entertainment":
        d.ellipse((33,33,111,111),outline=color,width=6)
        d.polygon([(62,52),(62,92),(93,72)],fill=color)
    elif key == "social_media":
        d.rounded_rectangle((33,38,111,96),22,outline=color,width=6)
        d.polygon([(47,87),(47,113),(78,90)],fill=color)
        d.polygon([(53,86),(53,101),(74,86)],fill=tint(color,.12))
        for x in [54,72,90]:
            d.ellipse((x-4,63,x+4,71),fill=color)
    else:
        for x in (49,72,95):
            d.ellipse((x-6,66,x+6,78),fill=color)
    return image.resize((size,size),Image.Resampling.LANCZOS)


def ring_picture(size, parts, active):
    """Ranh giới dựa trên thời gian thật. Thu nhỏ khe hở cho nhóm rất ít thời gian."""
    n = size * 3
    mask = Image.new("L", (n, n))
    stroke = Image.new("RGB", (n,n), PANEL)
    d = ImageDraw.Draw(mask)
    pen = ImageDraw.Draw(stroke)
    live = [(key, value*3.6) for key, value in parts if value > 0]
    start = -90.
    for key, angle in live or [(None,360)]:
        full = not active or key == active
        color = PALETTE.get(key, "#343942")
        if not full:
            color = tint(color,.36)
        gap = min(1.65, angle*.115) if len(live)>1 else 0
        pad = round(n*(.041 if key and key == active else .059))
        bounds = (pad,pad,n-pad-1,n-pad-1)
        if len(live)<=1:
            pen.ellipse(bounds, fill=color)
            d.ellipse(bounds, fill=255)
        else:
            pen.pieslice(bounds,start+gap,start+angle-gap,fill=color)
            d.pieslice(bounds,start+gap,start+angle-gap,fill=255)
        start += angle
    inner = round(n*.145)
    d.ellipse((inner, inner, n-inner-1, n-inner-1), fill=0)
    # Làm mềm góc của các lát cắt, vẫn giữ được cung nhỏ.
    mask = mask.filter(ImageFilter.GaussianBlur(n*.0045)).point(
        lambda v: max(0, min(255, 5*v-510)))
    pen_mask = Image.new("L",(1,2))
    pen_mask.putdata([0,43])
    dark = Image.new("RGB",stroke.size, "#112933")
    stroke = Image.composite(dark, stroke, pen_mask.resize(stroke.size))
    result = Image.new("RGB",stroke.size,PANEL)
    result.paste(stroke,mask=mask)
    return result.resize((size,size), Image.Resampling.LANCZOS)


class PurposeChart(tk.Canvas):
    """Rê chuột để xem nhanh. Chọn một cung hay dòng chú thích để lọc bảng."""
    def __init__(self, parent, on_select):
        super().__init__(parent, bg=BG, width=1, height=250, highlightthickness=0, takefocus=True)
        self.groups = {}
        self.on_select = on_select
        self.selected = self.hover = None
        self.picture_key = None
        self.pictures, self.icons = {}, {}
        self.centers = {}
        self.bind("<Configure>", lambda _: self.draw())
        self.bind("<Motion>", lambda e: self.highlight(self.at(e.x, e.y)))
        self.bind("<Leave>", lambda _: self.highlight(None))
        self.bind("<Button-1>", self.click)
        self.bind("<Escape>", lambda _: self.select(None))
        self.bind("<FocusOut>", lambda _: self.highlight(None))
        for key in ("Down","Right","Up","Left"):
            self.bind("<"+key+">", self.advance)
        for key in ("Return","space"):
            self.bind("<"+key+">", lambda _: self.select(self.hover))

    def advance(self, event):
        keys = list(self.groups)
        if keys:
            current = self.hover or self.selected
            step = 1 if event.keysym in ("Down","Right") else -1
            index = keys.index(current)+step if current in keys else (0 if step==1 else -1)
            self.highlight(keys[index%len(keys)])
        return "break"

    def at(self, x, y):
        if not self.centers:
            return None
        if self.left-12 <= x <= self.right+12:
            return next((k for k, mid in self.centers.items() if abs(mid-y) <= self.step/2), None)
        dx, dy = x-self.cx, y-self.cy
        if not .335*self.size <= math.hypot(dx,dy) <= .475*self.size:
            return None
        angle = (math.degrees(math.atan2(dy,dx))+90)%360
        for key, group in self.groups.items():
            angle -= group["percent"]*3.6
            if angle < 0:
                return key
        return None

    def click(self, e):
        self.focus_set()
        self.select(self.at(e.x,e.y))

    def highlight(self, key):
        if self.hover != key:
            self.hover = key
            self.configure(cursor="hand2" if key else "")
            self.draw()

    def select(self, key):
        self.selected = None if self.selected == key else key
        if self.selected is None:
            self.hover = None
        self.on_select(self.selected)
        self.draw()
        return "break"

    def update_data(self, groups, total, period):
        if self.groups and (self.period != period or
                            (self.selected and groups[self.selected]["seconds"] <= .01)):
            self.hover = self.selected = None
            self.on_select(None)
        self.groups, self.total, self.period = groups, total, period
        self.draw()

    def draw(self):
        self.delete("all")
        self.centers.clear()
        w, h = self.winfo_width(), self.winfo_height()
        if not self.groups or w < 400 or h < 100:
            return
        row_card(self, 0, 0, w, h, fill=PANEL, outline="#30363D", radius=23)
        self.size = size = min(252,h-4)
        self.cx, self.cy = x,y = round(w*.184), h//2
        parts = tuple((k,g["percent"]) for k,g in self.groups.items())
        active = self.hover or self.selected
        if self.picture_key != (size,parts):
            self.pictures.clear()
            self.picture_key = size,parts
        if active not in self.pictures:
            self.pictures[active] = ImageTk.PhotoImage(ring_picture(size,parts,active),master=self)
        self.create_image(x,y,image=self.pictures[active])
        group = self.groups.get(active)
        label = group["label"] if group else "Tổng thời gian"
        value = elapsed(group["seconds"] if group else self.total)
        detail = pct(group["percent"]) if group else period_text(self.period)
        small = h < 220
        self.create_text(x, y-size*.132, text=label, fill=PALETTE.get(active,"#BEC4CE"),
                         font=("Segoe UI Semibold", -12 if small else -14))
        self.create_text(x,y, text=value, fill=INK,
                         font=("Segoe UI Semibold", -min(32, int(size*1.07/max(7,len(value))))))
        self.create_text(x,y+size*.14,text=detail,fill=PALETTE.get(active,MUTED),font=SMALL)
        self.left, self.right = left,right = round(w*.35),w-38
        self.step = step = min(60, (h-20)//4)
        icon_size = min(36,step-9)
        if len(self.icons) >= 20 and ("work_study",icon_size) not in self.icons:
            self.icons.clear()
        for i,(key,group) in enumerate(self.groups.items()):
            mid = self.centers[key] = y+(i-1.5)*step
            color = PALETTE[key]
            enabled = not active or key == active
            if active == key:
                row_card(self,left-12,mid-step/2+2,right-left+24,step-4,
                         fill=tint(color,.066),outline=tint(color,.21),radius=12,background=PANEL)
            if (key,icon_size) not in self.icons:
                self.icons[key,icon_size] = ImageTk.PhotoImage(category_icon(key,icon_size),master=self)
            self.create_image(left,mid,anchor="w",image=self.icons[key,icon_size])
            self.create_text(left+icon_size+13,mid,text=group["label"],anchor="w",
                             font=MEDIUM,fill=INK if enabled else MUTED)
            a, b = left+round((right-left)*.385), right-193
            if b-a>50:
                self.create_line(a,mid,b,mid,fill="#32373F",width=6,capstyle="round")
                if group["percent"]:
                    self.create_line(a,mid,a+(b-a)*group["percent"]/100,mid,
                                     fill=color if enabled else tint(color,.36),width=6,capstyle="round")
            self.create_text(right-96,mid,text=elapsed(group["seconds"]),fill="#C7CBD2" if enabled else MUTED,
                             font=REGULAR,anchor="e")
            self.create_text(right,mid,text=pct(group["percent"]),fill=color if enabled else MUTED,
                             font=("Segoe UI Semibold",-18 if small else -20),anchor="e")
