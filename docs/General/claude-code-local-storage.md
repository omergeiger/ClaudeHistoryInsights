# Claude Code Local Storage

Where Claude Code stores communication history, metadata, and configuration on the local machine.

## Root: `~/.claude/`

Everything Claude Code owns lives under this directory. It is not synced to Anthropic's servers and is not included in Anthropic data exports (which cover `claude.ai`, a separate product).

---

## Configuration

| Path | What it is |
|---|---|
| `~/.claude/settings.json` | Global settings (model, theme, permissions, hooks) |
| `~/.claude/settings.local.json` | Machine-local overrides, not committed to git |
| `~/.claude/CLAUDE.md` | Global instructions injected into every session |
| `~/.claude/keybindings.json` | Custom key bindings |

---

## Conversation Storage

### `~/.claude/projects/<encoded-path>/<session-id>.jsonl`

The primary conversation store. Each project maps to a subdirectory named by encoding the working directory path (e.g. `-home-alice-projects-myapp` for `/home/alice/projects/myapp`). Inside, each `.jsonl` file is one session - one JSON object per line. Record types include:

- Session mode and permission state
- File-history snapshots (pre-edit backups enabling undo)
- Message turns (user prompts and assistant responses)

### `~/.claude/history.jsonl`

A flat chronological log of every prompt typed across all projects and sessions. Each entry stores: `display` text, `timestamp` (Unix ms), `project` path, `sessionId`, and `pastedContents`. Powers shell-style history recall.

### `~/.claude/sessions/<pid>.json`

Live process registry. Each running Claude Code instance writes a file here while active. Keys: `pid`, `sessionId`, `cwd`, `version`, `status`, `kind`, `startedAt`. Lets multiple instances discover each other.

---

## Memory and Plans

| Path | What it is |
|---|---|
| `~/.claude/memory/` | Persistent memory files, readable across future sessions |
| `~/.claude/plans/` | Named plan files (`.md`) created during plan mode; randomly slugged filenames |
| `~/.claude/tasks/<uuid>/` | Task tracking data per task set |

---

## Extensibility

| Path | What it is |
|---|---|
| `~/.claude/skills/` | Installed skill definitions (subdirectory per skill) |
| `~/.claude/commands/` | Custom slash command definitions (`.md` files) |
| `~/.claude/plugins/` | Plugin data |

---

## Operational Data

| Path | What it is |
|---|---|
| `~/.claude/cache/` | Miscellaneous cached data |
| `~/.claude/file-history/` | Pre-edit file backups for undo |
| `~/.claude/paste-cache/` | Clipboard paste content cache |
| `~/.claude/stats-cache.json` | Usage stats cache |
| `~/.claude/mcp-needs-auth-cache.json` | Which MCP servers still need authentication |
| `~/.claude/telemetry/` | Failed-to-send telemetry events queued for retry |
| `~/.claude/backups/` | Additional backup data |
| `~/.claude/shell-snapshots/` | Shell environment snapshots |
| `~/.claude/session-env/` | Per-session environment variable state |
| `~/.claude/observer-last-run.log` | Log from continuous-learning observer hook |

---

## Project-Level: `.claude/` (per repo)

Each repository can have its own `.claude/` directory:

| Path | What it is |
|---|---|
| `.claude/settings.json` | Project-scoped settings; committed and shared with the team |
| `.claude/settings.local.json` | Machine-local project overrides; gitignored |
| `CLAUDE.md` | Project instructions injected into sessions opened in this directory |

---

## Relationship to Anthropic Data Exports

Claude Code stores conversation turns **locally only**. The Anthropic export (downloadable from `claude.ai`) covers the web product and API - not Claude Code CLI sessions. If you want a record of Claude Code conversations, the source is `~/.claude/projects/`.
