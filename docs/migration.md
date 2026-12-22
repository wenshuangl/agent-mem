# Upgrade from v0.2 · 旧数据迁移

[Home](../README.md) · [中文首页](../README.zh.md) · [Storage behavior](api.md)

## Before importing · 先保护原数据

Stop writers and back up the old workspace and any existing target directory, including SQLite sidecar files. Keep the original folder until you have verified the new one. Use a fresh destination for the first run. The importer reads the source files and writes to the target database.

先停止写入，备份源工作区和已有的目标数据目录，保留数据库附属文件。建议先导入空目录，确认结果后再切换客户端。旧版 JSON 图谱、向量索引、调度统计和反馈规则不会自动迁移。

| Input under the source directory | Import behavior |
| --- | --- |
| `MEMORY.md` | Saved under main at importance 7 or higher |
| `memory/*.md` | One fact per line under main. Skip headings, quotes and blank lines. Date prefix YYYY-MM-DD uses midnight UTC. Otherwise use file modification time. |
| `memory/hot_cache/AGENT.json` | JSON array for that agent. Each entry needs text, channel and timestamp. Importance is optional. Internal broadcasts are skipped. |

## Preview and apply · 预览与导入

Replace the example paths with your own. Run from the v1 checkout. Migration uses the default user and project. In PowerShell set `$env:AGENT_MEM_HOME` instead of using export.

```sh
export AGENT_MEM_HOME="$HOME/agent-mem-v1-trial"
uv run agent-mem migrate /path/to/old-workspace
uv run agent-mem migrate /path/to/old-workspace --apply
uv run agent-mem status
uv run agent-mem search "meeting" --archive
```

The first migrate command validates and deduplicates records inside a transaction and rolls it back. It may initialize an empty target database. With unchanged inputs the second command should report the same counts and commit them. Repeating the import should add zero records. An invalid date or malformed JSON aborts the transaction.

先看预览结果。added 是新增的 Markdown 记录，hot 是去重后的缓存记录，removed 是来源消失后将移除的未修正记录，preserved_edits 是保留的手动修订。过期记录不会出现在搜索结果中。HOT 按原 Agent 归属，可用 `uv run agent-mem --agent AGENT search QUERY --archive` 核对。

## Resync and rollback · 同步与恢复

- `daily` syncs main's local Markdown under the selected data directory. Re-run migrate with the same source path to sync a separate workspace. Neither command schedules background work.
- Import fingerprints include the source location. Moving the source may create a second set of records. An unchanged line deleted manually in AgentMem stays deleted on the next sync. Manual corrections and their revision histories survive removal of the source line.
- `uv run agent-mem export ./notes.md` writes current, owned, unexpired text, including archives. This readable export cannot restore IDs, history or permissions.
- To roll back, stop the new clients and server, point them back to the previous directory and regenerate their configuration. Restore the complete backup into a separate location if needed. Do not merge SQLite files by hand.

核对无误后，在相同的 AGENT_MEM_HOME 下重新生成客户端配置。要恢复旧库，先关闭新进程，切回备份目录并更新客户端配置。Markdown 导出仅供阅读，无法还原版本、授权和调度记录。
