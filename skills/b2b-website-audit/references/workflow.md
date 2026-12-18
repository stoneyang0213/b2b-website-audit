# 执行、输入与验收

## 1. 固定范围

公司名称、主评估 URL 必填。产品品类、目标客户/市场、语言、目标、已有基线及用户愿意提供的佐证分别登记，未知字段待确认。由用户确认主域归属。

按 scope-template.json 创建任务工作区 scope.json，换掉所有示例字段和占位 URL。BH 是首页，BA 公司介绍，BK 联系，BI 询盘，BC/BD 分类，BT 技术文章，B1–B6 产品。编号可扩展，必须唯一且与真实 URL 一一对应。首次评估后不得通过更换样本混算增长。

- 通常 8–15 个主站 URL，最多 20，尽量 3–6 款代表商品。产品存在但无公开详情，将产品编号写入 product_fields 与 unresolved_products（注明原因），不加入虚假 URL，未取得规则保留 unknown。missing_page_roles 列出未找到的页面类型。
- 按品类选择最相关的 6 个字段，例如接口、材料、长度、线规、额定值、接线、速率、安装、环境要求。正式基线固定后不改。服务型 B2B 可选择可核实的服务规格与条件；当前产品规则不适用时明确局限。
- reference 仅限客户确认的关联域名。H 对照首页、K 对照联系页等；无对照站时 groups.contacts 为空组。不适用的权重明确列出。company_facts 固定为名称、经验及市场数三个判断对象，没有可比意义的陈述请标为 na 并说明原因。
- performance.pages 固定首页及一个代表产品页面；次数和工况不变。无法取得产品页时保留真实页面并披露缺口。
- 只使用公开 URL，无口令或私密查询。allowed_asset_hosts 仅列明渲染所需且已确认的公开 CDN。

## 2. 执行命令

下列 SKILL 为实际安装目录。所有命令在任务工作区运行。Python 3.10+（也可用 python3）；固定 HTML 解析库和两个 robots 解析器源码已随包提供。Node 支持 TypeScript 类型擦除时可运行 OpenSEO；否则 G01 保留未测。Playwright/Chrome 与 Lighthouse 是可选能力，不自动安装依赖或购买服务。

### A. 发现 URL

    python SKILL/scripts/capture.py --mode auto discover https://客户官网/ discovery

discovery/discovery.json 是首页实际链接候选。必要时用宿主网页工具读少量分类或地图找到真实 URL，再完成 scope.json。拒绝、限流或 robots 不可读时保留事实，不绕过明确的访问拒绝。

### B. 新建独立运行

    python SKILL/scripts/audit_engine.py --scope scope.json init audit-run-001

创建新目录，复制原字节 scope.json，生成空人工 review.json 与固定样本清单。每轮新目录，复测不覆盖旧证据。

### C. 只读采集（按宿主可用能力选择）

    python SKILL/scripts/capture.py --mode auto capture audit-run-001/scope.json audit-run-001/evidence

正常 Chrome/Playwright 可用时取初始响应和可见正文，其余情况 HTTP-only。HTTP-only 无法证明浏览器可访问或渲染，因此 T01、G02 及需渲染验证项留待补测。响应保存于 evidence/raw 与 evidence/render，每条记录包含 id、url、start、status、final、method、headers、file、bytes 等，浏览器可用时另存 text、forms 和 browser 版本。遵守 robots、HTTP 拒绝和限速，仅采样公开页。

如用宿主网页读取或浏览能力代替采集器，保存实际主文档响应为 evidence/raw/<ID>.html，生成 evidence/render/<ID>.json，至少记录真实 URL、时间、HTTP 状态、最终 URL、方法、响应文件、响应头、浏览器版本与可见 text（如有）。robots/sitemap 使用 BR.txt、BS.xml；不可获得原件时不造文件。搜索摘要可作旁证，无实际响应则不能宣称源码检查。完整响应与截图只留任务工作区。

### D. 性能（可选）

    python SKILL/scripts/performance.py audit-run-001/scope.json audit-run-001/evidence --cli /实际安装路径/lighthouse

固定 Lighthouse 13.8.0、mobile、simulate、RTT 150ms、1638.4kbps、CPU 4 倍降速、412×823、冷启动；最多两页、各三次。无 CLI 留未测，不安装全套工具拖延报告。TBT 是实验指标，真实 URL 级 CWV 需现场数据。比较记录 Chrome 主版本，工况改变的权重剔除出同口径增长。可从宿主取得实际 Lighthouse JSON 存 evidence/performance，必须有数值、设置、时间和最终 URL。

## 3. 人工核查工作表

review.json 列明人工规则的通过条件及固定对象。每个单位填写：

    {"state":"pass","note":"本页实际说明10 pcs minimum order","public_note":"明确10件起订","evidence":["raw/B1.html","render/B1.json"]}

pass / fail / unknown / na。fail 有实际检测与明确不满足；unknown 无可靠结果；na 为真正不适用及原因。pass/fail 必须有新证据相对路径、具体观察或检查位置。只适宜对外的摘要才写 public_note。

- G02 锚点 pass 填 quote（本期原文），初始 HTML 与渲染文字都必须检出。语义锚点固定，原句可更新。
- P01 规格字段 pass 填 value（具体原字串值），产品详情文本与可见文字均检出；未解释矛盾为 fail，注明原文和条件，另填 conflict: true。没有确认的媒体内容不推断。
- G05：无依据的零价、错误金额或币种为 fail；询价站若未声明虚假机器报价也可通过。
- P02：公开料号与机器 SKU 的可追溯关系；不存在这一映射不等于产品没有其他型号。
- C04、T05、Q04 需要证书原件、URL 级现场 CWV、企业授权实发的送达证据。无资料/授权为 unknown。
- Q03 检查数量字段或可见数量指引。电话、邮箱存在不证明实际送达。
- I01 针对英文主站。指定其他主语言时声明适用限制，其他语言没有开设不构成失败。

完成自动检测与人工证据合成：

    python SKILL/scripts/audit_engine.py --scope audit-run-001/scope.json observe audit-run-001/evidence audit-run-001/review.json baseline-YYYYMMDD audit-run-001/observations.json
    python SKILL/scripts/audit_engine.py --scope audit-run-001/scope.json score audit-run-001/observations.json audit-run-001/score.json

observe 复用双 robots 解析器、自动元数据/结构化类型/性能等并核对人工正例。解析器未同时运行或有异议，G01 保留 unknown。sitemap index 并非页面 loc 表，子地图未测时维持未知。

如只能用宿主工具分项取证，可用 observation-template 建立全量 unknown 的模板，填核实后的数据及证据。固定单位不得改名或删掉；动态地图 ratio 的 state=measured、passed=不同 loc 数、total=总 loc 数、evidence=原件路径；未测 ratio state=unknown。seal 核验原件与 SHA-256，G02/P01 正例仍需 raw 与浏览器文字字面匹配。

    python SKILL/scripts/audit_engine.py --scope audit-run-001/scope.json observation-template baseline-YYYYMMDD audit-run-001/observations-unsealed.json
    python SKILL/scripts/audit_engine.py --scope audit-run-001/scope.json seal audit-run-001/evidence audit-run-001/observations-unsealed.json audit-run-001/observations.json

无法核查的留未测。全部未测显示「待测」。不同模型的人工理解可能不同；准确引用、规则判定和固定计算用于控制差异。

## 4. 单文件 HTML 与业务分析

制作仅含适宜分享内容的 commentary.json，其内容不影响得分：

    {
      "overview": "先修正采购资料与询盘信息，再验证首屏体验。",
      "rules": {
        "P05": {
          "diagnosis": "六个采样商品仅一款正文有数字 MOQ，定位见 B1。",
          "priority": "P1",
          "action": "补齐常规与定制产品的最小订货量及适用条件。",
          "acceptance": "原六页逐个检查，数字 MOQ 与单位可见。"
        }
      }
    }

示例仅示字段格式，实际发现、优先级、影响和动作全部按本次真实证据填写。主要扣分规则填 diagnosis/action/acceptance；未测指标只给补测目标。P0 必须基于实际风险。report.py 自动生成每项实得/满分、通过/适用数量与缺口。原始数据不嵌入公开 HTML；证据 URL 可点击，手工原句仅在明确适合分享时填 public_note。不要另外生成模型主观总分或未来预测。

    python SKILL/scripts/report.py --scope audit-run-001/scope.json --observations audit-run-001/observations.json --evidence audit-run-001/evidence --commentary audit-run-001/commentary.json --output audit-run-001/report.html

主交付独立 HTML；留档 scope.json、observations.json、score.json、原始证据与 commentary。基线证据 ZIP 可单独交给用户，默认仅本地保留。在线分享用平台真正生成的链接。

## 5. 整改后复测

使用同一 scope.json 原字节及相同 rubric，新目录新采集、新填写。环境变化单独披露。实际复测：

    python SKILL/scripts/audit_engine.py --scope audit-run-002/scope.json compare audit-run-001/observations.json audit-run-002/observations.json audit-run-002/comparison.json
    python SKILL/scripts/report.py --scope audit-run-002/scope.json --observations audit-run-002/observations.json --previous audit-run-001/observations.json --evidence audit-run-002/evidence --commentary audit-run-002/commentary.json --output audit-run-002/report.html

比较输出 comparable_delta、共同测得权重和共同已测百分制变化、变化的规则/样本及双方证据编号。newly_measured_weight、lost_measured_weight 与 incomparable_weight 分开记录；规则或范围签名不同拒绝比较，建立新基线。

## 技术依据与开源组件

- [Web Vitals](https://web.dev/articles/vitals)、[Lighthouse TBT](https://developer.chrome.com/docs/lighthouse/performance/lighthouse-total-blocking-time)、[结构化数据质量](https://developers.google.com/search/docs/appearance/structured-data/sd-policies)、[搜索摘要](https://developers.google.com/search/docs/appearance/snippet)。
- [OpenSEO 0.3.0 固定提交](https://github.com/alexsilver8/open-seo/tree/27108f406a65645a6a360d9bc4d013ef1c2031e3)（MIT）、[GEO Optimizer 4.33.0 固定提交](https://github.com/Auriti-Labs/geo-optimizer-skill/tree/6842566259f8f434ab06974360a1750132afabad)（MIT），使用已审核的 robots 模块而非完整联网扫描。
- Beautiful Soup 4.13.4、Soup Sieve 2.7、typing-extensions 4.14.1 固定运行代码与许可证随包提供。没有大模型 API key 与付费服务依赖。业务项、权重为内部自定义。
