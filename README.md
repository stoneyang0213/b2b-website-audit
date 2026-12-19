# B2B 外贸独立站评估 Skill

面向 B2B 外贸企业的可复测网站体检工具。先向客户收集信息，再检测公开网站、按七维 35 项固定规则评分，生成可分享的单文件 HTML 报告。

**作者** stoneyang · **Skill 版本** 0.3.0 · **评分规则** V0.4

## 一句话开始使用

复制下面这句话给 WorkBuddy、豆包工作、Codex、Claude Code 或其他具备网页和文件操作能力的 AI 助手。

```text
请阅读 https://raw.githubusercontent.com/stoneyang0213/b2b-website-audit/main/START.md 并获取新版 Skill。每次只问我一个问题，等我回答再继续，最后实测并交付 HTML 报告。
```

[Agent 启动指南 START.md](START.md) · [原始文本入口](https://raw.githubusercontent.com/stoneyang0213/b2b-website-audit/main/START.md)

Agent 可以在任务工作区下载并直接使用这个 Skill。完整测评需要宿主支持网络、文件和 Python 脚本执行。用户继续使用自己在平台中选择的大模型，无需额外配置模型 API Key。

## 安装到 AI 平台

| 平台 | 安装方式 |
| --- | --- |
| WorkBuddy | [直接下载 ZIP](https://github.com/stoneyang0213/b2b-website-audit/releases/latest/download/b2b-website-audit-workbuddy.zip) · 技能 → 添加技能 → 上传技能 |
| 豆包工作 | [直接下载 ZIP](https://github.com/stoneyang0213/b2b-website-audit/releases/latest/download/b2b-website-audit-doubao.zip) · 如当前客户端支持自定义技能导入，使用此包 |
| Codex、Claude Code、Cursor 等 | 支持 Skills CLI 的环境可用下方命令安装 |

```bash
npx skills add https://github.com/stoneyang0213/b2b-website-audit --skill b2b-website-audit
```

该命令使用 [Skills CLI](https://github.com/vercel-labs/skills)，并由 CLI 选择支持的 Agent。WorkBuddy 与豆包工作可通过上面的对话入口尝试直接在任务中执行。永久原生导入及权限由各平台管理。

[全部发布版本与校验文件](https://github.com/stoneyang0213/b2b-website-audit/releases)

## 客户需要准备什么

首次评估只需要官网和正式公司名。助手每轮只问一题，可跳过产品、买家与目标等选填内容。选择「只检查公开网站」即可跳过全部后台材料。

如希望进一步了解获客情况，助手会分次询问 Google 搜索表现、网站访问来源、有效询盘汇总。可用现成截图或导出，建议选择同一时间段。仅经客户同意才将汇总数字放进 HTML。经营数据独立展示，网站质量评分沿用 V0.4 规则。[查看逐题流程与数据说明](skills/b2b-website-audit/references/interview.md)

## 评估内容

公开可测的项目优先自动取证。采集命令会自动尝试本地 Lighthouse 手机测试，首页和代表产品页各三轮。未完成的页面再尝试 Google PageSpeed Insights。默认仅向 Google 提交公开页面网址和测试选项，如只允许本地测量请指定 `--local-only`。遇到网站拒绝或服务限流会停止相应请求，报告显示执行记录。云端单次数据单列供参考，不混入固定配置的评分和复测。

| 维度 | 权重 |
| --- | ---: |
| SEO 搜索基础 | 15% |
| GEO 基础适配 | 15% |
| 技术与性能 | 15% |
| 产品与采购信息 | 25% |
| 企业可信度 | 15% |
| 询盘转化 | 10% |
| 国际化 | 5% |

每次报告包含评估对象、综合分及已测权重、七维得分、逐规则及样本证据、整改优先级和验收目标。已测范围不足适用权重一半时显示「覆盖不足」，保留实得分与已测范围。新版人工核查要求脱敏摘要，关键事实和产品规格通过项须有可定位的原文。跨取证版本时这两项的共同已测部分单列，按相同要求复核历史原件后可比。

复测保存原始样本范围、规则版本及证据记录。使用同一规则和样本复测，可区分真实增长、首次补测和环境变化。详细规则见 [rubric-v0.4.json](skills/b2b-website-audit/references/rubric-v0.4.json)。

## 交付与分享

每个客户得到独立的 `report.html`，可以在浏览器中打开。报告样式内嵌，无外部资源依赖。WorkBuddy 的 HTML 产物可以由用户授权后通过平台发布为在线网页。豆包工作使用实际客户端提供的预览和分享功能。

下一期复测所需的 `scope.json`、`observations.json`、`score.json` 和原始证据由用户在任务工作区保存。

## 技术与兼容状态

- Python 3.10+，随包提供固定版本的 HTML 解析组件及两套开源 robots 解析器；可选 Node、浏览器和 Lighthouse 用于更多实测项目。
- 固定评分、复测比较及 HTML 渲染已通过历史真实基线和独立模拟站点测试，桌面与移动端 HTML 已检查。
- WorkBuddy、豆包工作原生导入包已在本地解包和验证结构，平台端完整执行流程仍待实测。
- [平台使用说明](skills/b2b-website-audit/references/platforms.md) · [检测和复测流程](skills/b2b-website-audit/references/workflow.md) · [第三方组件许可](THIRD_PARTY_NOTICES.md)

本仓库提供通用 Skill 供下载和执行。真实客户报告、私有资料及检测原件需留在客户任务工作区。
