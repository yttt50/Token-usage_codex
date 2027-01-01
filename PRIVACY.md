# 隐私说明

[English](#privacy)

## 本机程序

- 程序从 Codex 数据目录的 `sessions` 和 `archived_sessions` 读取普通日志和压缩归档。默认目录为 `~/.codex`，可通过 `CODEX_HOME` 指定。若存在可用的 `state_*.sqlite`，程序以只读方式读取会话名称、来源、模型与核对用的累计值。
- 程序只保留统计所需的用量和元数据。面板不展示消息正文，但会话名本身可能包含提示词片段。运行期间会在内存中缓存已解析的记录，退出后释放。程序不会修改原始日志。
- 浏览器通过 `127.0.0.1` 上的随机端口和随机路径访问本机服务。程序没有遥测或日志上传功能，统计无需 API Key。请勿转发此端口或分享页面地址。打开面板中的外部链接时，浏览器会访问对应网站。
- 浏览器可能保存语言和外观偏好、历史记录与下载记录。共享电脑上请使用自己的浏览器配置，查看完毕后关闭标签页。

## 文件与反馈

离线 HTML 内嵌完整统计数据，切换筛选不会移除其他记录。CSV 包含全部匹配行，可能包含会话名、项目路径、标识、模型和时间。请妥善保管导出文件。公开反馈请使用虚构记录或体验页截图，勿上传真实日志、数据库、密钥或私人报告。

## GitHub Pages

体验页只加载公开的界面和模拟数据，没有文件上传或扫描本机目录的入口。浏览器会向 GitHub Pages 请求静态资源。公开样例由 [生成脚本](scripts/build_demo.py) 在临时目录构造，自动测试会比对生成结果。

---

# Privacy

## Local app

- The app reads plain and compressed logs from `sessions` and `archived_sessions` under `~/.codex` or `CODEX_HOME`. When available, it opens a `state_*.sqlite` index read-only for titles, sources, fallback models and cross-checks.
- The parser retains usage and associated metadata. The dashboard omits message bodies, although a title may itself contain part of a prompt. The in-memory cache lasts until the process exits. The app leaves the original logs unchanged.
- Your browser connects to a random port and path on `127.0.0.1`. The app has no telemetry or log upload feature and needs no API key. Keep the local URL private and avoid forwarding the port. Opening an external link contacts that site.
- Your browser may retain language and theme preferences, history and download records. On shared devices use your own browser profile and close dashboard tabs when finished.

## Exports and reports

An offline HTML snapshot embeds the full report even when filters hide rows. CSV contains every matching row. Both may reveal session titles, project paths, IDs, models and times. Keep these files private. Use invented examples or demo screenshots in public reports. Never submit real logs, databases, credentials or personal reports.

## GitHub Pages demo

The demo loads static assets and fictional data from GitHub Pages. It has no upload control or local directory scanner. The [generator](scripts/build_demo.py) creates synthetic logs in an isolated temporary directory. Automated tests check the published sample against a fresh build.
