# Token usage_codex

**[中文](README.md) · [English](README.en.md)**　[更新日志](CHANGELOG.md) · [隐私说明](PRIVACY.md) · [MIT](LICENSE)

在本机查看 Codex 用了多少 Token，找到消耗最多的项目、会话和轮次。支持 Windows x64 便携运行，无需 API Key。

[![下载 Windows x64 便携版](assets/download.svg)](https://github.com/yttt50/Token-usage_codex/releases/latest)　[![打开互动演示](assets/demo.svg)](https://yttt50.github.io/Token-usage_codex/#zh)

[在线体验](https://yttt50.github.io/Token-usage_codex/#zh)和下图都使用模拟数据。要查看自己的用量，请下载便携版或从源码运行。

[![Token usage_codex 中文面板，显示虚构项目、每日趋势和缓存占比](assets/preview-zh.png)](https://yttt50.github.io/Token-usage_codex/#zh)

## 开始使用

1. 从 [GitHub Releases](https://github.com/yttt50/Token-usage_codex/releases/latest) 下载名称以 `windows-x64.zip` 结尾的附件，解压后双击 `Token usage_codex.exe`。程序未签名，无需安装任何证书。可按[校验步骤](#校验下载文件)检查 ZIP。
2. 默认浏览器会打开本机面板。首次扫描包含历史记录和压缩归档。页面可见时每分钟刷新，也可以手动刷新。右上角可切换中英文和深浅色。
3. 点日期卡片或选择起止日期。点热力图中的日期看小时分布。超过 90 天的趋势按月展示，点柱形图可以逐级查看。
4. 在明细表中点项目，再点会话，即可查看轮次。筛选条件作用于面板，搜索只影响明细和 CSV。导出包含全部匹配行。
5. 点「用量核对」查看当前范围的分项和全库检查结果。在「全部记录」中选「压缩响应」可单独查看上下文压缩消耗。

程序只监听 `127.0.0.1` 的随机端口。关闭所有面板约 150 秒后服务自动退出。如果休眠后连接中断，请重新运行程序。

## 数字怎么算

| 日志来源 | 计入方式 | 核对方式 |
| --- | --- | --- |
| 普通响应 | 读取 `token_usage_record.usage`，按响应 ID 去重 | 每轮汇总五项用量，与最后的 `turn_token_usage` 比较 |
| 上下文压缩 | 通过压缩响应 ID 识别，只计有独立用量的响应，同一份记录只算一次 | 与普通响应一起核对轮末值。仅有上下文长度时不推测用量 |
| 旧版计数 | 对未配对的 `token_count` 按会话计算增量，跳过重复通知和已识别的父会话回放 | 仅含旧记录的会话与本地索引末值扣除起始基数后的结果比对 |
| 累计补差 | 两个可比较的累计值之间还有未覆盖的已知差额时，单独列出 | 放在后一次记录所在时段，保留项目和会话，不猜测模型、轮次、请求数或费用 |

例如，普通响应先后使用 100 和 20 Token，中间有一次独立的 30 Token 压缩。即使累计通知只到 120，三条响应合计仍为 **150 Token**。重复通知不会再次相加。

- **总量 = 输入 + 输出 + 未分类**。缓存已含在输入中，推理已含在输出中。明细不足时保留可用的总量。索引只用于核对。
- 按北京时间 UTC+8 归档，周一为每周起点。逐响应记录使用响应时间，旧记录使用通知时间。项目按工作目录区分，轮次按日志中的 `turn_id` 分组。
- 无法归属的起始基数单列且排除。日志删除、损坏、跨日补差、分支继承和写入中的文件可能影响结果。核对范围限于本机已有的记录，无法确认其他设备的消耗或账号余额。
- 等效费用使用内置的 [API 标准价格](https://developers.openai.com/api/docs/pricing/) 快照估算。价格日期和假设见「统计说明」。星号代表仅部分计价，短横线代表无法估价。请以实际账单为准。

## 本地数据

默认读取 `~/.codex/sessions` 和 `~/.codex/archived_sessions` 里的 `.jsonl`、`.jsonl.zst`，以及可用的只读 `state_*.sqlite` 会话索引。设置 `CODEX_HOME` 可以指定其他数据目录。**快照和 CSV 可能包含会话名、路径和标识，请勿公开上传。** 详见[隐私说明](PRIVACY.md)。

## 校验下载文件

把同一版本的 ZIP 和 `SHA256SUMS.txt` 放到同一目录。在该目录运行 PowerShell，结果应为 `True`。

~~~powershell
$expected, $file = (Get-Content -LiteralPath .\SHA256SUMS.txt -Raw).Trim() -split '\s+', 2
(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -eq $expected
~~~

## 从源码运行

在仓库根目录使用 Windows PowerShell 和 Python 3.11。

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python panel.py
~~~

以下命令分别生成私人离线快照、运行测试、重新生成模拟数据和构建 Windows 发行包。

~~~powershell
.\.venv\Scripts\python panel.py --snapshot TokenReport.html
.\.venv\Scripts\python -m unittest -v
.\.venv\Scripts\python -m scripts.build_demo
.\.venv\Scripts\python -m pip install -r requirements-build.txt
.\.venv\Scripts\python -m scripts.build_release
~~~

`dist` 中包含 EXE、便携 ZIP 和校验文件。[Windows 工作流](.github/workflows/windows.yml)还会用 Edge 检查桌面快照和体验页。请只用虚构数据[反馈问题](https://github.com/yttt50/Token-usage_codex/issues/new/choose)。

本项目为独立工具，与 OpenAI 无官方关联。项目代码采用 [MIT 许可](LICENSE)，随包运行时的许可见 [licenses](licenses)。
