# 客户问答与 Google 数据

## 每轮操作

只发送 interview.json 中当前的一道题，然后等待客户回答。不要把本页或题库整段发给客户。把本轮已确认的答案合并至本次工作区的 intake.json，首轮可从空对象 `{}` 开始。程序每次读取当前进度，返回下一题或 READY。平台没有 Python 时也遵循同一顺序。客户要求帮助时只解释当前一步。

1. site 为客户确认的唯一主网址，含协议。多站时只问「这次以哪个网址为主？」。company 填正式名称。切换客户或主站时建立新任务文件，禁止沿用旧站经营数字。
2. mode 为 new 或 repeat。复测时检查原 scope.json、observations.json、证据、规则及网站，确认可比后 baseline 填 verified，沿用原采样和业务信息。基线缺失或范围变化则说明原因，改建新基线时填 new，不计算增长。
3. products、market、goal 依次填重点产品、市场与买家、主要目标。已知信息不重复问，可填 skip。只说「直接开始」且已确认公司和网址时，填 quick 为 true、mode 为 new、analysis 为 public。已明确要求复测的客户仍走复测分支。
4. analysis 为 public 或 extended。明确只看公开网站、没有统计或全部略过时选 public，立即跳过经营资料及披露问题。选 extended 后按 gsc → ga4 → crm 逐项提出请求。已提供的材料先识别，明确没有、跳过、不确定或稍后补的单项填 skip。一张图能解决的就不再要明细。客户只愿提供某一种时，其余直接填 skip。
5. 有任何汇总值才问 display，同意在可转发报告中列出填 yes，拒绝、跳过或不确定填 no。客户可随时要求只测公开网站。授权写入文件与授权公开发布分别处理。

客户不熟悉 Google 后台时，当前轮用白话解释「搜索结果里有多少人看到、多少人点进来」或「买家从哪里来、在站内做了什么」。可让网站运营同事协助提供一张现有的截图。没有统计也继续公开体检。客户只问如何准备材料时，可以单独解释其所问的资料。

## 数据处理

建议最近 90 个完整日，也接受客户现成的日期范围。这是便于对比的默认窗口。核对实际网址、起止日期、时区、设备及筛选条件。多域合并统计需标清资源范围，无法区分本次主站的汇总不用于该站结论。时间不同分别标注，复测用等长、同筛选条件的区间。没有上期就建立基线。勿索取口令、验证码、访问密钥、姓名或联系方式。

- GSC 搜索结果概览选网页搜索，取总点击、总展示、平均点击率与平均排名。用总点击和总展示计算 CTR，分母为零时留空。不要把查询明细之和当作总计。要查具体改哪一页时才补同筛选的页面或查询导出。收录问题另查网页索引或网址检查，点击量不能证明全站索引。
- GA4 流量获取按带来会话的来源/媒介查看。分析 Google 自然访问时核对 google / organic，全部渠道则明确标注。记录会话数，若已配置询盘关键事件，核实事件名称与触发含义后再记录次数。搜索点击、会话、按钮点击、客户确认的有效询盘各自独立，不能互相替代。
- 询盘只记录同范围、去重、去垃圾后的有效官网询盘汇总。没有可核对原件的口述数字留在访谈记录，不能直接证实 Q04 受控送达。
- 真实用户体验 T05 优先核查 PageSpeed Insights 的「此网址」现场数据。没有 URL 级数据时可接受客户提供的同页现场记录。整站来源、网址组、实验室值、GSC 点击和 GA4 访问数据均不可替代。无需客户准备 Lighthouse。

材料存于 intake.json 所在目录下独立的 private/ 子目录。逐项对照截图或导出，缺少的指标省略。缺站点、日期、范围或可核查文件时当前项追问一次，仍不清楚则填 skip。下方为结构示意，数字均属模拟。site 与 scope 的目标网站须一致。scope 和 event 仅填写可公开的简短说明。CLI 校验记录字段和文件存在性，原件内容由当前 Agent 核对。

```json
{
  "site": "https://example.invalid/",
  "company": "示例公司",
  "mode": "new",
  "products": "工业连接器",
  "market": "欧洲经销商",
  "goal": "有效询盘",
  "analysis": "extended",
  "gsc": {"site":"https://example.invalid/","file":"private/search.png","start":"2026-04-01","end":"2026-06-29","scope":"网页搜索 · 全部设备","clicks":15,"impressions":600,"position":12.3},
  "ga4": {"site":"https://example.invalid/","file":"private/traffic.csv","start":"2026-04-01","end":"2026-06-29","scope":"google / organic","sessions":13,"event":"generate_lead","key_events":2},
  "crm": "skip",
  "display": "yes"
}
```

可在交付后补录当前时间窗资料，重新生成 HTML。将新的经营汇总写入新一期 intake.json，始终保持评分 scope 不含经营数字。报告正文、截图、证据文件名和分享说明均需检查，防止泄露内部数据。

## 官方说明

- [Google 搜索与访问的口径](https://developers.google.com/search/docs/monitor-debug/google-analytics-search-console?hl=zh-cn)
- [Search Console 搜索结果效果报告](https://support.google.com/webmasters/answer/7576553?hl=zh-Hans)
- [GA4 流量获取情况](https://support.google.com/analytics/answer/12923437?hl=zh-Hans)
- [PageSpeed Insights 现场与实验数据](https://developers.google.com/speed/docs/insights/v5/about?hl=zh-cn)
