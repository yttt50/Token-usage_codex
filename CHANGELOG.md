# 更新日志 / Changelog

## [1.2.0](https://github.com/yttt50/Token-usage_codex/releases/tag/v1.2.0) · 2027-01-01

- 新增中英文切换，覆盖图表、核对说明、异常提示和 CSV 表头。切换时保留日期和筛选。
- GitHub Pages 体验页与桌面程序共用界面。演示数据通过虚构日志生成，截图也来自演示。
- 新增图标、Windows 文件属性、MIT 许可、隐私说明和问题模板。
- Windows 自动构建会运行回归测试、打包并生成 `SHA256SUMS.txt`，再用 Edge 检查快照和演示。
- 沿用 1.1.0 的用量统计规则。Windows 版保持未签名。

Switch between Chinese and English across charts, audit details and exports. Try the dashboard with synthetic logs on GitHub Pages. The Windows build includes a custom icon, version metadata and license notices. CI runs packaging and browser checks. Accounting rules remain unchanged from 1.1.0.

## [1.1.0](https://github.com/yttt50/Token-usage_codex/releases/tag/v1.1.0) · 2027-01-01

优先使用逐响应记录，修正上下文压缩和分支回放的统计，增加用量核对、活动热力图、日期范围、深色模式和轮次明细。

Prioritize response records, account for compactions and inherited history, and add audits, a heatmap, custom dates, dark mode and turn details.

## [1.0.1](https://github.com/yttt50/Token-usage_codex/releases/tag/v1.0.1) · 2027-01-01

项目更名为 Token usage_codex。Renamed the project to Token usage_codex.

## [1.0.0](https://github.com/yttt50/Token-usage_codex/releases/tag/v1.0.0) · 2027-01-01

首个 Windows 便携版，支持本机日志、压缩归档、离线快照和 CSV 导出。

Initial portable Windows dashboard with local logs, compressed archives, offline snapshots and CSV exports.
