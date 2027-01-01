# Token usage_codex

**[中文](README.md) · [English](README.en.md)**　[Changelog](CHANGELOG.md) · [Privacy](PRIVACY.md#privacy) · [MIT](LICENSE)

See which projects, sessions and turns account for your Codex token usage. The portable Windows x64 app runs locally in your browser without an API key.

[![Download Windows x64](assets/download.svg)](https://github.com/yttt50/Token-usage_codex/releases/latest)　[![Open the interactive demo](assets/demo.svg)](https://yttt50.github.io/Token-usage_codex/#en)

The [interactive demo](https://yttt50.github.io/Token-usage_codex/#en) and screenshot use fictional data. To see your own usage, download the app or run it from source.

[![Dark dashboard showing daily usage, a cache breakdown and fictional projects](assets/preview-en.png)](https://yttt50.github.io/Token-usage_codex/#en)

## Quick start

1. Download the attachment ending in `windows-x64.zip` from [Releases](https://github.com/yttt50/Token-usage_codex/releases/latest). [Verify the ZIP](#verify-a-download), extract it and run `Token usage_codex.exe`. The app is unsigned. No certificate installation is required.
2. Your default browser opens the dashboard. The first scan includes archived and compressed logs. The visible page refreshes every minute. Use the header to refresh manually or switch theme and language.
3. Pick a card, adjust the dates, or select a heatmap cell to see an hourly chart. Ranges longer than 90 days are grouped by month. Select a bar to zoom in.
4. Select a project and then a session to inspect its turns. Filters apply across the dashboard. Search only affects details and CSV, which includes every matching row.
5. Open **Usage audit** to check the selected breakdown and the full history. Select **Compactions** in the records menu to isolate context compaction usage.

The server listens only on a random port on `127.0.0.1`. It exits after about 150 seconds without requests once all dashboard tabs are closed. If the connection drops after sleep, reopen the app.

## Accounting

| Source | Counted usage | Cross-check |
| --- | --- | --- |
| Responses | Read `token_usage_record.usage` once per response ID | Sum all five fields per turn and compare with the final `turn_token_usage` |
| Compactions | Match the compaction response ID and count unique usage records | Include in turn checks. Context length alone cannot establish token usage |
| Legacy notifications | Reconcile unpaired `token_count` events by session, skipping repeats and identified parent history | Compare legacy-only sessions with the index total minus their starting balance |
| Gaps | Recover only the uncovered difference between comparable cumulative readings | Keep the project and session, use the later timestamp and leave model, turn, request count and cost unassigned |

For example, two responses of 100 and 20 tokens plus a 30-token compaction total **150 tokens**, even if the cumulative notification only reaches 120. Duplicate notifications add nothing.

- **Total = input + output + unclassified.** Input includes cached tokens. Output includes reasoning. Incomplete records retain the available total. Index values never add to usage.
- Days follow UTC+8 and weeks start on Monday. The app uses response timestamps where available and notification timestamps for legacy records. Working directories define projects. A `turn_id` can span multiple responses.
- Unattributed starting balances are listed separately and excluded. Deleted, damaged or changing logs, inherited history and gaps spanning days can affect attribution. Checks cover the available local records. They cannot establish activity on other devices or remaining subscription quota.
- Cost estimates use a built-in [API pricing](https://developers.openai.com/api/docs/pricing/) snapshot. **How it works** shows the date and assumptions. An asterisk means partial pricing and a dash means no estimate. Refer to your provider for actual charges.

## Local data

The app reads `.jsonl` and `.jsonl.zst` in `~/.codex/sessions` and `~/.codex/archived_sessions`. If available, it opens the `state_*.sqlite` session index read-only. Set `CODEX_HOME` to use another directory. **Keep snapshots and CSVs private.** They can contain session titles, paths and IDs. See [Privacy](PRIVACY.md#privacy).

## Verify a download

Save the ZIP and `SHA256SUMS.txt` from the same release in one folder. Run these commands there in PowerShell. A match returns `True`.

~~~powershell
$expected, $file = (Get-Content -LiteralPath .\SHA256SUMS.txt -Raw).Trim() -split '\s+', 2
(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -eq $expected
~~~

## Run from source

Use Python 3.11 in Windows PowerShell from the repository root.

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python panel.py
~~~

To generate a private snapshot, run the tests, regenerate the public sample and build the portable release, use the following commands.

~~~powershell
.\.venv\Scripts\python panel.py --snapshot TokenReport.html
.\.venv\Scripts\python -m unittest -v
.\.venv\Scripts\python -m scripts.build_demo
.\.venv\Scripts\python -m pip install -r requirements-build.txt
.\.venv\Scripts\python -m scripts.build_release
~~~

The executable, ZIP and checksum are written to `dist`. The [Windows workflow](.github/workflows/windows.yml) also tests the packaged dashboard and demo in Edge. Please use only fictional data in [issue reports](https://github.com/yttt50/Token-usage_codex/issues/new/choose).

This independent project has no official affiliation with OpenAI. The project uses the [MIT License](LICENSE). See [licenses](licenses) for bundled runtime notices.
