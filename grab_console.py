#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""系统控制台终端版（由 gui.py 以新的控制台窗口启动；也可单独运行）。

Kali 风格着色日志：绿色 [+] 成功、红色 [-] 错误、黄色 [!] 警告、灰色 [*] 普通信息。
直接使用 Windows 自带的终端窗口，支持系统终端的字体缩放（Ctrl + 滚轮 / Ctrl + +/-）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import core
import disclaimer

APP_DIR = Path(__file__).resolve().parent

GRAY = "\033[90m"
RESET = "\033[0m"
BOLD = "\033[1m"
COLOR = {"+": "\033[92m", "-": "\033[91m", "!": "\033[93m", "*": "\033[90m"}


def enable_ansi():
    """在 Windows 控制台开启 VT100 转义序列，设置窗口标题与编码。"""
    if os.name == "nt":
        try:
            os.system("")
        except Exception:
            pass
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW("公选课抢课器 - 终端")
        except Exception:
            pass


class ColorLogger:
    def __init__(self, path):
        self.fh = open(path, "a", encoding="utf-8") if path else None

    def __call__(self, level: str, msg: str):
        if level not in COLOR:
            level = "*"
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        plain = f"[{ts}] [{level}] {msg}"
        colored = f"{GRAY}[{ts}]{RESET} {COLOR[level]}[{level}]{RESET} {msg}"
        print(colored, flush=True)
        if self.fh:
            self.fh.write(plain + "\n")
            self.fh.flush()


def main() -> int:
    parser = argparse.ArgumentParser(description="公选课抢课器 — 系统终端版")
    parser.add_argument("--config", default=None, help="配置文件路径（默认同目录 config.json）")
    parser.add_argument("--no-disclaimer", action="store_true", help="不显示免责声明（由 GUI 启动时使用）")
    parser.add_argument("--no-pause", action="store_true", help="结束后不等待回车")
    args = parser.parse_args()

    enable_ansi()
    cfg_path = Path(args.config) if args.config else APP_DIR / "config.json"
    with open(cfg_path, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)

    if not args.no_disclaimer and disclaimer.should_show(cfg):
        disclaimer.show_cli()

    log_file = cfg.get("log_file", "grab.log")
    if log_file and not Path(log_file).is_absolute():
        log_file = str(cfg_path.parent / log_file)
    log = ColorLogger(log_file)

    print(f"{BOLD}公选课抢课器 — 系统终端{RESET}")
    print(f"{GRAY}提示：本窗口是系统终端，可用 Ctrl + 滚轮 / Ctrl + 加减号 缩放字体；关闭本窗口会停止抢课。{RESET}")
    print()
    code = 0
    try:
        code = core.run_grab(cfg, emit=log, stop_check=lambda: False, wait_new_token=None)
    except KeyboardInterrupt:
        log("!", "已手动停止（Ctrl+C）。")
    except Exception as exc:
        log("-", f"运行异常: {exc!r}")
        code = -1
    print()
    print(f"{GRAY}进程结束（退出码 {code}）。{RESET}")
    if not args.no_pause:
        try:
            input("按回车键关闭本终端窗口...")
        except Exception:
            pass
    return code


if __name__ == "__main__":
    sys.exit(main())
