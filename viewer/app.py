import json
import os
import re
import tomllib
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

# --- Config ---

# VIEWER_CONFIG overrides the config file location (used by the tests).
CONFIG_PATH = Path(os.environ.get("VIEWER_CONFIG") or Path(__file__).parent / "config.toml")
if not CONFIG_PATH.exists():
    st.error(
        "viewer/config.toml not found. Copy `viewer/config.example.toml` to "
        "`viewer/config.toml` (or `examples/config.mock.toml` to try the mock data)."
    )
    st.stop()
with open(CONFIG_PATH, "rb") as f:
    config = tomllib.load(f)

_viewer = Path(__file__).parent  # paths in the config are relative to viewer/
BATCH_DIR          = (_viewer / config["data"]["batch_dir"]).resolve()
STATS_PATH         = (_viewer / config["outputs"]["chat_stats"]).resolve()
CC_STATS_PATH      = (_viewer / config["outputs"]["cc_stats"]).resolve()
INITIATIVE_IDEAS_PATH = (_viewer / config["outputs"]["initiative_ideas"]).resolve()
# `themes` was added later: fall back to the default so an older config.toml still loads.
THEMES_PATH           = (_viewer / config["outputs"].get("themes", "../docs/User-specific/themes.md")).resolve()

# Claude Code session storage: $CLAUDE_CONFIG_DIR if set (as in Claude Code), else ~/.claude
CLAUDE_PROJECTS_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def _missing_file(path: Path, how: str) -> bool:
    """Show a hint and return True when a generated file is missing."""
    if path.exists():
        return False
    st.info(f"`{path.name}` not found at `{path}`. {how}")
    return True


def _find_real_path(encoded: str) -> str | None:
    """Decode a ~/.claude/projects/<encoded> folder name back to a real filesystem path."""
    parts = [p for p in encoded.lstrip("-").split("-") if p]

    def search(idx: int, path: Path) -> Path | None:
        if idx == len(parts):
            return path
        for end in range(len(parts), idx, -1):
            candidate = path / "-".join(parts[idx:end])
            if candidate.exists():
                result = search(end, candidate)
                if result:
                    return result
        return None

    result = search(0, Path("/"))
    return str(result) if result else None

# --- Data loaders ---

@st.cache_data(show_spinner="Loading conversations...")
def load_conversations():
    with open(BATCH_DIR / "conversations.json", encoding="utf-8") as f:
        return json.load(f)

@st.cache_data(show_spinner="Loading memories...")
def load_memories():
    with open(BATCH_DIR / "memories.json", encoding="utf-8") as f:
        return json.load(f)[0]

@st.cache_data(show_spinner="Loading users...")
def load_users():
    with open(BATCH_DIR / "users.json", encoding="utf-8") as f:
        return json.load(f)

@st.cache_data(show_spinner="Loading projects...")
def load_projects():
    proj_dir = BATCH_DIR / "projects"
    projects = []
    for p in sorted(proj_dir.glob("*.json")):
        with open(p, encoding="utf-8") as f:
            projects.append(json.load(f))
    return sorted(projects, key=lambda x: x["created_at"])

@st.cache_data(show_spinner="Loading stats...")
def load_stats():
    with open(STATS_PATH, encoding="utf-8") as f:
        return json.load(f)

@st.cache_data(show_spinner="Loading Claude Code stats...")
def load_cc_stats():
    with open(CC_STATS_PATH, encoding="utf-8") as f:
        return json.load(f)

@st.cache_data(show_spinner="Loading initiative ideas...")
def load_initiative_ideas():
    with open(INITIATIVE_IDEAS_PATH, encoding="utf-8") as f:
        return json.load(f)

def _parse_themes_md(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    # Split on lines that start a ## section
    sections = re.split(r"\n(?=## )", text)

    intro_lines = [l for l in sections[0].split("\n") if not l.startswith("# ")]
    intro = "\n".join(intro_lines).strip()

    themes = []
    for section in sections[1:]:
        lines = section.strip().split("\n")

        # Heading: "## 3. Education & Language Tools"
        heading = lines[0].lstrip("#").strip()
        m = re.match(r"(\d+)\.\s+(.*)", heading)
        number = int(m.group(1)) if m else 0
        name = m.group(2).strip() if m else heading

        # Summary: "_Period: X  |  Chat: Y turns, Zk words  |  Code: A sessions, Bk words_"
        stats: dict[str, str] = {}
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("_") and "Period:" in stripped:
                summary = stripped.strip("_")
                for part in (p.strip() for p in summary.split("|")):
                    if part.startswith("Period:"):
                        stats["period"] = part[len("Period:"):].strip()
                    elif part.startswith("Chat:"):
                        chat = part[len("Chat:"):].strip()
                        mt = re.search(r"([\d,]+) turns", chat)
                        mw = re.search(r"([\d,.]+k?) words", chat)
                        if mt: stats["chat_turns"] = mt.group(1)
                        if mw: stats["chat_words"] = mw.group(1)
                    elif part.startswith("Code:"):
                        code = part[len("Code:"):].strip()
                        ms = re.search(r"([\d,]+) sessions", code)
                        mw = re.search(r"([\d,.]+k?) words", code)
                        if ms: stats["code_sessions"] = ms.group(1)
                        if mw: stats["code_words"] = mw.group(1)
                break

        # Table rows (header at index 0, separator at index 1, data from index 2)
        table_lines = [l for l in lines if l.startswith("|")]
        items = []
        if len(table_lines) >= 3:
            for row in table_lines[2:]:
                cells = [c.strip() for c in row.split("|")[1:-1]]
                if len(cells) >= 8:
                    items.append({
                        "Item":         cells[0],
                        "Source":       cells[1],
                        "ID":           cells[2].strip("`"),
                        "Ref":          cells[3].strip("`"),
                        "First Active": cells[4] if cells[4] != "-" else "",
                        "Last Active":  cells[5] if cells[5] != "-" else "",
                        "Turns":        cells[6] if cells[6] != "-" else "",
                        "Words Out":    cells[7] if cells[7] != "-" else "",
                    })

        themes.append({"number": number, "name": name, "stats": stats, "items": items})

    return {"intro": intro, "themes": themes}

@st.cache_data(show_spinner="Loading themes...")
def load_themes() -> dict | None:
    if not THEMES_PATH.exists():
        return None
    return _parse_themes_md(THEMES_PATH)

@st.cache_data(show_spinner="Scanning Claude Code projects...")
def load_cc_project_list() -> list[dict]:
    """Return all Claude Code projects that have at least one session, sorted by most recent activity."""
    projects = []
    if not CLAUDE_PROJECTS_DIR.is_dir():
        return projects
    for folder in sorted(CLAUDE_PROJECTS_DIR.iterdir()):
        if not folder.is_dir() or "homunculus" in folder.name:
            continue
        jsonl_files = sorted(folder.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
        if not jsonl_files:
            continue
        real_path = _find_real_path(folder.name)
        display_path = real_path or folder.name.replace("-", "/")
        projects.append({
            "name": Path(display_path).name,
            "path": display_path,
            "folder": str(folder),
            "session_count": len(jsonl_files),
            "session_files": [str(f) for f in jsonl_files],
        })
    projects.sort(key=lambda p: p["session_files"][0] if p["session_files"] else "", reverse=True)
    return projects

@st.cache_data(show_spinner="Loading sessions...")
def load_cc_sessions_for_project(folder: str) -> list[dict]:
    """Return session metadata (title, timestamp) for all sessions in a project folder."""
    sessions = []
    for jf in sorted(Path(folder).glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True):
        title = ""
        first_ts = ""
        with open(jf, encoding="utf-8") as f:
            for line in f:
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not first_ts and obj.get("timestamp"):
                    first_ts = obj["timestamp"]
                if obj.get("type") == "ai-title" and obj.get("title"):
                    title = obj["title"]
        sessions.append({
            "session_id": jf.stem,
            "path": str(jf),
            "title": title,
            "first_timestamp": first_ts,
        })
    return sessions

@st.cache_data(show_spinner="Loading session messages...")
def load_session_messages(jsonl_path: str) -> list[dict]:
    """Parse a JSONL session file into a list of user/assistant message dicts."""
    _SKIP_PREFIXES = (
        "<local-command-caveat>",
        "<command-name>",
        "<command-message>",
        "<command-args>",
    )
    messages = []
    with open(jsonl_path, encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = obj.get("type")
            if t == "user":
                if obj.get("isMeta"):
                    continue
                msg = obj.get("message", {})
                if msg.get("role") != "user":
                    continue
                content = msg.get("content", "")
                if isinstance(content, str):
                    stripped = content.strip()
                    if not stripped or stripped.startswith(_SKIP_PREFIXES):
                        continue
                messages.append({
                    "role": "user",
                    "content": content,
                    "timestamp": obj.get("timestamp", ""),
                })
            elif t == "assistant":
                content = obj.get("message", {}).get("content", [])
                if content:
                    messages.append({
                        "role": "assistant",
                        "content": content,
                        "timestamp": obj.get("timestamp", ""),
                    })
    return messages

# --- Page renderers ---

def page_themes():
    data = load_themes()
    if data is None:
        st.info(f"`{THEMES_PATH.name}` not found at `{THEMES_PATH}`. Optional: copy "
                "`scripts/themes.example.toml` to `scripts/themes.toml`, set your themes, "
                "then run `python scripts/themes.py` (README, Optional: Themes).")
        return

    themes = data["themes"]
    total_items = sum(len(t["items"]) for t in themes)
    st.caption(f"{len(themes)} themes  ·  {total_items} items total")

    source_filter = st.radio("Source", ["All", "Chat", "Code"], horizontal=True)

    st.divider()

    for theme in themes:
        stats = theme["stats"]
        items = theme["items"]

        if source_filter != "All":
            items = [i for i in items if i["Source"] == source_filter]

        st.subheader(f"{theme['number']}. {theme['name']}")

        if stats.get("period"):
            st.caption(f"Period: {stats['period']}")

        metrics = []
        if stats.get("chat_turns"):  metrics.append(("Chat turns",      stats["chat_turns"]))
        if stats.get("chat_words"):  metrics.append(("Chat words",      stats["chat_words"]))
        if stats.get("code_sessions"): metrics.append(("Code sessions", stats["code_sessions"]))
        if stats.get("code_words"):  metrics.append(("Code words",      stats["code_words"]))

        if metrics:
            cols = st.columns(len(metrics))
            for col, (label, value) in zip(cols, metrics):
                col.metric(label, value)

        if items:
            st.dataframe(pd.DataFrame(items), width="stretch", hide_index=True)
        else:
            st.caption("No items for this source filter.")

        st.divider()


def page_stats():
    if _missing_file(STATS_PATH, "Run `python scripts/ClaudeChat/ClaudeChat_stats.py` first."):
        return
    stats = load_stats()
    c = stats["conversations"]
    if not c["total_conversations"]:
        st.info("The export has no conversations.")
        return

    generated = stats.get("generated_at", "")[:19].replace("T", " ")
    st.caption(f"Stats generated at {generated} UTC")

    # --- Overview metrics ---
    st.subheader("Overview")
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Conversations", c["total_conversations"])
    col2.metric("Messages", c["total_messages"])
    col3.metric("Active days", c["date_range"]["active_days"])
    col4.metric("Avg turns / convo", c["avg_turns_per_conversation"])
    col5.metric("Thinking convos", f"{c['thinking_block_conversation_pct']}%")

    dr = c["date_range"]
    span = f"{dr['total_days_span']} day span"
    if c["avg_gap_between_conversations_days"] is not None:  # None with a single conversation
        span += (
            f", avg gap {c['avg_gap_between_conversations_days']:.2f} d"
            f", longest gap {c['longest_gap_between_conversations_days']:.2f} d"
        )
    st.caption(f"From {(dr['first'] or '')[:10]} to {(dr['last'] or '')[:10]}  ({span})")

    st.divider()

    # --- Word counts ---
    st.subheader("Words")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Human words (total)", f"{c['total_human_words']:,}")
    col2.metric("Assistant words (total)", f"{c['total_assistant_words']:,}")
    col3.metric("Avg human words / convo", c["avg_human_words_per_conversation"])
    col4.metric("Avg assistant words / convo", c["avg_assistant_words_per_conversation"])

    st.divider()

    # --- Temporal activity ---
    st.subheader("Activity over time")

    cpm = c["conversations_per_month"]
    df_month = pd.DataFrame({"Month": list(cpm.keys()), "Conversations": list(cpm.values())})
    st.altair_chart(
        alt.Chart(df_month).mark_bar().encode(
            x=alt.X("Month:O", sort=None, title="Month"),
            y=alt.Y("Conversations:Q"),
        ).properties(title="Conversations per month", height=220),
        width="stretch",
    )

    col1, col2 = st.columns(2)
    with col1:
        df_dow = pd.DataFrame(c["most_active_day_of_week"], columns=["Day", "Count"])
        st.altair_chart(
            alt.Chart(df_dow).mark_bar().encode(
                x=alt.X("Day:O", sort=None),
                y=alt.Y("Count:Q"),
            ).properties(title="By day of week", height=200),
            width="stretch",
        )
    with col2:
        df_hod = pd.DataFrame(c["most_active_hour_of_day"], columns=["Hour", "Count"])
        df_hod["Hour"] = df_hod["Hour"].apply(lambda h: f"{h:02d}:00")
        st.altair_chart(
            alt.Chart(df_hod).mark_bar().encode(
                x=alt.X("Hour:O", sort=None),
                y=alt.Y("Count:Q"),
            ).properties(title=f"By hour of day ({stats.get('timezone', 'UTC')})", height=200),
            width="stretch",
        )

    st.divider()

    # --- Conversation lengths ---
    st.subheader("Conversation lengths")
    cld = c["conversation_length_distribution_by_turns"]
    order = ["2-5", "6-10", "11-20", "21+"]
    df_cld = pd.DataFrame({"Turns": order, "Count": [cld.get(k, 0) for k in order]})
    st.altair_chart(
        alt.Chart(df_cld).mark_bar().encode(
            x=alt.X("Turns:O", sort=None),
            y=alt.Y("Count:Q"),
        ).properties(title="Distribution by turn count", height=200),
        width="stretch",
    )

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Longest by turns**")
        st.dataframe(
            pd.DataFrame(c["longest_conversations_by_turns"])[["name", "turns", "total_words"]],
            width="stretch", hide_index=True,
        )
    with col2:
        st.markdown("**Longest by words**")
        st.dataframe(
            pd.DataFrame(c["longest_conversations_by_words"])[["name", "turns", "total_words"]],
            width="stretch", hide_index=True,
        )

    st.divider()

    # --- Tool usage ---
    st.subheader("Tool usage")
    tc = c["tool_calls"]
    col1, col2, col3 = st.columns(3)
    col1.metric("Total tool calls", tc["total"])
    col2.metric("Convos with tools", tc["conversations_with_tools"])
    col3.metric("Unique tools", len(tc["by_tool_name"]))

    if tc["by_tool_name"]:
        df_tools = (
            pd.DataFrame(list(tc["by_tool_name"].items()), columns=["Tool", "Calls"])
            .sort_values("Calls", ascending=False)
        )
        st.altair_chart(
            alt.Chart(df_tools).mark_bar().encode(
                x=alt.X("Tool:O", sort="-y"),
                y=alt.Y("Calls:Q"),
            ).properties(title="Calls by tool", height=260),
            width="stretch",
        )

        with st.expander("Most tool-heavy conversations"):
            st.dataframe(
                pd.DataFrame(tc["most_tool_heavy_conversations"])[["name", "tool_calls"]],
                width="stretch", hide_index=True,
            )
    else:
        st.caption("No tool calls in this export.")

    st.divider()

    # --- File attachments ---
    st.subheader("File attachments")
    fa = c["file_attachments"]
    col1, col2 = st.columns(2)
    col1.metric("Total file references", fa["total_file_references"])
    col2.metric("Unique filenames", fa["unique_file_names"])

    if fa["by_extension"]:
        df_ext = (
            pd.DataFrame(list(fa["by_extension"].items()), columns=["Extension", "Count"])
            .sort_values("Count", ascending=False)
        )
        st.altair_chart(
            alt.Chart(df_ext).mark_bar().encode(
                x=alt.X("Extension:O", sort="-y"),
                y=alt.Y("Count:Q"),
            ).properties(title="By file type", height=180),
            width="stretch",
        )

    st.divider()

    # --- Projects & Memories ---
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Projects")
        proj = stats["projects"]
        st.metric("Total projects", proj["total_projects"])
        if proj["projects"]:
            df_proj = pd.DataFrame(proj["projects"])[["name", "is_private", "doc_count", "has_system_prompt"]]
            st.dataframe(df_proj, width="stretch", hide_index=True)
    with col2:
        st.subheader("Memories")
        mem = stats["memories"]
        st.metric("Global memory words", mem["global_memory_word_count"])
        st.metric("Project memories", mem["project_memory_count"])
        if mem.get("project_memories"):
            proj_lookup = {p["uuid"]: p["name"] for p in proj["projects"]}
            df_pmem = pd.DataFrame(mem["project_memories"])
            df_pmem["project"] = df_pmem["project_uuid"].map(lambda u: proj_lookup.get(u, u[:8]))
            st.dataframe(
                df_pmem[["project", "word_count", "char_count"]],
                width="stretch", hide_index=True,
            )


def page_conversations():
    convos = load_conversations()
    if not convos:
        st.info("No conversations in this export.")
        return

    st.caption(f"{len(convos)} conversations total")

    options = [f"{c['name']}  ·  {c['created_at'][:10]}" for c in convos]
    idx = st.selectbox("Select a conversation", range(len(options)), format_func=lambda i: options[i])
    conv = convos[idx]

    with st.expander("Thread metadata"):
        col1, col2 = st.columns(2)
        with col1:
            st.markdown(f"**uuid**  \n`{conv['uuid']}`")
            st.markdown(f"**created_at**  \n{conv['created_at']}")
            st.markdown(f"**updated_at**  \n{conv['updated_at']}")
            st.markdown(f"**account.uuid**  \n`{conv['account']['uuid']}`")
        with col2:
            summary = conv.get("summary", "").strip()
            if summary:
                st.markdown("**summary**")
                st.markdown(summary)

    st.divider()

    messages = conv.get("chat_messages", [])
    if not messages:
        st.info("No messages in this conversation.")
        return

    for msg in messages:
        role = "user" if msg["sender"] == "human" else "assistant"
        content = msg.get("content", [])
        if not content:
            continue
        with st.chat_message(role):
            for block in content:
                btype = block.get("type")
                if btype == "text":
                    text = block.get("text", "").strip()
                    if text:
                        st.markdown(text)
                elif btype == "thinking":
                    thinking = block.get("thinking", "").strip()
                    if thinking:
                        with st.expander("🧠 Thinking"):
                            st.markdown(thinking)
            st.caption(msg.get("created_at", ""))


def page_memories():
    memories = load_memories()
    projects = {p["uuid"]: p["name"] for p in load_projects()}

    st.subheader("Conversation Memory")
    conv_mem = memories.get("conversations_memory", "").strip()
    if conv_mem:
        st.markdown(conv_mem)
    else:
        st.info("No conversation memory recorded.")

    st.divider()
    st.subheader("Project Memories")

    proj_memories = memories.get("project_memories", {})
    if not proj_memories:
        st.info("No project memories recorded.")
        return

    for uuid, content in proj_memories.items():
        name = projects.get(uuid, "Unknown project")
        with st.expander(f"{name}  ·  `{uuid}`"):
            st.markdown(content.strip())


def page_projects():
    projects = load_projects()
    st.caption(f"{len(projects)} projects")

    for proj in projects:
        label = f"{proj['name']}  ·  {proj['created_at'][:10]}"
        with st.expander(label):
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"**uuid**  \n`{proj['uuid']}`")
                st.markdown(f"**created_at**  \n{proj['created_at']}")
                st.markdown(f"**updated_at**  \n{proj['updated_at']}")
                st.markdown(f"**is_private**  \n{proj.get('is_private')}")
                st.markdown(f"**is_starter_project**  \n{proj.get('is_starter_project')}")
                creator = proj.get("creator", {})
                st.markdown(f"**creator**  \n{creator.get('full_name')}  \n`{creator.get('uuid')}`")
            with col2:
                desc = proj.get("description", "").strip()
                if desc:
                    st.markdown(f"**description**  \n{desc}")
                prompt = proj.get("prompt_template", "").strip()
                if prompt:
                    st.markdown("**prompt_template**")
                    st.code(prompt, language=None)

            docs = proj.get("docs", [])
            if docs:
                st.markdown(f"**Docs ({len(docs)})**")
                for doc in docs:
                    with st.expander(f"📄 {doc['filename']}"):
                        st.markdown(doc.get("content", "").strip())


def page_users():
    users = load_users()
    st.caption(f"{len(users)} user(s)")

    for user in users:
        st.markdown(f"**uuid**  \n`{user['uuid']}`")
        st.markdown(f"**full_name**  \n{user.get('full_name')}")
        st.markdown(f"**email_address**  \n{user.get('email_address')}")
        phone = user.get("verified_phone_number")
        st.markdown(f"**verified_phone_number**  \n{phone if phone else '-'}")
        st.divider()


def _render_content_blocks(content):
    """Render a list of content blocks (text, thinking, tool_use) inside a chat message."""
    if isinstance(content, str):
        st.markdown(content)
        return
    if not isinstance(content, list):
        return
    for block in content:
        if not isinstance(block, dict):
            continue
        btype = block.get("type")
        if btype == "text":
            text = block.get("text", "").strip()
            if text:
                st.markdown(text)
        elif btype == "thinking":
            thinking = block.get("thinking", "").strip()
            if thinking:
                with st.expander("🧠 Thinking"):
                    st.markdown(thinking)
        elif btype == "tool_use":
            with st.expander(f"🔧 {block.get('name', 'tool_use')}"):
                inp = block.get("input", {})
                if isinstance(inp, dict):
                    st.json(inp)
                else:
                    st.text(str(inp))
        elif btype == "tool_result":
            result_content = block.get("content", "")
            if isinstance(result_content, list):
                # Structured results: a list of blocks (text, image, ...)
                parts = []
                for part in result_content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        parts.append(part.get("text", ""))
                    elif isinstance(part, dict):
                        parts.append(f"[{part.get('type', 'block')}]")
                result_content = "\n".join(parts)
            if isinstance(result_content, str) and result_content.strip():
                with st.expander("📤 tool_result"):
                    st.text(result_content)


def page_claude_code_sessions():
    projects = load_cc_project_list()
    if not projects:
        st.info(f"No Claude Code sessions found in `{CLAUDE_PROJECTS_DIR}`")
        return

    proj_labels = [f"{p['name']}  ·  {p['session_count']} sessions  ·  {p['path']}" for p in projects]
    proj_idx = st.selectbox("Project", range(len(projects)), format_func=lambda i: proj_labels[i])
    proj = projects[proj_idx]

    sessions = load_cc_sessions_for_project(proj["folder"])
    if not sessions:
        st.info("No sessions found.")
        return

    def sess_label(s):
        ts = s["first_timestamp"][:10] if s["first_timestamp"] else "?"
        title = s["title"] or s["session_id"][:8]
        return f"{ts}  ·  {title}"

    sess_idx = st.selectbox("Session", range(len(sessions)), format_func=lambda i: sess_label(sessions[i]))
    sess = sessions[sess_idx]

    with st.expander("Session metadata"):
        st.markdown(f"**session_id**  \n`{sess['session_id']}`")
        st.markdown(f"**started**  \n{sess['first_timestamp']}")
        st.markdown(f"**file**  \n`{sess['path']}`")

    st.divider()

    messages = load_session_messages(sess["path"])
    if not messages:
        st.info("No displayable messages in this session.")
        return

    st.caption(f"{len(messages)} messages")

    for msg in messages:
        with st.chat_message(msg["role"]):
            _render_content_blocks(msg["content"])
            ts = msg.get("timestamp", "")
            if ts:
                st.caption(ts)


def page_claude_code():
    if _missing_file(CC_STATS_PATH, "Run `python scripts/ClaudeCode/ClaudeCode_stats.py` first."):
        return
    cc = load_cc_stats()
    projects = cc.get("projects", [])

    st.caption(f"Stats generated at {cc.get('generated_at', '')}")

    total_sessions = sum(p["sessions"] for p in projects)
    most_recent = projects[0] if projects else None

    col1, col2, col3 = st.columns(3)
    col1.metric("Projects", cc.get("count", 0))
    col2.metric("Total sessions", total_sessions)
    col3.metric("Most recently active", most_recent["name"] if most_recent else "-")

    st.divider()

    if not projects:
        st.info(f"No Claude Code projects found (looked in `{CLAUDE_PROJECTS_DIR}`).")
        return

    df = pd.DataFrame(projects)[["name", "path", "sessions", "last_active"]]
    df_chart = df[df["sessions"] > 0].sort_values("sessions", ascending=False)
    st.altair_chart(
        alt.Chart(df_chart).mark_bar().encode(
            x=alt.X("name:O", sort="-y", title="Project"),
            y=alt.Y("sessions:Q", title="Sessions"),
            tooltip=["name", "path", "sessions", "last_active"],
        ).properties(title="Sessions per project", height=300),
        width="stretch",
    )

    st.divider()
    st.subheader("All projects")
    st.dataframe(df, width="stretch", hide_index=True)


def page_initiative_ideas():
    if _missing_file(
        INITIATIVE_IDEAS_PATH,
        "Run `python scripts/ClaudeChat/initiative_ideas.py` first (it uses your Claude plan quota).",
    ):
        return
    data = load_initiative_ideas()
    initiatives = data.get("initiatives", [])
    if not initiatives:
        st.info("No initiative ideas in this file.")
        return

    generated = data.get("generated_at", "")[:19].replace("T", " ")
    st.caption(f"{data.get('total', len(initiatives))} initiatives  ·  generated {generated} UTC")

    df = pd.DataFrame(initiatives)[["id", "title", "description"]]
    st.dataframe(df, width="stretch", hide_index=True)

    st.divider()
    st.subheader("Details")
    for item in initiatives:
        with st.expander(f"#{item['id']}  {item['title']}"):
            st.markdown(item["description"])
            st.caption(f"conv `{item['conv_id']}`  ·  msg `{item['msg_id']}`")


# --- App shell ---

st.set_page_config(page_title="User-Claude Conversation Viewer", layout="wide", page_icon="💬")

st.title("💬 User-Claude Conversation Viewer")

tab_chat, tab_code, tab_common = st.tabs(["Claude Chat", "Claude Code", "Common"])

with tab_chat:
    chat_page = st.radio(
        "Claude Chat section",
        ["Stats", "Conversations", "Memories", "Projects", "Users", "Initiative Ideas"],
        horizontal=True,
        label_visibility="collapsed",
    )
    if chat_page == "Stats":
        page_stats()
    elif chat_page == "Conversations":
        page_conversations()
    elif chat_page == "Memories":
        page_memories()
    elif chat_page == "Projects":
        page_projects()
    elif chat_page == "Users":
        page_users()
    elif chat_page == "Initiative Ideas":
        page_initiative_ideas()

with tab_code:
    code_page = st.radio(
        "Claude Code section",
        ["Projects", "Sessions"],
        horizontal=True,
        label_visibility="collapsed",
    )
    if code_page == "Projects":
        page_claude_code()
    elif code_page == "Sessions":
        page_claude_code_sessions()

with tab_common:
    common_page = st.radio(
        "Common section",
        ["Themes"],
        horizontal=True,
        label_visibility="collapsed",
    )
    if common_page == "Themes":
        page_themes()
