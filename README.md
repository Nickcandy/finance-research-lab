# finance-research-lab

一个面向个人投资研究和 AI Agent 作品集展示的 Event-driven A 股研究工具。目标产品主动发现新闻、公告和行情异动，把多个来源聚合成市场事件，再拆解产业链和供给卡点、发现 A 股候选，并通过 tools 校验证据，最终生成可复盘的 Markdown 研究报告。

当前代码已实现 URL 手动研究入口和下游证据流程。URL 后续继续作为事件的 `source_url` 和单事件深挖入口，但不再是产品主输入。

## 目标

`finance-research-lab` 解决六个问题：

1. **事件发现**：主动拉取近期新闻、公告和行情异动，识别值得研究的热点。
2. **事件聚合**：把描述同一事件的多个来源去重、聚类，并保留全部来源。
3. **产业链拆解**：分析谁付钱、谁收钱、影响路径，以及难扩产、难替代的供给卡点。
4. **A股候选发现**：从事件和产业链卡点出发发现可能受影响的 A 股，不把 watchlist 当作候选边界。
5. **工具校验与报告输出**：通过 tools 校验公司、代码、主营和证据，生成 Markdown 研究报告。
6. **Agent 工程展示**：用 workflow、tools、structured output、fallback 和 agent steps 展示一个可解释的 AI Agent 雏形。

核心原则：

- 只输出研究辅助和观察框架，不直接给确定性买卖结论。
- 每条判断保留来源、规则和验证点。
- LLM 负责提出假设和解释，tools 负责校验事实，workflow 负责记录过程。
- `watchlist` 只是个人上下文、排序和复盘线索，不限制系统输出股票范围。
- 先做小而完整的本地工具，后续再扩展 A 股数据源、行情指标和回测。

## 目标 MVP

```text
新闻源 / 公司公告 / 行情异动
→ NewsItem 标准化
→ MarketEvent 去重与聚合
→ 热点事件排序
→ 产业链层级与供给卡点
→ A股候选发现
→ 公告 / 财报 / 行情证据核验
→ reports/daily-radar.md
```

## 当前已实现路径

主动事件发现主入口：

```text
同花顺最近 24 小时新闻
→ NewsItem
→ MarketEvent 聚类
→ 全量 Claim / EvidenceLedger / ImpactAssessment
→ AnalysisRouter 分配 Pro / Flash / deterministic
→ 重要事件使用 AkShare 公司证据 + BaoStock / AkShare 行情校验
→ Snapshot v2.3 + Markdown + point-in-time 归档
```

URL 手动深挖辅助入口：

```text
输入：
- data/watchlist.example.csv：个人关注股票上下文
- 一条或多条可直接访问的静态 HTML 新闻 URL

处理：
- 抓取新闻标题、来源、发布时间和正文
- 读取 watchlist 作为个人上下文
- 生成新闻追源卡片
- 根据 LLM 或规则做事件理解、产业链拆解和股票影响映射
- 输出 Markdown 报告

输出：
- reports/*.md
```

当前实现已经包含无 URL 的 `daily-radar` 主入口，以及 `trace-news`、`radar` 和 `research-agent`
三个 URL 手动研究入口。当前链路会处理同花顺最近 24 小时的全部可研究新闻，完成事件聚类、Claim
提取、证据账本、影响评分、分层分析、A 股候选发现和证据校验，并输出固定 Markdown 日报和
`DailyRadarSnapshot v2.3`。

系统会把只描述个股涨跌、涨跌停、成交额或市值且没有原因的新闻标记为“纯行情播报”：它仍保留在
`/events`，但标记为 `not_applicable`。`/today` 展示重大事件、重点股票、高影响待核验、
Watchlist 风险和评分 breakdown；正负影响不会被合成净分。这些结果用于安排研究优先级，不是收益预测
或买入建议。

## 项目结构

```text
finance-research-lab/
  data/                         # 示例 watchlist / 后续本地数据缓存
  reports/                      # 生成的 Markdown 报告和 JSON 快照
  web/                          # React 今日雷达前端
  src/finance_research_lab/
    cli.py                      # 命令行入口
    models.py                   # 核心数据结构和 Agent-ready ResearchReport schema
    agent_models.py             # Agent run / step / tool result 数据结构
    tools.py                    # Agent 可调用工具封装
    workflow.py                 # 代码控制的 Agent v0 工作流
    event_sources.py            # 主动事件源
    event_clustering.py         # 确定性事件聚类与热点排序
    company_profiles.py         # 免费公司资料同步与本地缓存
    value_chains.py             # 确定性产业链节点和上下游映射
    daily_radar_report.py       # Event-driven 日报生成
    news_fetcher.py             # 静态 HTML 新闻抓取和正文提取
    news_trace.py               # 热点新闻追源逻辑
    report.py                   # Markdown 报告生成
  prompts/                      # Agent prompt 和输出约束
  tests/                        # 单元测试
```

## 快速开始

需要 Python 3.11 及以上（项目用 3.12，见 `.python-version`）。推荐用 [uv](https://docs.astral.sh/uv/) 安装 Python 和建环境：

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e '.[akshare,baostock,dev]'
pytest
```

本地 LLM key 放在 `.env`，不要提交真实 key：

```env
LLM_API_KEY=your_api_key_here
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=https://api.openai.com/v1
LLM_RESPONSE_FORMAT=json_schema
LLM_TIMEOUT_SECONDS=60
LLM_USAGE_STORE=data/agent_runs.sqlite3
```

`trace-news` 会优先尝试用兼容 OpenAI Chat Completions 的 Structured Outputs 生成严格的 `ResearchReport`。如果没有配置 key、LLM 请求失败、模型拒答、返回 JSON 解析失败或 schema 校验失败，会自动回退到本地规则 fallback，仍然生成 Markdown 报告。

`LLM_BASE_URL` 可以填写任意兼容 OpenAI Chat Completions 的服务地址；代码会请求 `{LLM_BASE_URL}/chat/completions`。不配置时默认使用 OpenAI 官方地址。

`LLM_RESPONSE_FORMAT` 控制结构化输出请求格式：

- `json_schema`：默认值，用于支持 OpenAI JSON Schema Structured Outputs 的服务。
- `json_object`：用于 DeepSeek 这类支持 JSON Output 但不支持 OpenAI `json_schema` 请求格式的服务。

所有 CLI 与网页按需分析发出的真实 LLM 请求都会写入 `LLM_USAGE_STORE`。CLI 和生成的
Markdown 报告会显示本次运行与上海自然日累计的 token 和已计价费用。当前阶段只记录、不阻止请求；
无法识别单价的模型仍可运行，但会标记为“费用不完整”。账本不保存 Prompt、模型输出或 API Key。

DeepSeek 示例：

```env
LLM_API_KEY=your_deepseek_key_here
LLM_MODEL=deepseek-v4-pro
LLM_BASE_URL=https://api.deepseek.com
LLM_RESPONSE_FORMAT=json_object
LLM_TIMEOUT_SECONDS=90
```

Structured Outputs 只能约束返回结构，不能保证投资结论正确；报告仍然只用于研究辅助，需要人工复核证据和风险。

## 命令示例

分批填充本地 A 股公司语义库。默认处理 100 只，重复执行直到输出 `pending=0`：

```bash
finance-lab sync-company-profiles \
  --universe data/a_share_universe.csv \
  --cache data/company_profile_cache \
  --output data/a_share_universe.csv
```

也可以运行全量续跑脚本。它每批处理 100 只，任一批失败时立即停止，否则持续到 `pending=0`：

```bash
./scripts/sync-company-profiles-all.sh
```

也可以只同步指定股票：

```bash
finance-lab sync-company-profiles \
  --symbols 300308.SZ 001309.SZ 920000.BJ
```

同步过程仅使用 BaoStock 与 AkShare，按股票原子缓存行业、主营、产品和主营构成；失败后重新执行即可
续跑。新闻分析仍只读取本地 `a_share_universe.csv`，不会在请求链路实时抓公司资料。免费网页源可能因
限流或字段变化暂时不可用，此时保留已有成功缓存并显式报告失败。

生成真实日报和前端 JSON 快照：

```bash
finance-lab daily-radar \
  --output reports/daily-radar.md \
  --json-output reports/daily-radar.json
```

启动本地 API（日报读取 + 单事件按需分析）：

```bash
finance-lab serve --host 127.0.0.1 --port 8000
```

前端打包后可以直接由 Python 服务提供，只跑一个进程（部署到服务器也用这种方式，详见
[`docs/deployment.md`](docs/deployment.md)）：

```bash
(cd web && corepack pnpm build)
finance-lab serve --static-dir web/dist --schedule 08:30,20:00
```

- `--schedule`：按北京时间定时自动生成日报；`--schedule-weekdays-only` 仅工作日。
- 环境变量 `FRL_ACCESS_PASSWORD`：设置后网页需要密码登录，所有写操作和 LLM 调用都受保护。
- 观察池保存在 `data/watchlist.csv`（首次使用时从 `watchlist.example.csv` 复制），不会再改动示例文件。
- 每次成功生成的日报归档到 `reports/history/`，在「运行记录」页回看，并显示近 30 天 LLM 花费。

本地 API 同时提供日报生成和观察池管理：

```text
POST   /api/radars/generate
GET    /api/radars/current
POST   /api/radars/current/cancel
GET    /api/radars/history
GET    /api/radars/history/{run_id}
GET    /api/usage?days=30
GET    /api/schedule
POST   /api/auth/login
GET    /api/watchlist
GET    /api/stocks/search?q=中际
POST   /api/watchlist
DELETE /api/watchlist/{symbol}
```

日报生成接口立即返回 HTTP 202，并在后台串行执行。`/api/radars/current` 提供当前阶段、
完成数量、已拉取新闻和部分事件结果；重复生成请求复用同一个 run。失败、取消或服务重启后，
再次调用生成接口会使用固定时间窗口和已保存的 Claim checkpoint 继续运行。只有完整成功的
run 才会原子替换 `reports/daily-radar.json`。

前端 `/watchlist` 支持按股票代码或名称搜索、加入和删除。新增 A 股会从本地
`data/a_share_universe.csv` 自动补齐名称、行业和主题；观察池只影响提醒与研究排序，
不限制事件候选范围。

另开一个终端启动前端：

```bash
cd web
corepack pnpm install
corepack pnpm dev
```

访问 `http://127.0.0.1:5173/today` 查看全量事件评分与重点影响榜，访问 `http://127.0.0.1:5173/events`
浏览最近 24 小时全部聚类事件。事件详情页可以后台生成单事件报告，并通过 Markdown 接口查看结果。
Vite 会把 `/api` 转发到本地 Python 服务；刷新按钮只重新读取最新成功快照。可通过
`http://127.0.0.1:8000/api/health` 检查 API 和快照是否可用。

同花顺新闻缓存保存最新 `(published_at, item_id)` 游标。新 run 从游标前 10 分钟开始重叠
抓取并去重，合并为固定的最近 24 小时输入；中断 run 续跑时不会把中断后的新新闻加入原窗口。

`daily-radar` 会对全部可研究事件生成 Claim、证据账本、影响评分和分析路由；只有
`critical / verify_first / high` 进入 Pro 深度分析，其余走 Flash 或规则摘要。运行同时写入
`DailyRadarSnapshot v2.3`、完整 event catalog、单事件分析产物和按 run ID / scoring version
隔离的 point-in-time 归档。纯行情播报保留在事件目录，但标记为 `not_applicable`。

每个“事件—股票—方向”同时输出市场反应周期和基本面兑现周期，包含即时、短期、中期、长期、
结构性或待验证分类、预计区间、周期置信度、依据和失效条件。周期只用于研究与复盘，不改变当前
影响分公式和 Pro / Flash 路由，也不表示股价会在整个区间内持续上涨或下跌。

生成最近 24 小时的 Event-driven 日报：

```bash
finance-lab daily-radar \
  --event-cache data/event_cache/ths \
  --output reports/daily-radar.md \
  --json-output reports/daily-radar.json
```

生成一份示例热点追源报告：

```bash
finance-lab trace-news \
  --url "https://example.com/news/article" \
  --watchlist data/watchlist.example.csv \
  --output reports/demo-news-trace.md
```

也可以不用安装脚本，直接运行模块：

```bash
PYTHONPATH=src python -m finance_research_lab.cli trace-news \
  --url "https://example.com/news/article" \
  --watchlist data/watchlist.example.csv \
  --output reports/demo-news-trace.md
```

生成一份多 URL 投资雷达报告：

```bash
finance-lab radar \
  --urls "https://example.com/news/a" "https://example.com/news/b" \
  --watchlist data/watchlist.example.csv \
  --output reports/demo-opportunity-radar.md
```

生成一份包含研究任务和证据的 Agent 报告：

```bash
finance-lab research-agent \
  --url "https://example.com/news/article" \
  --watchlist data/watchlist.example.csv \
  --output reports/agent-report.md
```

## 中长期量化模块（`finance_research_lab.quant`）

日线、只做多、每周或每月才调一次仓的趋势策略研究：数据下载与校验、回测、参数敏感性、模拟盘和本地看板。和上面的事件研究互相独立，依赖装在可选组 `quant` 里。

```bash
uv pip install -e '.[akshare,baostock,quant,dev]'

finance-lab quant data update            # 下载 / 增量更新 config/quant_universe.yaml 里的全部标的
finance-lab quant data check             # 数据质量检查（含 ETF 复权因子校验）
finance-lab quant backtest 000300.SH --strategy ma --param window=200
finance-lab quant sweep 510300.SH --strategy donchian   # 参数网格：样本内 / 样本外
finance-lab quant report --strategy ma   # 写 reports/quant/ma.md（含图）
finance-lab quant paper run              # 模拟盘：更新数据、成交上周信号、记录本周信号
finance-lab quant paper status
finance-lab quant extra update           # 因子研究数据：情绪、估值、财务、资金费率等（见下）
finance-lab quant extra status
streamlit run apps/quant_dashboard.py    # 本地看板：当前信号、回测、参数敏感性、模拟盘
# 网页前端里也有同样四块：finance-lab serve 后打开 /quant（只读；没装 quant 依赖时接口返回 503）
```

**组成**

| 文件 | 作用 |
|---|---|
| `config/quant_universe.yaml` | 标的池、成本、样本外起点、模拟盘设置 |
| `quant/data/` | BaoStock（A 股指数、ETF、个股）和 ccxt（Binance 现货）日线；Parquet 存储；增量更新；质量检查 |
| `quant/strategies.py` | 均线过滤、唐奇安突破，以及各自的参数网格 |
| `quant/backtest.py` | vectorbt 回测，外加一份独立的逐日循环实现用来对账 |
| `quant/research.py` / `report.py` | 样本内外拆分、参数扫描、Markdown 报告和图 |
| `quant/paper.py` | 模拟盘账本（SQLite）：信号、纸面成交、净值 |
| `apps/quant_dashboard.py` | Streamlit 看板（只读） |
| `quant/web.py` + `web/src/pages/QuantPage.tsx` | 网页前端的“中长期量化”页：`/api/quant/overview`、`backtest`、`sweep`、`paper` 四个只读接口 |
| `quant/data/extra.py` | 因子研究数据（`quant extra update / status`），存 `data/quant/extra/<数据集>/<键>.parquet`，见下表 |
| `notebooks/quant/` | 研究 Notebook |
| `scripts/quant-paper-weekly.*` | 每周五 16:30 自动跑模拟盘的脚本和 launchd 模板 |

**几条写死的规则**

- **不用未来数据**：第 t 天收盘出信号，第 t+1 天开盘价成交；策略代码改不了这一点。
- **算成本**：每笔成交收手续费和滑点（按标的类型配置）。
- **对账**：每次报告都用逐日循环重算一遍净值，和 vectorbt 的结果比较，误差在 1e-15 量级。
- **样本外只用来检验**：`split_date`（默认 2019-01-01）之后的数据不参与挑参数。
- **复权**：存不复权价格加复权因子，用后复权价格回测（历史价格不会因为新的分红而变动）。BaoStock 的 ETF 复权因子有时是错的（例如 510500 漏了 2015 年的份额合并和 2022 年的大额分红，2024 年的分红因子又被写坏）；配置了 `tracks` 的 ETF 会和跟踪指数逐日对照，偏差超过 10% 的那天按指数重建复权因子，`data check` 和报告里会列出每一处修复。

**因子研究数据**（`finance-lab quant extra update [--datasets ...] [--symbols ...]`）

| 数据集 | 内容 | 来源 / 起始 |
|---|---|---|
| `a_share_turnover` | 个股换手率、流通股本 | 新浪，`extra.stock_start` 起 |
| `a_share_valuation` | 个股 PE(TTM)、PB、PS、市现率、市值 | 东方财富数据中心，约 2018 起 |
| `a_share_fundamentals` | 全市场业绩报表（EPS、营收和净利润及增速、ROE、毛利率），每个报告期一个文件 | 东方财富，2015 起；`date` 是公告日期，按它对齐不会用到未来数据 |
| `a_share_margin` | 全市场融资融券余额、买入额、担保比例（亿元） | 2012 起 |
| `a_share_limit` | 每日涨停 / 炸板 / 跌停家数、最高连板 | 来源只保留约三周，历史靠每周运行攒起来 |
| `crypto_funding` | 币安 USDⓈ-M 永续资金费率（每 8 小时） | 2019 起 |
| `crypto_open_interest` | 永续持仓量（日） | 来源只给 30 天，历史靠每周运行攒起来 |
| `crypto_fear_greed` | 恐惧贪婪指数 | alternative.me，2018 起 |

- 个股池默认是**当前**沪深300成分股（`extra.stock_index`，必须加引号，否则 YAML 会把 000300 读成八进制），所以用它回测有幸存者偏差；也可以在 `extra.stocks` 里直接列股票。
- 东方财富对频繁请求会临时封 IP（`Push2RateLimitError`），逐只股票的循环之间默认停 1 秒（`--pause`）；换手率走新浪，避开了东方财富的行情服务器。
- 某一项失败不会中断其他项，结尾会列出失败项，退出码为 1。

**当前结论**（2026-12-14 数据，见 `reports/quant/`）：趋势过滤在几乎所有标的上都明显降低了最大回撤；但在 2019 年以后的样本外区间，A 股宽基上的夏普比率基本跑输买入持有，样本内的优势主要来自 2008 年和 2015 年两次大跌。

**网络**：ccxt 不读取 `https_proxy` 环境变量，`quant/data/crypto.py` 会把它显式传给 ccxt。

## 价值投资学习（网页 `/value`）

以巴菲特、芒格的一手材料为主线的学习区，英文为主、每段配一句中文要点。和量化模块的分工：核心仓拿宽基指数（量化页研究怎么拿），个股卫星仓用这里的方法研究。

| 页面 | 内容 |
|---|---|
| `/value` | 学习总览：进度、下一步、9 课（学习方法 + 8 个主题）、2027 学习安排 |
| `/value/lessons/<id>` | 课文、要读的原信（链接伯克希尔官网）、术语、英文思考题（可保存回答）、练习 |
| `/value/letters` | 1977 年至今股东信进度表：状态、一句英文摘要、笔记 |
| `/value/calculator` | 买入拆解（基本面覆盖比例）+ 十年三情景 + 十年五问 + 跟踪指标，可存成卡片 |
| `/value/glossary` | 中英术语表 |

- 课程内容在 `web/src/content/valueCourse.ts`，是自己写的学习笔记；原信不转载，只给官网链接。
- 阅读进度、回答和估值卡存在 `data/value/study.json`（`value_store.py`），**有意提交进 git**，当作学习记录。
- 接口：`GET /api/value/state`，`PUT /api/value/letters/<year>`、`/api/value/lessons/<id>`、`/api/value/cards/<id>`，`DELETE /api/value/cards/<id>`。
- 估值公式在 `web/src/utils/valuation.ts`（有单元测试）。这是学习工具，不构成买卖建议。

## 个股研究 Agent 与技术面

### 研究助手（真正的 Agent）

日报流水线是**固定步骤**（代码决定先做什么、后做什么，LLM 只负责填结构化 JSON）；
研究助手是**模型自己规划**：

```
问题 → [模型选择工具 → 代码执行 → 结果回传模型] × N → 带来源的回答
```

- 代码：`src/finance_research_lab/stock_agent.py`
- 工具（`build_stock_tools`）：`resolve_stock`（名称→代码）、`get_company_profile`、
  `get_technical_analysis`、`get_announcements`（巨潮）、`get_financials`、
  `search_news`（本地同花顺快讯缓存）、`get_radar_view`（日报中的影响评估/预警）、`get_watchlist`
- 护栏：最多 8 轮模型调用、16 次工具调用；最后一轮强制 `tool_choice=none` 收尾；
  工具结果截断到 6000 字符；参数错误/工具异常回传给模型而不是中断；
  每次调用记入 LLM 计费账本（operation=`stock_agent`）；系统提示要求数字只能来自工具结果、不给买卖指令
- 运行：`POST /api/agent/runs {question, symbol?}` → 后台线程执行，每一步写入
  `reports/agent-runs/<id>.json`；前端轮询 `GET /api/agent/runs/<id>` 展示步骤
- 兼容 DeepSeek 思考模型：带工具调用的回合会把 `reasoning_content` 一并回传

使用 DeepSeek：在 `.env` 中设置

```
LLM_API_KEY=你的 key
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat
LLM_RESPONSE_FORMAT=json_object
```

### 技术面分析（确定性计算，不用 LLM）

`GET /api/stocks/<symbol>/technical`，代码在 `technical_analysis.py` / `price_history.py`：

- 数据：BaoStock 前复权日线（北交所或失败时用 AkShare），按收盘时间缓存到 `data/price_cache/`
- 指标：MA5/10/20/60、MACD、RSI14、布林带、ATR14、量比；趋势（多头/空头排列/震荡）
- 利多/利空信号：MACD 金叉死叉、RSI 超买超卖、布林带突破、站上/跌破 MA20、放量涨跌、20 日新高新低
- 支撑/压力：近一年摆动高低点按 0.5ATR 聚类，给出价位、触及次数、距离
- 参考止损：偏多取「2×ATR」与「最近支撑下方 0.5ATR」中较近者；偏空对称；附第一目标与盈亏比
- 历史相似形态统计：在本股历史中找技术状态（MA20 上/下、MA20 与 MA60、MACD 柱正负、RSI 区间）
  与今天相同的日子（相邻样本间隔 ≥5 天，避免重复计数），统计之后 5/10/20 日涨跌分布，
  以及 20 日内先触及 +2ATR 还是 −2ATR 的比例；**始终显示样本数，样本 <20 时提示不可靠**

这些是历史统计与参考价位，不是买卖建议。

## Agent v0 设计

当前版本不是自由循环的黑盒 Agent，而是一个 **代码控制的 Agent-shaped workflow**。真实 Agent 会优先输出 Agent-ready `ResearchReport`；失败时规则 fallback 会填充同一套结构：

```text
fetch_news_tool        # 获取静态 HTML 并生成 NewsItem
→ read_watchlist_tool
→ trace_news_tool      # LLM Structured Outputs 优先，规则 fallback 保底
→ render_report_tool   # 从 ResearchReport 渲染 Markdown
→ write_report_tool
```

目标 Event-driven workflow 为：

```text
discover_news_items
→ normalize_news_items
→ cluster_market_events
→ rank_hot_events
→ analyze_event_with_llm
→ map_value_chain_and_scarce_layers
→ discover_a_share_candidates
→ verify_candidates_with_tools
→ classify_impact
→ render_report
→ write_report
```

每一步都会记录成 `AgentStep`，包含：

```text
step_name
tool_name
status
summary
```

这样做的目的：

- 先把工具调用、状态记录、报告生成跑通。
- 用 JSON Schema 约束 Agent 输出，避免把自由文本直接塞进报告链路。
- 让 LLM 提出研究假设，tools 校验事实，workflow 保留可解释执行轨迹。
- 后续可以加入 `agent_runs / agent_steps` SQLite 表、RAG、A 股行情数据和回测。

Prompt 约束位于：

```text
prompts/investment_research_agent.md
```

## 热点追源模板

每条热点新闻按 7 个问题拆解：

1. **新闻类型**：资本开支、订单/合同、业绩/指引、政策落地、价格/产能变化、并购/融资、产品发布、概念炒作。
2. **谁付钱**：云厂商、政府、企业客户、消费者、交易所、协议、车企等。
3. **谁收钱**：上游材料、设备、零部件、软件/SaaS、运营商、平台、数据服务、基础设施。
4. **产业链路径**：例如 `AI CapEx -> 数据中心 -> GPU/ASIC -> 交换机 -> 光模块 -> PCB -> 液冷 -> 电力设备`。
5. **A股影响映射**：区分利多、利空、直接受益、间接受益、情绪映射和伪相关。
6. **当前阶段**：启动 / 验证 / 高潮 / 分歧 / 退潮。
7. **研究状态**：重点验证 / 进入跟踪 / 等待更多证据 / 风险偏高 / 暂不跟踪 / 伪相关排除 / 待确认。

## MVP 路线

- 产品文档：[`docs/product-spec-v0.md`](docs/product-spec-v0.md)
- 路线文档：[`docs/mvp-roadmap.md`](docs/mvp-roadmap.md)
- 模型接入、上下文控制与 Tool Calling 架构：[`docs/model-and-tooling-architecture.md`](docs/model-and-tooling-architecture.md)
- 全量新闻事件分级与股票影响评分：[`docs/full-news-impact-scoring-design.md`](docs/full-news-impact-scoring-design.md)
- 全量新闻评分实施计划与分段提示词：[`docs/full-news-impact-scoring-implementation-plan.md`](docs/full-news-impact-scoring-implementation-plan.md)

```text
V0 URL 新闻追源（辅助入口）
→ V1 A股候选发现与验证
→ V1.5 证据工具与受控 Tool Calling
→ V2 自动事件发现与每日雷达
→ V3 Serenity 产业链卡点研究
→ V4 复盘与信号回测
→ V5 AI Agent 简历展示版
```

## 后续路线

### Phase 1：URL 研究辅助与证据工具

- [x] 项目骨架和 README
- [x] 示例 watchlist
- [x] 静态 HTML 新闻 URL 抓取
- [x] 热点新闻追源报告生成
- [x] 多 URL 雷达报告
- [x] A 股候选发现与 universe 校验
- [x] BaoStock 行情主源与 AkShare 公告、财报、行情 fallback
- [x] 受控 Evidence Tool Calling

### Phase 2：自动事件发现

- [x] `NewsItem` / `MarketEvent` / `Theme` 模型
- [x] 同花顺财经直播分页源和最近 24 小时原始快照
- [ ] 巨潮最新公告、全市场行情异动和官方政策 source adapters
- [x] 事件去重、聚类和热点排序
- [x] Event-driven `daily-radar.md`
- [x] 全量事件列表与单事件按需分析
- [ ] Serenity 产业链层级与供给卡点分析

### Phase 3：稳定数据源与回测验证

- [ ] Tushare 或其他稳定 provider
- [ ] 公告正文 / PDF 解析
- [ ] 涨跌幅、成交额变化、均线偏离、波动率、最大回撤
- [ ] 双均线 / 动量 / 突破等基础策略
- [ ] 手续费、滑点、调仓频率
- [ ] 年化收益、Sharpe、最大回撤、胜率
- [ ] 失败策略记录和复盘

## 风险边界

本项目只用于个人研究、学习和工程作品集展示，不构成投资建议。所有新闻、数据和市场映射都需要二次复核，尤其是社媒传闻、热点题材和已经充分发酵的交易。追源报告的重点是“看懂钱流和验证点”，不是制造追涨理由。
