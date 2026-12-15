# Claude Data Export - File Structure Reference

## Top-level layout

```
<export-root>/
├── data-<batch-id>/          # One or more batch directories
│   ├── conversations.json
│   ├── memories.json
│   ├── users.json
│   └── projects/
│       ├── <project-uuid>.json
│       └── ...
├── anthropic-data-retention.md
└── claude-export-coverage.md
```

The batch directory name encodes the account UUID, a timestamp, and a batch identifier. If the account has a large history, multiple batch directories may be present.

---

## `users.json`

Array of user account objects (typically one entry for a personal account).

```json
[
  {
    "uuid": "<account-uuid>",
    "full_name": "string",
    "email_address": "string",
    "verified_phone_number": "string | null"
  }
]
```

---

## `conversations.json`

Array of all conversation objects across all contexts (both standalone and project-linked). **Note:** the export does not include a `project_uuid` field on conversations - the conversation-to-project link is only recoverable via `memories.json` (see below).

### Conversation object

```json
{
  "uuid": "<conversation-uuid>",
  "name": "string",
  "summary": "string",
  "created_at": "ISO 8601 timestamp",
  "updated_at": "ISO 8601 timestamp",
  "account": {
    "uuid": "<account-uuid>"
  },
  "chat_messages": [ /* Message objects */ ]
}
```

### Message object

```json
{
  "uuid": "<message-uuid>",
  "text": "string",
  "sender": "human | assistant",
  "created_at": "ISO 8601 timestamp",
  "updated_at": "ISO 8601 timestamp",
  "parent_message_uuid": "<uuid>",
  "attachments": [],
  "files": [],
  "content": [ /* Content block objects */ ]
}
```

- `text` is a flat string rendering of all content blocks concatenated.
- `parent_message_uuid` for root messages is the nil UUID `00000000-0000-4000-8000-000000000000`.

### Content block objects

Content blocks are typed via a `type` discriminator field.

**Text block**

```json
{
  "type": "text",
  "text": "string",
  "citations": [],
  "start_timestamp": "ISO 8601 timestamp",
  "stop_timestamp": "ISO 8601 timestamp",
  "flags": null
}
```

**Thinking block** (extended thinking / reasoning traces)

```json
{
  "type": "thinking",
  "thinking": "string",
  "summaries": [
    { "summary": "string" }
  ],
  "cut_off": false,
  "truncated": false,
  "alternative_display_type": null,
  "signature": null,
  "start_timestamp": "ISO 8601 timestamp",
  "stop_timestamp": "ISO 8601 timestamp",
  "flags": null
}
```

- `summaries` contains compressed digests of long thinking traces.
- `cut_off` / `truncated` indicate whether the thinking content was clipped.

---

## `projects/`

One JSON file per project, named `<project-uuid>.json`.

### Project object

```json
{
  "uuid": "<project-uuid>",
  "name": "string",
  "description": "string",
  "prompt_template": "string",
  "is_private": true,
  "is_starter_project": false,
  "created_at": "ISO 8601 timestamp",
  "updated_at": "ISO 8601 timestamp",
  "creator": {
    "uuid": "<account-uuid>",
    "full_name": "string"
  },
  "docs": [
    {
      "uuid": "<doc-uuid>",
      "filename": "string",
      "content": "string"
    }
  ]
}
```

- `prompt_template` is the project's system prompt / custom instructions.
- `docs` are the knowledge base files uploaded to the project.
- Project files do **not** contain a list of conversation UUIDs (see linking note below).

---

## `memories.json`

Array with a single object representing Claude's synthesized memory for the account. Memory is not raw conversation content - it is Claude's distilled, markdown-formatted understanding of the user built up over time.

```json
[
  {
    "account_uuid": "<account-uuid>",
    "conversations_memory": "string (markdown)",
    "project_memories": {
      "<project-uuid>": "string (markdown)",
      "<project-uuid>": "string (markdown)"
    }
  }
]
```

- `conversations_memory` - synthesized profile derived from all non-project conversations.
- `project_memories` - a map from project UUID to a per-project synthesized profile. This is the **only place in the export where project UUIDs are associated with conversation content**.

---

## Relationship map

```
users.json
  └── account.uuid
        ├── referenced by conversations[*].account.uuid
        ├── referenced by projects[*].creator.uuid
        └── referenced by memories[0].account_uuid

conversations.json
  └── conversation.uuid
        └── (no direct project link in export)

projects/<uuid>.json
  └── project.uuid
        └── referenced by memories[0].project_memories keys

memories.json
  └── project_memories.<project-uuid>  →  links to projects/<project-uuid>.json
```

**Known gap:** Conversations are not tagged with a `project_uuid` in the export, and project files do not list their conversations. The conversation-to-project membership is implicit and must be inferred from memory content, conversation timestamps relative to project activity, or topic overlap.
