#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""免责声明：GUI / CLI 启动时展示，5 秒倒计时结束后才允许关闭。"""
"""你知道将 config.json 的 skip_disclaimer 改为 true 可以跳过免责吗？"""
from __future__ import annotations

import sys
import time

DISCLAIMER_TITLE = "免责声明"
COUNTDOWN_SECONDS = 5

DISCLAIMER_TEXT = """该脚本适用于铜仁学院教务系统的选课服务，可以全自动帮你抢课。
该脚本是完全免费且开源的， 如果你花钱了，那么说明你被骗了。
该脚本只能用于交流和学习，将不对任何负面情况负法律责任。
请不要与他人进行分享该脚本，请在下载后的24小时内删除该脚本。

为什么开发该脚本？
因为某些傻福乱选/多选课，让真正需要这门课程的人抢不到。
你只需要科学精神，哲学智慧，国际视野这三科一共修2个学分，艺术审美修2个学分，四史1分即可修满。
所以请不要乱抢课，将名额留给需要的人。前人种树后人乘凉才是对的。

抢课得看运气，别人不退你照样进不去。"""


def should_show(cfg) -> bool:
    """配置文件隐藏开关：skip_disclaimer 为 true 时不显示免责声明（仅手动改配置文件生效）。"""
    try:
        return not bool(cfg.get("skip_disclaimer", False))
    except Exception:
        return True


def show_cli(seconds: int = COUNTDOWN_SECONDS) -> None:
    """命令行版：打印免责声明并倒计时，倒计时结束前不继续。"""
    bar = "=" * 64
    print(bar)
    print("【" + DISCLAIMER_TITLE + "】")
    print(DISCLAIMER_TEXT)
    print(bar)
    left = max(0, int(seconds))
    while left > 0:
        sys.stdout.write(f"\r请仔细阅读以上声明，{left} 秒后自动继续...")
        sys.stdout.flush()
        time.sleep(1)
        left -= 1
    sys.stdout.write("\r" + " " * 60 + "\r")
    sys.stdout.flush()


def show_gui(root, seconds: int = COUNTDOWN_SECONDS) -> None:
    """图形界面版：模态窗口，倒计时结束后才允许关闭（按钮或标题栏 X）。"""
    import tkinter as tk
    from tkinter import font as tkfont

    ui_family = "Microsoft YaHei UI"
    try:
        if ui_family not in tkfont.families(root):
            ui_family = "TkDefaultFont"
    except Exception:
        pass

    top = tk.Toplevel(root)
    top.title(DISCLAIMER_TITLE)
    top.configure(bg="#161616")
    top.resizable(False, False)
    w, h = 800, 620
    try:
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        top.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
    except Exception:
        top.geometry(f"{w}x{h}")
    # 注意：不要 transient(root)——主窗口在显示免责声明时是 withdraw 状态，
    # transient 到已隐藏的父窗口会导致本窗口也变成 withdrawn 不可见。
    try:
        top.lift()
        top.focus_force()
        top.grab_set()
    except Exception:
        pass

    state = {"left": max(0, int(seconds)), "done": False}

    tk.Label(top, text="免责声明", bg="#161616", fg="#ffd740", font=(ui_family, 16, "bold")).pack(anchor="w", padx=26, pady=(18, 4))
    box = tk.Text(top, bg="#0f0f0f", fg="#e6e6e6", font=(ui_family, 12), relief="flat", wrap="word", padx=18, pady=14, height=12, insertbackground="#e6e6e6")
    box.pack(fill="both", expand=True, padx=26, pady=(6, 12))
    box.insert("1.0", DISCLAIMER_TEXT)
    box.configure(state="disabled")

    btn = tk.Button(top, text=f"我已知悉（{state['left']}）", state="disabled", font=(ui_family, 12, "bold"), bg="#2f2f2f", fg="#8a8a8a", disabledforeground="#777777", activebackground="#0a84ff", activeforeground="#ffffff", relief="flat", padx=24, pady=8, cursor="hand2")
    btn.pack(pady=(0, 8))
    tip = tk.Label(top, text="倒计时结束后才允许关闭本窗口", bg="#161616", fg="#8a8a8a", font=(ui_family, 10))
    tip.pack(pady=(0, 16))

    def close(_event=None):
        if not state["done"]:
            return
        try:
            top.grab_release()
        except Exception:
            pass
        try:
            top.destroy()
        except Exception:
            pass

    def block_close():
        if not state["done"]:
            try:
                top.bell()
            except Exception:
                pass

    def tick():
        state["left"] -= 1
        if state["left"] > 0:
            btn.configure(text=f"我已知悉（{state['left']}）")
            top.after(1000, tick)
        else:
            state["done"] = True
            btn.configure(text="我已知悉", state="normal", bg="#0a84ff", fg="#ffffff", disabledforeground="#ffffff")
            tip.configure(text="现在可以点击「我已知悉」或直接关闭本窗口", fg="#00e676")
            top.protocol("WM_DELETE_WINDOW", close)

    btn.configure(command=close)
    top.protocol("WM_DELETE_WINDOW", block_close)
    if state["left"] <= 0:
        state["done"] = True
        btn.configure(text="我已知悉", state="normal", bg="#0a84ff", fg="#ffffff")
        top.protocol("WM_DELETE_WINDOW", close)
    else:
        top.after(1000, tick)
    try:
        top.wait_window(top)
    except Exception:
        pass
