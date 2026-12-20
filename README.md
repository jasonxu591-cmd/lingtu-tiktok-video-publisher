# 灵途 TikTok 视频批量发布

把本地视频或文件夹拖进对话，用对话安排账号、商品和发布时间。提交前，先在本地 HTML 预览里逐条核对视频、文案、账号、商品和当地时间。只有你明确确认后，Agent 才会提交这一批任务。

## 第一次使用

1. [下载 v0.6.0 完整工作流](https://github.com/jasonxu591-cmd/lingtu-tiktok-video-publisher/releases/download/v0.6.0/lingtu-tiktok-video-publisher-V0.6.0.zip) 并解压，保留隐藏的 `.workflow/` 目录。用 Codex 或 WorkBuddy 打开整个文件夹。
2. 打开根目录的 `使用指南.html` 查看离线指南，或直接阅读[使用指南](.workflow/使用指南源稿.md)。
3. 将下面这段话发给 Agent，先检查环境。

> 请读取 AGENTS.md，检查灵途 CLI、lingtu-video-publish 技能、Python 3.9+ 和 ffprobe，再检查灵途 AI 凭证和 TikTok 账号授权。先不要上传视频或提交任务。

如需安装，请参考[灵途 CLI 安装指南](https://lingtuzaowu.com/cli/install.md)。请在本机完成授权，勿将密钥粘贴到聊天或仓库。

## 试一批视频

将视频或文件夹拖入对话，或将原视频放进 `待发布/`，商品资料和已有文案放进 `参考/`。也可以直接指定本机视频目录。

> 帮我检查待发布目录，列出重复或曾提交的视频。用我的 TikTok Business 账号发不带货视频，按纽约时间每天上午 10 点发一条。先跟我确认账号和开始日期，再给我逐条预览。

带货时请说明每条视频对应的 TikTok Shop 商品。多账号发布时，请说明每条只发一次，还是每个账号都发全部。

## 查询结果

打开 `发布管理.html` 查看本地进度，在 `输出/` 查看报告。已提交的定时任务可能仍在等待平台执行。只有平台返回 `SUCCESS` 或 `COMPLETED` 才计入发布成功。后续可以说「查一下上批视频的状态」，Agent 会核对原批次。

仓库只包含工作流模板。复制目录不会迁移 CLI 的提交记录。换电脑后请先核对原任务，避免重复发布。

## 验证范围

v0.6.0 支持导入去重、按账号续排、卡片预览和离线演练。内容分析需主动提出，抽帧需要 FFmpeg。个人偏好和素材库仅保存在本机，请勿分享使用过的目录。

旧版已在 Codex 上验证单账号 Business 视频上传、定时提交和状态查询。平台最终成功、真实归档、多账号、带货和 WorkBuddy 仍待完整验证。详见[验收摘要](.workflow/验收记录.md)。

本地测试使用临时素材，不提交平台任务。

```sh
python3 -m unittest discover -s .workflow/tests -v
```
