<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="公选课抢课器：粘贴选课页 URL，自动识别学号 / 轮次 / Token，2 学分优先自动轮询抢课">
</p>

# 铜仁学院公选课抢课器（GUI + CLI）

针对铜仁学院（gztrc.edu.cn）教务系统「奕教务」H5 选课接口的公共选修课自动抢课工具，提供图形界面（Tkinter）与命令行两种用法，仅依赖 Python 标准库。

<p align="center">
  <img src="./assets/screenshots/gui.png" width="90%" alt="公选课抢课器 GUI 主界面：选课信息、公选课列表、抢课设置与内置终端">
</p>

## 快速开始

**环境要求**：Python 3.8+（Windows 官方安装包自带 tkinter；Linux 需 `sudo apt install python3-tk`），**无需 `pip install` 任何第三方库**。

下载或 clone 本仓库后，在项目目录运行：

```bash
python gui.py          # 图形界面（推荐）
python grab_course.py  # 命令行
```

Windows 下也可以直接双击 `run_gui.bat` / `run.bat`。

> 启动时会先弹出 5 秒倒计时的免责声明（全文见文末「免责声明」）：GUI 为模态窗口，倒计时结束前无法关闭，点「我已知悉」后进入；CLI 与系统终端会打印免责声明并倒计时 5 秒后继续。

## 如何获取教务系统链接

### ① 打开教务系统并登录

[教务系统登录页](https://www.gztrc.edu.cn:17230/yjw/pages/login/login.html)

![教务系统登录页](assets/screenshots/step-1-login.png)

### ② 点击「网上选课」

![首页的网上选课入口](assets/screenshots/step-2-home.png)

### ③ 复制地址栏链接（下面两种页面任选其一）

可以直接复制这个页面的地址栏链接，也可以点击红圈进入下一个页面：

![选课轮次页面，地址栏里带有 accessToken](assets/screenshots/step-3a-select-round.png)

进入后也可以复制这里的链接：

![选课列表页面，同样可复制地址栏链接](assets/screenshots/step-3b-course-list.png)

### ④ 粘贴到 GUI 并校验

把 URL 粘贴到下面红框位置，点击「解析 URL 并校验」：

![把 URL 粘贴到 GUI 顶部的输入框](assets/screenshots/step-4-paste-url.png)

## 图形界面用法

```bash
python gui.py                          # 或双击 run_gui.bat
python gui.py --config 其它配置.json     # 使用其它配置文件
```

1. **粘贴 URL**：把选课页地址栏的完整 URL（含 `id=` 与 `accessToken=`）粘到「① 选课信息」的输入框，点「解析 URL 并校验」。
   - 支持 `.../yjw/pages/course/student_choose_course.html?id=...&accessToken=...` 和 `.../select_list.html?id=...&selectionRoundId=...&accessToken=...` 两种页面。
   - URL 里没有 `selectionRoundId` 时，会自动匹配当前进行中的轮次（可在「轮次」下拉框切换）。
2. **确认轮次信息**：校验通过后会显示轮次名、学期、选课开始~结束时间、当前状态（进行中 / 未开始 / 已结束）以及名单校验结果。
3. **勾选要抢的课**：点「刷新列表」可重新拉取全部公选课；顶部可搜索课程名 / 教师、按类别筛选、只看有余量；**点击任意一行即可勾选 / 取消**（第一列 ☐ / ☑）。也可以用「只勾 2 学分课」「清空勾选」快速操作。首次加载会用配置文件里的 `course_names` 预勾选。
4. **调整设置**（③ 区域）：轮询间隔、随机抖动、最多抢到门数、选课策略、单次超时、时间冲突跳过秒数、截止时间、服务地址、校验 HTTPS 证书、每轮刷新日志、日志文件。改完点「保存设置」（点「开始抢课」时也会自动保存）。
5. **开始抢课**：点「▶ 开始抢课」，会**新弹出一个系统终端窗口**（黑色 Kali 风格彩色日志）进行抢课，主窗口下方终端同步显示同一份日志（每轮一行）。点「■ 停止」或关闭系统终端窗口即可停止。抢满 `max_courses` 门、到达截止时间或 token 失效时自动结束并给出汇总。

> **关于终端**：独立窗口调用的是 Windows 自带终端（Windows Terminal / 控制台），原生支持 Ctrl + 滚轮 / Ctrl + 加减号 缩放字体、复制与滚动。主窗口内置终端可以取消「自动滚动」方便向上翻日志，也支持 Ctrl + 滚轮缩放。

## 命令行用法

```bash
python grab_course.py                   # 按 config.json 开始抢课（先显示 5 秒免责声明倒计时）
python grab_course.py --dry-run         # 只查一遍课程余量，不提交选课
python grab_course.py --interval 1.5    # 临时改轮询间隔（秒）
python grab_course.py --strategy only2  # 临时改策略: prefer2 / only2 / any
python grab_course.py --config x.json   # 其它配置文件
```

系统终端版也可以单独运行：

```bash
python grab_console.py                  # 独立运行（显示 5 秒免责声明 + 彩色日志）
python grab_console.py --no-disclaimer --no-pause --config x.json   # 无免责声明、结束后不等回车
```

CLI 版在 token 失效时会每 10 秒重读 `config.json`，把新的 `access_token` 填进去即可自动续跑。

## 抢课策略与逻辑

| 策略 | 说明 |
| --- | --- |
| `prefer2`（默认） | 2 学分课优先 → 余量多 → 课程名；没有 2 学分课时 1 学分课也会抢（先占位，可手动退） |
| `only2` | 只抢 2 学分课 |
| `any` | 不限学分，余量多优先 |

- **停止条件**：已选目标课程门数 `>= max_courses`（默认 4 门）、到达截止时间、或手动停止。
- 每轮查可选列表：只挑 `alreadyChoose < volume`（有余量）且命中白名单（GUI 勾选）的课程提交选课，然后回查「已选」名单确认是否真的选上（不轻信接口返回 200）。
- 若提交选课返回“时间冲突”，该课程在 `conflict_skip_seconds`（默认 600 秒）内不再尝试；其他失败（已满 / 被抢 / 轮次限制）记录日志后继续。
- 网络错误 / 接口异常自动指数退避重试（上限 30 秒）。
- token 失效（接口返回 `53000505` 或 HTTP 401/403）：GUI 提示重新粘贴 URL 解析；CLI 等待 `config.json` 更新 token。

<details>
<summary>接口列表（使用「古老」教务系统，默认 https://www.gztrc.edu.cn:17230 ）</summary>

- `POST /api/elective/mobile/courseChooseList/queryCurrentSelectRoundInfo`：查轮次与起止时间
- `POST /api/elective/mobile/courseChooseList/listCheckout`：名单校验（`data.type == 6` 为可进入选课）
- `GET  /api/practice/mobile/practice/common/getCodeList/XTGL_GXKLB`：公选课类别表
- `POST /api/elective/mobile/courseChooseList/queryCourseAll`：查课程及余量（`studentChooseStatus=0` 可选 / `=1` 已选）
- `POST /api/elective/mobile/courseChoose/confirm`：提交选课

</details>

## config.json 字段

| 字段 | 说明 |
| --- | --- |
| `base_url` | 教务接口地址，默认 `https://www.gztrc.edu.cn:17230` |
| `student_id` | 学号（从 URL 的 `id=` 自动识别） |
| `selection_round_id` | 选课轮次 ID（从 URL 的 `selectionRoundId=` 自动识别，或在 GUI 下拉框选择） |
| `access_token` | 登录令牌（从 URL 的 `accessToken=` 自动识别） |
| `category_code` / `category_name` | 类别，默认 `02` / 艺术审美（仅 CLI 在未指定课程白名单时作为候选范围） |
| `max_courses` | 最多抢到几门后停止，默认 `4` |
| `strategy` | `prefer2`（2学分优先，默认）/ `only2`（只抢2学分）/ `any`（不限学分，余量优先） |
| `interval_seconds` | 轮询间隔（秒），默认 `2.0`，下限 0.2 |
| `jitter_seconds` | 每次间隔的随机抖动上限（秒），默认 `0.3` |
| `timeout_seconds` | 单次 HTTP 超时（秒），默认 15 |
| `verify_ssl` | 是否校验 HTTPS 证书，默认 `false`（学校证书链可能不完整） |
| `conflict_skip_seconds` | 遇到时间冲突后跳过该课程的秒数，默认 600 |
| `deadline` | 截止时间，默认 `2026-12-31 23:59:59`（实际取它与轮次结束时间中较早者） |
| `log_file` | 日志文件名，默认 `grab.log`（写在脚本同目录） |
| `log_every_round` | 是否每轮都输出进度日志，默认 `true` |
| `skip_disclaimer` | 隐藏开关：手动改为 `true` 可跳过启动时的 5 秒免责声明（GUI / CLI / 系统终端均生效，界面不提供该选项） |
| `course_names` | 课程白名单（GUI 勾选后写回；CLI 用；留空 = 类别内全部课程） |

> 课程名与教务系统实际名称不一致时，可用 `core.py` 里的 `NAME_ALIASES` 自动映射（例如 `笔尖上的艺术——书法基础与欣赏` → `笔尖上的艺术——书法基础与赏析`、`建立成为唱歌高手` → `教你成为歌唱高手`、`西方现代艺术鉴赏（吉林联盟）` → `西方现代艺术赏析（吉林联盟）`）。

## 终端日志格式

```
[2026-12-31 12:34:56] [*] 第42轮 | 可选 0/73 | 已选 1/4 门 (1.0 学分)
[2026-12-31 12:34:56] [+] 选课成功: 家具鉴赏（2.0学分） | 已选 2/4 门, 3.0 学分
[2026-12-31 12:34:56] [!] 该课程上课时间冲突，600 秒内不再尝试它
[2026-12-31 12:34:56] [-] 选课被拒绝: 该教学班人数已满，请重新选择！
```

颜色：`[+]` 绿（成功）、`[-]` 红（错误）、`[!]` 黄（警告）、`[*]` 灰（普通信息）。

## 实测记录（2026-2027-2 公共选修课轮次）

- 轮次：`2026-2027-2（公共选修课）`，`2026-12-30 08:00:00 ~ 2026-12-31 23:59:59`。
- 类别代码表 `XTGL_GXKLB`：`01` 哲学智慧、`02` 艺术审美、`03` 写作与沟通、`04` 科学精神、`05` 国际视野、`06` 四史教育、`07` 微专业。
- 全部公选课 73~74 门，其中「艺术审美」18 门（2 学分 7 门、1 学分 11 门）；实测时刻全部满员（50/50 或 100/100）。
- 选课确认接口实测返回：`{"code": 200, "data": "该教学班人数已满，请重新选择！"}` —— **code=200 时 data 可能是拒绝原因文本**；成功时为 `{"code": 200, "data": null}`。脚本始终以回查「已选」名单为准。
- 实测成功选到「插花艺术」（1 学分）。

## 常见问题

**accessToken 失效 / 换账号怎么办？**

- GUI：重新登录教务系统，进入选课页，复制新的 URL 粘贴回「① 选课信息」再点「解析 URL 并校验」。
- CLI：把新的 `access_token`（必要时 `student_id`、`selection_round_id`）填进 `config.json` 保存，运行中的脚本 10 秒内自动读取。
- `accessToken` 等同于账号凭证，**不要把 `config.json` 提交到 GitHub**（已写入 `.gitignore`）。

**关于新版教务系统（17232 端口）**

`https://gztrc.edu.cn:17232/#/jwxt/js/student/childServiceQuery/choose` 是新版 SPA，走另一套接口（`/api/elective/courseChoose/queryCommonElective`、`/api/elective/courseSelectionList/create`），需要浏览器登录 cookie 并带 `csrfToken = md5(时间戳 + "lyedu")` 请求头，未登录直接 401。本工具使用的是 17230 的老接口（同一套 `elective` 后端，带 accessToken 即可用）。若以后老系统停用，需要抓包获取新系统 cookie 后再适配。

## 免责声明

> 该脚本适用于铜仁学院教务系统的选课服务，可以全自动帮你抢课。
> 该脚本是完全免费且开源的， 如果你花钱了，那么说明你被骗了。
> 该脚本只能用于交流和学习，将不对任何负面情况负法律责任。
> 请不要与他人进行分享该脚本，请在下载后的24小时内删除该脚本。
>
> 为什么开发该脚本？
> 因为某些傻福乱选/多选课，让真正需要这门课程的人抢不到。
> 你只需要科学精神，哲学智慧，国际视野这三科一共修2个学分，艺术审美修2个学分，四史1分即可修满。
> 所以请不要乱抢课，将名额留给需要的人。前人种树后人乘凉才是对的。
>
> 抢课得看运气，别人不退你照样进不去。

## 注意事项

- 轮询间隔默认 2 秒（约 30 次/分钟）；不建议调到 1 秒以下长时间运行，请求过频可能被网关限流或判为异常，风险自负。
- 本工具只用于本人账号抢本人需要的公选课；请遵守学校的选课规定。
- 抢到后建议登录教务系统页面核对一次「已选」列表，确认课程和学分无误；不需要的课可手动退选。
