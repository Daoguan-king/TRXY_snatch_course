#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公选课抢课器 —— 图形界面版（Tkinter，仅标准库）。

用法:
    python gui.py                 # 使用同目录 config.json
    python gui.py --config x.json # 使用其它配置文件

启动时先弹出 5 秒倒计时的免责声明窗口。
点「开始抢课」会在新的系统终端窗口（Windows 控制台）中运行 grab_console.py，
下方内置终端同步显示日志；系统终端支持自带的字体缩放。
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

import core
import disclaimer

APP_DIR = Path(__file__).resolve().parent

BG = "#1b1b1b"
PANEL = "#252526"
FIELD = "#2d2d30"
FG = "#d4d4d4"
MUTED = "#8a8a8a"
BORDER = "#3c3c3c"
TERM_BG = "#0c0c0c"

LOG_COLORS = {"+": "#00e676", "-": "#ff5555", "!": "#ffd740", "*": "#b0b0b0"}

UI_FONT_CANDIDATES = ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "TkDefaultFont")
TERM_FONT_CANDIDATES = ("Sarasa Mono SC", "Noto Sans Mono CJK SC Regular", "Cascadia Mono", "Consolas", "Courier New")

TAIL_LINE_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\] \[(.)\] (.*)$")


def load_config(path: Path) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


class App:
    def __init__(self, root: tk.Tk, config_path: Path):
        self.root = root
        self.config_path = config_path
        self.cfg = load_config(config_path)
        self.queue = queue.Queue()
        self.rows = []
        self.row_by_id = {}
        self.categories = []
        self.cat_name = {}
        self.rounds = []
        self.round_id_var = tk.StringVar(value=str(self.cfg.get("selection_round_id", "") or ""))
        self.selected_names = set()
        self._selection_initialized = False
        self._round_labels = []
        self.whitelist_cfg = [str(n) for n in (self.cfg.get("course_names") or [])]
        self.worker = None
        self.proc = None
        self.console_log = None
        self.tail_pos = 0
        self.tail_buf = b""
        self.stop_event = threading.Event()
        self.loading = False
        self.v_autoscroll = tk.BooleanVar(value=True)
        self.term_font_size = 11
        self.ui_family = "Microsoft YaHei UI"
        self.term_family = "Consolas"

        self._setup_fonts()
        self._build_style()
        self._build_ui()
        self._apply_config(self.cfg)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._poll)
        if self.v_token.get().strip() and self.v_student.get().strip():
            self.root.after(400, self._auto_validate)

    # ------------------------------------------------------------------ fonts / style
    def _setup_fonts(self):
        fams = set(tkfont.families(self.root))
        for name in UI_FONT_CANDIDATES:
            if name in fams:
                self.ui_family = name
                break
        for name in TERM_FONT_CANDIDATES:
            if name in fams:
                self.term_family = name
                break
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont", "TkIconFont"):
            try:
                tkfont.nametofont(name).configure(family=self.ui_family, size=11)
            except Exception:
                pass

    def _build_style(self):
        ui = self.ui_family
        self.root.configure(bg=BG)
        self.root.title("公选课抢课器")
        self.root.geometry("1300x980")
        self.root.minsize(1120, 860)
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("TButton", background=FIELD, foreground=FG, borderwidth=0, padding=(12, 6), font=(ui, 11))
        style.map("TButton", background=[("active", "#3e3e42"), ("disabled", "#2a2a2a")], foreground=[("disabled", "#666666")])
        style.configure("Accent.TButton", background="#0a84ff", foreground="#ffffff", borderwidth=0, padding=(16, 8), font=(ui, 12, "bold"))
        style.map("Accent.TButton", background=[("active", "#3394ff"), ("disabled", "#274a6e")])
        style.configure("Danger.TButton", background="#b33a3a", foreground="#ffffff", borderwidth=0, padding=(16, 8), font=(ui, 12, "bold"))
        style.map("Danger.TButton", background=[("active", "#cc4a4a"), ("disabled", "#4a2a2a")])
        style.configure("TEntry", fieldbackground=FIELD, foreground=FG, insertcolor=FG, borderwidth=0, font=(ui, 11))
        style.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=FG, arrowcolor=FG, font=(ui, 11))
        style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)])
        style.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=FG, rowheight=31, borderwidth=0, font=(ui, 11))
        style.configure("Treeview.Heading", background="#333337", foreground=FG, borderwidth=0, font=(ui, 11, "bold"))
        style.map("Treeview", background=[("selected", "#264f78")])

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        root = self.root
        ui = self.ui_family
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        root.rowconfigure(4, weight=1)

        # ① 选课信息
        sec1 = tk.Frame(root, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        sec1.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))
        tk.Label(sec1, text="① 选课信息（粘贴选课页地址栏 URL，自动识别学号 / 轮次 / Token）", bg=PANEL, fg="#ffffff", font=(ui, 12, "bold")).pack(anchor="w", padx=10, pady=(8, 2))

        row1 = tk.Frame(sec1, bg=PANEL)
        row1.pack(fill="x", padx=10, pady=(2, 4))
        self.v_url = tk.StringVar()
        url_entry = tk.Entry(row1, textvariable=self.v_url, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", bd=0, font=(ui, 11))
        url_entry.pack(side="left", fill="x", expand=True, ipady=5)
        ttk.Button(row1, text="解析 URL 并校验", command=self._on_parse_url).pack(side="left", padx=(8, 0))

        row2 = tk.Frame(sec1, bg=PANEL)
        row2.pack(fill="x", padx=10, pady=(2, 2))
        tk.Label(row2, text="学号", bg=PANEL, fg=MUTED, font=(ui, 11)).pack(side="left")
        self.v_student = tk.StringVar()
        tk.Entry(row2, textvariable=self.v_student, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", width=15, font=(ui, 11)).pack(side="left", padx=(4, 12), ipady=3)
        tk.Label(row2, text="轮次", bg=PANEL, fg=MUTED, font=(ui, 11)).pack(side="left")
        self.round_cb = ttk.Combobox(row2, state="readonly", width=60, font=(ui, 11))
        self.round_cb.pack(side="left", padx=(4, 12))
        self.round_cb.bind("<<ComboboxSelected>>", self._on_round_changed)
        tk.Label(row2, text="Token", bg=PANEL, fg=MUTED, font=(ui, 11)).pack(side="left")
        self.v_token = tk.StringVar()
        tk.Entry(row2, textvariable=self.v_token, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", width=30, font=(ui, 11)).pack(side="left", padx=(4, 0), ipady=3, fill="x", expand=True)

        self.lbl_round_info = tk.Label(sec1, text="尚未解析 URL", bg=PANEL, fg=FG, justify="left", anchor="w", font=(ui, 11))
        self.lbl_round_info.pack(fill="x", padx=10, pady=(4, 0))
        self.lbl_check = tk.Label(sec1, text="名单校验: —", bg=PANEL, fg=MUTED, justify="left", anchor="w", font=(ui, 11))
        self.lbl_check.pack(fill="x", padx=10, pady=(0, 8))

        # ② 课程列表
        sec2 = tk.Frame(root, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        sec2.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)
        top = tk.Frame(sec2, bg=PANEL)
        top.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(top, text="② 选择要抢的公选课（点击某一行勾选 / 取消）", bg=PANEL, fg="#ffffff", font=(ui, 12, "bold")).pack(side="left")
        ttk.Button(top, text="刷新列表", command=self._on_refresh_clicked).pack(side="right")
        self.v_only_avail = tk.BooleanVar(value=False)
        tk.Checkbutton(top, text="只看有余量", variable=self.v_only_avail, bg=PANEL, fg=FG, selectcolor=FIELD, activebackground=PANEL, activeforeground=FG, font=(ui, 11), command=self._render_courses).pack(side="right", padx=8)
        self.v_cat = tk.StringVar(value="全部类别")
        self.cat_combo = ttk.Combobox(top, textvariable=self.v_cat, values=["全部类别"], width=16, state="readonly", font=(ui, 11))
        self.cat_combo.bind("<<ComboboxSelected>>", lambda e: self._render_courses())
        self.cat_combo.pack(side="right", padx=4)
        self.v_search = tk.StringVar()
        self.v_search.trace_add("write", lambda *a: self._render_courses())
        tk.Entry(top, textvariable=self.v_search, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", width=18, font=(ui, 11)).pack(side="right", padx=4, ipady=4)
        tk.Label(top, text="搜索", bg=PANEL, fg=MUTED, font=(ui, 11)).pack(side="right")

        tbl = tk.Frame(sec2, bg=PANEL)
        tbl.pack(fill="both", expand=True, padx=10, pady=(4, 4))
        cols = ("sel", "name", "credit", "time", "teacher", "quota", "cat")
        headers = {"sel": "选", "name": "课程名", "credit": "学分", "time": "上课时间", "teacher": "教师", "quota": "名额（已选/容量）", "cat": "类别"}
        widths = {"sel": 42, "name": 300, "credit": 60, "time": 240, "teacher": 150, "quota": 160, "cat": 110}
        self.tree = ttk.Treeview(tbl, columns=cols, show="headings", height=10, selectmode="browse")
        for c in cols:
            self.tree.heading(c, text=headers[c])
            self.tree.column(c, width=widths[c], anchor="center" if c in ("sel", "credit") else "w", stretch=(c == "name"))
        vsb = ttk.Scrollbar(tbl, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self._on_tree_click)

        bar = tk.Frame(sec2, bg=PANEL)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(bar, text="勾选当前筛选结果", command=self._select_filtered).pack(side="left")
        ttk.Button(bar, text="只勾 2 学分课", command=self._select_two_credit).pack(side="left", padx=6)
        ttk.Button(bar, text="清空勾选", command=self._clear_selected).pack(side="left")
        self.lbl_count = tk.Label(bar, text="已勾选 0 门", bg=PANEL, fg=LOG_COLORS["+"], font=(ui, 11))
        self.lbl_count.pack(side="right")

        # ③ 设置
        sec3 = tk.Frame(root, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        sec3.grid(row=2, column=0, sticky="ew", padx=10, pady=5)
        tk.Label(sec3, text="③ 抢课设置", bg=PANEL, fg="#ffffff", font=(ui, 12, "bold")).grid(row=0, column=0, columnspan=8, sticky="w", padx=10, pady=(8, 0))
        self.v_interval = tk.StringVar()
        self.v_jitter = tk.StringVar()
        self.v_max_courses = tk.StringVar()
        self.v_strategy = tk.StringVar()
        self.v_timeout = tk.StringVar()
        self.v_conflict = tk.StringVar()
        self.v_deadline = tk.StringVar()
        self.v_base_url = tk.StringVar()
        self.v_log_file = tk.StringVar()
        self.v_verify_ssl = tk.BooleanVar()
        self.v_log_every_round = tk.BooleanVar()

        r = 1
        self._field(sec3, r, 0, "轮询间隔(秒)", self.v_interval, 8)
        self._field(sec3, r, 2, "随机抖动(秒)", self.v_jitter, 8)
        self._field(sec3, r, 4, "最多抢到(门)", self.v_max_courses, 8)
        self._field(sec3, r, 6, "选课策略", self.v_strategy, 16, kind="combo", values=list(core.STRATEGY_NAMES.values()))
        r += 1
        self._field(sec3, r, 0, "单次超时(秒)", self.v_timeout, 8)
        self._field(sec3, r, 2, "时间冲突跳过(秒)", self.v_conflict, 8)
        self._field(sec3, r, 4, "截止时间", self.v_deadline, 19)
        r += 1
        self._field(sec3, r, 0, "服务地址", self.v_base_url, 40)
        tk.Checkbutton(sec3, text="校验 HTTPS 证书", variable=self.v_verify_ssl, bg=PANEL, fg=FG, selectcolor=FIELD, activebackground=PANEL, activeforeground=FG, font=(ui, 11)).grid(row=r, column=4, sticky="w", padx=10, pady=3)
        tk.Checkbutton(sec3, text="每轮刷新日志", variable=self.v_log_every_round, bg=PANEL, fg=FG, selectcolor=FIELD, activebackground=PANEL, activeforeground=FG, font=(ui, 11)).grid(row=r, column=5, sticky="w", padx=10, pady=3)
        r += 1
        tk.Label(sec3, text="日志文件", bg=PANEL, fg=MUTED, font=(ui, 11)).grid(row=r, column=0, sticky="e", padx=(10, 4), pady=4)
        tk.Entry(sec3, textvariable=self.v_log_file, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", width=16, font=(ui, 11)).grid(row=r, column=1, sticky="w", pady=4, ipady=3)
        ttk.Button(sec3, text="保存设置", command=self._on_save_clicked).grid(row=r, column=2, sticky="w", padx=6, pady=4)
        tk.Label(sec3, text="提示：改设置后点「保存设置」；点「开始抢课」也会自动保存。", bg=PANEL, fg=MUTED, font=(ui, 10)).grid(row=r, column=3, columnspan=5, sticky="w", padx=6)
        for i in range(0, 8, 2):
            sec3.columnconfigure(i, weight=1)

        # 控制按钮
        ctl = tk.Frame(root, bg=BG)
        ctl.grid(row=3, column=0, sticky="ew", padx=10, pady=(4, 2))
        self.btn_start = ttk.Button(ctl, text="▶ 开始抢课", style="Accent.TButton", command=self._on_start)
        self.btn_start.pack(side="left")
        self.btn_stop = ttk.Button(ctl, text="■ 停止", style="Danger.TButton", command=self._on_stop, state="disabled")
        self.btn_stop.pack(side="left", padx=(8, 0))
        self.lbl_state = tk.Label(ctl, text="状态: 未开始", bg=BG, fg=MUTED, font=(ui, 11))
        self.lbl_state.pack(side="left", padx=12)

        # ④ 终端
        sec4 = tk.Frame(root, bg=TERM_BG, highlightbackground=BORDER, highlightthickness=1)
        sec4.grid(row=4, column=0, sticky="nsew", padx=10, pady=(2, 10))
        head = tk.Frame(sec4, bg="#1a1a1a")
        head.pack(fill="x")
        tk.Label(head, text="● ● ●   终端（开始抢课时会弹出系统终端窗口）", bg="#1a1a1a", fg="#8a8a8a", font=(self.term_family, 10)).pack(side="left", padx=8, pady=3)
        ttk.Button(head, text="清空终端", command=self._clear_term).pack(side="right", padx=4, pady=2)
        tk.Checkbutton(head, text="自动滚动", variable=self.v_autoscroll, bg="#1a1a1a", fg=FG, selectcolor=FIELD, activebackground="#1a1a1a", activeforeground=FG, font=(ui, 10)).pack(side="right", padx=8)
        tk.Label(head, text="Ctrl+滚轮缩放", bg="#1a1a1a", fg="#666666", font=(ui, 9)).pack(side="right", padx=4)
        self.term = tk.Text(sec4, bg=TERM_BG, fg="#d0d0d0", insertbackground="#d0d0d0", relief="flat", bd=0, font=(self.term_family, self.term_font_size), wrap="word", state="disabled", padx=8, pady=6)
        self.term.pack(fill="both", expand=True)
        self._configure_term_tags(self.term)
        self.term.bind("<Control-MouseWheel>", self._on_term_zoom)

    def _configure_term_tags(self, widget):
        widget.tag_configure("time", foreground="#7a7a7a")
        widget.tag_configure("+", foreground=LOG_COLORS["+"])
        widget.tag_configure("-", foreground=LOG_COLORS["-"])
        widget.tag_configure("!", foreground=LOG_COLORS["!"])
        widget.tag_configure("*", foreground=LOG_COLORS["*"])
        widget.tag_configure("msg", foreground="#d0d0d0")

    def _on_term_zoom(self, event):
        if getattr(event, "delta", 0) > 0:
            self.term_font_size = min(24, self.term_font_size + 1)
        else:
            self.term_font_size = max(8, self.term_font_size - 1)
        self.term.configure(font=(self.term_family, self.term_font_size))
        return "break"

    def _field(self, parent, row, col, label, var, width, kind="entry", values=None):
        ui = self.ui_family
        tk.Label(parent, text=label, bg=PANEL, fg=MUTED, font=(ui, 11)).grid(row=row, column=col, sticky="e", padx=(10, 4), pady=4)
        if kind == "combo":
            w = ttk.Combobox(parent, textvariable=var, values=values or [], width=width, state="readonly", font=(ui, 11))
        else:
            w = tk.Entry(parent, textvariable=var, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", width=width, font=(ui, 11))
        w.grid(row=row, column=col + 1, sticky="w", pady=4, ipady=3)
        return w

    # ------------------------------------------------------------------ config
    def _apply_config(self, cfg: dict):
        self.v_base_url.set(str(cfg.get("base_url", "https://www.gztrc.edu.cn:17230")))
        self.v_student.set(str(cfg.get("student_id", "")))
        self.v_token.set(str(cfg.get("access_token", "")))
        self.v_interval.set(str(cfg.get("interval_seconds", 2.0)))
        self.v_jitter.set(str(cfg.get("jitter_seconds", 0.3)))
        self.v_max_courses.set(str(cfg.get("max_courses", 4)))
        self.v_timeout.set(str(cfg.get("timeout_seconds", 15)))
        self.v_conflict.set(str(cfg.get("conflict_skip_seconds", 600)))
        self.v_deadline.set(str(cfg.get("deadline", "2026-12-31 23:59:59")))
        self.v_log_file.set(str(cfg.get("log_file", "grab.log")))
        self.v_verify_ssl.set(bool(cfg.get("verify_ssl", False)))
        self.v_log_every_round.set(bool(cfg.get("log_every_round", True)))
        strategy = str(cfg.get("strategy", core.STRATEGY_PREFER2))
        self.v_strategy.set(core.STRATEGY_NAMES.get(strategy, core.STRATEGY_NAMES[core.STRATEGY_PREFER2]))

    def _strategy_key(self) -> str:
        name = self.v_strategy.get()
        for key, value in core.STRATEGY_NAMES.items():
            if value == name:
                return key
        return core.STRATEGY_PREFER2

    def _collect_config_validated(self, for_grab: bool):
        token = self.v_token.get().strip()
        sid = self.v_student.get().strip()
        rid = self.round_id_var.get().strip()
        if for_grab:
            if not token or not sid or not rid:
                messagebox.showwarning("缺少信息", "请先粘贴选课页 URL 并点击「解析 URL 并校验」")
                return None
            if not self.selected_names:
                messagebox.showwarning("未选择课程", "请先在课程列表中勾选至少一门要抢的公选课")
                return None
        try:
            interval = float(self.v_interval.get())
            jitter = float(self.v_jitter.get())
            max_courses = int(self.v_max_courses.get())
            timeout = float(self.v_timeout.get())
            conflict = float(self.v_conflict.get())
            deadline_str = self.v_deadline.get().strip()
            core.parse_dt(deadline_str)
            if interval < 0.2 or jitter < 0 or max_courses < 1 or timeout <= 0 or conflict < 0:
                raise ValueError
        except Exception:
            messagebox.showwarning("设置无效", "请检查设置：轮询间隔≥0.2 秒、抖动≥0、最多门数为≥1 的整数、超时>0、冲突跳过≥0、截止时间格式 YYYY-MM-DD HH:MM:SS")
            return None
        names = [str(r.get("courseName")) for r in self.rows if str(r.get("courseName")) in self.selected_names]
        cfg = {
            "base_url": self.v_base_url.get().strip().rstrip("/"),
            "student_id": sid,
            "selection_round_id": rid,
            "access_token": token,
            "category_code": self.cfg.get("category_code", "02"),
            "category_name": self.cfg.get("category_name", "艺术审美"),
            "max_courses": max_courses,
            "strategy": self._strategy_key(),
            "interval_seconds": interval,
            "jitter_seconds": jitter,
            "timeout_seconds": timeout,
            "verify_ssl": bool(self.v_verify_ssl.get()),
            "conflict_skip_seconds": conflict,
            "deadline": deadline_str,
            "log_file": self.v_log_file.get().strip() or "grab.log",
            "log_every_round": bool(self.v_log_every_round.get()),
            "skip_disclaimer": bool(self.cfg.get("skip_disclaimer", False)),
            "course_names": names,
        }
        return cfg

    def _save_config(self, cfg: dict):
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        self.cfg = cfg
        self.whitelist_cfg = list(cfg.get("course_names") or [])

    def _on_save_clicked(self):
        cfg = self._collect_config_validated(for_grab=False)
        if cfg is None:
            return
        try:
            self._save_config(cfg)
        except Exception as exc:
            self._log("!", f"保存配置失败: {exc}")
            return
        self._log("+", f"设置已保存到 {self.config_path.name}")

    # ------------------------------------------------------------------ logging
    def _log(self, level: str, msg: str):
        self._append_log(level, msg)

    def _insert_term_line(self, ts: str, level: str, msg: str):
        if level not in LOG_COLORS:
            level = "*"
        self.term.configure(state="normal")
        self.term.insert("end", f"[{ts}] ", ("time",))
        self.term.insert("end", f"[{level}] ", (level,))
        self.term.insert("end", msg + "\n", ("msg",))
        if int(self.term.index("end-1c").split(".")[0]) > 3000:
            self.term.delete("1.0", "1000.0")
        if self.v_autoscroll.get():
            self.term.see("end")
        self.term.configure(state="disabled")

    def _append_log(self, level: str, msg: str):
        if level not in LOG_COLORS:
            level = "*"
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._insert_term_line(ts, level, msg)
        log_name = self.v_log_file.get().strip() if hasattr(self, "v_log_file") else ""
        if log_name:
            try:
                path = Path(log_name)
                if not path.is_absolute():
                    path = self.config_path.parent / path
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write(f"[{ts}] [{level}] {msg}\n")
            except Exception:
                pass

    def _append_tail_line(self, line: str):
        m = TAIL_LINE_RE.match(line)
        if m:
            self._insert_term_line(m.group(1), m.group(2), m.group(3))
        else:
            self._insert_term_line(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "*", line)

    def _drain_console_log(self):
        path = self.console_log
        if not path:
            return
        try:
            if not path.exists():
                return
            size = path.stat().st_size
            if size <= self.tail_pos:
                return
            with open(path, "rb") as fh:
                fh.seek(self.tail_pos)
                chunk = fh.read(size - self.tail_pos)
                self.tail_pos = fh.tell()
        except Exception:
            return
        self.tail_buf += chunk
        while b"\n" in self.tail_buf:
            raw, self.tail_buf = self.tail_buf.split(b"\n", 1)
            text = raw.decode("utf-8", errors="replace").rstrip("\r")
            if text.strip():
                self._append_tail_line(text)

    def _clear_term(self):
        self.term.configure(state="normal")
        self.term.delete("1.0", "end")
        self.term.configure(state="disabled")

    # ------------------------------------------------------------------ data
    def _on_parse_url(self):
        url = self.v_url.get().strip()
        try:
            info = core.parse_selection_url(url)
        except ValueError as exc:
            self._log("!", f"URL 解析失败: {exc}")
            messagebox.showwarning("URL 解析失败", str(exc))
            return
        self.v_student.set(info["student_id"])
        self.v_token.set(info["access_token"])
        if info["selection_round_id"]:
            self.round_id_var.set(info["selection_round_id"])
        extra = f"，轮次 {info['selection_round_id']}" if info["selection_round_id"] else "，未带 selectionRoundId（自动匹配当前轮次）"
        self._log("*", f"已从 URL 识别: 学号 {info['student_id']}，token 长度 {len(info['access_token'])}{extra}")
        self._load_data_async(with_rounds=True)

    def _auto_validate(self):
        self._log("*", "检测到已保存的选课信息，自动校验 token 并加载数据...")
        self._load_data_async(with_rounds=True)

    def _on_refresh_clicked(self):
        self._load_data_async(with_rounds=False)

    def _load_data_async(self, with_rounds: bool = False):
        if self.loading:
            return
        token = self.v_token.get().strip()
        sid = self.v_student.get().strip()
        rid = self.round_id_var.get().strip()
        base_url = self.v_base_url.get().strip().rstrip("/")
        if not base_url or not token or not sid:
            messagebox.showwarning("缺少信息", "请先粘贴选课页 URL 并点击「解析 URL 并校验」（URL 需包含 id 与 accessToken）")
            return
        try:
            timeout = float(self.v_timeout.get() or 15)
        except ValueError:
            timeout = 15.0
        verify_ssl = bool(self.v_verify_ssl.get())
        self.loading = True
        self.lbl_state.configure(text="状态: 正在查询教务系统…")
        self._log("*", "正在查询选课轮次与课程列表..." if with_rounds else "正在刷新课程列表...")
        threading.Thread(target=self._load_data_thread, args=(base_url, token, sid, rid, with_rounds, timeout, verify_ssl), daemon=True).start()

    def _load_data_thread(self, base_url, token, sid, rid, with_rounds, timeout, verify_ssl):
        try:
            api = core.Api(base_url, token, timeout=timeout, verify_ssl=verify_ssl)
            rounds = list(self.rounds)
            if with_rounds or not rounds:
                rounds = core.query_rounds(api)
                if not rid and rounds:
                    now_ms = time.time() * 1000
                    active = None
                    for r in rounds:
                        try:
                            if float(r.get("selectionRoundBeginDate")) <= now_ms <= float(r.get("selectionRoundEndDate")):
                                active = str(r.get("selectionRoundId"))
                                break
                        except (TypeError, ValueError):
                            pass
                    rid = active or str(rounds[0].get("selectionRoundId"))
            round_info = None
            for r in rounds:
                if str(r.get("selectionRoundId")) == str(rid):
                    round_info = r
                    break
            categories = core.fetch_categories(api)
            checkout = None
            rows = []
            chosen = []
            credits = 0.0
            if rid:
                checkout = core.list_checkout(api, rid, sid)
                rows, _ = core.fetch_list(api, rid, sid, 0, "")
                chosen_rows, _ = core.fetch_list(api, rid, sid, 1)
                chosen, credits = core.chosen_in_category(chosen_rows, "", None)
            self.queue.put(("data_loaded", {
                "rounds": rounds, "round_id": str(rid), "round_info": round_info,
                "categories": categories, "checkout": checkout, "rows": rows,
                "chosen": chosen, "chosen_credits": credits, "error": None,
            }))
        except core.TokenInvalid as exc:
            self.queue.put(("log", "-", f"token 校验失败: {exc}"))
            self.queue.put(("data_loaded", {"error": "token"}))
        except Exception as exc:
            self.queue.put(("log", "-", f"加载数据失败: {exc}"))
            self.queue.put(("data_loaded", {"error": str(exc)}))

    def _round_status(self, rinfo) -> str:
        try:
            now_ms = time.time() * 1000
            begin = float(rinfo.get("selectionRoundBeginDate"))
            end = float(rinfo.get("selectionRoundEndDate"))
            if now_ms < begin:
                return "未开始"
            if now_ms > end:
                return "已结束"
            return "进行中"
        except (TypeError, ValueError):
            return "未知"

    def _on_data_loaded(self, res: dict):
        self.loading = False
        if res.get("error"):
            self.lbl_state.configure(text="状态: token 无效，请重新粘贴 URL" if res.get("error") == "token" else "状态: 查询失败")
            return
        rounds = res.get("rounds") or []
        rid = str(res.get("round_id") or "")
        self.rounds = rounds
        self.round_id_var.set(rid)
        self._round_labels = [str(r.get("selectionRoundId")) for r in rounds]
        labels = [f"{r.get('selectionRoundName')}  [{r.get('selectionRoundBeginDateStr')} ~ {r.get('selectionRoundEndDateStr')}]" for r in rounds]
        self.round_cb.configure(values=labels)
        if rid in self._round_labels:
            self.round_cb.current(self._round_labels.index(rid))
        else:
            self.round_cb.set("")
        rinfo = res.get("round_info")
        if rinfo:
            self.lbl_round_info.configure(text=f"轮次: {rinfo.get('selectionRoundName')}    学期: {rinfo.get('semesterId')}\n选课时间: {rinfo.get('selectionRoundBeginDateStr')} ~ {rinfo.get('selectionRoundEndDateStr')}    状态: {self._round_status(rinfo)}")
            try:
                end_str = str(rinfo.get("selectionRoundEndDateStr"))
                core.parse_dt(end_str)
                self.v_deadline.set(end_str)
            except Exception:
                pass
        else:
            self.lbl_round_info.configure(text="未获取到轮次信息（请检查 selectionRoundId 是否正确）")
        self._log("+", "token 校验通过，轮次信息已加载")
        checkout = res.get("checkout")
        if checkout:
            data = checkout.get("data") or {}
            if checkout.get("code") == 200 and str(data.get("type")) == str(core.CHECKOUT_OK_TYPE):
                self.lbl_check.configure(text="名单校验: 通过，可以选课", fg=LOG_COLORS["+"])
                self._log("+", "名单校验通过，可以选课")
            else:
                msg = (data.get("message") if isinstance(data, dict) else "") or checkout.get("message") or "未知原因"
                self.lbl_check.configure(text=f"名单校验: 未通过（{msg}）", fg=LOG_COLORS["-"])
                self._log("-", f"名单校验未通过: {msg}")
        cats = res.get("categories") or []
        self.categories = cats
        self.cat_name = {str(c.get("dm")): str(c.get("mc")) for c in cats}
        values = ["全部类别"] + [f"{c.get('dm')} {c.get('mc')}" for c in cats]
        self.cat_combo.configure(values=values)
        if self.v_cat.get() not in values:
            self.v_cat.set("全部类别")
        self.rows = res.get("rows") or []
        self.row_by_id = {str(r.get("selectionRoundCourseId")): r for r in self.rows}
        if not self._selection_initialized:
            wl = {core.norm(core.NAME_ALIASES.get(n, n)) for n in self.whitelist_cfg}
            self.selected_names = {str(r.get("courseName")) for r in self.rows if core.norm(r.get("courseName")) in wl}
            self._selection_initialized = True
        else:
            present = {str(r.get("courseName")) for r in self.rows}
            self.selected_names &= present
        self._render_courses()
        chosen = res.get("chosen") or []
        self.lbl_state.configure(text=f"状态: 已加载 {len(self.rows)} 门公选课，已选 {len(chosen)} 门")
        self._log("*", f"课程列表已加载: {len(self.rows)} 门（类别 {len(cats)} 个）")
        if chosen:
            names = "、".join(f"{r.get('courseName')}({core.to_float(r.get('credit')):g}分)" for r in chosen)
            self._log("*", f"当前已选公选课 {len(chosen)} 门: {names}")

    def _on_round_changed(self, event=None):
        idx = self.round_cb.current()
        if idx < 0 or idx >= len(self._round_labels):
            return
        rid = self._round_labels[idx]
        self.round_id_var.set(rid)
        if idx < len(self.rounds):
            r = self.rounds[idx]
            self.lbl_round_info.configure(text=f"轮次: {r.get('selectionRoundName')}    学期: {r.get('semesterId')}\n选课时间: {r.get('selectionRoundBeginDateStr')} ~ {r.get('selectionRoundEndDateStr')}    状态: {self._round_status(r)}")
            end_str = str(r.get("selectionRoundEndDateStr") or "")
            try:
                core.parse_dt(end_str)
                self.v_deadline.set(end_str)
            except Exception:
                pass
        self._log("*", f"切换到轮次: {rid}")
        self._load_data_async(with_rounds=False)

    # ------------------------------------------------------------------ courses table
    def _filtered_rows(self):
        q = self.v_search.get().strip().lower()
        cat = self.v_cat.get()
        cat_dm = cat.split(" ", 1)[0] if cat and cat != "全部类别" else ""
        only_avail = bool(self.v_only_avail.get())
        out = []
        for row in self.rows:
            name = str(row.get("courseName") or "")
            teacher = str(row.get("teacherName") or "")
            if q and q not in name.lower() and q not in teacher.lower():
                continue
            if cat_dm and str(row.get("publicElectiveCourseTypeCode") or "") != cat_dm:
                continue
            free = int(row.get("volume") or 0) - int(row.get("alreadyChoose") or 0)
            if only_avail and free <= 0:
                continue
            out.append(row)
        return out

    def _render_courses(self):
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        for row in self._filtered_rows():
            rid = str(row.get("selectionRoundCourseId"))
            name = str(row.get("courseName") or "")
            credit = core.to_float(row.get("credit"))
            free = int(row.get("volume") or 0) - int(row.get("alreadyChoose") or 0)
            cat_code = str(row.get("publicElectiveCourseTypeCode") or "")
            values = (
                "☑" if name in self.selected_names else "☐",
                name,
                f"{credit:g}",
                str(row.get("classTimes") or ""),
                str(row.get("teacherName") or ""),
                f"{row.get('alreadyChoose')}/{row.get('volume')} (余{free})",
                self.cat_name.get(cat_code, cat_code),
            )
            self.tree.insert("", "end", iid=rid, values=values)
        self._update_count()

    def _update_count(self):
        chosen_rows = [r for r in self.rows if str(r.get("courseName")) in self.selected_names]
        credits = sum(core.to_float(r.get("credit")) for r in chosen_rows)
        two = sum(1 for r in chosen_rows if core.to_float(r.get("credit")) >= 2.0 - 1e-6)
        self.lbl_count.configure(text=f"已勾选 {len(chosen_rows)} 门（{credits:g} 学分，其中 2 学分 {two} 门）/ 列表共 {len(self.rows)} 门")

    def _on_tree_click(self, event):
        if self.tree.identify_region(event.x, event.y) not in ("cell", "tree"):
            return None
        iid = self.tree.identify_row(event.y)
        if not iid:
            return None
        row = self.row_by_id.get(iid)
        if not row:
            return None
        name = str(row.get("courseName") or "")
        if name in self.selected_names:
            self.selected_names.discard(name)
        else:
            self.selected_names.add(name)
        self.tree.set(iid, "sel", "☑" if name in self.selected_names else "☐")
        self._update_count()
        return "break"

    def _select_filtered(self):
        for iid in self.tree.get_children():
            row = self.row_by_id.get(iid)
            if row:
                self.selected_names.add(str(row.get("courseName") or ""))
        self._render_courses()

    def _select_two_credit(self):
        self.selected_names = set()
        for iid in self.tree.get_children():
            row = self.row_by_id.get(iid)
            if row and core.to_float(row.get("credit")) >= 2.0 - 1e-6:
                self.selected_names.add(str(row.get("courseName") or ""))
        self._render_courses()

    def _clear_selected(self):
        self.selected_names = set()
        self._render_courses()

    # ------------------------------------------------------------------ grab control
    def _on_start(self):
        if (self.worker and self.worker.is_alive()) or self.proc is not None:
            return
        cfg = self._collect_config_validated(for_grab=True)
        if cfg is None:
            return
        try:
            self._save_config(cfg)
            self._log("*", f"配置已保存到 {self.config_path.name}")
        except Exception as exc:
            self._log("!", f"保存配置失败（不影响本次运行）: {exc}")
        self.stop_event.clear()
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.lbl_state.configure(text="状态: 抢课运行中…")
        if os.name == "nt":
            self._start_in_console(cfg)
        else:
            self.worker = threading.Thread(target=self._grab_thread, args=(cfg,), daemon=True)
            self.worker.start()

    def _start_in_console(self, cfg: dict):
        run_cfg = dict(cfg)
        run_cfg["log_file"] = "gui_run.log"
        run_cfg_path = APP_DIR / "gui_run_config.json"
        try:
            with open(run_cfg_path, "w", encoding="utf-8") as fh:
                json.dump(run_cfg, fh, ensure_ascii=False, indent=2)
        except Exception as exc:
            self._log("!", f"写入运行配置失败: {exc}")
            self._on_grab_done(-1)
            return
        log_path = APP_DIR / "gui_run.log"
        try:
            log_path.unlink()
        except FileNotFoundError:
            pass
        except Exception:
            pass
        self.console_log = log_path
        self.tail_pos = 0
        self.tail_buf = b""
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        console_script = APP_DIR / "grab_console.py"
        cmd = [sys.executable, str(console_script), "--config", str(run_cfg_path), "--no-disclaimer"]
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(APP_DIR), creationflags=flags)
        except Exception as exc:
            self._log("-", f"启动系统终端失败: {exc}")
            self.console_log = None
            self._on_grab_done(-1)
            return
        self._log("*", "已在新弹出的系统终端窗口中运行抢课（Ctrl+滚轮缩放字体）；下方终端同步显示日志。")

    def _grab_thread(self, cfg: dict):
        try:
            code = core.run_grab(
                cfg,
                emit=lambda level, msg: self.queue.put(("log", level, msg)),
                stop_check=self.stop_event.is_set,
                wait_new_token=None,
            )
        except Exception as exc:
            self.queue.put(("log", "-", f"抢课线程异常: {exc!r}"))
            code = -1
        self.queue.put(("grab_done", code))

    def _on_stop(self):
        if self.proc is not None:
            try:
                self.proc.terminate()
            except Exception:
                pass
            self.lbl_state.configure(text="状态: 正在停止…")
            self.btn_stop.configure(state="disabled")
        elif self.worker and self.worker.is_alive():
            self.stop_event.set()
            self.lbl_state.configure(text="状态: 正在停止…")
            self.btn_stop.configure(state="disabled")

    def _check_proc(self):
        if self.proc is None:
            return
        code = self.proc.poll()
        if code is None:
            return
        self._drain_console_log()
        self.proc = None
        self.console_log = None
        self.tail_buf = b""
        self._on_grab_done(code)

    def _on_grab_done(self, code):
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        text = {0: "状态: 已结束", 2: "状态: token 失效，请重新粘贴 URL 解析", 3: "状态: 已停止"}.get(code, f"状态: 异常结束({code})")
        self.lbl_state.configure(text=text)
        self._load_data_async(with_rounds=False)

    # ------------------------------------------------------------------ queue / close
    def _poll(self):
        self._drain_console_log()
        try:
            while True:
                item = self.queue.get_nowait()
                kind = item[0]
                if kind == "log":
                    self._append_log(item[1], item[2])
                elif kind == "data_loaded":
                    self._on_data_loaded(item[1])
                elif kind == "grab_done":
                    self._on_grab_done(item[1])
        except queue.Empty:
            pass
        self._check_proc()
        self.root.after(100, self._poll)

    def _on_close(self):
        if self.proc is not None:
            if not messagebox.askyesno("退出", "抢课正在运行（系统终端窗口），确定要停止并退出吗？"):
                return
            try:
                self.proc.terminate()
            except Exception:
                pass
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno("退出", "抢课正在运行，确定要停止并退出吗？"):
                return
            self.stop_event.set()
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="公选课抢课器（图形界面版）")
    parser.add_argument("--config", default=None, help="配置文件路径（默认脚本同目录 config.json）")
    args = parser.parse_args()
    cfg_path = Path(args.config) if args.config else APP_DIR / "config.json"
    cfg = load_config(cfg_path)
    root = tk.Tk()
    root.withdraw()
    if disclaimer.should_show(cfg):
        disclaimer.show_gui(root)
    App(root, cfg_path)
    root.deiconify()
    root.lift()
    root.mainloop()


if __name__ == "__main__":
    main()
