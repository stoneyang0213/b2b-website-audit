# 外贸独立站评估 · Agent 启动指南

本入口供用户直接发送给 WorkBuddy、豆包工作、Codex、Claude Code 等 Agent。使用当前会话由用户选择的模型完成任务。

**测评首轮只问一题，发出后等待真实回答。** 如果用户尚未提供网站，只发「这次想评估哪个官网？请发一个主网址。」禁止一次性发送问卷、全部材料清单或代客户回答。已有答案直接跳过。仅执行安装时无需访谈。

## 1. 获取完整 Skill

仓库地址 `https://github.com/stoneyang0213/b2b-website-audit`

- 当前稳定发布版本 `v0.3.0`，已有旧版时优先在本轮工作区获取新版。
- WorkBuddy 下载包 `https://github.com/stoneyang0213/b2b-website-audit/releases/download/v0.3.0/b2b-website-audit-workbuddy.zip`。
- 豆包工作及通用执行下载包 `https://github.com/stoneyang0213/b2b-website-audit/releases/download/v0.3.0/b2b-website-audit-doubao.zip`。
- 校验文件 `https://github.com/stoneyang0213/b2b-website-audit/releases/download/v0.3.0/SHA256SUMS.txt`。

使用当前环境实际提供的下载和解压工具，把对应发布包下载至任务工作区，核对 SHA-256 并解压到新目录。也可以克隆同版本源码，Skill 位于 `skills/b2b-website-audit/`。

读取完整 `SKILL.md`，检查 `references/rubric-v0.4.json`、`references/workflow.md`、`scripts/audit_engine.py`、`scripts/report.py` 与其余资源已经就绪。仅运行经检查、与本任务相关的脚本。Python 3.10+ 可用于正式评分，浏览器、Node 和 Lighthouse 为可选取证能力。

如果用户只需要本次评估，直接在任务工作区使用以上文件即可。如果用户明确要求永久安装，优先使用当前宿主实际开放的原生安装/导入功能。支持 Skills CLI 的 Agent 可运行 `npx skills add https://github.com/stoneyang0213/b2b-website-audit --skill b2b-website-audit`；WorkBuddy 与豆包工作可采用各自的 ZIP 导入功能。如平台没有向 Agent 开放原生导入接口，如实说明并提供真实下载路径。

## 2. 向客户收集信息

使用 `references/interview.md` 和 `references/interview.json`。每轮把主动提供的信息合并到私有 intake.json，运行 `python -X utf8 SKILL/scripts/interview.py intake.json`，把 SKILL 换成实际目录。只问返回的这一题并立即停下。无法执行脚本时，按同一题库和条件跳转。选择公开检测后跳过全部后台资料。选择补充数据才逐轮询问，每种都可跳过。流程完成后再测评，生成报告时传入 `--intake intake.json`。

## 3. 检测并生成报告

能自动检测的先实测。capture.py capture 自动尝试本地 Lighthouse，未完成的公开页面再尝试 Google PageSpeed Insights。限制外部测速时传 --local-only。用宿主自行采集时按 workflow.md 单独执行 performance.py。逐页核对结果与未测原因，云端参考值单列，禁止把未测当零分或满分。无需客户代为测速。

按照 `SKILL.md`、固定规则及 `references/workflow.md` 逐项执行。记录真实网页证据，使用固定程序计算分数及生成 HTML。无网络、脚本或某项取证工具时披露具体限制，不能编造检测数据。缺少正式评分所需能力时输出已完成的部分，并说明综合分待测。

检测任务只访问与客户确认的网站相关的公开页面。真实对外提交询盘、发布客户报告或向第三方发送内容须有相应授权。用户的检测原始资料和结果保存在本次任务工作区，不要上传至本 GitHub 仓库。

## 4. 交付成果

交付独立 `report.html`。保留本期评分与证据文件供后续复测。用户要求在线转发时，使用宿主真实可用的 HTML 分享功能并返回实际发布链接。如果没有此功能，直接交付 HTML 文件。WorkBuddy 的官方发布操作见 [HTML 轻量发布](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Library/Lightweight-Publish)。
