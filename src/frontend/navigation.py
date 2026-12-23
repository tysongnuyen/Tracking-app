"""Thanh điều hướng gọn, có chú thích khi rê chuột hoặc di chuyển bằng Tab."""
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk

from frontend.ui_widgets import INK, MUTED, SIDEBAR, SoftButton


def tooltip(widget, label):
    """Hiện tên thao tác ngay trong cửa sổ chính, không tạo thêm window."""
    root = widget.winfo_toplevel()
    hint = tk.Label(root, bg="#333438", fg=INK, font=("Segoe UI", -14), padx=11, pady=6)
    def show(event):
        x = widget.winfo_rootx()-root.winfo_rootx()+widget.winfo_width()+10
        y = widget.winfo_rooty()-root.winfo_rooty()+widget.winfo_height()//2
        hint.configure(text=label())
        hint.place(x=x, y=y, anchor="w")
        hint.lift()
    for event in ("<Enter>", "<FocusIn>"):
        widget.bind(event, show, add="+")
    for event in ("<Leave>", "<FocusOut>", "<ButtonRelease-1>", "<KeyPress>", "<Unmap>"):
        widget.bind(event, lambda _: hint.place_forget(), add="+")


def symbol(name, color):
    """Tự vẽ nét icon ở độ phân giải cao để đường chéo không bị răng cưa."""
    picture = Image.new("RGBA", (96, 96))
    pen = ImageDraw.Draw(picture)
    def line(*coords, width=7):
        pen.line([v*4 for v in coords], fill=color, width=width, joint="curve")
    if name == "overview":
        line(1,12,6,12,10,4,14,20,17,12,23,12)
    elif name == "comparison":
        for x,y in [(5,11),(12,4),(19,8)]:
            pen.rounded_rectangle((x*4-5,y*4,x*4+5,82), radius=5, fill=color)
    elif name == "limits":
        pen.ellipse((10,10,86,86), outline=color, width=7)
        line(12,6,12,12,16,15)
    elif name == "settings":
        for x,y in [(5,8),(12,16),(19,10)]:
            line(x,3,x,21)
            line(x-3,y,x+3,y,width=9)
    elif name == "pause":
        for x in (8,16):
            line(x,5,x,19,width=9)
    elif name == "play":
        line(7,4,20,12,7,20,7,4,width=8)
    return picture.resize((22,22), Image.Resampling.LANCZOS)


class RailButton(SoftButton):
    def __init__(self, parent, icon, label, command):
        super().__init__(parent, label, command, width=46, height=46, radius=13, hover="#252629")
        self.icon = icon
        self.picture_key = None
        self.itemconfigure(self.text_id, state="hidden")
        self.symbol_id = self.create_image(23, 23)
        tooltip(self, lambda: self.caption)

    def paint(self):
        super().paint()
        color = "#82E6C6" if self.fill != SIDEBAR else INK if self.hovering or self.focused else "#B3B3BA"
        if self.picture_key != (self.icon, color):
            self.picture_key = self.icon, color
            self.picture = ImageTk.PhotoImage(symbol(*self.picture_key), master=self)
            self.itemconfigure(self.symbol_id, image=self.picture)
        self.coords(self.symbol_id, self.winfo_width()/2, self.winfo_height()/2)
