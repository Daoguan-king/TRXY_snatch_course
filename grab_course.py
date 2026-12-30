#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公选课自动抢课脚本 —— 命令行版（奕教务 legacy 接口，端口 17230）。

用法:
    python grab_course.py                 # 按 config.json 运行，持续到截止时间或抢满 max_courses 门
    python grab_course.py --dry-run       # 只查询并打印当前课程余量，不提交选课
    python grab_course.py --interval 2.5  # 临时覆盖轮询间隔（秒）
    python grab_course.py --strategy only2  # 临时覆盖策略: prefer2 / only2 / any
    python grab_course.py --config x.json # 使用其它配置文件

图形界面版本见 gui.py（python gui.py）。仅使用 Python 标准库。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import core
import disclaimer


class Logger:
    def __init__(self, path):
        self.fh = open(path, "a", encoding="utf-8") if path else None

    def __call__(self, level: str, msg: str):
        line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] [{level}] {msg}"
        print(line, flush=True)
        if self.fh:
            self.fh.write(line + "\n")
            self.fh.flush()


def dry_run(api, cfg, log):
    round_id = str(cfg["selection_round_id"])
    student_id = str(cfg["student_id"])
    category = str(cfg.get("category_code", "") or "")
    max_courses = max(1, int(cfg.get("max_courses", 4)))
    whitelist = [core.NAME_ALIASES.get(n, n) for n in (cfg.get("course_names") or [])]
    wl_norm = {core.norm(n) for n in whitelist if core.norm(n)}
    list_category = "" if wl_norm else category

    try:
        rows, _ = core.fetch_list(api, round_id, student_id, 0, list_category)
    except core.TokenInvalid as exc:
        log("-", f"token 失效: {exc}")
        return 2
    except Exception as exc:
        log("-", f"查询失败: {exc}")
        return 1
    try:
        chosen_rows, _ = core.fetch_list(api, round_id, student_id, 1)
        picked, credits = core.chosen_in_category(chosen_rows, category, wl_norm)
    except Exception as exc:
        log("!", f"查询已选课程失败: {exc}")
        picked, credits = [], 0.0
    names = {core.norm(r.get("courseName")) for r in rows} | {core.norm(r.get("courseName")) for r in picked}
    missing = [n for n in whitelist if core.norm(n) not in names]
    log("*", f"【查询结果】可选中 {len(rows)} 门（已选 {len(picked)}/{max_courses} 门，{credits} 学分）:")
    for row in rows:
        credit = core.to_float(row.get("credit"))
        free = int(row.get("volume") or 0) - int(row.get("alreadyChoose") or 0)
        mark = "##" if (not wl_norm or core.norm(row.get("courseName")) in wl_norm) else "  "
        log("*", f"{mark} {row.get('courseName')} | {credit}学分 | 余量{free} ({row.get('alreadyChoose')}/{row.get('volume')}) | {row.get('teacherName')} | {row.get('classTimes')}")
    if missing:
        log("!", f"白名单中以下课程未在系统中找到: {missing}")
    log("*", f"已选目标课程 {len(picked)}/{max_courses} 门, 共 {credits} 学分")
    for row in picked:
        log("*", f"  - {row.get('courseName')} | {core.to_float(row.get('credit'))}学分 | {row.get('teacherName')} | {row.get('classTimes')}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="公选课自动抢课脚本（命令行版）")
    parser.add_argument("--config", default=None, help="配置文件路径（默认脚本同目录 config.json）")
    parser.add_argument("--interval", type=float, default=None, help="轮询间隔秒数（覆盖配置）")
    parser.add_argument("--strategy", default=None, choices=[core.STRATEGY_PREFER2, core.STRATEGY_ONLY2, core.STRATEGY_ANY], help="选课策略（覆盖配置）")
    parser.add_argument("--dry-run", action="store_true", help="只查询一次并打印余量，不提交选课")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    script_dir = Path(__file__).resolve().parent
    cfg_path = Path(args.config) if args.config else script_dir / "config.json"
    with open(cfg_path, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    if disclaimer.should_show(cfg):
        disclaimer.show_cli()
    if args.interval is not None:
        cfg["interval_seconds"] = args.interval
    if args.strategy is not None:
        cfg["strategy"] = args.strategy

    log_file = cfg.get("log_file", "grab.log")
    if log_file and not Path(log_file).is_absolute():
        log_file = str(script_dir / log_file)
    log = Logger(log_file)

    base_url = str(cfg.get("base_url", "https://www.gztrc.edu.cn:17230")).rstrip("/")
    round_id = str(cfg["selection_round_id"])
    student_id = str(cfg["student_id"])
    category = str(cfg.get("category_code", "") or "")
    max_courses = max(1, int(cfg.get("max_courses", 4)))
    strategy = str(cfg.get("strategy", core.STRATEGY_PREFER2))
    interval = max(0.2, float(cfg.get("interval_seconds", 2.0)))
    jitter = max(0.0, float(cfg.get("jitter_seconds", 0.3)))
    cfg["interval_seconds"] = interval
    cfg["strategy"] = strategy

    api = core.Api(
        base_url,
        str(cfg["access_token"]),
        timeout=float(cfg.get("timeout_seconds", 15)),
        verify_ssl=bool(cfg.get("verify_ssl", False)),
    )

    log("*", "=" * 60)
    log("*", "公选课自动抢课脚本（命令行版）启动")
    log("*", f"接口: {base_url}  学号: {student_id}  轮次: {round_id}")
    log("*", f"类别: {category or '全部'}  最多选 {max_courses} 门  策略: {core.STRATEGY_NAMES.get(strategy, strategy)}  轮询间隔: {interval}s ± {jitter}s")

    round_info = None
    try:
        round_info = core.query_round(api, round_id)
    except core.TokenInvalid as exc:
        log("-", f"选课轮次查询失败（token 可能失效）: {exc}")
    except Exception as exc:
        log("!", f"选课轮次查询异常: {exc}")
    if round_info:
        log("*", f"轮次: {round_info.get('selectionRoundName')}  时间: {round_info.get('selectionRoundBeginDateStr')} ~ {round_info.get('selectionRoundEndDateStr')}")
    else:
        log("!", "未获取到当前轮次信息，将直接使用 config.json 中的轮次 ID 与截止时间继续。")
    log("*", f"截止时间: {cfg.get('deadline', '2026-12-31 23:59:59')}")

    if args.dry_run:
        return dry_run(api, cfg, log)

    def wait_new_token(old_token: str):
        try:
            with open(cfg_path, "r", encoding="utf-8") as fh:
                new_cfg = json.load(fh)
            new_token = str(new_cfg.get("access_token", "")).strip()
            if new_token and new_token != old_token:
                return new_token
        except Exception:
            pass
        return None

    try:
        return core.run_grab(cfg, emit=log, stop_check=lambda: False, wait_new_token=wait_new_token)
    except KeyboardInterrupt:
        log("!", "已手动停止（Ctrl+C）。")
        return 0


if __name__ == "__main__":
    sys.exit(main())
