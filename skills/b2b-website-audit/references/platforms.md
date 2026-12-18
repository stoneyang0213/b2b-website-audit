# 宿主兼容与 HTML 转发

本技能遵循 Agent Skill 的 SKILL.md、references、scripts、assets 目录结构。执行时由宿主平台选择和提供模型及权限。代码不调用模型 API。要完成确定性评分与复测，需要 Python 3.10+ 或等价、可验证的计算环境，并能保存证据文件。网络、浏览器、Node 和 Lighthouse 能力根据平台实际可用性降级。

## WorkBuddy

已查到官方支持：

- [技能](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)：左侧「专家·技能·连接器」进入技能板块，添加技能 → 上传技能，选择本地 ZIP，在已安装列表中启用。
- [结果查看](https://www.workbuddy.cn/docs/workbuddy/Results)：任务产物中可直接查看 HTML 网页和报告。
- [轻量发布](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Library/Lightweight-Publish)：打开实际报告 HTML，点击右上角分享 → 发布 → 发布为网站，平台生成 workbuddy.link/p/... 类型在线链接，持链接者可访问。发布前确认客户可分享范围；不默认开启公开发布，不以文件路径冒充在线链接。

可以用用户在 WorkBuddy 内实际选择的可执行任务模型，不需要绑定 GPT、Claude 或某厂商 API。具体是否支持运行脚本、访问网页或发布权限取决于版本、模型能力及用户设置。

## 豆包工作

[官方技能接入指南](https://open.doubao.com/document/doubao-developer-guide/skill-integration-guide) 说明独立技能包为 ZIP 根目录 SKILL.md，可含 scripts、references、assets。当前客户端如提供本地自定义技能上传，使用根目录版 ZIP。企业专属或公开上架按开放平台实际流程上传及审核。本技能不需要为客户配置指定模型 API。

尚未验证豆包工作当前版本的本地导入、脚本调用与 HTML 在线发布链路。如果宿主允许打开/预览并生成分享链接，则在用户明确授权后使用该真实分享功能；没有经过验证的分享入口时交付 report.html，不能凭空生成在线 URL。完整功能与入口以用户当前客户端为准。

## 交付方式与安全

HTML 使用单文件、内嵌 CSS、无远程字体、脚本服务、外部图片或本地文件依赖。公开来源链接是真实网页。原始响应、截图、内部资料及证据包默认只留在任务工作区。报告发布或转发前核对内容与接收者范围；公开链接通常不等于私有授权。分享能力由宿主管理，不在技能中硬编码个人官网、云服务账号或发布 Token。
