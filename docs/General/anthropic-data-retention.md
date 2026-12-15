# Anthropic Data Retention Mechanics

How data flows, what gets stored, for how long, and under what conditions -
across Claude's product surfaces.

---

## Two Separate Data Pipelines

The fundamental distinction is between the **claude.ai consumer product** and
the **Anthropic API**. They are separate systems with separate storage.

```
claude.ai conversation
        |
        └─► Anthropic account servers
                Stored indefinitely in your account
                Visible in Settings > Privacy export
                Linked to your profile

Claude Code / API call
        |
        ├─► ~/.claude/projects/   (local JSONL - your machine only)
        |
        └─► api.anthropic.com     (processed in cloud, temporarily retained)
                NOT linked to your claude.ai account
                NOT included in data export
                Deleted after retention window
```

---

## Retention Periods by Account Type

### Consumer (Free, Pro, Max)

| Model improvement setting | Retention on Anthropic servers |
|---|---|
| ON (default for Free) | 5 years; data may be used for model training |
| OFF | 30 days; not used for training |

Setting can be changed at: `claude.ai/settings/data-privacy-controls`

### API / Team / Enterprise

| Arrangement | Retention |
|---|---|
| Standard | 30 days; not used for training |
| Zero Data Retention (ZDR) | 0 - deleted immediately after response is returned |

ZDR requires a separate agreement with Anthropic. It is not included in standard
Team or Enterprise plans and must be enabled per-organization by the account team.

---

## How Claude Code Works

Claude Code runs locally but is not a local model. Every session involves:

1. **Local context management** - Claude Code tracks conversation history in
   `~/.claude/projects/` as plaintext JSONL files. Default cleanup: 30 days.
   Controlled by the `cleanupPeriodDays` setting.

2. **API transmission** - All prompts, Claude's responses, and the full context
   window (including any file contents Claude reads) are sent to `api.anthropic.com`
   over TLS for model inference. Claude does not run on-device.

3. **Server-side retention** - What Anthropic retains after the API response follows
   the retention period for your account type (see table above). It is not stored
   as account conversation history.

---

## Model Training

| Account type | Used for training? |
|---|---|
| Free/Pro/Max with improvement ON | Yes |
| Free/Pro/Max with improvement OFF | No |
| API / Team / Enterprise (standard) | No (unless opted in via Developer Partner Program) |
| ZDR | No |

---

## Optional Data Sharing (Claude Code)

**`/feedback` command** - Sends a copy of the conversation transcript to Anthropic.
Retained for 5 years. You choose how much history to include before submitting.

**Session quality survey ("Yes" to transcript share)** - Uploads the full session
transcript, subagent transcripts, and raw session log. Retained up to 6 months.
Nothing is sent unless you explicitly select Yes.

Both can be disabled:
- `DISABLE_FEEDBACK_COMMAND=1`
- `CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY=1`
- `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` (disables both plus telemetry)

---

## Telemetry

Claude Code sends operational metrics (latency, reliability, usage patterns) to
Anthropic. This does not include code or file paths. Opt out: `DISABLE_TELEMETRY=1`.

Error logging goes to Sentry (encrypted). Opt out: `DISABLE_ERROR_REPORTING=1`.

---

## Safety Exception

Even under ZDR or after a deletion request, Anthropic may retain data for up to
**2 years** if a conversation is flagged for a usage policy violation or to
investigate malicious use of the platform.

---

## ZDR Scope and Limitations

ZDR applies to the core Messages API and Claude Code (with a Commercial API key or
through Enterprise with ZDR enabled). It does not cover:

- Batch API (29-day retention required for async storage)
- Files API (retained until explicitly deleted)
- Code execution tool (container data up to 30 days)
- Claude Managed Agents (stateful; transcripts persist until you delete them)
- Claude consumer products (Free, Pro, Max)
- Claude Teams product interface

Some newer models (Fable 5, Mythos 5) require 30-day retention and are incompatible
with ZDR unless a specific workspace override is configured.

---

## Practical Checklist

- Check your training opt-in at `claude.ai/settings/data-privacy-controls`
- If using Claude Code for sensitive work on a consumer plan, consider that
  sessions are retained for 30 days (or 5 years if improvement is on)
- Local `~/.claude/projects/` files are plaintext - apply filesystem-level
  controls if the machine is shared
- `/feedback` sends real transcript content - review before submitting
