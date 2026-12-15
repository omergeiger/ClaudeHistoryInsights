"""
Extract initiative ideas from a Claude Chat export and write to initiative_ideas.json.

Uses the `claude` CLI (Claude Code) so no API key is needed - subscription auth is used.
Every conversation is sent to Claude, so a run uses your own Claude plan quota
(one Haiku call per 20 conversations, one Sonnet call per candidate).
Fails immediately if `claude` is not installed.

Usage:
    python scripts/ClaudeChat/initiative_ideas.py [--data <export-dir>] [--out <output-file>]

Phase 1 (Haiku): scans all conversations using name + summary + human messages
                 in batches of 20 to identify candidate conv_ids.
Phase 2 (Sonnet): extracts title, description, and msg_id from each candidate.
"""

import json
import os
import re
import sys
import tomllib
import time
import argparse
import subprocess
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

PHASE1_MODEL = "claude-haiku-4-5-20251001"
PHASE2_MODEL = "claude-sonnet-4-6"
BATCH_SIZE = 20
SUMMARY_CHAR_CAP = 600
HUMAN_MSGS_CHAR_CAP = 2000

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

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


def load_conversations(data_dir):
    with open(os.path.join(data_dir, "conversations.json")) as f:
        return json.load(f)


def check_claude_available():
    """Fail fast if claude CLI is not installed or not authenticated."""
    try:
        result = subprocess.run(
            ["claude", "--version"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            print("ERROR: `claude` CLI returned non-zero exit code.", file=sys.stderr)
            sys.exit(1)
    except FileNotFoundError:
        print("ERROR: `claude` CLI not found. Install Claude Code first.", file=sys.stderr)
        sys.exit(1)
    except subprocess.TimeoutExpired:
        print("ERROR: `claude --version` timed out.", file=sys.stderr)
        sys.exit(1)


def call_claude(prompt, model, max_retries=3, timeout=120):
    """Call `claude -p` with subscription auth. Raises on failure."""
    cmd = ["claude", "--model", model, "-p", prompt]

    for attempt in range(max_retries):
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                return result.stdout.strip()
            err = result.stderr.strip()
            if attempt == max_retries - 1:
                raise RuntimeError(f"claude error (exit {result.returncode}): {err[:300]}")
            print(f"  Retry {attempt + 1}/{max_retries}: {err[:100]}")
            time.sleep(2 ** attempt)
        except subprocess.TimeoutExpired:
            if attempt == max_retries - 1:
                raise RuntimeError(f"claude timed out after {timeout}s")
            print(f"  Timeout, retrying...")
            time.sleep(5)

    raise RuntimeError("All retries exhausted")


def build_phase1_card(convo):
    uuid = convo.get("uuid", "")
    name = convo.get("name", "")
    summary = (convo.get("summary") or "")[:SUMMARY_CHAR_CAP]

    msgs = convo.get("chat_messages") or []
    human_parts = []
    total = 0
    for m in msgs:
        if m.get("sender") != "human":
            continue
        text = (m.get("text") or "").strip()
        if not text:
            continue
        remaining = HUMAN_MSGS_CHAR_CAP - total
        if remaining <= 0:
            break
        human_parts.append(text[:remaining])
        total += len(text)

    human_block = "\n---\n".join(human_parts) if human_parts else "(none)"

    return (
        f"UUID: {uuid}\n"
        f"NAME: {name}\n"
        f"SUMMARY: {summary}\n"
        f"HUMAN_MESSAGES:\n{human_block}"
    )


# ---------------------------------------------------------------------------
# Phase 1 - candidate identification
# ---------------------------------------------------------------------------

PHASE1_PROMPT_TMPL = """\
You are scanning Claude conversation exports to identify initiative ideas.

An initiative idea is a software project, tool, application, or system that \
the user proposed, prototyped, or seriously contemplated building. This includes \
ideas that emerge mid-conversation, not just conversations whose opening message \
states a project goal.

Below are {n} conversations. Identify which contain an initiative idea.

{cards}

Return ONLY a JSON object with a single key "candidates" containing an array \
of UUIDs for conversations that contain an initiative idea. No other text.
Example: {{"candidates": ["uuid1", "uuid2"]}}\
"""


def phase1_identify_candidates(convos):
    print(f"Phase 1: scanning {len(convos)} conversations in batches of {BATCH_SIZE}...")
    candidates = []

    for i in range(0, len(convos), BATCH_SIZE):
        batch = convos[i:i + BATCH_SIZE]
        cards = "\n\n===\n\n".join(build_phase1_card(c) for c in batch)
        prompt = PHASE1_PROMPT_TMPL.format(n=len(batch), cards=cards)

        end = min(i + BATCH_SIZE, len(convos))
        print(f"  Batch {i // BATCH_SIZE + 1}: conversations {i + 1}-{end}...")

        text = call_claude(prompt, PHASE1_MODEL)

        try:
            # Strip markdown code fences if present
            text = re.sub(r"^```[a-z]*\n?", "", text).rstrip("` \n")
            data = json.loads(text)
            batch_candidates = data.get("candidates", [])
            print(f"    -> {len(batch_candidates)} candidates")
            candidates.extend(batch_candidates)
        except json.JSONDecodeError:
            print(f"    WARNING: unparseable response: {text[:200]}")

    print(f"Phase 1 done: {len(candidates)} candidates total")
    return candidates


# ---------------------------------------------------------------------------
# Phase 2 - detail extraction
# ---------------------------------------------------------------------------

PHASE2_PROMPT_TMPL = """\
You are extracting a structured initiative idea from a Claude conversation.

An initiative idea is a software project, tool, application, or system that \
the user proposed, prototyped, or seriously contemplated building.

Return a JSON object with exactly these fields:
- "title": string, max 20 characters, a short descriptive name
- "description": string, max 100 characters, one-line summary of what it is or does
- "msg_id": string, UUID of the human message where the initiative was first \
clearly articulated (use the earliest relevant message)

If no clear initiative idea exists, return {{"skip": true}}.
Return ONLY valid JSON, no other text.

Conversation:

{messages}\
"""


def build_phase2_messages(convo):
    msgs = convo.get("chat_messages") or []
    lines = []
    for m in msgs:
        sender = m.get("sender", "?")
        uuid = m.get("uuid", "")
        text = (m.get("text") or "").strip()
        if text:
            lines.append(f"[{sender.upper()} | uuid={uuid}]\n{text[:1500]}")
    return "\n\n".join(lines)


def phase2_extract_details(convos, candidate_ids):
    conv_map = {c["uuid"]: c for c in convos}
    print(f"\nPhase 2: extracting details for {len(candidate_ids)} candidates...")
    results = []

    for idx, conv_id in enumerate(candidate_ids, 1):
        convo = conv_map.get(conv_id)
        if not convo:
            print(f"  [{idx}] WARNING: {conv_id} not found in data")
            continue

        name = convo.get("name", "")
        print(f"  [{idx}] {name[:70]}...")

        messages_block = build_phase2_messages(convo)
        prompt = PHASE2_PROMPT_TMPL.format(messages=messages_block)

        text = call_claude(prompt, PHASE2_MODEL)

        try:
            text = re.sub(r"^```[a-z]*\n?", "", text).rstrip("` \n")
            data = json.loads(text)
            if data.get("skip"):
                print(f"    Skipped - no clear initiative")
                continue
            results.append({
                "id": len(results) + 1,
                "title": data.get("title", ""),
                "description": data.get("description", ""),
                "conv_id": conv_id,
                "msg_id": data.get("msg_id", ""),
            })
            print(f"    -> \"{data.get('title', '?')}\"")
        except json.JSONDecodeError:
            print(f"    WARNING: unparseable response: {text[:200]}")

    print(f"Phase 2 done: {len(results)} initiatives extracted")
    return results


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Extract initiative ideas from a Claude Chat export."
    )
    parser.add_argument("--data", help="Path to the export directory")
    parser.add_argument(
        "--out",
        default=str(Path(__file__).parent.parent / "outputs" / "ClaudeChat" / "initiative_ideas.json"),
        help="Output JSON file path",
    )
    args = parser.parse_args()

    check_claude_available()

    base = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data")
    data_dir = args.data or find_export_dir(base)
    if not data_dir:
        print("ERROR: export directory not found. Use --data to specify it.", file=sys.stderr)
        sys.exit(1)

    print(f"Loading data from: {data_dir}")
    convos = load_conversations(data_dir)
    print(f"Loaded {len(convos)} conversations")

    candidate_ids = phase1_identify_candidates(convos)
    initiatives = phase2_extract_details(convos, candidate_ids)

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "export_dir": os.path.basename(os.path.normpath(data_dir)),
        "total": len(initiatives),
        "initiatives": initiatives,
    }

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"\nDone - {len(initiatives)} initiatives written to: {args.out}")


if __name__ == "__main__":
    main()
