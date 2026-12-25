---
name: dashboard
description: Use when the user asks to open, refresh, or rebuild the vault dashboard, and when the brief or the wrap has pushed its commit.
---

# Dashboard

The dashboard is a claude.ai artifact of the Dashboard type (listed as "Data") that shows the vault: today's brief, the week, a project board, the open tasks, and the maintainer agents. It reads five JSON files that `scripts/export.py` writes from the vault. The vault lives at `$VAULT_DIR` (default `~/vault`). Its `CLAUDE.md` names the dashboard's URL under `## Dashboard`. Where that section replaces a step or names fewer datasets, follow the vault.

**The page** is `dashboard/index.html` in the vault when that file exists, and this skill's `assets/index.html` otherwise.

The dashboard holds a **snapshot**: it changes only when this skill uploads a new export.

## Tools

The steps name the `Artifact` and `ArtifactData` tools. In a session without them, use the `claude-artifacts` MCP server, whose tools may be deferred until a tool search loads them. They take the artifact's `slug` in place of `url`:

| Step says | `claude-artifacts` tool |
| --- | --- |
| `Artifact` `quickstart`, then publish with `type_url` | `list_types`, then `create_from_type` with the slug of the Dashboard type |
| `Artifact` `publish` with `asset: true` | `upload_asset`, all files in one call |
| `ArtifactData` `list` | `db_list` |
| `ArtifactData` `batch` | `db_write`, with `ifVersion` on each document that exists |
| `set` through `file_path` | `db_write_files`, with the file in the working directory when a path under `/tmp` is refused |
| `Artifact` `delete` | `delete_asset` |

With neither set of tools, reply "Dashboard not refreshed: no artifact tools in this session." and stop.

## Refresh

1. Pull, as the vault's `CLAUDE.md` says under sync. Take the URL from its `## Dashboard` section. With no URL there, follow **Create** instead.
2. Run `uv run --script scripts/export.py "$VAULT_DIR" <dir>`, with the script path resolved against this skill's directory and `<dir>` a fresh scratch directory. It writes `vault-projects.json`, `vault-tasks.json`, `vault-log.json`, `vault-days.json`, and `vault-maintainers.json`.
3. Read the dashboard's `datasets` collection with `ArtifactData` `list`. Note each document's `version` and its `source.url`, which is the file this run replaces.
4. Upload each of the five files to the dashboard: `Artifact` `publish` with `url`, `asset: true`, and `file_path`, one call per file.
5. In one `ArtifactData` `batch`, `update` each `datasets/<id>` (`projects`, `tasks`, `log`, `days`, `maintainers`), pinned with its `if_version`: `source` set to `{kind: "file", url: <new url>, name: <file name>, format: "json"}`, and `updated` set to `{at: <now, ISO 8601 UTC>, by: "Claude"}`. A dataset that step 3 did not list is new to this dashboard: `set` it as step 4 of **Create** does, and publish the page into `files/index.html` as that step does, so the page that reads it arrives with it.
6. Delete each replaced file: `Artifact` `delete` with `url` and its id (the part of the old `source.url` after `/_blob/`) as `path`. When a delete is refused, go on, and name the files left behind in the reply.
7. Reply in one line: the dashboard's URL, the snapshot time, and the row count of each file.

The refresh is complete when every dataset points at a file uploaded in this run and carries this run's `updated.at`.

## Create

1. Call `Artifact` with `action: "quickstart"` and `intent: "other"`. Publish with the Dashboard `type_url` it names, `title: "Vault"`, and `auto_open: "after_first_write"`. Follow the instructions that result carries for the store's documents.
2. Do steps 2 and 4 of **Refresh**.
3. Write a JSON file `{"text": <contents of the page>}` to the scratch directory.
4. In one `ArtifactData` `batch`, `set`:
   - `dash/meta` to `{title: "Vault"}`
   - each `datasets/<id>` from `assets/datasets.json`: its `title`, `description`, `schedule`, and `staleAfterHours`, plus `source` and `updated` as in step 5 of **Refresh**
   - `files/index.html` from the JSON file of step 3, through `file_path`
5. Add the URL to the vault's `CLAUDE.md` under `## Dashboard`, then commit and push, as that file says.

The dashboard is created when its page loads every dataset and the vault records its URL.

## Change the page

The page reads the datasets by id, and their columns are the keys `export.py` writes. Publish a change into the dashboard's `files/index.html` and commit it to the page's own file, so a rebuilt dashboard keeps it.
