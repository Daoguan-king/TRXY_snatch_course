#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""共享核心：广文艺教务系统（奕教务 legacy 接口）选课查询与抢课逻辑。

被 grab_course.py（命令行）与 gui.py（图形界面）共同使用，仅依赖 Python 标准库。
"""
from __future__ import annotations

import json
import random
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime
from urllib.parse import parse_qs, urlparse

API_ROUND = "/api/elective/mobile/courseChooseList/queryCurrentSelectRoundInfo"
API_LIST = "/api/elective/mobile/courseChooseList/queryCourseAll"
API_CONFIRM = "/api/elective/mobile/courseChoose/confirm"
API_CATEGORIES = "/api/practice/mobile/practice/common/getCodeList/XTGL_GXKLB"
API_LIST_CHECKOUT = "/api/elective/mobile/courseChooseList/listCheckout"

CODE_TOKEN_INVALID = 53000505
CHECKOUT_OK_TYPE = 6

# 用户给出的课程名与教务系统实际名称不一致时的别名（同义名可在此追加）
NAME_ALIASES = {
    "笔尖上的艺术——书法基础与欣赏": "笔尖上的艺术——书法基础与赏析",
    "建立成为唱歌高手": "教你成为歌唱高手",
    "西方现代艺术鉴赏（吉林联盟）": "西方现代艺术赏析（吉林联盟）",
}

STRATEGY_PREFER2 = "prefer2"   # 2 学分优先，没有 2 学分就抢 1 学分
STRATEGY_ONLY2 = "only2"       # 只抢 2 学分课
STRATEGY_ANY = "any"           # 不限学分，余量多的优先

STRATEGY_NAMES = {
    STRATEGY_PREFER2: "2学分优先",
    STRATEGY_ONLY2: "只抢2学分",
    STRATEGY_ANY: "不限学分（余量优先）",
}


def norm(name) -> str:
    """去掉空白和标点，便于课程名比对。"""
    return "".join(
        ch for ch in (name or "").strip().lower()
        if ch.isalnum() or "\u4e00" <= ch <= "\u9fff"
    )


def parse_dt(text: str) -> datetime:
    return datetime.strptime(str(text).strip(), "%Y-%m-%d %H:%M:%S")


def to_float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


class ApiError(Exception):
    def __init__(self, message: str, payload=None):
        super().__init__(message)
        self.payload = payload


class TokenInvalid(ApiError):
    pass


class Api:
    """教务接口客户端（urllib，直连/环境代理自动回退）。"""

    def __init__(self, base_url: str, token: str, timeout: float = 15.0, verify_ssl: bool = False):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.ctx = ssl.create_default_context()
        if not verify_ssl:
            self.ctx.check_hostname = False
            self.ctx.verify_mode = ssl.CERT_NONE
        self._direct_opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=self.ctx),
        )
        self._env_opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=self.ctx),
        )
        self._opener = self._direct_opener

    def _open(self, req):
        try:
            return self._opener.open(req, timeout=self.timeout)
        except urllib.error.HTTPError:
            raise
        except (urllib.error.URLError, OSError):
            other = self._env_opener if self._opener is self._direct_opener else self._direct_opener
            resp = other.open(req, timeout=self.timeout)
            self._opener = other
            return resp

    def _request(self, method: str, path: str, payload=None):
        url = self.base_url + path
        data = None
        headers = {
            "accessToken": self.token,
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
            ),
        }
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json;charset=UTF-8"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self._open(req) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                body = json.loads(raw.decode("utf-8", errors="replace"))
            except Exception:
                body = None
            code = body.get("code") if isinstance(body, dict) else None
            if exc.code in (401, 403) or code == CODE_TOKEN_INVALID:
                raise TokenInvalid(f"HTTP {exc.code} 登录失效", body)
            msg = body.get("message") if isinstance(body, dict) else raw[:200]
            raise ApiError(f"HTTP {exc.code}: {msg}", body)
        try:
            body = json.loads(raw.decode("utf-8", errors="replace"))
        except Exception:
            raise ApiError(f"响应不是 JSON: {raw[:200]!r}")
        if isinstance(body, dict) and body.get("code") == CODE_TOKEN_INVALID:
            raise TokenInvalid("登录已失效(53000505)", body)
        return body

    def post(self, path: str, payload=None):
        return self._request("POST", path, {} if payload is None else payload)

    def get(self, path: str):
        return self._request("GET", path)


def parse_selection_url(url: str) -> dict:
    """从选课页 URL 中提取 学号(id) / 选课轮次(selectionRoundId) / accessToken。

    支持两种页面：
      .../student_choose_course.html?id=学号&accessToken=...
      .../select_list.html?id=学号&selectionRoundId=轮次&accessToken=...
    也允许只粘贴带查询串的片段。缺 accessToken 或 id 时抛 ValueError。
    """
    text = (url or "").strip()
    if not text:
        raise ValueError("URL 为空")
    start = text.find("http")
    if start > 0:
        text = text[start:]
    parsed = urlparse(text)
    params = parse_qs(parsed.query)
    low = {k.lower(): v[0] for k, v in params.items() if v}
    token = low.get("accesstoken", "").strip()
    student_id = (low.get("id", "") or low.get("studentid", "")).strip()
    round_id = (low.get("selectionroundid", "") or low.get("roundid", "")).strip()
    if not token:
        raise ValueError("URL 中没有找到 accessToken，请复制登录后的选课页地址栏完整 URL")
    if not student_id:
        raise ValueError("URL 中没有找到 id（学号）")
    return {"student_id": student_id, "selection_round_id": round_id, "access_token": token}


def query_rounds(api: Api) -> list:
    resp = api.post(API_ROUND, {})
    data = resp.get("data")
    return data if isinstance(data, list) else []


def query_round(api: Api, round_id: str):
    for item in query_rounds(api):
        if str(item.get("selectionRoundId")) == str(round_id):
            return item
    return None


def fetch_categories(api: Api) -> list:
    """公选课类别列表: [{"dm": "01", "mc": "哲学智慧"}, ...]"""
    resp = api.get(API_CATEGORIES)
    data = resp.get("data")
    return data if isinstance(data, list) else []


def list_checkout(api: Api, round_id: str, student_id: str) -> dict:
    """名单校验：data.type == 6 表示可以进入选课。"""
    return api.post(API_LIST_CHECKOUT, {"studentId": student_id, "selectionRoundId": round_id})


def fetch_list(api: Api, round_id: str, student_id: str, status: int, category: str = ""):
    """查课程列表。status=0 可选（未选），status=1 已选。category 为空表示全部公选课。"""
    payload = {
        "selectionRoundId": round_id,
        "studentId": student_id,
        "studentChooseStatus": status,
        "pageNo": 1,
        "pageSize": 200,
    }
    if status == 0:
        payload["publicElectiveCourseTypeCode"] = category
        payload["courseName"] = ""
    resp = api.post(API_LIST, payload)
    data = resp.get("data") or {}
    rows = data.get("rows") or []
    return rows, resp


def chosen_in_category(rows, category: str = "", wl_norm=None):
    """统计「目标课程」的已选情况。给了白名单按名称过滤，否则按类别过滤。"""
    picked = []
    credits = 0.0
    for row in rows:
        name = norm(row.get("courseName"))
        if wl_norm:
            if name not in wl_norm:
                continue
        elif category:
            ctype = row.get("publicElectiveCourseTypeCode")
            if ctype not in (None, "") and str(ctype) != str(category):
                continue
        picked.append(row)
        credits += to_float(row.get("credit"))
    return picked, round(credits, 3)


def choose_candidates(rows, wl_norm, skip_until, now, strategy: str = STRATEGY_PREFER2):
    """挑有余量、未选、命中白名单的课程并排序。

    prefer2 / only2: 2 学分优先，其次余量多；any: 余量多优先。
    白名单为空时不按名称过滤（即所选类别内全部课程）。
    """
    pool = []
    for row in rows:
        if wl_norm and norm(row.get("courseName")) not in wl_norm:
            continue
        if int(row.get("studentChoose") or 0) == 1:
            continue
        rid = str(row.get("selectionRoundCourseId"))
        if skip_until.get(rid, 0.0) > now:
            continue
        volume = int(row.get("volume") or 0)
        already = int(row.get("alreadyChoose") or 0)
        free = volume - already
        if free <= 0:
            continue
        credit = to_float(row.get("credit"))
        if credit <= 0:
            continue
        if strategy == STRATEGY_ONLY2 and credit < 2.0 - 1e-6:
            continue
        pool.append((row, credit, free))
    if strategy == STRATEGY_ANY:
        pool.sort(key=lambda item: (-item[2], -item[1], str(item[0].get("courseName"))))
    else:
        pool.sort(key=lambda item: (-item[1], -item[2], str(item[0].get("courseName"))))
    return pool


def confirm_course(api: Api, row, round_id: str, student_id: str):
    payload = {
        "selectionRoundCourseId": str(row.get("selectionRoundCourseId")),
        "courseSelectionRounds": round_id,
        "selectionRoundId": round_id,
        "studentId": student_id,
        "teachingClassId": str(row.get("teachingTaskId")),
        "semesterId": str(row.get("semester")),
        "volume": row.get("volume"),
    }
    return api.post(API_CONFIRM, payload)


def run_grab(cfg, emit, stop_check=None, wait_new_token=None):
    """执行抢课主循环。

    emit(level, message): level 取 "+" 成功 / "-" 错误 / "!" 警告 / "*" 普通信息
    stop_check(): 返回 True 时尽快停止
    wait_new_token(old_token): token 失效时调用；返回新 token 则继续，返回 None 则退出。
                              CLI 用它监视 config.json；GUI 传 None（提示重新粘贴 URL）。
    返回退出码: 0 正常结束/达到门数, 2 token 失效, 3 被手动停止
    """
    stop_check = stop_check or (lambda: False)
    base_url = str(cfg.get("base_url", "https://www.gztrc.edu.cn:17230")).rstrip("/")
    student_id = str(cfg.get("student_id", ""))
    round_id = str(cfg.get("selection_round_id", ""))
    category = str(cfg.get("category_code", "") or "")
    token = str(cfg.get("access_token", ""))
    max_courses = max(1, int(cfg.get("max_courses", 4)))
    strategy = str(cfg.get("strategy", STRATEGY_PREFER2))
    interval = max(0.2, float(cfg.get("interval_seconds", 2.0)))
    jitter = max(0.0, float(cfg.get("jitter_seconds", 0.3)))
    timeout = float(cfg.get("timeout_seconds", 15))
    verify_ssl = bool(cfg.get("verify_ssl", False))
    skip_seconds = float(cfg.get("conflict_skip_seconds", 600))
    log_every_round = bool(cfg.get("log_every_round", True))
    deadline = parse_dt(cfg.get("deadline", "2026-12-31 23:59:59")).timestamp()

    whitelist = [NAME_ALIASES.get(n, n) for n in (cfg.get("course_names") or [])]
    wl_norm = {norm(n) for n in whitelist if norm(n)}
    list_category = "" if wl_norm else category

    api = Api(base_url, token, timeout=timeout, verify_ssl=verify_ssl)

    def nap(seconds):
        """可被 stop_check 打断的 sleep；返回 False 表示被停止。"""
        end = time.time() + max(0.0, seconds)
        while True:
            if stop_check():
                return False
            left = end - time.time()
            if left <= 0:
                return not stop_check()
            time.sleep(min(0.2, left))

    emit("*", "===== 抢课启动 =====")
    emit("*", f"服务地址: {base_url}")
    emit("*", f"学号: {student_id}  选课轮次: {round_id}")
    emit("*", f"最多选 {max_courses} 门；策略: {STRATEGY_NAMES.get(strategy, strategy)}；轮询间隔 {interval}s ± {jitter}s")
    if wl_norm:
        emit("*", f"目标课程白名单: {len(wl_norm)} 门")
    else:
        emit("!", "未指定目标课程，将抢所选类别内所有有余量的课程")

    round_info = None
    try:
        round_info = query_round(api, round_id)
    except TokenInvalid as exc:
        emit("-", f"token 校验失败: {exc}")
        return 2
    except Exception as exc:
        emit("!", f"查询轮次信息失败: {exc}")

    begin_ts = 0.0
    if round_info:
        emit("*", f"轮次: {round_info.get('selectionRoundName')}  ({round_info.get('selectionRoundBeginDateStr')} ~ {round_info.get('selectionRoundEndDateStr')})")
        try:
            end_ms = float(round_info.get("selectionRoundEndDate"))
            if end_ms > 0:
                deadline = min(deadline, end_ms / 1000.0)
        except (TypeError, ValueError):
            pass
        try:
            begin_ms = float(round_info.get("selectionRoundBeginDate"))
            if begin_ms > 0:
                begin_ts = begin_ms / 1000.0
        except (TypeError, ValueError):
            pass
    else:
        emit("!", "未从接口获取到该轮次信息，将直接按配置的轮次与截止时间运行")
    emit("*", f"截止时间: {datetime.fromtimestamp(deadline):%Y-%m-%d %H:%M:%S}")

    chosen_credits = 0.0
    chosen_count = 0
    skip_until = {}
    fail_count = 0
    cycle = 0
    warned_missing = False
    checked_once = False
    picked = []
    last_heartbeat = 0.0

    def refresh_chosen():
        nonlocal chosen_credits, chosen_count
        rows, _ = fetch_list(api, round_id, student_id, 1)
        got, credits = chosen_in_category(rows, category, wl_norm)
        chosen_credits = credits
        chosen_count = len(got)
        return got, credits

    def finish(got):
        emit("+", f"已达停止条件：已选 {chosen_count}/{max_courses} 门，共 {chosen_credits} 学分。")
        for r in got:
            emit("*", f"  - {r.get('courseName')} | {to_float(r.get('credit'))}学分 | {r.get('teacherName')} | {r.get('classTimes')}")
        emit("*", "抢课结束。请登录教务系统核对已选结果，不需要的课程可手动退选。")

    while True:
        if stop_check():
            emit("!", "已手动停止。")
            return 3
        now = time.time()
        if now >= deadline:
            emit("*", "已到截止时间，退出。")
            try:
                got, _ = refresh_chosen()
                emit("*", f"最终已选 {chosen_count} 门，共 {chosen_credits} 学分。")
                for r in got:
                    emit("*", f"  - {r.get('courseName')} | {to_float(r.get('credit'))}学分 | {r.get('teacherName')} | {r.get('classTimes')}")
            except Exception:
                pass
            return 0
        if begin_ts and now < begin_ts:
            wait = min(begin_ts - now, 30.0)
            emit("*", f"选课轮次尚未开始，等待 {wait:.0f} 秒...")
            if not nap(wait):
                emit("!", "已手动停止。")
                return 3
            continue

        cycle += 1
        try:
            if not checked_once:
                picked, credits = refresh_chosen()
                checked_once = True
                emit("*", f"当前已选目标课程 {chosen_count}/{max_courses} 门，共 {credits} 学分")
                if chosen_count >= max_courses:
                    finish(picked)
                    return 0

            rows, _ = fetch_list(api, round_id, student_id, 0, list_category)

            if not warned_missing and wl_norm:
                names_in_cat = {norm(r.get("courseName")) for r in rows} | {norm(r.get("courseName")) for r in picked}
                missing = [n for n in whitelist if norm(n) not in names_in_cat]
                if missing:
                    emit("!", f"白名单中以下课程在系统中未找到: {missing}")
                warned_missing = bool(rows)

            if cycle % 5 == 0:
                picked, credits = refresh_chosen()

            if chosen_count >= max_courses:
                finish(picked)
                return 0

            avail = sum(1 for r in rows if int(r.get("volume") or 0) > int(r.get("alreadyChoose") or 0))
            if log_every_round or time.time() - last_heartbeat > 30:
                emit("*", f"第{cycle}轮 | 可选 {avail}/{len(rows)} | 已选 {chosen_count}/{max_courses} 门 ({chosen_credits} 学分)")
                last_heartbeat = time.time()

            candidates = choose_candidates(rows, wl_norm, skip_until, now, strategy)
            if not candidates:
                fail_count = 0
                if not nap(interval + random.uniform(0, jitter)):
                    emit("!", "已手动停止。")
                    return 3
                continue

            attempts = 0
            for row, credit, free in candidates:
                if attempts >= 3 or stop_check():
                    break
                attempts += 1
                name = row.get("courseName")
                emit("*", f"发现有余量: {name}（{credit}学分，余{free}，{row.get('teacherName')}，{row.get('classTimes')}），提交选课...")
                try:
                    resp = confirm_course(api, row, round_id, student_id)
                except TokenInvalid:
                    raise
                except ApiError as exc:
                    emit("-", f"提交选课请求失败: {exc}")
                    break
                code = resp.get("code")
                data = resp.get("data")
                msg = str(resp.get("message") or "")
                detail = ""
                if isinstance(data, str):
                    detail = data.strip()
                elif isinstance(data, dict):
                    detail = str(data.get("message") or "")
                if code != 200:
                    emit("-", f"选课未成功: code={code} message={msg or detail}")
                elif detail and "成功" not in detail:
                    emit("-", f"选课被拒绝: {detail}")
                else:
                    emit("*", "选课接口返回 200，核对已选名单...")
                text = detail + " " + msg
                if "冲突" in text:
                    skip_until[str(row.get("selectionRoundCourseId"))] = time.time() + skip_seconds
                    emit("!", f"该课程上课时间冲突，{int(skip_seconds)} 秒内不再尝试它")
                    continue
                try:
                    picked, credits = refresh_chosen()
                except TokenInvalid:
                    raise
                except Exception as exc:
                    emit("!", f"核对已选名单失败: {exc}")
                    picked = []
                if any(str(r.get("selectionRoundCourseId")) == str(row.get("selectionRoundCourseId")) for r in picked):
                    emit("+", f"选课成功: {name}（{credit}学分） | 已选 {chosen_count}/{max_courses} 门, {chosen_credits} 学分")
                    break
                if code != 200 or (detail and "成功" not in detail):
                    if any(k in text for k in ("轮次", "未开始", "已结束", "学分", "门数", "上限")):
                        break
                    continue
                emit("!", "已选名单中暂未出现该课程（可能延迟），下一轮重试。")
                break

            if chosen_count >= max_courses:
                finish(picked)
                return 0

            fail_count = 0
            if not nap(interval + random.uniform(0, jitter)):
                emit("!", "已手动停止。")
                return 3
        except TokenInvalid as exc:
            emit("-", f"token 已失效: {exc}")
            if wait_new_token is None:
                emit("-", "请重新登录教务系统，复制新的选课页 URL 到程序里重新解析。")
                return 2
            emit("!", "请把新的 accessToken 填到 config.json，程序会自动继续（每 10 秒检查一次）。")
            new_token = None
            while time.time() < deadline and not stop_check():
                if not nap(10):
                    break
                new_token = wait_new_token(api.token)
                if new_token:
                    break
            if stop_check():
                emit("!", "已手动停止。")
                return 3
            if not new_token:
                emit("-", "截止前未检测到新的 token，退出。")
                return 2
            emit("*", "检测到新的 accessToken，继续运行。")
            api = Api(base_url, new_token, timeout=timeout, verify_ssl=verify_ssl)
            continue
        except (ApiError, urllib.error.URLError, TimeoutError, OSError) as exc:
            fail_count += 1
            wait = min(interval * (2 ** min(fail_count, 5)), 30.0) + random.uniform(0, jitter)
            emit("-", f"请求异常({fail_count}): {exc}；{wait:.1f}s 后重试")
            if not nap(wait):
                emit("!", "已手动停止。")
                return 3
        except Exception as exc:
            fail_count += 1
            wait = min(interval * (2 ** min(fail_count, 5)), 30.0)
            emit("-", f"未知异常({fail_count}): {exc!r}；{wait:.1f}s 后重试")
            if not nap(wait):
                emit("!", "已手动停止。")
                return 3

