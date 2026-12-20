# Lingtu TikTok Video Batch Publisher

**[⬇ Download the latest ZIP (v0.6.2)](https://github.com/jasonxu591-cmd/lingtu-tiktok-video-publisher/releases/download/v0.6.2/lingtu-tiktok-video-publisher-V0.6.2.zip)** · [Guide in Chinese](https://link2.cn/t/tiktok-video-publish-workflow#guide) · [Release notes](https://github.com/jasonxu591-cmd/lingtu-tiktok-video-publisher/releases/latest) · [简体中文](README.md)

Drop videos or folders into Codex or WorkBuddy. Specify the TikTok accounts, products and time zone. The workflow checks for duplicates and schedules videos for each account. Review the videos, captions, product links and local posting times before approving the batch.

![Local dashboard with task counts and filters for account, date and status](docs/images/dashboard-preview.png)

*The screenshot uses fictional coffee mug videos. The download starts with an empty dashboard. The interface and online guide are in Chinese.*

## Try an example

Drop a folder of six videos into the conversation and ask:

> Use only the new videos in this folder. Split them evenly between the two Business accounts I select. Post each video once, without product links. Schedule one per account per day at 10 AM New York time, starting after each account’s last scheduled post. Use English captions, original audio and the first frame as the cover. Show me the full preview first.

If all six videos are new, each account gets three. Check the calendar by account and date. To change the schedule, try “Move the second video to 3 PM local time and keep everything else the same.” Review the updated batch before approving it.

## Quick start

1. Extract the entire ZIP, including the hidden `.workflow/` directory. Open the folder in Codex or WorkBuddy. Open `发布管理.html` and click “使用指南” at the top right to view the [online guide](https://link2.cn/t/tiktok-video-publish-workflow#guide).
2. Ask your agent to read `AGENTS.md` and check Python 3.9+, ffprobe, the [Lingtu CLI](https://lingtuzaowu.com/cli/install.md), the `lingtu-video-publish` skill and account authorization without uploading or submitting anything. Complete authorization locally. Keep credentials out of chat and Git.
3. Drag in files or folders, provide a local path or place videos in `待发布/`. Put product information and captions in `参考/`. Import checks copies for duplicates and leaves originals in place.
4. Verify TikTok Shop products for shoppable videos. Use a Business account for videos without product links. Approve the complete preview to submit the batch.

## Track progress

Open `发布管理.html` to filter by account, date or status. Ask the agent to update the previous batch’s results, then reopen the dashboard. Refreshing the browser only reloads the local snapshot. Reports are in `输出/`.

Scheduled posts can remain pending after submission. Only `SUCCESS` and `COMPLETED` count as published. Check the original tasks before retrying or switching computers. Share the clean ZIP above to keep your media and account records private.

## Verification

Version 0.6.2 passed 60 local tests. An earlier version was tested in Codex for uploads, scheduling and status queries with one Business account. Final publication, live archiving, multiple accounts, shoppable videos and WorkBuddy still need end-to-end verification.

## Contact

Scan the WeChat code to contact Lingtu AI support. Mention “视频发布” in your request.

<img src="docs/images/wechat-qr.png" width="220" alt="Lingtu AI support on WeChat">

[Lingtu AI tools](https://link2.cn/) · [Lingtu AI](https://ailingtu.com/) · [TikTok Carousel Workflow](https://github.com/jasonxu591-cmd/lingtu-tiktok-carousel)
