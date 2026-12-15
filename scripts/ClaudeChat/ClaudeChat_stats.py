"""
Generate quantitative statistics from a Claude data export and write them to JSON.

Usage:
    python scripts/ClaudeChat/ClaudeChat_stats.py [--data <export-dir>] [--out <output-file>] [--tz <IANA name>]

Defaults:
    --data  batch_dir from viewer/config.toml, else the only export directory under data/
    --out   scripts/outputs/ClaudeChat/ClaudeChat_stats.json
    --tz    [display] timezone in viewer/config.toml, else UTC (used for day-of-week,
            hour-of-day, month and active-day counts)
"""

import json
import os
import re
import sys
import tomllib
import argparse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def parse_ts(s):
    """Return a timezone-aware datetime from an ISO-8601 string, or None."""
    if not s:
        return None
    s = s.rstrip("Z")
    try:
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def load_timezone(cli_value=None):
    """Timezone for dates and hours: --tz, else [display] timezone in viewer/config.toml, else UTC."""
    name = cli_value
    if not name:
        cfg = Path(__file__).resolve().parents[2] / "viewer" / "config.toml"
        if cfg.exists():
            with open(cfg, "rb") as f:
                name = tomllib.load(f).get("display", {}).get("timezone")
    name = name or "UTC"
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        sys.exit(f"ERROR: unknown timezone {name!r} (use an IANA name such as 'UTC' or 'Europe/Paris').")


def word_count(text):
    if not text:
        return 0
    return len(text.split())


def find_export_dir(base):
    """Default export: batch_dir from viewer/config.toml, else the only export under data/."""
    viewer = Path(__file__).resolve().parents[2] / "viewer"
    cfg = viewer / "config.toml"
    if cfg.exists():
        with open(cfg, "rb") as f:
            batch_dir = tomllib.load(f).get("data", {}).get("batch_dir")
        if batch_dir and (viewer / batch_dir).is_dir():
            return str((viewer / batch_dir).resolve())
    if not os.path.isdir(base):
        return None
    pattern = re.compile(r"^data-[0-9a-f\-]+-batch-\d+$")
    found = sorted(n for n in os.listdir(base) if pattern.match(n) and os.path.isdir(os.path.join(base, n)))
    if len(found) > 1:
        sys.exit(f"ERROR: several exports under {base}: set batch_dir in viewer/config.toml or pass --data.")
    return os.path.join(base, found[0]) if found else None


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------

def load_conversations(data_dir):
    path = os.path.join(data_dir, "conversations.json")
    with open(path) as f:
        return json.load(f)


def load_memories(data_dir):
    path = os.path.join(data_dir, "memories.json")
    with open(path) as f:
        raw = json.load(f)
    return raw[0] if isinstance(raw, list) else raw


def load_projects(data_dir):
    proj_dir = os.path.join(data_dir, "projects")
    projects = []
    if os.path.isdir(proj_dir):
        for fname in os.listdir(proj_dir):
            if fname.endswith(".json"):
                with open(os.path.join(proj_dir, fname)) as f:
                    projects.append(json.load(f))
    return projects


def load_users(data_dir):
    path = os.path.join(data_dir, "users.json")
    with open(path) as f:
        raw = json.load(f)
    return raw[0] if isinstance(raw, list) else raw


# ---------------------------------------------------------------------------
# Stats builders
# ---------------------------------------------------------------------------

def conversation_stats(convos, tz=timezone.utc):
    total = len(convos)
    all_dates = []
    turns_per_convo = []
    words_human_all = []
    words_assistant_all = []
    tool_calls_all = Counter()
    tool_results_all = 0
    thinking_convos = 0
    files_count = 0
    file_names = []
    dow_counter = Counter()   # day-of-week
    hour_counter = Counter()  # hour-of-day
    convo_gaps = []           # gaps in days between consecutive conversation starts

    per_convo = []

    sorted_convos = sorted(convos, key=lambda c: c.get("created_at") or "")

    prev_start = None
    for c in sorted_convos:
        msgs = c.get("chat_messages") or []
        human_msgs = [m for m in msgs if m.get("sender") == "human"]
        asst_msgs  = [m for m in msgs if m.get("sender") == "assistant"]

        human_words = sum(word_count(m.get("text") or "") for m in human_msgs)
        asst_words  = sum(word_count(m.get("text") or "") for m in asst_msgs)

        has_thinking = False
        tool_calls_convo = Counter()
        for m in msgs:
            for block in m.get("content") or []:
                btype = block.get("type")
                if btype == "thinking":
                    has_thinking = True
                elif btype == "tool_use":
                    name = block.get("name") or "unknown"
                    tool_calls_convo[name] += 1
                    tool_calls_all[name] += 1
                elif btype == "tool_result":
                    tool_results_all += 1

            for fref in m.get("files") or []:
                files_count += 1
                fname = fref.get("file_name") or ""
                if fname:
                    file_names.append(fname)

        if has_thinking:
            thinking_convos += 1

        created = parse_ts(c.get("created_at"))
        if created:
            created = created.astimezone(tz)
            all_dates.append(created)
            dow_counter[created.strftime("%A")] += 1
            hour_counter[created.hour] += 1
            if prev_start is not None:
                gap = (created - prev_start).total_seconds() / 86400
                convo_gaps.append(gap)
            prev_start = created

        turns = len(msgs)
        turns_per_convo.append(turns)
        words_human_all.append(human_words)
        words_assistant_all.append(asst_words)

        per_convo.append({
            "uuid": c.get("uuid"),
            "name": c.get("name"),
            "created_at": c.get("created_at"),
            "turns": turns,
            "human_words": human_words,
            "assistant_words": asst_words,
            "has_thinking": has_thinking,
            "tool_call_count": sum(tool_calls_convo.values()),
        })

    # File extension breakdown
    ext_counter = Counter()
    for fn in file_names:
        ext = os.path.splitext(fn)[1].lower() or "(no extension)"
        ext_counter[ext] += 1

    # Active days
    active_days = sorted({d.date().isoformat() for d in all_dates})

    # Date range
    date_range = {
        "first": all_dates[0].isoformat() if all_dates else None,
        "last":  all_dates[-1].isoformat() if all_dates else None,
        "total_days_span": (all_dates[-1].date() - all_dates[0].date()).days + 1 if len(all_dates) >= 2 else 0,
        "active_days": len(active_days),
    }

    # Temporal distribution - conversations per month
    monthly = Counter()
    for d in all_dates:
        monthly[d.strftime("%Y-%m")] += 1

    # Turn-length distribution buckets
    def bucket_dist(values, buckets):
        dist = Counter()
        for v in values:
            for label, lo, hi in buckets:
                if lo <= v < hi:
                    dist[label] += 1
                    break
            else:
                dist[buckets[-1][0]] += 1
        return dict(dist)

    turn_buckets = [
        ("1",    1,  2),
        ("2-5",  2,  6),
        ("6-10", 6, 11),
        ("11-20",11, 21),
        ("21+",  21, 10**9),
    ]
    turns_dist = bucket_dist(turns_per_convo, turn_buckets)

    # Top / bottom conversations
    sorted_by_turns = sorted(per_convo, key=lambda x: x["turns"], reverse=True)
    sorted_by_words = sorted(per_convo, key=lambda x: x["human_words"] + x["assistant_words"], reverse=True)

    def summarize(c):
        return {"uuid": c["uuid"], "name": c["name"], "created_at": c["created_at"],
                "turns": c["turns"], "total_words": c["human_words"] + c["assistant_words"]}

    total_human_msgs  = sum(len([m for m in (c.get("chat_messages") or []) if m.get("sender") == "human"]) for c in convos)
    total_asst_msgs   = sum(len([m for m in (c.get("chat_messages") or []) if m.get("sender") == "assistant"]) for c in convos)

    avg = lambda lst: round(sum(lst) / len(lst), 2) if lst else 0

    return {
        "total_conversations": total,
        "total_messages": total_human_msgs + total_asst_msgs,
        "human_messages": total_human_msgs,
        "assistant_messages": total_asst_msgs,
        "date_range": date_range,
        "conversations_per_month": dict(sorted(monthly.items())),
        "most_active_day_of_week": dow_counter.most_common(7),
        "most_active_hour_of_day": sorted(hour_counter.items()),
        "avg_turns_per_conversation": avg(turns_per_convo),
        "avg_human_words_per_conversation": avg(words_human_all),
        "avg_assistant_words_per_conversation": avg(words_assistant_all),
        "total_human_words": sum(words_human_all),
        "total_assistant_words": sum(words_assistant_all),
        "conversation_length_distribution_by_turns": turns_dist,
        "longest_conversations_by_turns": [summarize(c) for c in sorted_by_turns[:5]],
        "longest_conversations_by_words": [summarize(c) for c in sorted_by_words[:5]],
        "shortest_conversations_by_turns": [summarize(c) for c in sorted_by_turns[-5:]],
        "thinking_block_conversations": thinking_convos,
        "thinking_block_conversation_pct": round(thinking_convos / total * 100, 1) if total else 0,
        "tool_calls": {
            "total": sum(tool_calls_all.values()),
            "total_tool_results": tool_results_all,
            "conversations_with_tools": sum(1 for c in per_convo if c["tool_call_count"] > 0),
            "by_tool_name": dict(tool_calls_all.most_common()),
            "top_5_tools": tool_calls_all.most_common(5),
            "most_tool_heavy_conversations": [
                {"uuid": c["uuid"], "name": c["name"], "tool_calls": c["tool_call_count"]}
                for c in sorted(per_convo, key=lambda x: x["tool_call_count"], reverse=True)[:5]
                if c["tool_call_count"] > 0
            ],
        },
        "file_attachments": {
            "total_file_references": files_count,
            "unique_file_names": len(set(file_names)),
            "by_extension": dict(ext_counter.most_common()),
        },
        "longest_gap_between_conversations_days": round(max(convo_gaps), 2) if convo_gaps else None,
        "avg_gap_between_conversations_days": round(sum(convo_gaps) / len(convo_gaps), 2) if convo_gaps else None,
    }


def project_stats(convos, projects):
    # Build project uuid -> name map
    proj_map = {p["uuid"]: p["name"] for p in projects}

    # conversations.json has no project field - approximate by matching project names
    # in conversation names/summaries is unreliable; instead report project metadata only.
    proj_details = []
    for p in sorted(projects, key=lambda x: x.get("created_at") or ""):
        proj_details.append({
            "uuid": p["uuid"],
            "name": p["name"],
            "created_at": p.get("created_at"),
            "updated_at": p.get("updated_at"),
            "is_private": p.get("is_private"),
            "doc_count": len(p.get("docs") or []),
            "has_system_prompt": bool(p.get("prompt_template")),
            "system_prompt_words": word_count(p.get("prompt_template") or ""),
        })

    return {
        "total_projects": len(projects),
        "projects": proj_details,
    }


def memory_stats(mem):
    global_mem = mem.get("conversations_memory") or ""
    proj_mems  = mem.get("project_memories") or {}

    proj_mem_details = [
        {"project_uuid": k, "word_count": word_count(v), "char_count": len(v)}
        for k, v in proj_mems.items()
    ]

    return {
        "global_memory_word_count": word_count(global_mem),
        "global_memory_char_count": len(global_mem),
        "project_memory_count": len(proj_mems),
        "project_memories": proj_mem_details,
    }


def user_stats(user):
    return {
        "has_verified_phone": bool(user.get("verified_phone_number")),
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Generate stats.json from a Claude export.")
    parser.add_argument("--data", help="Path to the export directory")
    parser.add_argument("--out",
                        default=str(Path(__file__).parent.parent / "outputs" / "ClaudeChat" / "ClaudeChat_stats.json"),
                        help="Output JSON file path")
    parser.add_argument("--tz", help="IANA timezone for dates and hours (default: viewer config, else UTC)")
    args = parser.parse_args()
    tz = load_timezone(args.tz)

    # Repo root is two levels above scripts/ClaudeChat/
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data")
    data_dir = args.data or find_export_dir(base)
    if not data_dir:
        print("ERROR: Could not find export directory. Use --data to specify it.", file=sys.stderr)
        sys.exit(1)

    print(f"Loading data from: {data_dir}")

    convos   = load_conversations(data_dir)
    memories = load_memories(data_dir)
    projects = load_projects(data_dir)
    user     = load_users(data_dir)

    stats = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "export_dir": os.path.basename(os.path.normpath(data_dir)),
        "timezone": str(tz),
        "conversations": conversation_stats(convos, tz),
        "projects": project_stats(convos, projects),
        "memories": memory_stats(memories),
        "user": user_stats(user),
    }

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(stats, f, indent=2)

    print(f"Stats written to: {args.out}")


if __name__ == "__main__":
    main()
