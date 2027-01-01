# Token usage_codex

用浏览器查看本机 Codex 用量。按工作目录、会话、模型或日期追踪 Token，区分缓存输入、未缓存输入、普通输出和推理输出。支持 Windows 单文件运行，无需 API Key。

## Windows 快速开始

1. 从 [Releases](https://github.com/yttt50/Token-usage_codex/releases/latest) 下载 Windows x64 压缩包，解压后运行 `Token usage_codex.exe`。
2. 默认浏览器会打开本机面板。点击今日、本周、本月或全部历史切换范围。页面可见时每分钟刷新，也可手动刷新。
3. 在来源菜单中选择对话、子代理或自动审核。点击明细表头排序，可搜索并导出当前筛选结果为 CSV。

程序绑定 127.0.0.1 的临时端口。关闭标签页后，约 150 秒无请求便会退出。重新运行即可打开新面板。

## 数据范围与限制

- 默认读取用户目录下 .codex 的 sessions 和 archived_sessions，支持 .jsonl 和 .jsonl.zst。设置 CODEX_HOME 可切换数据目录。可选的 state_*.sqlite 索引以只读方式打开，用于补充会话名称、来源与模型。
- 按北京时间 UTC+8 汇总，本周从周一开始。项目按工作目录划分，同一仓库的不同工作树会分开显示。
- 从累计计数计算新增用量，遇到跳变时优先取单次值。为避免重复计入分支复制的历史，会跳过累计输入、缓存、输出、推理和总量完全相同的记录。独立会话恰好出现相同计数时可能少计。日志缺失、格式变化或会话继承都可能影响结果。
- 缓存属于输入，推理属于输出。只有总量的记录标为未分类。按内置的 [OpenAI API 价格](https://developers.openai.com/api/docs/pricing/) 估算美元等效成本，价格表日期见面板。缺失价格或缺少明细的用量不参与估算。请以服务商账单和套餐页面为准。
- 程序不上传日志，不使用 API Key。HTML 快照与 CSV 包含本机路径、会话名称等信息，请勿公开分享。提交问题时请使用虚构数据。

## 从源码运行

Windows PowerShell，建议使用 Python 3.11。

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python panel.py
~~~

生成独立 HTML 快照、运行合成日志测试及构建 Windows 程序：

~~~powershell
.\.venv\Scripts\python panel.py --snapshot TokenReport.html
.\.venv\Scripts\python -m unittest -v
.\.venv\Scripts\python -m pip install -r requirements-build.txt
.\.venv\Scripts\python -m PyInstaller --clean --noconfirm Token-usage_codex.spec
~~~

构建结果位于 dist 目录。发布包随附第三方许可声明。此项目为独立工具，与 OpenAI 无官方关联。
