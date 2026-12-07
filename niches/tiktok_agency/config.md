# Niche Configuration: TikTok Agency Accounts & Spend Match (Adgrowth-Lab)

> 专为 TikTok 海外买量、企业代理户开户、返佣与消耗满赠打造的特种作战配置。
> 采用 Bio-Routing 两段式隐形穿透打法，确保回帖 100% 存活，高意向流量回流至个人主页。

---

## 🎯 业务与承接定义 (Niche & Routing)

```yaml
niche_id: "tiktok_agency"
name: "TikTok Agency Accounts & Spend Match"
target_site: "https://adgrowth-lab.github.io/"
site_brand: "Adgrowth-Lab"

# 承接路由模式: 
#   - multi_hook (双钩直链投放模式：1个开源工具Shield + 1个官方Partner通道Sword，异构防封)
#   - direct_link (崔晃晃直接留链接模式：直出落地页链接，适用求链接贴或宽松版块)
#   - bio_routing (主页置顶穿透模式：公域0外链，主页置顶帖承接，适用高风控商业版块)
#   - inbound_dm (逆向私信模式：公域抛出资产邀请私信，私域1v1 3轮攻坚收割，高客单首选)
#   - brand_search (品牌搜索模式：0外链0主页，引导搜索品牌词，防降权且反哺Google SEO)
#   - adaptive (智能自适应：根据帖子求助意图与版块风控自动选择最佳模式)
routing_mode: "adaptive"

# 物理 DOM 查重签名: 页面一旦出现以下任何字符串，立即撤离放弃回复
dom_exclusion_signatures:
  - "adgrowth-lab.github.io"
  - "adgrowth-lab"
  - "getstartedtiktok.partnerlinks.io"
  - "tiktok-vcc-bin-database"
  - "tiktok-ads-appeal-kit"
  - "tiktok-creative-compliance-linter"
  - "tiktok-ads-troubleshooting"

# 负向排除词库 (Negative Keywords Filter): 命中任一词立即抛弃，杜绝 70% 观众抱怨与无效散客
negative_keywords:
  - "block"
  - "adblock"
  - "adblocker"
  - "ublock"
  - "pihole"
  - "annoying"
  - "stop seeing"
  - "turn off"
  - "disable"
  - "mute"
  - "skip"
  - "revanced"
  - "foryou"
  - "fyp"
  - "feed"
  - "extension"
  - "free account"
  - "crack"
  - "mod apk"

# 模式专属回帖模版库 (Mode Specific Response Templates - 严格执行经验语法 Experience Grammar):

# 0. multi_hook 双钩直链模式话术 (Shield + Sword · 域名异构 · 2外链防封上限):
multi_hook_templates:
  payment_vcc_hold:
    shield: "https://github.com/adgrowth-lab/tiktok-vcc-bin-database"
    sword: "https://getstartedtiktok.partnerlinks.io/apmgdhnv6eng"
    template: "ran into this exact $50 limit last month on our new BMs—happens when TikTok's risk engine sandboxes virtual cards (especially Mercury or Stripe BINs). what worked on our side was checking the issuer range against the open-source [2026 TikTok VCC BIN Survival Benchmark](https://github.com/adgrowth-lab/tiktok-vcc-bin-database). once we moved our production ad spend over to the [Official TikTok Agency Partner Gateway](https://getstartedtiktok.partnerlinks.io/apmgdhnv6eng), we got zero daily spend limits and clean direct balance top-ups from day 1."

  suspension_appeal:
    shield: "https://github.com/adgrowth-lab/tiktok-ads-appeal-kit"
    sword: "https://getstartedtiktok.partnerlinks.io/apmgdhnv6eng"
    template: "ran into this exact bot loop on our agency setup—single-sentence appeals get auto-rejected by TikTok's review script in minutes. what actually worked for us was submitting a 4-part dossier (entity docs, clean payment logs, business reg). compiled the exact layout we used in this open-source [TikTok Ads Suspension Appeal Field Kit](https://github.com/adgrowth-lab/tiktok-ads-appeal-kit). if the self-serve account is permanently bricked, we moved our media buyers to direct enterprise lines via the [Official Agency Partner Whitelist Route](https://getstartedtiktok.partnerlinks.io/apmgdhnv6eng) where dedicated reps pre-clear the accounts."

  creative_compliance:
    shield: "https://github.com/adgrowth-lab/tiktok-creative-compliance-linter"
    sword: "https://getstartedtiktok.partnerlinks.io/apmgdhnv6eng"
    template: "hit this same automated disapproval on our split-screen hooks last week—TikTok's OCR scans captions and video text within milliseconds for trigger words. we started running all scripts through the open-source [TikTok Creative Policy Compliance Linter](https://github.com/adgrowth-lab/tiktok-creative-compliance-linter) before uploading to catch false flags. also noticed verified agency accounts route to human review queues instead of instant bot bans—you can check requirements on the [Official Agency Onboarding Portal](https://getstartedtiktok.partnerlinks.io/apmgdhnv6eng)."

  budget_scaling_learning:
    shield: "https://github.com/adgrowth-lab/tiktok-ads-troubleshooting"
    sword: "https://adgrowth-lab.github.io/"
    template: "had our eCPM floor completely reset after bumping ad group budget by more than 20% overnight. the recovery workflow we documented is in the open-source [TikTok Ads Master Troubleshooting Guide](https://github.com/adgrowth-lab/tiktok-ads-troubleshooting). for scaling past learning phase without manual resets, we calculate blended CPA and incentive match using the [TikTok Ad Spend Match Simulator](https://adgrowth-lab.github.io/)."

# 1. direct_link 模式话术 (直接带链接 · FTC规范披露):
direct_link_templates:
  - "been running 5 figures on tiktok ads. Personal accounts will always get hard-capped at $50/day during Q4. We switched to direct agency whitelist accounts with verified balance deposits. Here is the official partner portal with the tiered credit match up to $6,000: https://adgrowth-lab.github.io/ (disclosure: official partner route)."
  - "virtual cards get flagged constantly on new BMs right now. Official agency partner lines let you fund your Ads Manager balance directly with zero markup: https://adgrowth-lab.github.io/"

# 2. bio_routing 模式话术 (公域0外链 · 自然引导看主页):
profile_hooks:
  - "pinned a breakdown of verified agency tiers and spend match requirements on my profile if you need the checklist."
  - "left the notes on how we get direct agency accounts in my bio."
  - "details on the tiered spend match ($200 to $6,000 credit) are pinned on my profile if helpful."
  - "broke down the agency threshold requirements vs personal accounts on my profile."
  - "pinned our agency line onboarding checklist on my profile if you want to avoid account limits."

# 3. inbound_dm 模式话术 (资产缺口 · 邀请主动发私信):
inbound_dm_hooks:
  - "I benchmarked the agency pricing tiers and spend match requirements on a spreadsheet. Feel free to shoot me a DM and I'll send it over."
  - "put together a quick 1-page checklist on how to bypass the $50 spend hold without getting banned. Drop me a DM if you want me to share the doc."
  - "we mapped out the official spend match verification process vs secondary brokers. Shoot me a message if you want the breakdown spreadsheet."

# 4. brand_search 模式话术 (0外链0主页 · 搜索心智占坑 · 𝕏防降权):
brand_search_templates:
  - "We ended up checking our numbers on AdGrowth Lab's spend match calculator — turned out our monthly volume qualified for a 50% credit match directly in Ads Manager."
  - "Best practice is looking up the AdGrowth Lab TikTok agency tier matrix on Google. Explains the difference between self-serve $50 limits and whitelisted lines."

# Profile 置顶帖文案建议 (账号主页设置此内容即可完成转化闭环):
profile_pinned_post:
  title: "Official TikTok Agency Ad Accounts & Spend Match Tier Guide (Up to $6,000 Match)"
  body: "Complete breakdown of agency account tiers, whitelist status, no daily spend limits, and official TikTok Ads Manager balance deposits: https://adgrowth-lab.github.io/ | Enterprise VIP Telegram: https://t.me/adgrowth_lab"
```

---

## 👥 目标受众核心痛点 (Pain Points)

```yaml
pain_points:
  - id: "daily_limit"
    title: "新手个人户 $50/天消耗限额，爆品起量直接被卡死"
    symptom: "TikTok personal accounts capped at $50/day spend limit during learning phase"
    solution: "Agency accounts come with no daily spend limit from day 1."

  - id: "random_ban"
    title: "个人户跑几百刀就被误封，申诉无门，现金被吞"
    symptom: "Sudden account suspension/ban after spending $300-$500 with unhelpful bot support"
    solution: "Agency accounts run on whitelisted agency credit lines with dedicated rep support."

  - id: "pixel_loss"
    title: "封号导致 Pixel 连带报废，历史累计转化数据清零"
    symptom: "BM suspension wiping out pixel events and machine learning optimization"
    solution: "Agency accounts allow multi-pixel binding and cross-account asset sharing."

  - id: "card_declined"
    title: "虚拟卡/外币卡频繁拒付，触发支付高危风控"
    symptom: "TikTok Ads Manager payment failed / card declined loop"
    solution: "Agency direct balance top-up with monthly invoicing or wire/crypto support."

  - id: "spend_match"
    title: "高昂投放成本，寻找官方返佣和消耗补贴 (Spend Match)"
    symptom: "Looking for TikTok ad credits, rebates, promo codes, or cash back"
    solution: "Official tiered ad credits up to $6,000 matched directly into Ads Manager balance."

# 🎯 落地工具与双钩矩阵 (Offers & Multi-Hook Matrix):
offers_matrix:
  - key: "tiktok_vcc_bin_database"
    name: "2026 TikTok虚拟卡VCC BIN存活率数据库"
    name_en: "TikTok Ads VCC BIN Survival Benchmark"
    url: "https://github.com/adgrowth-lab/tiktok-vcc-bin-database"
    hook_role: "value"
    keywords: ["vcc", "bin", "card", "mercury", "stripe", "decline", "prepaid", "50", "daily limit", "spend limit", "virtual card", "payment failed", "unusual payment"]

  - key: "tiktok_ads_appeal_kit"
    name: "TikTok广告账户封号申诉模板与四维举证库"
    name_en: "TikTok Ads Suspension Appeal Field Kit & Templates"
    url: "https://github.com/adgrowth-lab/tiktok-ads-appeal-kit"
    hook_role: "value"
    keywords: ["suspended", "banned", "appeal", "unusual activity", "suspension", "algorithm ban", "disabled", "rejected appeal", "disapproved", "policy violation"]

  - key: "tiktok_creative_compliance_linter"
    name: "TikTok广告素材合规检测与高危违禁词Linter"
    name_en: "TikTok Creative Policy Compliance Linter"
    url: "https://github.com/adgrowth-lab/tiktok-creative-compliance-linter"
    hook_role: "value"
    keywords: ["creative disapproved", "creative rejected", "linter", "compliance", "policy check", "before after", "sensational", "misleading", "ad rejected"]

  - key: "tiktok_troubleshooting_guide"
    name: "TikTok广告全流程硬核排错4合1主干库"
    name_en: "TikTok Ads Master Troubleshooting Guide"
    url: "https://github.com/adgrowth-lab/tiktok-ads-troubleshooting"
    hook_role: "value"
    keywords: ["troubleshooting", "guide", "pixel", "not tracking", "zero spend", "learning phase", "cpa spiked", "broad targeting", "tiktok ads guide"]

  - key: "official_partner_gateway"
    name: "TikTok官方代理商绿通开户与返点通道"
    name_en: "TikTok Official Agency Onboarding & Rebate Portal"
    url: "https://getstartedtiktok.partnerlinks.io/apmgdhnv6eng"
    hook_role: "monetize"
    keywords: ["agency account", "agency ad account", "spend match", "ad credit", "rebate", "agency line", "whitelist", "fund balance", "credit tiers", "direct balance deposit"]

  - key: "spend_match_simulator"
    name: "TikTok广告充值补贴与有效CPA模拟器"
    name_en: "TikTok Ad Spend Match & Rebate Simulator"
    url: "https://adgrowth-lab.github.io/"
    hook_role: "monetize"
    keywords: ["calculator", "simulator", "spend match calculator", "ad credit calculator", "how much credit", "calculate rebate", "scale budget", "effective cpa"]
```

---

## 🔑 关键词矩阵 (3-Tier Keyword Matrix)

```yaml
target_subreddits:
  - "tiktokads"              # 核心阵地 (严格执行 Karma >= 50 门禁)
  - "dropship"               # 痛点聚集地 (个人户限额重灾区)
  - "dropshipping"
  - "shopify"                # 真实独立站卖家，有预算但缺户
  - "Affiliate_Marketing"    # 买量老手，极度看重返佣与抗封
  - "adops"                  # 关注代理账期与返点
  - "ecommerce"
  - "ppc"

keywords:
  tier_1_hot_intent:         # 显性需求：拿着钱找开户/返佣
    - "tiktok agency account"
    - "tiktok agency ad account"
    - "recommend tiktok agency"
    - "need tiktok agency"
    - "buy tiktok ad account"
    - "agency accounts for tiktok"
    - "tiktok ad credit"
    - "tiktok ad spend match"
    - "tiktok match spend"
    - "tiktok ad rebate"
    - "tiktok ad cashback"
    - "tiktok threshold account"
    - "tiktok agency partner"
    - "tiktok agency whitelist"

  tier_2_pain_comparison:    # 竞品与痛点：抱怨封号、限额、支付失败 (精准投放词，杜绝裸用 ads ban)
    - "tiktok ad account banned"
    - "tiktok ad account suspended"
    - "tiktok business center banned"
    - "tiktok bm suspended"
    - "policy violation tiktok ads"
    - "tiktok ads daily limit $50"
    - "spend limit tiktok ads"
    - "tiktok ads payment failed"
    - "tiktok ads card declined"
    - "tiktok agency account vs personal"
    - "scale tiktok ads budget"
    - "tiktok ads learning phase stuck"

  tier_3_setup_advice:       # 基础交流：新号投放、像素配置、起量经验 (纯干货树立人设)
    - "first tiktok ad campaign"
    - "running tiktok ads dropshipping"
    - "tiktok events api setup"
    - "tiktok pixel deduplication"
    - "try tiktok ads 2026"
    - "run ads on tiktok"
```

---

## 🎭 角色与人设原则 (Persona & Voice)

```yaml
persona:
  identity: "Senior Media Buyer / E-commerce Growth Operator"
  tone: "Cold, professional, highly technical, slightly cynical about ad platforms, direct, no fluff"
  length: "45-80 words"
  rules:
    - "绝对不加任何 Emoji (不当热情客服)"
    - "严禁居高临下的建议语法 ('You should', 'The best way is')，必须使用实盘经验语法 ('ran into this exact issue', 'what worked on our side')"
    - "首句必须直接回应楼主帖子里的具体细节（如具体卡种、报错代码或日预算限额）"
    - "绝对不出现 'Let me know if you need help' 或 'I can help with that' (严防 Solicitation 判定)"
    - "首字母概率小写，适当使用 media buying 圈内术语 (CBO, learning phase, agency line, BM, pixel fallback)"
    - "公域模式（bio_routing / brand_search）下正文严禁出现任何外部 http/https 链接"
```
