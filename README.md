# Universal Hunter v2.0 🛡️

> **Multi-Niche Stealth Traffic Hunter, Batch Lead Radar & Barnacle SEO Sniper**  
> 专为高风控对抗平台（Reddit、𝕏、垂直论坛）设计的自包含 Agentic 社媒获客与联盟转化框架。

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-brightgreen.svg)](https://www.python.org/)
[![Anti-Ban: v2.0](https://img.shields.io/badge/Anti--Ban-v2.0-purple.svg)](#)

---

## 🌟 v2.0 核心能力升级

1. **配置驱动一键扫池 (`hunt` + `show_config`)**：自动解析 `niches/<niche>/config.md` 里的社区、3 级词库与负向词，一条命令跑完频控校验、双源雷达、藤壶 SEO 与线索排序输出。
2. **免 Key 双源商机雷达 (`scripts/radar.py`)**：无需 API Key，并发抓取 **Reddit RSS** 与 **Hacker News Algolia API**，批量筛选入库。
2. **藤壶 SEO 首页讨论帖挖掘 (`scripts/barnacle.py`)**：抓取 SERP 首页高流量 Reddit 讨论帖，探测是否锁帖/归档并按机会分排序入库，回一条吃长期搜索复利。
3. **真买家意图硬门禁 (`scripts/intent_filter.py`)**：按 5 大商业意图打分（0–100），自动一票否决科普对比串、自推广告和负向噪音，杜绝凑数回复。
4. **代码级风控状态机 (`scripts/db.py`)**：
   - 平台级日限与冷却门禁（𝕏：5/天、60 分钟间隔；Reddit：8/天、45 分钟间隔）；
   - 滚动外链比守卫（`<= 20%`）与 𝕏 连续外链自动降级为 `brand_search`；
   - 账号成熟度分级（`COLD` / `WARMING` / `MATURE`）、Jaccard 反聚类（`< 50%`）、拟真降质（`humanize`）、Bio 校验、游客存活巡检与养号模式。
5. **浏览器执行规范对齐 `ego-browser`**：真实已登录 Chromium 会话执行 80% 养号 + 20% 狙击，遇验证自动 `handOff()` 交给人工。

---

## 📂 项目结构

```text
universal-hunter/
├── SKILL.md                          # 核心工作流与 v2.0 行动准则 (Agent Skill)
├── README.md                         # 项目文档
├── scripts/
│   ├── db.py                         # SQLite 多项目引擎、线索队列、频控/外链守卫与统一 CLI
│   ├── intent_filter.py              # 真买家意图打分与科普/自推拦截门禁
│   ├── radar.py                      # 免 API Key Reddit RSS 批量商机雷达
│   ├── barnacle.py                   # 藤壶 SEO 首页讨论帖挖掘与健康探针
│   ├── humanize.py                   # 动态拟真降质与 AI 招揽尾句清理
│   ├── bio_checker.py                # 个人主页 Bio 承接就绪校验
│   ├── visibility.py                 # 游客态 DOM 评论存活巡检
│   └── warming.py                    # 低风险通用社区养号引擎
├── niches/                           # 独立项目配置空间
│   ├── beehiiv_x/                    # Beehiiv Newsletter 𝕏 平台转化配置
│   ├── tiktok_agency/                # TikTok 海外代理户与 Spend Match 项目
│   ├── fairway_fort/                 # 高尔夫球车 LSV 合规与 VIN 查号项目
│   └── justmysocks/                  # 高速 CN2 GIA 网络节点服务项目
├── references/                       # 反风控手册、私信话术、养号指南与配置模板
├── tests/
│   └── test_db.py                    # 全模块单元测试
└── data/
    └── .gitkeep                      # 运行时 SQLite 数据库目录 (history.db)
```

---

## 🚀 快速上手 (CLI)

```bash
# 0. 一键配置驱动扫池（自动读 config.md -> 频控 -> Reddit RSS + HN + 藤壶 SEO -> 输出 Top 线索）
python3 scripts/db.py hunt beehiiv_x 10

# 查看配置解析结果
python3 scripts/db.py show_config beehiiv_x

# 1. 检查平台频控与小时冷却
python3 scripts/db.py check_rate_limit beehiiv_x x

# 2. 对候选帖执行真买家意图打分（拦截科普串/自推帖）
python3 scripts/db.py score_intent "What is the best newsletter platform? Is Mailchimp still worth it?" "" x

# 3. 免 Key 批量扫 Reddit 商机并写入 leads 表
python3 scripts/db.py radar beehiiv_x "Newsletters,Substack" "substack alternative,beehiiv vs" 15

# 4. 挖 Google/SERP 首页高流量藤壶讨论帖并入队
python3 scripts/db.py barnacle "substack vs beehiiv" beehiiv_x 10

# 5. 查看待打高分线索队列
python3 scripts/db.py leads beehiiv_x new 10

# 6. 校验外链比例与 𝕏 连续外链守卫 / 拟真降质 / Jaccard 相似度
python3 scripts/db.py check_link_ratio beehiiv_x x 0.20 10 "Your draft reply..."
python3 scripts/db.py humanize "Your draft reply..."
python3 scripts/db.py check_similarity "Your finalized reply..." beehiiv_x
```

---

## 📄 License

MIT License.
