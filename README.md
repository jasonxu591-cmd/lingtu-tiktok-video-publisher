# 灵途 TikTok 视频批量发布

**[⬇ 下载最新版 ZIP（V0.6.2）](https://github.com/jasonxu591-cmd/lingtu-tiktok-video-publisher/releases/download/v0.6.2/lingtu-tiktok-video-publisher-V0.6.2.zip)** · [使用指南](https://link2.cn/t/tiktok-video-publish-workflow#guide) · [版本更新](https://github.com/jasonxu591-cmd/lingtu-tiktok-video-publisher/releases/latest) · [English](README.en.md)

把视频或文件夹拖进 Codex 或 WorkBuddy，告诉它发到哪些 TikTok 账号、是否挂商品、按哪个时区排期。工作流会检查重复素材，按账号安排时间。你可以在本地预览里逐条核对视频、文案、商品和发布时间，确认后再提交。

![灵途发布管理示例，展示等待发布、处理中和已发布的任务，以及账号、日期和状态筛选](docs/images/dashboard-preview.png)

*截图使用虚构的咖啡杯系列任务。下载包里的发布管理页从空白记录开始。*

## 先看一个例子

假设你有 6 条咖啡杯视频，想分给两个账号，每条只发一次。拖入文件夹后，可以这样说：

> 只处理这次拖入的新视频。把 6 条视频平均分给我选的两个 Business 账号，不挂商品。按纽约时间，每个账号每天上午 10 点发一条，从各自最后一条排期之后接着排。用英文文案、保留原声、首帧做封面。先给我完整预览。

如果 6 条视频都是新素材，两个账号各分到 3 条。打开预览，按账号和日期检查排期。如果想调整，可以说「把第二条改到当地下午 3 点，其他不变」。改完后再核对整批预览。

## 快速开始

1. **解压完整 ZIP**，保留隐藏的 `.workflow/` 目录。用 Codex 或 WorkBuddy 打开整个文件夹，打开 `发布管理.html`，点击右上角的「使用指南」查看[在线指南](https://link2.cn/t/tiktok-video-publish-workflow#guide)。
2. **检查环境和授权**。把下面这段话发给 Agent，按提示完成本机配置。

   > 请读取 AGENTS.md，检查 Python 3.9+、ffprobe、灵途 CLI 和 lingtu-video-publish 技能，再检查灵途 AI 凭证和 TikTok 账号授权。先不要上传视频或提交任务。

3. **导入视频**。拖入本地文件、文件夹，或指定本机路径。也可以把视频放进 `待发布/`，将商品说明和已有文案放进 `参考/`。导入时会校验副本并按内容去重，原片留在原处。
4. **核对后提交**。带货视频要逐条确认 TikTok Shop 商品。不带货视频使用 Business 账号。确认预览后，Agent 才会提交这一批任务。

安装与授权可参考[灵途 CLI 安装指南](https://lingtuzaowu.com/cli/install.md)。请在本机完成授权，勿将密钥粘贴到聊天或仓库。

## 查看进度

双击 `发布管理.html`，按账号、日期或状态筛选任务。在对话里说「更新上批视频的发布结果」，再打开管理页查看最新记录。刷新浏览器只会重新加载本地快照。逐批报告保存在 `输出/`。

**已提交的定时任务可能仍在等待发布。** 只有平台返回 `SUCCESS` 或 `COMPLETED` 才计入发布成功。换电脑或查询中断时，先核对原任务，避免重复提交。分享工作流时请使用顶部的干净下载包，保护本机素材和账号记录。

## 验证范围

V0.6.2 已通过 60 项本地测试。旧版在 Codex 上验证过单账号 Business 视频上传、定时提交和状态查询。平台最终成功、真实归档、多账号、带货和 WorkBuddy 仍待完整验证。详见[验收摘要](.workflow/验收记录.md)和[本地工具说明](.workflow/本地工具说明.md)。

## 联系我们

使用中遇到问题，可扫码联系灵途 AI 团队，备注「视频发布」。

<img src="docs/images/wechat-qr.png" width="220" alt="灵途 AI 团队客服微信二维码">

[灵途 AI 导航](https://link2.cn/) · [灵途 AI](https://ailingtu.com/) · [灵途 TikTok 图文批量复刻](https://github.com/jasonxu591-cmd/lingtu-tiktok-carousel)
