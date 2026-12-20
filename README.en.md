# Lingtu TikTok Video and Photo Batch Publisher

**[Published versions on GitHub](https://github.com/jasonxu591-cmd/lingtu-tiktok-video-publisher/releases)** · [Guide in Chinese](https://link2.cn/t/tiktok-video-publish-workflow#guide) · [Release notes](https://github.com/jasonxu591-cmd/lingtu-tiktok-video-publisher/releases/latest) · [简体中文](README.md)

Drop videos or folders into Codex or WorkBuddy. Specify the TikTok accounts, products and time zone. The workflow checks for duplicates and schedules videos for each account. Review the videos, captions, product links and local posting times before approving the batch.

![Local dashboard with task counts and filters for account, date and status](docs/images/dashboard-preview.png)

*The screenshot uses fictional coffee mug videos. The download starts with an empty dashboard. The interface and online guide are in Chinese.*

## Local views in v0.8.0

Open 发布管理.html and choose 打开五项离线演示 to try the media browser, account and product pickers, music player and scheduling calendar. Paste your selections back into the conversation. Local scripts summarize large results. Publishing still requires explicit approval of the complete batch preview.

## Try an example

Drop a folder of six videos into the conversation and ask:

> Use only the new videos in this folder. Split them evenly between the two Business accounts I select. Post each video once, without product links. Schedule one per account per day at 10 AM New York time, starting after each account’s last scheduled post. Use English captions, original audio and the first frame as the cover. Show me the full preview first.

If all six videos are new, each account gets three. Check the calendar by account and date. To change the schedule, try “Move the second video to 3 PM local time and keep everything else the same.” Review the updated batch before approving it.

## Quick start

1. Follow the [setup guide](https://link2.cn/t/tiktok-video-publish-workflow#setup) or extract the entire ZIP and open the folder containing `发布管理.html` in Codex or WorkBuddy.
2. Send **启动** (start) in the project chat. Follow the prompts to check Lingtu AI authorization and TikTok accounts. Reopen the same folder next time. The local dashboard lets you copy prompts.
3. Drag in files or folders, provide a local path or place videos in `待发布/`. Put product information and captions in `参考/`. Import checks copies for duplicates and leaves originals in place.
4. Verify TikTok Shop products for shoppable videos. Use a Business account for videos without product links. Approve the complete preview to submit the batch.

## Track progress

Open `发布管理.html` to filter by account, date or status. Ask the agent to update the previous batch’s results, then reopen the dashboard. Refreshing the browser only reloads the local snapshot. Reports are in `输出/`.

Scheduled posts can remain pending after submission. Only `SUCCESS` and `COMPLETED` count as published. Check the original tasks before retrying or switching computers. Share the clean ZIP above to keep your media and account records private.

## Verification

Version 0.8.0 passed 76 local tests. An earlier version was tested in Codex for uploads, scheduling and status queries with one Business account. Final publication, live archiving, multiple accounts, shoppable videos and WorkBuddy still need end-to-end verification.

## Contact

Scan the WeChat code to contact Lingtu AI support. Mention “视频发布” in your request.

<img src="docs/images/wechat-qr.png" width="220" alt="Lingtu AI support on WeChat">

[Lingtu AI tools](https://link2.cn/) · [Lingtu AI](https://ailingtu.com/) · [TikTok Carousel Workflow](https://github.com/jasonxu591-cmd/lingtu-tiktok-carousel)
