# Claude Data Export Coverage

A surface-by-surface map of what Anthropic's data export captures and what it misses,
and why. Export is initiated at: Settings > Privacy (web or Claude Desktop only).

---

## Surfaces Included

| Surface | Captured | Notes |
|---|---|---|
| claude.ai web | Yes | Full coverage |
| Claude Desktop app | Yes | Syncs to your account; same data |
| Claude iOS app | Yes | Conversations sync to account; export cannot be *initiated* from mobile but the data is present |
| Claude Android app | Yes | Same as iOS |
| Claude Projects | Yes | Metadata, system prompt, knowledge docs, and per-project memory |
| Claude Memory | Yes | Both global memory and per-project memory strings |
| MCP tool calls within conversations | Yes | Tool invocations and results are embedded in the conversation transcript |

---

## Surfaces Not Included

| Surface | Excluded | Why |
|---|---|---|
| Claude Code CLI | No | Sessions stored locally in `~/.claude/projects/` - never written to claude.ai account history |
| Anthropic API (direct) | No | API calls are not linked to a claude.ai consumer account |
| Third-party apps using Claude API | No | Cursor, Zed, etc. call the API independently; Anthropic does not store these on your behalf |
| Teams / Enterprise conversations | No | Separate export, initiated by the Primary Owner via Organization Settings |
| Deleted conversations | No | Permanently removed; not recoverable via export |
| Uploaded file content | No | Only `file_uuid` and `file_name` are exported, not the binary content |

---

## What the Export Contains Per Conversation

- Full message text (human and assistant turns)
- Extended thinking blocks (Claude's internal reasoning, when enabled)
- Tool uses and tool results with full input/output content
- File references (name and UUID, not content)
- Timestamps, UUIDs, parent message links (branching structure)
- Conversation name and summary

---

## How to Export

1. Go to claude.ai > Settings > Privacy (web or Desktop only - not mobile)
2. Request export
3. Receive download link via email (expires after 24 hours)
4. Download a ZIP containing JSON files

Organization Primary Owners can export all member conversations via
Organization Settings > Data and Privacy.

---

## Key Constraints

**Deletion is permanent.** Conversations deleted before the export is requested are
not included and cannot be recovered through this mechanism.

**Mobile can't initiate, but data is there.** You cannot trigger an export from the
iOS or Android apps, but conversations held on those devices sync to your account and
are captured in an export initiated elsewhere.

**File content is not exported.** Images, PDFs, and other files you uploaded are
referenced by UUID in the JSON but the actual bytes are not included in the ZIP.

**Claude Code is a separate silo.** Even though Claude Code may use the same
Anthropic account credentials, its session history lives in `~/.claude/projects/`
on your local machine and is not part of the claude.ai account data export.
