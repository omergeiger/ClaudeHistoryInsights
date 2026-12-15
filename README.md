# ClaudeHistoryInsights

Explore your own Claude history in one local app: your claude.ai conversations (from the Anthropic data export) and your local Claude Code sessions, side by side.

For heavy Claude users who want to see how they actually use it: activity stats, every conversation and session in full, your Claude Memory, and an LLM-extracted list of the project ideas you discussed along the way. Everything runs on your machine; your data stays in gitignored folders.

**Status:** Prototype. Tested on a claude.ai export from June 2026; later exports may differ.

All screenshots below come from the bundled fictional mock data.

![Claude Chat > Stats: overview metrics and activity charts](docs/images/stats.png)

| Conversation with a thinking block | Claude Code session with a tool call |
|---|---|
| ![Claude Chat > Conversations](docs/images/conversation.png) | ![Claude Code > Sessions](docs/images/code-session.png) |

![Common > Themes: chats and Claude Code projects grouped by theme](docs/images/themes.png)

## What you can explore

**Claude Chat tab** (from your Anthropic data export):
- **Stats** - conversation counts, word totals, tool usage, activity by month/day/hour, file attachment breakdown, longest conversations
- **Conversations** - browse every conversation with full message rendering, thinking blocks, and thread metadata
- **Memories** - your global Claude Memory and per-project memories
- **Projects** - all claude.ai projects with descriptions, system prompts, and attached docs
- **Users** - account identity
- **Initiative Ideas** - an LLM-extracted list of software projects, tools, and apps you proposed or prototyped across your conversation history

**Claude Code tab** (from `~/.claude/projects/` on your machine):
- **Projects** - every project Claude Code has touched, with session counts, last-active dates, and a sessions-per-project chart
- **Sessions** - pick a project and a session and read it in full, including tool calls and their text results (non-text results such as images show as a type label, e.g. `[image]`)

**Common tab**
- **Themes** - your Chat initiatives and Claude Code projects grouped into themes you define (`scripts/themes.py`)

## Quickstart: try it on mock data

Needs Python 3.11+. The repo ships a small fictional export (`examples/mock-export/`, five invented conversations) and mock Claude Code sessions (`examples/mock-claude/`), so you can see the viewer before downloading your own data.

```bash
git clone https://github.com/omergeiger/ClaudeHistoryInsights.git
cd ClaudeHistoryInsights
python3 -m venv viewer/.venv
viewer/.venv/bin/pip install -r viewer/requirements.txt
examples/try_mock.sh
```

`try_mock.sh` generates the stats and themes from the mock data into `examples/outputs/` and opens the viewer. It does not read your `~/.claude` folder or your `viewer/config.toml`, and makes no Claude calls (the mock Initiative Ideas list is pre-made).

## Use it on your own history

### 1. Get your Claude data export

1. Go to **claude.ai - Settings - Privacy - Export data**
2. Anthropic emails you a download link (expires in 24 hours)
3. Download the ZIP and extract the batch directory into `data/`:
   ```
   data/data-<batch-id>/
   ```

Claude Code sessions are **not** in the export. They are read directly from `~/.claude/projects/` on your machine (or `$CLAUDE_CONFIG_DIR/projects/` if you set that variable for Claude Code).

### 2. Configure the viewer

```bash
cp viewer/config.example.toml viewer/config.toml
```

Open `viewer/config.toml` and set `batch_dir` to your batch directory name, and optionally your timezone (IANA name, default UTC):
```toml
[data]
batch_dir = "../data/data-<your-batch-id>"

[display]
timezone = "UTC"
```

### 3. Generate the stats

The Stats and Claude Code Projects pages read precomputed JSON. Run these once, and again after a new export:

```bash
# Claude Chat stats (reads the export set in batch_dir; or pass --data <dir>)
python3 scripts/ClaudeChat/ClaudeChat_stats.py

# Claude Code stats
python3 scripts/ClaudeCode/ClaudeCode_stats.py
```

Both accept `--tz <IANA name>` to override the timezone from `viewer/config.toml`.

### 4. Run the viewer

```bash
viewer/.venv/bin/streamlit run viewer/app.py
```

### Optional: Initiative Ideas

Scans all conversations with a two-phase LLM pipeline to surface software ideas you proposed or built:

- Phase 1 (Haiku) - identifies candidate conversations in batches of 20
- Phase 2 (Sonnet) - extracts title, description, and source message for each

```bash
python3 scripts/ClaudeChat/initiative_ideas.py
```

It calls the `claude` CLI (Claude Code), so no API key is needed, but **it sends your conversations to Claude and uses your own Claude plan quota**: one Haiku call per 20 conversations plus one Sonnet call per candidate.

### Optional: Themes

Group your initiatives and Claude Code projects into themes:

```bash
cp scripts/themes.example.toml scripts/themes.toml   # then edit: your chat ID prefixes and project paths
python3 scripts/themes.py
```

It writes `docs/User-specific/themes.md`, shown in the Common > Themes tab. Run the Initiative Ideas and Claude Code stats scripts first.

## Privacy

All personal data is gitignored - only code, platform-level reference docs and the fictional mock data are tracked:

| Gitignored | Why |
|---|---|
| `data/data-<batch-id>/` | Your raw export |
| `docs/User-specific/` | Analysis derived from your export, including `themes.md` |
| `scripts/outputs/` | Generated JSON files |
| `scripts/themes.toml` | Your theme rules (chat IDs, project paths) |
| `viewer/config.toml` | Contains your batch directory path |

`docs/General/` has reference notes on the export format, what it covers, Anthropic's data retention, Claude Code's local storage and privacy considerations.

## Tests

```bash
viewer/.venv/bin/pip install pytest
viewer/.venv/bin/python -m pytest tests/
```

The tests run the stats and themes scripts on the mock data and render every viewer page with Streamlit's test runner, including small-export edge cases. The Initiative Ideas script is not run (it calls Claude); its page is rendered from the pre-made mock list. The tests point `HOME` and `CLAUDE_CONFIG_DIR` at temp folders.

## How it was built

Python, Streamlit, pandas and Altair. The scripts read the export JSON and Claude Code's JSONL session files directly; the Initiative Ideas script calls the `claude` CLI. Developed with Claude Code; its project notes are in `CLAUDE.md`.

## License

MIT - see [LICENSE](LICENSE).

Built by Omer Geiger - [omergeiger.com](https://omergeiger.com)
