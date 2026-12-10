# novel-repo-radar

固定爬取 GitHub 上 AI 小说写作相关仓库的元数据，每 2 小时自动更新，用于跟踪新出的小说写作项目。

## 数据来源与方式

- GitHub Search API（`search/repositories`），关键词：ai novel / ai novel writing / novel generator ai / webnovel ai / fiction writing ai / story writing agent llm / 小说生成 / AI小说 / 网文 AI 写作 / 长篇小说 生成 / novel writing agent / book writing ai agent
- 每个关键词按更新时间、star 数、创建时间三种排序各取 Top 20，遵守 Search API 限速（未认证 10 次/分钟，Actions 内用 GITHUB_TOKEN 30 次/分钟）
- 只存元数据：仓库名、地址、stars、forks、语言、许可证、创建/更新/推送时间、描述、topics。不下载任何仓库正文/代码。

## 数据文件

- `data/YYYY-MM-DD/repos.csv` / `repos.jsonl`：当日去重快照（按 stars 降序）
- `data/YYYY-MM-DD/summary.json`：当日汇总（总数、新增数、Top10、错误）
- `data/latest.csv`：最新快照副本
- `data/seen.json`：历史见过的仓库 id → 首次发现日期，用于增量标记 `is_new`

## 自动运行

GitHub Actions 每 2 小时运行 `collect.py`，有新增仓库才自动提交快照（无新增不提交，避免刷屏），也可手动触发。每次 36 个 Search 请求，Actions 内认证限速 30 次/分钟，间隔 2.2 秒，远低于限额。
