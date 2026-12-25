# 次元脉冲 · DIMENSION PULSE

> **2026-12-20 六站更新**　[本机入口](http://127.0.0.1:8776/) · [逐源审计](../deliverables/intel-suite-20261220/report.html) · [界面预览](../deliverables/intel-suite-20261220/preview.html)
>
> 配置 68 个来源，启用 68 个。本轮新增 10 个，包括ラノベニュースオンライン、The Beat · Manga、GAME Watch、Godot Engine · News、Manga Bookshelf、Blender Developers Blog、少年ジャンプ＋、indienova 独立游戏、4Gamers Taiwan、PlayStation.Blog 日本。榜单接口另行运行。订阅来源的 direct 控制网络连接方式，内容仍来自相同站点。
>
> 默认使用浅色报刊版式，可在页首切换深色。选择「信源体检」查看本站最近采集状态，按异常、新增、变更或停用筛选。文末旧版实测数字仅对应各自的测试时间。[界面维护说明](../tools/intel-suite/README.md)

> 类似「新闻脉冲」的 **ACGN 情报追踪聚合站**：聚合动画、漫画·轻小说、游戏、影视、产业·活动的中外直连一手信源，自动译成中文，按时间线汇成一条持续跳动的次元情报脉冲。

- 本机地址：<http://127.0.0.1:8776/>（仅监听回环，当前未接入 demo 网关/公网）
- 技术栈：**单 Python 进程（标准库）+ SQLite + 原生 JS**，无 npm、无构建步骤、无第三方数据库
- 项目目录：`<WORKSPACE>\agentworkplace3\acg-pulse`
- 独立运行，**不读写** `global-news-timeline`（新闻脉冲）的代码、数据库与配置

| 情报脉冲（首页） | 前沿雷达 |
|---|---|
| ![情报脉冲](docs/shots/final-index.png) | ![前沿雷达](docs/shots/final-radar.png) |
| **次元简报** | **信源矩阵** |
| ![次元简报](docs/shots/final-briefing.png) | ![信源矩阵](docs/shots/final-sources.png) |

---

## 1. 四个页面

| 路径 | 页面 | 内容 |
|---|---|---|
| `/` | **情报脉冲** | 三栏情报工作台：左侧筛选矩阵（时间窗 6h/24h/3d/7d、领域、16 类内容标签、语区、信源），中间中文优先的时间线情报流（原文对照、自动摘要翻译、实体标签、缩略图、按天分组、加载更多），右侧脉冲面板（窗口总量与环比、24h 脉冲曲线、领域构成、正在升温实体、活跃信源、今日放送） |
| `/radar.html` | **前沿雷达** | AniList 全球趋势动画 TOP15 / 趋势漫画·轻小说 TOP12；Bangumi 每周番剧放送表（7 天切换、评分/评分人数/排名）；Steam 国区热销 / 新品 / 即将推出 / 特惠 四榜 |
| `/briefing.html` | **次元简报** | 过去 24/48/72 小时分版简报（头条要闻 + 动画 / 漫画·轻小说 / 游戏 / 影视 / 产业活动 / 综合）；DeepSeek 生成「今日总览」（主线一句话 + 4–6 条看点 + 接下来关注，只依据已收录标题）；今日放送、Steam 热销、升温实体侧栏；支持打印 / 存 PDF |
| `/sources.html` | **信源矩阵** | 68 个信源的语区、语言、类型、刷新间隔、状态（OK / 304 / ERROR / 待抓取）、最近抓取、近 24h 产出、累计条数、最近错误；支持按语区筛选与「立即抓取全部信源」 |

交互细节：
- 顶栏搜索（`/` 聚焦、`Esc` 失焦），非首页搜索回车自动跳回首页情报流；搜索覆盖标题、中文译文、摘要、实体、信源名
- 点击升温实体、卡片内实体、右侧领域条 / 活跃信源 / 左侧筛选项，都会直接联动情报流筛选，URL 同步（可分享）
- 情报流每 90 秒静默刷新；「重要度」排序按官方公告 / 预告 / 定档 / 销量 / 商业 / 奖项等标签与实体密度加权
- 非中文卡片：标题在入库后自动批量译为中文；摘要仅对滚入视口的卡片按需翻译并写回缓存（Google 网页翻译 → DeepSeek → MyMemory 回退链）
- 移动端：筛选矩阵折叠为「展开筛选」按钮，无横向溢出

## 2. 信源（68 个 · RSS/Atom 直连，无聚合平台）

定义在 `config/sources.json`，字段：`id / name / publisher / url / homepage / lang / zone / hint / kind / region / refresh_minutes / max_items / enabled / direct`。

| 语区 | 数量 | 代表信源 |
|---|---|---|
| 日系 `jp` | 13 | アニメ！アニメ！、リスアニ！、声優グランプリ、4Gamer.net、電ファミニコゲーマー、AUTOMATON、Game*Spark、IGN Japan、インサイド |
| 欧美 `en` | 47 | Anime News Network、Anime Corner、MyAnimeList News、Anime Herald、Honey's Anime；Gematsu、Siliconera、Eurogamer、IGN、GameSpot、PC Gamer、RPS、Polygon、Kotaku、PlayStation Blog、Xbox Wire、Nintendo Life、Push Square、Steam News、GamesIndustry.biz、VGC、Game Developer、Destructoid、GamesRadar+、Game Rant、TheGamer、DualShockers；Variety（正刊/Film/TV）、Deadline、THR、Collider、/Film、IndieWire、TheWrap、Animation Magazine、Cartoon Brew、MovieWeb、FirstShowing、Screen Rant、Den of Geek、ComicBook |
| 中文 `cn` | 6 | 机核 GCORES、触乐、游研社、ACG17（直连，不走代理） |
| 韩系 `kr` | 2 | GameMeca、Ruliweb News |

实测说明：
- 国内 4 站 `direct:true` 直连；其余经本机代理 `http://127.0.0.1:7897`（`config/settings.json` 的 `proxy`）
- 每个信源带 `ETag / Last-Modified` 条件请求；调度器每 45 秒巡检一次，只抓到期的源；每源 15–30 分钟刷新一次；失败源下轮自动重试并记录 `last_error`
- 入库只保留最近 60 天、按 `max_items` 截断；按站点规范化 URL 去重（同一文章跨版块/栏目也只入库一次），`(source_id, 标题指纹)` 唯一约束防同源重复
- 未接入：X/Twitter、Telegram、Discord、YouTube（它们在新闻脉冲里由专门模块承载，本站在第一阶段先走纯 RSS 直连）

## 3. 分类 / 标签 / 实体（确定性规则，无随机）

代码在 `server/lexicon.py`、`server/classify.py`，`LEXICON_VERSION` 变更后启动时自动全量重分类（当前 v4）。

- **领域（单选）**：动画、漫画·轻小说、游戏、影视、产业·活动、综合。按多语言关键词加权 + 信源栏目先验 + `hint` 兜底；对含义明确的 IP 实体额外 +2 分（如标题出现 Jujutsu Kaisen 必归动画，不被 ComicBook 的影视先验抢走）
- **内容标签（多选，最多 6 个）**：预告·影像、定档·上映、官方公告、卡司·声优、制作·主创、评测·口碑、销量·票房、访谈、活动·联动、延期·变动、新作·续作、改编·动画化、平台·硬件、电竞、商业·资本、奖项
- **实体词典**：约 150 个规范实体（IP / 公司 / 展会奖项），中英日韩别名 600+ 条；模糊多栖 IP（宝可梦 / 蜘蛛侠 / Fate / 赛马娘 等）不做主领域加分；`文明 / 地铁 / 光环 / 命运` 等泛词不自动匹配，仅通过明确别名触发
- **重要度**：`1.0 + 标签数×0.35 + 实体数×0.45 + 信源类型加成 + 高价值标签×0.3`（官方源 +0.6，产业/资料库 +0.25，综合领域 −0.4）

## 4. 翻译与 AI

| 用途 | 主链路 | 回退 |
|---|---|---|
| 标题批量翻译（后台 worker，每 6 秒一轮、每轮最多 80 条、20 条/批） | DeepSeek `deepseek-chat`（JSON 批量，附 ACGN 通行译名表：电锯人 / 咒术回战 / 境界触发者 / 葬送的芙莉莲 / 我推的孩子…） | Google 网页翻译 gtx → DeepSeek 单条 → MyMemory |
| 摘要按需翻译（`GET /api/translate-summary?id=`，前端 IntersectionObserver 触发，并发 ≤3） | Google gtx（缓存命中优先） | DeepSeek 单条 → MyMemory |
| 次元简报「今日总览」（`POST /api/briefing/ai`，按 日期+窗口 缓存，可强制重生成） | DeepSeek `deepseek-chat` JSON 输出（lead / bullets / watch） | 无缓存时展示确定性分版简报 |

- 全部译后文本写入 SQLite `translations` 缓存（按 `sha1(原文):目标语言`），避免重复计费
- DeepSeek 凭据不落本项目：读取既有 `<WORKSPACE>\有声书阅读器\data\briefing.local.json`（`config/settings.json` → `ai.config_path`），日志/接口/前端均不回显密钥
- 边界：机器翻译与 AI 总览均可能有误，页面页脚与简报中已注明「请以原文为准」「未做事实核查」
- 实测：Google gtx 在并发 3 时很快触发 `429`，因此标题批量改用 DeepSeek（80 条/约 15 秒，1126 条非中文标题约 3 分钟补齐）；gtx 仅作摘要按需第一优先并保留冷却退避

## 5. 榜单数据（`server/radar.py`）

| 区块 | 接口 | 缓存 | 说明 |
|---|---|---|---|
| 趋势动画 / 漫画 | AniList GraphQL `TRENDING_DESC`（15 + 12） | 3 小时 | 封面、评分、热度、类型、季度、集数/卷数 |
| 番剧放送表 | Bangumi `https://api.bgm.tv/calendar`（7 天约 114 部） | 3 小时 | 每日按评分人数排序；图片 https 升级 |
| Steam 热榜 | `featuredcategories?cc=cn&l=schinese` | 3 小时 | 热销 / 新品 / 即将推出 / 特惠，人民币价格 |
| 封面图代理 | `GET /api/img?u=` | 内存 6 小时（≤400 张） | 仅白名单主机（Bangumi / AniList / Steam CDN），经代理抓取后同源输出，避免直连超时与混合内容 |

服务启动后 2 秒预热雷达；`POST /api/radar/refresh` 可手动触发，页面「刷新雷达数据」按钮轮询等待更新。

## 6. 目录结构

```text
<WORKSPACE>\agentworkplace3\acg-pulse\
├─ config\
│  ├─ settings.json        # 端口 8776、代理、刷新/翻译/雷达/AI 参数
│  └─ sources.json         # 68 个直连信源
├─ server\
│  ├─ app.py               # HTTP 服务 + 路由 + 静态文件 + 图片代理 + 后台线程
│  ├─ common.py            # 配置、时间、文本清洗、URL 规范化、RSS/Atom/RDF 容错解析、HTTP
│  ├─ db.py                # SQLite schema（sources / articles / translations / kv）
│  ├─ ingest.py            # 并发抓取、条件请求、入库、信源健康、重分类
│  ├─ classify.py          # 领域 / 标签 / 实体 / 重要度
│  ├─ lexicon.py           # 词表与实体词典
│  ├─ translate.py         # DeepSeek 批量 + gtx/MyMemory 回退 + 缓存 + worker
│  ├─ queries.py           # 文章筛选/分面、脉冲统计
│  ├─ briefing.py          # 简报构建 + AI 总览
│  └─ radar.py             # AniList / Bangumi / Steam
├─ web\
│  ├─ index.html / app.js        # 情报脉冲
│  ├─ radar.html / radar.js      # 前沿雷达
│  ├─ briefing.html / briefing.js# 次元简报
│  ├─ sources.html / sources.js  # 信源矩阵
│  ├─ styles.css / ui.js         # 共享样式与工具
│  └─ favicon.svg
├─ data\                   # acg.db（WAL）、server.log（滚动 3MB×4）——本地数据不入库
├─ scripts\                # 探测、冒烟、浏览器 E2E、维护脚本
├─ tests\test_core.py      # 20 个纯函数单测
├─ docs\shots\             # 截图
├─ run.bat / run-debug.bat
└─ README.md
```

## 7. 运行与运维

```powershell
# 启动（后台无控制台，日志写 data\server.log）
Start-Process "C:\py\pythonw.exe" -ArgumentList "-X","utf8","<WORKSPACE>\agentworkplace3\acg-pulse\server\app.py" -WorkingDirectory "<WORKSPACE>\agentworkplace3\acg-pulse" -WindowStyle Hidden

# 或双击 run.bat；需要实时控制台日志用 run-debug.bat

# 健康检查
Invoke-RestMethod http://127.0.0.1:8776/api/health

# 运行测试
cd <WORKSPACE>\agentworkplace3\acg-pulse
$env:PYTHONIOENCODING='utf-8'
C:\py\python.exe -X utf8 -m unittest tests.test_core -v
C:\py\python.exe -X utf8 scripts\smoke_test.py        # 47 项实时 API/静态/安全冒烟
C:\py\python.exe -X utf8 scripts\browser_test.py      # 46 项 Playwright(系统 Chrome) E2E
```

- 端口/主机/代理/刷新间隔/翻译批量/AI 开关均在 `config/settings.json`；也可用环境变量 `HOST` / `PORT` 临时覆盖；`ACG_NO_BACKGROUND=1` 关闭后台线程（仅 API）
- 首次启动建库并同步 `sources.json`；`lexicon_version` 变化时自动重分类
- 数据可随时重建：删除 `data\acg.db*` 后重启，会自动重新抓取已启用的信源并重新翻译

## 8. HTTP API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 服务状态、总文章数、最近抓取时间、抓取锁状态 |
| GET | `/api/articles` | 参数 `window=6h/24h/72h/7d`、`category`、`tag`、`zone=jp/en/cn/kr`、`source`、`q`、`sort=latest/hot`、`limit(≤100)`、`offset`；返回 `items` + `total` + `facets`（领域/标签/语区/语言/信源计数） |
| GET | `/api/pulse` | 参数 `window`；返回窗口总量、环比、分领域计数、24 个本地小时桶、升温/降温实体、标签、语区、活跃信源、中文覆盖率、信源健康、头部条目 |
| GET | `/api/radar` | AniList 趋势动画/漫画、Bangumi 一周放送、Steam 四榜、`updated_at`、`errors` |
| POST | `/api/radar/refresh` | 仅本机；后台强制刷新雷达 |
| GET | `/api/briefing` | 参数 `window`；返回分版简报、头条、统计、今日放送、Steam 热销、已缓存的 AI 总览 |
| POST | `/api/briefing/ai` | 仅本机；参数 `window`、`force=1`；生成/重生成 DeepSeek 今日总览 |
| GET | `/api/ingest/status` | 抓取锁 + 最近一轮抓取摘要 |
| POST | `/api/refresh` | 仅本机；后台强制抓取全部启用信源（条件请求，304 计入 `sources_304`） |
| GET | `/api/sources` | 信源列表 + 汇总（total / enabled / ok / error / pending） |
| GET | `/api/translate-summary?id=` | 按需翻译单条摘要并缓存 |
| GET | `/api/img?u=` | 白名单封面图代理（Bangumi / AniList / Steam） |

安全：默认只监听 `127.0.0.1`；`POST /api/refresh`、`POST /api/briefing/ai`、`POST /api/radar/refresh` 校验来源为本机；响应头含 CSP（`default-src 'self'; script-src 'self'`，无内联脚本/事件）、`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: no-referrer`；前端所有外部文本经 `esc()` 转义，链接强制 http(s)，静态文件防目录穿越。

## 9. 验收记录（2026-12-20）

| 检查 | 结果 |
|---|---|
| `tests.test_core` | 20/20 OK（RSS/Atom/RDF 解析、坏实体容错、URL 规范化、日期、分类、标签、实体、重要度） |
| `scripts/smoke_test.py` | 47/47 PASS（健康、筛选、搜索、分页排序、脉冲、雷达、简报、DeepSeek 总览、信源 58/58 在线、静态页、CSP、路径穿越、404、手动刷新） |
| `scripts/browser_test.py`（Playwright + 系统 Chrome，1600×1100 与 390×844） | 46/46 PASS（首页筛选/标签/搜索/排序/实体联动/加载更多/7 天窗口/摘要懒翻译/刷新按钮；雷达 15+12 卡片、周三切换、Steam 新品切换、封面加载与搜索跳转；简报 AI 缓存与重生成、48h 切换；信源 58 行/语区筛选；移动端无横向溢出/筛选折叠展开/筛选生效；无 JS 报错） |
| 实测数据（12:30 本地） | 文章 1207 条（归档 60 天内入库）；24h 445 条；58/58 信源 OK；24h 中文标题覆盖 100%（440/440）；标题翻译 pending 0；雷达 anime 15 / manga 12 / Bangumi 114 / Steam 四榜；简报 AI 生成约 2.2 秒 |
| 已知限制 | ① 仅 RSS 直连，未接 X/Telegram/Discord/YouTube；② 部分信源封面图被站点防盗链或未提供，卡片会不显示缩略图；③ 翻译与 AI 总览为机器生成，可能有误；④ 未做公网发布与开机自启；⑤ 未做账号/多用户 |

## 10. 回退

- 停止服务：结束监听 8776 的 `pythonw.exe`（先确认命令行包含 `acg-pulse\server\app.py`）

---

## 11. 资源聚合（6 源 · 625 条 · 分页 · 定时调度，2026-12-25 第五轮）

- 页面：<http://127.0.0.1:8776/resources.html>（导航「资源」；625 条 / 141 作品 / 6 来源；每页 20 个作品，共 8 页）
- 来源与条数：dmhy 200、mikan 100、acgrip 150（`rss_pages: 5`）、nyaa 75、acgnx 50、kisssub 50；定义在 `config/resource_sources.json`（`direct: false` 走本机代理；根字段 `schedule_minutes: 60`）
- 代码：`server/resources/`（`adapters/{dmhy,mikan,acgrip,nyaa,acgnx,kisssub}.py`、`normalize.py`、`works.py`、`queries.py`、`service.py`）
- 标题归一：OpenCC 繁简字表；括号链/引号/花括号/搬运标题清洗；`config/resource_aliases.json` 中英别名表；同 bgm_id 合并；每轮按来源裁剪到最新 N 条并清理孤儿作品
- Bangumi 匹配：121/141 作品有元数据
- 调度：服务内 `resource-scheduler` 线程每 60 分钟刷新一次；`data\resources_refresh.lock` 文件锁防止服务调度与 CLI 刷新重叠；`QuietThreadingHTTPServer.allow_reuse_address = False` 防止双实例同时监听
- 表：`resource_sources` / `works` / `resources`（与现有 `articles` 隔离，现有 68 个信源与四个页面未动）
- API：`GET /api/resources`（limit 上限 1000）、`GET /api/works/<id>`、`GET /api/resource-sources`、`POST /api/resources/refresh`（仅本机）
- 刷新：`C:\py\python.exe -X utf8 scripts\refresh_resources.py`（一轮约 145 秒）；日志：`data\resources_refresh.log`
- 测试：`tests.test_resources`（18 项）、`tests.test_core`（20 项）；Playwright 复核 20 作品/页、8 页、6 源筛选、搜索、0 JS 报错
- 备份：`backups\resources-r2..r5-20261225\`、`data\acg.db.bak-resources-r{2,3,4,5}-20261225`
- 回退：恢复对应备份；删除 `server/resources/`、`config/resource_sources.json`、`config/resource_aliases.json`、`web/resources.{html,js,css}`、`scripts/refresh_resources.py`、`tests/test_resources.py`；移除 `app.py` 里的 `_resource_scheduler_loop` 线程与 `allow_reuse_address = False`
