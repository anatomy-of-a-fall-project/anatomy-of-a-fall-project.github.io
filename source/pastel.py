"""Monochrome, high-contrast color palette for Fall Project."""
from tkinter import ttk
FONT_FAMILY="Fall Teletext"
BG="#FAFAFA"
PAPER="#FFFFFF"
INK="#111111"
MUTED="#555555"
LINE="#D4D4D4"
MINT="#E7E7E7"
MINT_HOVER="#CACACA"
PALETTE={
    "ready":("#EEEEEE","#161616"),
    "warning":("#D6D6D6","#111111"),
    "alert":("#111111","#FFFFFF"),
    "unknown":("#F0F0F0","#4B4B4B"),
}
def apply(root):
    root.configure(background=BG)
    style=ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",font=("Helvetica",12),background=BG,foreground=INK,
                    bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,troughcolor=BG)
    style.configure("TFrame",background=BG)
    style.configure("Card.TFrame",background=PAPER)
    style.configure("TLabel",background=BG,foreground=INK)
    style.configure("Title.TLabel",font=(FONT_FAMILY,28),foreground=INK)
    style.configure("Eyebrow.TLabel",font=(FONT_FAMILY,13),foreground=MUTED)
    style.configure("Section.TLabel",font=(FONT_FAMILY,14),foreground=INK)
    style.configure("Status.TLabel",font=(FONT_FAMILY,16),foreground=INK)
    style.configure("Muted.TLabel",font=("Helvetica",11),foreground=MUTED)
    style.configure("Card.TLabel",background=PAPER,foreground=INK)
    style.configure("CardMuted.TLabel",background=PAPER,foreground=MUTED,font=("Helvetica",11))
    style.configure("CardHeading.TLabel",background=PAPER,font=(FONT_FAMILY,15),foreground=INK)
    style.configure("TButton",background=PAPER,foreground=INK,bordercolor=LINE,
                    lightcolor=PAPER,darkcolor=PAPER,padding=(11,7),relief="flat")
    style.map("TButton",background=[("active","#E4E4E4"),("disabled","#EAEAEA")],
              foreground=[("disabled","#727272")])
    style.configure("Primary.TButton",background=INK,foreground=PAPER,font=("Helvetica",13,"bold"),padding=(16,10),bordercolor=INK,lightcolor=INK,darkcolor=INK)
    style.map("Primary.TButton",background=[("disabled","#EAEAEA"),("active","#333333")],foreground=[("disabled","#727272"),("!disabled",PAPER)])
    style.configure("Stop.TButton",background="#E6E6E6",foreground="#111111",font=("Helvetica",13,"bold"),padding=(16,10),bordercolor="#E6E6E6",lightcolor="#E6E6E6",darkcolor="#E6E6E6")
    style.map("Stop.TButton",background=[("active","#D0D0D0")])
    style.configure("TCheckbutton",background=BG,foreground=INK,indicatorcolor=PAPER,indicatorbackground=PAPER,padding=(2,4))
    style.map("TCheckbutton",background=[("active",BG)],indicatorcolor=[("selected","#404040"),("!selected",PAPER)])
    style.configure("TEntry",fieldbackground=PAPER,foreground=INK,padding=6)
    style.configure("TCombobox",fieldbackground=PAPER,foreground=INK,padding=5)
    style.map("TCombobox",fieldbackground=[("readonly",PAPER),("disabled","#EAEAEA")])
    return style
