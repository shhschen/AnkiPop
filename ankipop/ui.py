"""Tkinter front end: a small control window plus a per-word popup.

Colours follow the Anki note type this feeds, so the popup and the card it
produces look like the same thing.

Threading rule in here: the mouse hook and every network call run off the
UI thread, and anything that touches a widget comes back through
`root.after`. Tk is not thread-safe and will crash in creative ways if that
rule is broken.
"""

import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox

from . import anki as ankimod
from . import audio, config, mw
from .catcher import WordCatcher

BG = "#151c23"
BG_SOFT = "#1c242d"
BG_INPUT = "#222b35"
FG = "#e0e3e6"
FG_DIM = "#959faa"
ACCENT = "#ffe666"
GOOD = "#8bd17c"
BAD = "#ff9a8a"
BORDER = "#2b3540"

# 字型用「具名字型」而不是 (family, size) 的 tuple：改名字型的大小，
# 所有引用它的元件會立刻跟著變，不必把視窗拆掉重建。
# tkfont.Font 需要先有 root，所以這些在 _init_fonts() 裡才真正建立。
BASE_FONTS = {
    "body": ("Microsoft JhengHei UI", 10, "normal"),
    "small": ("Microsoft JhengHei UI", 9, "normal"),
    "word": ("Georgia", 19, "bold"),
    "pron": ("Cambria", 11, "normal"),
    "dot": ("Segoe UI", 13, "normal"),
}

# 卡片有兩個例句欄位（Context / Context2），各有自己的播放鍵，
# 所以勾選到此為止。規則本身寫在 anki.py，兩個前端共用一份。
MAX_CONTEXTS = ankimod.MAX_CONTEXTS

FONT = FONT_SM = FONT_WORD = FONT_PRON = FONT_DOT = None
SCALE = 1.0
MIN_SCALE, MAX_SCALE, SCALE_STEP = 0.8, 2.2, 0.1


def px(n):
    """把一個以「100% 時的像素」為單位的長度換算成目前縮放下的像素。"""
    return max(1, int(round(n * SCALE)))


def _init_fonts(root, scale):
    """建立具名字型。只在開視窗時呼叫一次。"""
    global FONT, FONT_SM, FONT_WORD, FONT_PRON, FONT_DOT, SCALE
    SCALE = scale
    made = {}
    for key, (family, size, weight) in BASE_FONTS.items():
        made[key] = tkfont.Font(root=root, name="ankipop." + key, exists=False,
                                family=family, weight=weight,
                                size=max(6, int(round(size * scale))))
    FONT, FONT_SM = made["body"], made["small"]
    FONT_WORD, FONT_PRON, FONT_DOT = made["word"], made["pron"], made["dot"]


def set_scale(scale):
    """改變縮放。字型是具名的，所以所有既有元件會立刻重繪。"""
    global SCALE
    SCALE = max(MIN_SCALE, min(MAX_SCALE, round(scale, 2)))
    for key, (_family, size, _weight) in BASE_FONTS.items():
        tkfont.nametofont("ankipop." + key).configure(
            size=max(6, int(round(size * SCALE))))
    return SCALE


def _scroll_area(parent, height):
    """A fixed-height scrollable column. Returns the frame to put rows in."""
    wrap = tk.Frame(parent, bg=BG_SOFT, highlightthickness=1,
                    highlightbackground=BORDER)
    wrap.pack(fill="x", padx=12, pady=(2, 6))
    canvas = tk.Canvas(wrap, bg=BG_SOFT, height=height, highlightthickness=0,
                       bd=0)
    bar = tk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
    inner = tk.Frame(canvas, bg=BG_SOFT)
    window = canvas.create_window((0, 0), window=inner, anchor="nw")

    def _resize(_event=None):
        canvas.configure(scrollregion=canvas.bbox("all"))
        canvas.itemconfigure(window, width=canvas.winfo_width())

    inner.bind("<Configure>", _resize)
    canvas.bind("<Configure>", _resize)

    def _wheel(event):
        canvas.yview_scroll(-1 * (event.delta // 120), "units")

    canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", _wheel))
    canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

    canvas.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    canvas.configure(yscrollcommand=bar.set)
    return inner


def _pos_label(entries, index):
    """按鈕上的字。同一個詞性出現不只一次時（M-W 偶爾有兩個名詞條目）
    加上編號，不然兩顆按鈕長得一模一樣。"""
    pos = entries[index].pos or "\u2014"
    same = [i for i, e in enumerate(entries) if (e.pos or "\u2014") == pos]
    if len(same) > 1:
        return "%s %d" % (pos, same.index(index) + 1)
    return pos


def _section(parent, text):
    tk.Label(parent, text=text, bg=BG, fg=FG_DIM, font=FONT_SM,
             anchor="w").pack(fill="x", padx=12, pady=(8, 0))


class Popup(tk.Toplevel):
    """One lookup: shows what M-W said and offers to make a card of it."""

    def __init__(self, app, word, x, y):
        super().__init__(app.root)
        self.app = app
        self.word = word
        self.entry = None
        self.entries = []
        self.pos_buttons = []
        self._audio_bytes = None
        self._busy = False

        self.title(word)
        self.configure(bg=BG)
        self.attributes("-topmost", True)
        w = px(int(app.settings.get("popup_width", 480)))
        h = px(int(app.settings.get("popup_height", 480)))
        self.geometry("%dx%d+%d+%d" % ((w, h) + self._place(x, y, w, h)))
        self.minsize(px(380), px(260))

        # 釋義和例句都可以複選，所以存的是「每個選項一個 BooleanVar」，
        # 不是一個共用的 StringVar。順序照 M-W 給的順序，勾了幾個就
        # 照那個順序進卡片。
        self.def_picks = []      # [(BooleanVar, text), ...]
        self.ex_picks = []
        self.custom_var = tk.StringVar()

        self._build()
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Return>", lambda e: self.add())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(50, self.focus_force)

    # -- geometry ------------------------------------------------------------
    def _place(self, x, y, w, h):
        """Put the popup near the cursor without letting it fall off screen."""
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        px = min(max(8, x + 18), sw - w - 8)
        py = y + 18
        if py + h > sh - 40:
            py = max(8, y - h - 18)
        return px, py

    # -- layout --------------------------------------------------------------
    def _build(self):
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=12, pady=(10, 0))

        self.word_label = tk.Label(head, text=self.word, bg=BG, fg=FG,
                                   font=FONT_WORD, anchor="w")
        self.word_label.pack(side="left")

        self.play_btn = tk.Button(head, text="\u25b6", font=FONT, width=3,
                                  bg=BG_SOFT, fg=ACCENT, bd=0,
                                  activebackground=BORDER,
                                  activeforeground=ACCENT,
                                  state="disabled", command=self.play)
        self.play_btn.pack(side="right")

        self.pron_label = tk.Label(self, text="", bg=BG, fg=FG_DIM,
                                   font=FONT_PRON, anchor="w")
        self.pron_label.pack(fill="x", padx=12)

        self.pos_label = tk.Label(self, text="", bg=BG, fg=ACCENT,
                                  font=FONT_SM, anchor="w")
        self.pos_label.pack(fill="x", padx=12, pady=(0, 2))

        # 一個字有好幾個詞性時（sail 既是名詞也是動詞）在這裡選。
        # 只有一個詞性就整列不出現，版面和以前一樣。
        self.pos_bar = tk.Frame(self, bg=BG)
        self.pos_bar.pack(fill="x", padx=12, pady=(0, 2))

        # Pack the footer and the status line against the bottom *before*
        # the body. Tk gives space in packing order, so with the body first
        # a long definition list pushes the buttons off the window entirely.
        foot = tk.Frame(self, bg=BG)
        foot.pack(side="bottom", fill="x", padx=12, pady=(0, 10))

        self.status = tk.Label(self, text="\u67e5\u8a62\u4e2d\u2026", bg=BG,
                               fg=FG_DIM, font=FONT_SM, anchor="w",
                               wraplength=px(440), justify="left")
        self.status.pack(side="bottom", fill="x", padx=12, pady=(4, 2))

        self.body = tk.Frame(self, bg=BG)
        self.body.pack(side="top", fill="both", expand=True)
        self.add_btn = tk.Button(foot, text="\u52a0\u5165 Anki  (Enter)",
                                 font=FONT, bg=ACCENT, fg="#1a1a1a", bd=0,
                                 activebackground="#ffd633",
                                 state="disabled", command=self.add)
        self.add_btn.pack(side="right")
        tk.Button(foot, text="\u53d6\u6d88  (Esc)", font=FONT, bg=BG_SOFT,
                  fg=FG_DIM, bd=0, activebackground=BORDER,
                  command=self.close).pack(side="right", padx=(0, 8))

    # -- state ---------------------------------------------------------------
    def set_status(self, text, colour=FG_DIM):
        self.status.configure(text=text, fg=colour)

    def show_error(self, exc):
        if isinstance(exc, mw.NotFound) and exc.suggestions:
            self.set_status("M-W \u6c92\u6709\u9019\u500b\u5b57\u3002\u610f\u601d\u662f\uff1a"
                            + "\u3001".join(exc.suggestions[:5]), BAD)
        elif isinstance(exc, mw.Throttled):
            self.set_status("M-W \u66ab\u6642\u64cb\u4e0b\u4e86\u8acb\u6c42"
                            "\uff08\u6c92\u6709 API key \u7684\u8a71\u5f88\u5bb9\u6613"
                            "\u9047\u5230\uff09\u3002", BAD)
        else:
            self.set_status(str(exc), BAD)

    def show_entries(self, entries):
        """M-W gives one entry per part of speech; show them all."""
        self.entries = entries
        self.word_label.configure(text=entries[0].word)

        for button in self.pos_buttons:
            button.destroy()
        self.pos_buttons = []
        if len(entries) > 1:
            for i, entry in enumerate(entries):
                button = tk.Button(
                    self.pos_bar, text=_pos_label(entries, i), font=FONT_SM,
                    bd=0, padx=10, pady=1, highlightthickness=0,
                    command=lambda i=i: self._render(i))
                button.pack(side="left", padx=(0, 4))
                self.pos_buttons.append(button)
        self._render(0)

    def _render(self, index):
        entry = self.entries[index]
        self.entry = entry
        self.pron_label.configure(
            text=("\\ %s \\" % entry.pron) if entry.pron else "")
        # 有選擇列的時候詞性已經寫在按鈕上了，不必再重複一次
        self.pos_label.configure(
            text="" if self.pos_buttons else (entry.pos or ""))
        for i, button in enumerate(self.pos_buttons):
            chosen = i == index
            button.configure(bg=ACCENT if chosen else BG_SOFT,
                             fg="#1a1a1a" if chosen else FG_DIM,
                             activebackground=ACCENT if chosen else BORDER,
                             activeforeground="#1a1a1a" if chosen else FG)

        # 換詞性就整段重建，選到一半的釋義和例句也跟著清掉 ——
        # 它們屬於上一個詞性，留著只會讓人加錯卡。
        for child in self.body.winfo_children():
            child.destroy()
        self.def_picks = []
        self.ex_picks = []
        self.custom_var.set("")

        _section(self.body, "\u91cb\u7fa9\uff08\u53ef\u8907\u9078\uff09")
        box = _scroll_area(self.body, px(132))
        for i, text in enumerate(entry.defs):
            plain = text.replace("<em>", "").replace("</em>", "")
            var = tk.BooleanVar(value=(i == 0))
            self.def_picks.append((var, plain))
            tk.Checkbutton(box, text=plain, variable=var, bg=BG_SOFT, fg=FG,
                           selectcolor=BG_INPUT, activebackground=BG_SOFT,
                           activeforeground=ACCENT, font=FONT_SM,
                           anchor="w", justify="left",
                           wraplength=px(400),
                           bd=0, highlightthickness=0).pack(fill="x",
                                                            padx=6, pady=1)

        _section(self.body,
                 "\u4f8b\u53e5\uff08\u53ef\u8907\u9078\uff0c\u6700\u591a"
                 "\u5169\u53e5\uff09")
        exbox = _scroll_area(self.body, px(92))
        for i, text in enumerate(entry.examples):
            var = tk.BooleanVar(value=(i < MAX_CONTEXTS))
            self.ex_picks.append((var, text))
            tk.Checkbutton(exbox, text=text, variable=var,
                           command=lambda v=var: self._cap_examples(v),
                           bg=BG_SOFT, fg=FG, selectcolor=BG_INPUT,
                           activebackground=BG_SOFT, activeforeground=ACCENT,
                           font=FONT_SM, anchor="w", justify="left",
                           wraplength=px(400), bd=0,
                           highlightthickness=0).pack(fill="x", padx=6, pady=1)

        custom = tk.Frame(self.body, bg=BG)
        custom.pack(fill="x", padx=12, pady=(2, 0))
        tk.Label(custom,
                 text="\u6216\u81ea\u5df1\u8f38\u5165\uff08\u6703\u6392\u5728"
                      "\u7b2c\u4e00\u53e5\uff09\uff1a",
                 bg=BG, fg=FG_DIM, font=FONT_SM).pack(side="left")
        tk.Entry(custom, textvariable=self.custom_var, bg=BG_INPUT, fg=FG,
                 insertbackground=FG, font=FONT_SM, relief="flat"
                 ).pack(side="left", fill="x", expand=True, padx=(6, 0))

        self.add_btn.configure(state="normal")
        source = ("API" if entry.source == "api"
                  else "\u7db2\u9801\uff08\u6c92\u8a2d API key\uff09")
        self.set_status("\u4f86\u6e90\uff1aMerriam-Webster %s" % source)

        self._audio_bytes = None
        self.play_btn.configure(state="disabled")
        if entry.audio_url and self.app.settings.get("download_audio", True):
            self.play_btn.configure(state="normal")
            threading.Thread(target=self._prefetch_audio, daemon=True).start()

    # -- picks ---------------------------------------------------------------
    def _cap_examples(self, just_ticked):
        """Keep at most MAX_CONTEXTS sentences ticked.

        Refusing the third tick rather than silently dropping it later
        means what the window shows is what the card gets.
        """
        ticked = [var for var, _text in self.ex_picks if var.get()]
        if len(ticked) <= MAX_CONTEXTS:
            return
        just_ticked.set(False)
        self.set_status("\u4f8b\u53e5\u6700\u591a\u5169\u53e5\uff0c"
                        "\u8981\u63db\u8acb\u5148\u53d6\u6d88\u4e00\u53e5\u3002",
                        ACCENT)

    def chosen(self):
        """(definitions, sentences) as the card will carry them."""
        return ankimod.choose(
            [text for var, text in self.def_picks if var.get()],
            [text for var, text in self.ex_picks if var.get()],
            self.custom_var.get(),
            self.def_picks[0][1] if self.def_picks else "")

    # -- audio ---------------------------------------------------------------
    def _prefetch_audio(self):
        try:
            data = mw.fetch(self.entry.audio_url, timeout=20)
        except Exception:
            return
        if data[:3] == b"ID3" or data[:2] == b"\xff\xfb":
            self._audio_bytes = data

    def play(self):
        if not self._audio_bytes:
            self.set_status("\u97f3\u6a94\u9084\u5728\u4e0b\u8f09\u2026")
            return
        problem = audio.play_bytes(self._audio_bytes)
        if problem:
            self.set_status(problem, BAD)

    # -- add -----------------------------------------------------------------
    def add(self):
        if self._busy or not self.entry or self.add_btn["state"] == "disabled":
            return
        self._busy = True
        self.add_btn.configure(state="disabled")
        self.set_status("\u52a0\u5165\u4e2d\u2026")
        definitions, sentences = self.chosen()
        threading.Thread(target=self._add_worker,
                         args=(definitions, sentences), daemon=True).start()

    def _add_worker(self, definitions, sentences):
        try:
            client = ankimod.Anki(self.app.settings)
            if client.find_existing(self.entry.word):
                self._ui(self.set_status,
                         "\u300c%s\u300d\u5df2\u7d93\u5728 %s \u88e1\u4e86\uff0c"
                         "\u6c92\u6709\u91cd\u8907\u52a0\u5165\u3002"
                         % (self.entry.word, client.deck), ACCENT)
                self._ui(self.after, 1400, self.close)
                return

            sound_tag = ""
            if (self.entry.audio_url
                    and self.app.settings.get("download_audio", True)):
                try:
                    sound_tag = client.store_audio(self.entry.word,
                                                   self.entry.audio_url)
                except Exception:
                    sound_tag = ""        # a card without audio still helps

            fields = ankimod.build_fields(
                word=self.entry.word,
                definition=definitions,
                context=sentences,
                pron=self.entry.pron,
                pos=self.entry.pos,
                link=self.entry.link,
                sound_tag=sound_tag,
            )
            client.add(fields)
        except Exception as exc:
            self._ui(self.set_status, str(exc), BAD)
            self._ui(self._reenable)
            return
        self._ui(self.app.note_added, self.entry.word)
        note = "\u52a0\u597d\u4e86" + ("" if sound_tag
                                       else "\uff08\u6c92\u6709\u97f3\u6a94\uff09")
        self._ui(self.set_status, note, GOOD)
        self._ui(self.after, 900, self.close)

    def _reenable(self):
        self._busy = False
        self.add_btn.configure(state="normal")

    def _ui(self, fn, *args):
        """Hop back to the Tk thread."""
        try:
            self.app.root.after(0, lambda: fn(*args))
        except tk.TclError:
            pass

    def close(self):
        try:
            self.destroy()
        except tk.TclError:
            pass
        if self.app.popup is self:
            self.app.popup = None


class SettingsWindow(tk.Toplevel):
    FIELDS = [
        ("mw_api_key", "Merriam-Webster API key", 46),
        ("deck", "Anki \u724c\u7d44", 46),
        ("model", "\u7b46\u8a18\u985e\u578b", 46),
    ]

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("AnkiPop \u8a2d\u5b9a")
        self.configure(bg=BG)
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self.vars = {}

        tk.Label(self, text="key \u5728 dictionaryapi.com/register "
                            "\u514d\u8cbb\u7533\u8acb\uff0c\u7533\u8acb\u5b8c\u8cbc"
                            "\u9032\u4f86\u5c31\u884c\u3002",
                 bg=BG, fg=FG_DIM, font=FONT_SM, justify="left",
                 wraplength=px(380)).pack(anchor="w", padx=14, pady=(12, 6))

        for key, label, width in self.FIELDS:
            row = tk.Frame(self, bg=BG)
            row.pack(fill="x", padx=14, pady=3)
            tk.Label(row, text=label, bg=BG, fg=FG, font=FONT_SM, width=22,
                     anchor="w").pack(side="left")
            var = tk.StringVar(value=str(app.settings.get(key, "")))
            self.vars[key] = var
            tk.Entry(row, textvariable=var, width=width, bg=BG_INPUT, fg=FG,
                     insertbackground=FG, font=FONT_SM, relief="flat"
                     ).pack(side="left", fill="x", expand=True)

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=14, pady=3)
        tk.Label(row, text="\u6a19\u7c64\uff08\u7a7a\u767d\u5206\u9694\uff09", bg=BG,
                 fg=FG, font=FONT_SM, width=22, anchor="w").pack(side="left")
        self.tags_var = tk.StringVar(value=" ".join(app.settings.get("tags", [])))
        tk.Entry(row, textvariable=self.tags_var, bg=BG_INPUT, fg=FG,
                 insertbackground=FG, font=FONT_SM, relief="flat"
                 ).pack(side="left", fill="x", expand=True)

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=14, pady=3)
        tk.Label(row, text="\u9ede\u64ca\u5f8c\u7b49\u5f85\uff08\u79d2\uff09", bg=BG,
                 fg=FG, font=FONT_SM, width=22, anchor="w").pack(side="left")
        self.settle_var = tk.StringVar(value=str(app.settings.get("settle", 0.12)))
        tk.Entry(row, textvariable=self.settle_var, width=8, bg=BG_INPUT,
                 fg=FG, insertbackground=FG, font=FONT_SM, relief="flat"
                 ).pack(side="left")
        tk.Label(row, text="  \u6162\u7684\u7a0b\u5f0f\u6f0f\u6293\u5b57\u5c31\u8abf\u5927",
                 bg=BG, fg=FG_DIM, font=FONT_SM).pack(side="left")

        self.audio_var = tk.BooleanVar(value=app.settings.get("download_audio", True))
        tk.Checkbutton(self, text="\u4e00\u4f75\u4e0b\u8f09\u767c\u97f3\u97f3\u6a94",
                       variable=self.audio_var, bg=BG, fg=FG, font=FONT_SM,
                       selectcolor=BG_INPUT, activebackground=BG,
                       activeforeground=ACCENT, anchor="w", bd=0,
                       highlightthickness=0).pack(fill="x", padx=14, pady=(6, 0))
        self.restore_var = tk.BooleanVar(
            value=app.settings.get("restore_clipboard", True))
        tk.Checkbutton(self, text="\u67e5\u5b8c\u628a\u526a\u8cbc\u7c3f\u9084\u539f",
                       variable=self.restore_var, bg=BG, fg=FG, font=FONT_SM,
                       selectcolor=BG_INPUT, activebackground=BG,
                       activeforeground=ACCENT, anchor="w", bd=0,
                       highlightthickness=0).pack(fill="x", padx=14)

        foot = tk.Frame(self, bg=BG)
        foot.pack(fill="x", padx=14, pady=12)
        tk.Button(foot, text="\u5132\u5b58", font=FONT, bg=ACCENT, fg="#1a1a1a",
                  bd=0, command=self.save).pack(side="right")
        tk.Button(foot, text="\u53d6\u6d88", font=FONT, bg=BG_SOFT, fg=FG_DIM,
                  bd=0, command=self.destroy).pack(side="right", padx=(0, 8))

    def save(self):
        s = self.app.settings
        for key, _label, _w in self.FIELDS:
            s[key] = self.vars[key].get().strip()
        s["tags"] = [t for t in self.tags_var.get().split() if t]
        try:
            s["settle"] = max(0.0, min(2.0, float(self.settle_var.get())))
        except ValueError:
            pass
        s["download_audio"] = bool(self.audio_var.get())
        s["restore_clipboard"] = bool(self.restore_var.get())
        try:
            config.save(s)
        except OSError as exc:
            messagebox.showerror("AnkiPop", "\u5132\u5b58\u5931\u6557\uff1a%s" % exc,
                                 parent=self)
            return
        self.app.apply_settings()
        self.destroy()


class App(object):
    def __init__(self):
        self.settings = config.load()
        self.popup = None
        self.added = 0

        self.root = tk.Tk()
        # 字型要在 root 之後、任何元件之前建立
        _init_fonts(self.root, float(self.settings.get("ui_scale", 1.0)))
        self.root.title("AnkiPop")
        self.root.configure(bg=BG)
        self.root.geometry("%dx%d" % (px(360), px(216)))
        self.root.minsize(px(330), px(200))
        self.root.attributes("-topmost",
                             bool(self.settings.get("always_on_top", True)))
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

        self.catcher = WordCatcher(
            on_word=self._word_from_hook,
            settle=self.settings.get("settle", 0.12),
            copy_timeout=self.settings.get("copy_timeout", 0.45),
            max_words=self.settings.get("max_words", 3),
            restore_clipboard=self.settings.get("restore_clipboard", True),
        )
        self._build()
        self.root.after(200, self._startup)

    # -- layout --------------------------------------------------------------
    def _build(self):
        head = tk.Frame(self.root, bg=BG)
        head.pack(fill="x", padx=14, pady=(12, 4))
        self.dot = tk.Label(head, text="\u25cf", bg=BG, fg=FG_DIM,
                            font=FONT_DOT)
        self.dot.pack(side="left")
        self.state_label = tk.Label(head, text="\u555f\u52d5\u4e2d\u2026", bg=BG,
                                    fg=FG, font=FONT)
        self.state_label.pack(side="left", padx=(6, 0))
        self.toggle_btn = tk.Button(head, text="\u66ab\u505c", font=FONT_SM,
                                    width=6, bg=BG_SOFT, fg=FG, bd=0,
                                    activebackground=BORDER,
                                    command=self.toggle)
        self.toggle_btn.pack(side="right")

        self.deck_label = tk.Label(self.root, text="", bg=BG, fg=FG_DIM,
                                   font=FONT_SM, anchor="w")
        self.deck_label.pack(fill="x", padx=14)

        self.count_label = tk.Label(self.root, text="", bg=BG, fg=FG_DIM,
                                    font=FONT_SM, anchor="w")
        self.count_label.pack(fill="x", padx=14, pady=(0, 6))

        row = tk.Frame(self.root, bg=BG)
        row.pack(fill="x", padx=14)
        self.manual = tk.Entry(row, bg=BG_INPUT, fg=FG, insertbackground=FG,
                               font=FONT, relief="flat")
        self.manual.pack(side="left", fill="x", expand=True, ipady=3)
        self.manual.bind("<Return>", lambda e: self.lookup_manual())
        tk.Button(row, text="\u67e5", font=FONT_SM, width=4, bg=ACCENT,
                  fg="#1a1a1a", bd=0, command=self.lookup_manual
                  ).pack(side="left", padx=(6, 0))

        self.hint = tk.Label(
            self.root,
            text="\u5728\u4efb\u4f55\u8996\u7a97\u96d9\u64ca\u4e00\u500b\u5b57\u5c31\u6703\u67e5",
            bg=BG, fg=FG_DIM, font=FONT_SM, anchor="w",
            wraplength=px(330), justify="left")
        self.hint.pack(fill="x", padx=14, pady=(8, 0))

        foot = tk.Frame(self.root, bg=BG)
        foot.pack(side="bottom", fill="x", padx=14, pady=10)
        tk.Button(foot, text="\u8a2d\u5b9a", font=FONT_SM, width=6, bg=BG_SOFT,
                  fg=FG, bd=0, activebackground=BORDER,
                  command=lambda: SettingsWindow(self)).pack(side="left")
        tk.Button(foot, text="\u96e2\u958b", font=FONT_SM, width=6, bg=BG_SOFT,
                  fg=FG_DIM, bd=0, activebackground=BORDER,
                  command=self.quit).pack(side="right")

        # 縮放：A- / 百分比 / A+
        zoom = tk.Frame(foot, bg=BG)
        zoom.pack(side="left", padx=(10, 0))
        tk.Button(zoom, text="A\u2212", font=FONT_SM, width=2, bg=BG_SOFT,
                  fg=FG, bd=0, activebackground=BORDER,
                  command=lambda: self.zoom(-SCALE_STEP)).pack(side="left")
        self.zoom_label = tk.Label(zoom, text="", bg=BG, fg=FG_DIM,
                                   font=FONT_SM, width=5)
        self.zoom_label.pack(side="left")
        tk.Button(zoom, text="A+", font=FONT_SM, width=2, bg=BG_SOFT,
                  fg=FG, bd=0, activebackground=BORDER,
                  command=lambda: self.zoom(SCALE_STEP)).pack(side="left")

        for seq in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
            self.root.bind_all(seq, lambda e: self.zoom(SCALE_STEP))
        for seq in ("<Control-minus>", "<Control-KP_Subtract>"):
            self.root.bind_all(seq, lambda e: self.zoom(-SCALE_STEP))
        self.root.bind_all("<Control-0>", lambda e: self.zoom(reset=True))

    # -- startup -------------------------------------------------------------
    def _startup(self):
        self.apply_settings()
        if not self.catcher.start():
            self.state_label.configure(text="\u9375\u5b50\u88dd\u4e0d\u4e0a", fg=BAD)
            self.hint.configure(
                text="Windows \u62d2\u7d55\u4e86\u6ed1\u9f20\u920d\u5b50\uff0c"
                     "\u96d9\u64ca\u6293\u5b57\u6c92\u8fa6\u6cd5\u7528\uff0c"
                     "\u4e0b\u9762\u7684\u624b\u52d5\u67e5\u8a62\u9084\u662f\u53ef\u4ee5\u3002",
                fg=BAD)
        else:
            self.catcher.enabled = bool(
                self.settings.get("listen_on_start", True))
        self._refresh()
        threading.Thread(target=self._check_anki, daemon=True).start()

    def _check_anki(self):
        try:
            problems = ankimod.Anki(self.settings).check()
        except ankimod.AnkiUnreachable as exc:
            msg, colour = str(exc), BAD
        except Exception as exc:
            msg, colour = str(exc), BAD
        else:
            if problems:
                msg, colour = "Anki\uff1a" + "\uff1b".join(problems), BAD
            else:
                return
        self.root.after(0, lambda: self.hint.configure(text=msg, fg=colour))

    def apply_settings(self):
        self.catcher.settle = self.settings.get("settle", 0.12)
        self.catcher.max_words = self.settings.get("max_words", 3)
        self.catcher.restore_clipboard = self.settings.get(
            "restore_clipboard", True)
        self.root.attributes("-topmost",
                             bool(self.settings.get("always_on_top", True)))
        self._refresh()

    def _refresh(self):
        listening = self.catcher.enabled
        self.dot.configure(fg=GOOD if listening else FG_DIM)
        self.state_label.configure(
            text="\u76e3\u807d\u4e2d" if listening else "\u5df2\u66ab\u505c",
            fg=FG if listening else FG_DIM)
        self.toggle_btn.configure(
            text="\u66ab\u505c" if listening else "\u958b\u59cb")
        self.deck_label.configure(
            text="\u724c\u7d44\uff1a%s" % self.settings.get("deck", ""))
        self.zoom_label.configure(text="%d%%" % round(SCALE * 100))
        key = (self.settings.get("mw_api_key") or "").strip()
        self.count_label.configure(
            text="\u672c\u6b21\u52a0\u5165 %d \u5f35%s"
                 % (self.added, "" if key
                    else "   \u00b7   \u6c92\u8a2d API key\uff0c\u6539\u722c\u7db2\u9801"))

    # -- actions -------------------------------------------------------------
    def toggle(self):
        self.catcher.enabled = not self.catcher.enabled
        self._refresh()

    def zoom(self, delta=0.0, reset=False):
        """\u653e\u5927\uff0f\u7e2e\u5c0f\u6574\u500b\u4ecb\u9762\u3002

        \u5b57\u578b\u662f\u5177\u540d\u7684\uff0c\u6240\u4ee5\u6539\u4e00\u6b21\u5c3a\u5bf8\u6240\u6709\u5143\u4ef6\u7acb\u523b\u8ddf\u8457\u8b8a\uff1b
        \u8996\u7a97\u672c\u8eab\u7684\u5c3a\u5bf8\u548c\u5e7e\u500b wraplength \u8981\u81ea\u5df1\u91cd\u7b97\u3002
        \u958b\u8457\u7684\u67e5\u8a62\u8996\u7a97\u76f4\u63a5\u95dc\u6389 \u2014\u2014 \u5b83\u88e1\u9762\u7684\u6372\u52d5\u5340\u9ad8\u5ea6\u662f\u5efa\u7acb\u6642
        \u5c31\u56fa\u5b9a\u7684\uff0c\u53ea\u63db\u5b57\u578b\u6703\u8b8a\u6210\u534a\u8abf\u597d\u7684\u6a23\u5b50\uff1b\u4e0b\u4e00\u6b21\u67e5\u8a62\u5c31\u662f\u65b0\u5c3a\u5bf8\u3002
        """
        before = SCALE
        after = set_scale(1.0 if reset else SCALE + delta)
        if after == before:
            return "break"
        self.settings["ui_scale"] = after
        self.root.geometry("%dx%d" % (px(360), px(216)))
        self.root.minsize(px(330), px(200))
        self.hint.configure(wraplength=px(330))
        if self.popup is not None:
            self.popup.close()
        self._refresh()
        try:
            config.save(self.settings)
        except OSError:
            pass            # \u5132\u5b58\u4e0d\u6210\u4e0d\u8a72\u640d\u5230\u756b\u9762
        return "break"

    def _word_from_hook(self, word, x, y):
        self.root.after(0, lambda: self.lookup(word, x, y))

    def lookup_manual(self):
        from .catcher import clean_selection
        word = clean_selection(self.manual.get(),
                               max_words=self.settings.get("max_words", 3))
        if not word:
            self.hint.configure(text="\u8f38\u5165\u7684\u4e0d\u50cf\u4e00\u500b\u5b57",
                                fg=BAD)
            return
        self.manual.delete(0, "end")
        x = self.root.winfo_rootx()
        y = self.root.winfo_rooty() + self.root.winfo_height()
        self.lookup(word, x, y)

    def lookup(self, word, x, y):
        if self.popup is not None:
            self.popup.close()
        popup = Popup(self, word, x, y)
        self.popup = popup
        threading.Thread(target=self._lookup_worker, args=(word, popup),
                         daemon=True).start()

    def _lookup_worker(self, word, popup):
        try:
            entries = mw.lookup(word, self.settings)
        except Exception as exc:
            self.root.after(0, lambda e=exc: popup.show_error(e))
            return
        self.root.after(0, lambda: popup.show_entries(entries))

    def note_added(self, word):
        self.added += 1
        self.hint.configure(text="\u5df2\u52a0\u5165\uff1a%s" % word, fg=GOOD)
        self._refresh()

    def quit(self):
        try:
            self.catcher.stop()
        finally:
            audio.cleanup()
            self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    App().run()
