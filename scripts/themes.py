#!/usr/bin/env python3
"""
Generate a themed lookup table (Markdown) of your project activity.

Groups Chat initiatives and Claude Code projects into themes that you define
in a TOML rules file (default scripts/themes.toml, gitignored; start from
scripts/themes.example.toml).

Combines:
  - scripts/outputs/ClaudeChat/initiative_ideas.json  (Chat initiatives)
  - data/<batch>/conversations.json                    (per-conversation metadata)
  - <Claude config dir>/projects/                      (Claude Code JSONL sessions)
  - scripts/outputs/ClaudeCode/ClaudeCode_stats.json   (project list + session counts)

The Claude config dir is $CLAUDE_CONFIG_DIR if set, else ~/.claude.

Usage:
    python scripts/themes.py [--config <rules.toml>] [--data <export-dir>]
                             [--initiatives <json>] [--code-stats <json>] [--out <md>]
"""

import argparse
import json
import os
import re
import sys
import tomllib
from pathlib import Path

REPO_ROOT    = Path(__file__).resolve().parent.parent
CLAUDE_DIR   = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
PROJECTS_DIR = CLAUDE_DIR / "projects"
CONFIG_F     = REPO_ROOT / "scripts" / "themes.toml"
OUTPUT_MD    = REPO_ROOT / "docs" / "User-specific" / "themes.md"
INITIATIVES  = REPO_ROOT / "scripts" / "outputs" / "ClaudeChat" / "initiative_ideas.json"
CODE_STATS_F = REPO_ROOT / "scripts" / "outputs" / "ClaudeCode" / "ClaudeCode_stats.json"
DATA_PAT     = re.compile(r"^data-[0-9a-f\-]+-batch-\d+$")


# ── Helpers ───────────────────────────────────────────────────────────────────

def find_data_dir():
    """Default export: batch_dir from viewer/config.toml, else the only export under data/."""
    viewer = REPO_ROOT / "viewer"
    cfg = viewer / "config.toml"
    if cfg.exists():
        with open(cfg, "rb") as f:
            batch_dir = tomllib.load(f).get("data", {}).get("batch_dir")
        if batch_dir and (viewer / batch_dir).is_dir():
            return (viewer / batch_dir).resolve()
    base = REPO_ROOT / "data"
    found = sorted(n for n in os.listdir(base) if DATA_PAT.match(n) and (base / n).is_dir()) if base.is_dir() else []
    if len(found) > 1:
        sys.exit("ERROR: several exports under data/: set batch_dir in viewer/config.toml or pass --data.")
    if found:
        return base / found[0]
    sys.exit("ERROR: no export dir found under data/. Use --data to specify it.")


def find_real_path(encoded: str) -> str | None:
    parts = [p for p in encoded.lstrip("-").split("-") if p]

    def search(idx, path):
        if idx == len(parts):
            return path
        for end in range(len(parts), idx, -1):
            c = path / "-".join(parts[idx:end])
            if c.exists():
                r = search(end, c)
                if r:
                    return r
        return None

    r = search(0, Path("/"))
    return str(r) if r else None


def path_to_folder_map(skip_dirs):
    """Map each project path (as ClaudeCode_stats.py reports it) to its session folder."""
    m = {}
    if not PROJECTS_DIR.is_dir():
        return m
    for f in PROJECTS_DIR.iterdir():
        if not f.is_dir() or any(s in f.name for s in skip_dirs):
            continue
        # Same fallback as ClaudeCode_stats.py when the path no longer exists
        m[find_real_path(f.name) or f.name.replace("-", "/")] = f
    return m


def wc(text):
    return len(text.split()) if text else 0


def fmt_n(n):
    return f"{n:,}" if n else "-"


def fmt_kw(n):
    if not n:
        return "-"
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


# ── Chat items ────────────────────────────────────────────────────────────────

def build_chat_items(data_dir, initiatives_path):
    if not initiatives_path.exists():
        print(f"  WARNING: {initiatives_path} not found - no Chat items")
        return {}
    with open(initiatives_path) as f:
        initiatives = json.load(f)["initiatives"]
    with open(data_dir / "conversations.json") as f:
        convos = json.load(f)

    conv_lookup = {c["uuid"]: c for c in convos}
    items = {}

    for ini in initiatives:
        cid  = ini["conv_id"]
        conv = conv_lookup.get(cid)
        if not conv:
            continue
        msgs = conv.get("chat_messages") or []
        asst = [m for m in msgs if m.get("sender") == "assistant"]
        items[cid] = {
            "title":        ini["title"],
            "source":       "Chat",
            "id":           cid[:8],
            "ref":          ini["msg_id"][:8],
            "first_active": (conv.get("created_at") or "")[:10],
            "last_active":  (conv.get("updated_at") or "")[:10],
            "turns":        len(asst),
            "words_out":    sum(wc(m.get("text")) for m in asst),
            "sessions":     None,
        }
    return items


# ── Code items ────────────────────────────────────────────────────────────────

def scan_folder(folder):
    turns, words, tss = 0, 0, []
    for jf in folder.glob("*.jsonl"):
        try:
            with open(jf) as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    e = json.loads(line)
                    ts = e.get("timestamp")
                    if ts:
                        tss.append(ts)
                    if e.get("type") == "assistant":
                        turns += 1
                        for blk in (e.get("message") or {}).get("content") or []:
                            if blk.get("type") == "text":
                                words += wc(blk.get("text"))
        except Exception:
            pass
    tss.sort()
    return {
        "turns":        turns,
        "words_out":    words,
        "first_active": tss[0][:10] if tss else None,
        "last_active":  tss[-1][:10] if tss else None,
    }


def build_code_items(folder_map, code_stats_path):
    if not code_stats_path.exists():
        print(f"  WARNING: {code_stats_path} not found - no Code items")
        return {}
    with open(code_stats_path) as f:
        projects = json.load(f)["projects"]

    merged = {}
    for p in projects:
        path = p["path"]
        if path not in merged:
            merged[path] = dict(p)
        else:
            merged[path]["sessions"] += p["sessions"]
            a = merged[path].get("last_active") or ""
            b = p.get("last_active") or ""
            merged[path]["last_active"] = max(a, b) or None

    items = {}
    for path, proj in merged.items():
        folder = folder_map.get(path)
        if folder and proj["sessions"] > 0:
            print(f"  scanning {proj['name']} ({proj['sessions']} sessions)...")
            s = scan_folder(folder)
        else:
            s = {"turns": 0, "words_out": 0, "first_active": None, "last_active": None}

        la = s["last_active"] or (proj.get("last_active") or "")[:10] or None

        items[path] = {
            "title":        proj["name"],
            "source":       "Code",
            "id":           proj["name"],
            "ref":          "-",
            "first_active": s["first_active"],
            "last_active":  la,
            "turns":        s["turns"],
            "words_out":    s["words_out"],
            "sessions":     proj["sessions"],
        }
    return items


# ── Theme rules ──────────────────────────────────────────────────────────────
# Read from a TOML file (default scripts/themes.toml, gitignored). See
# scripts/themes.example.toml for the format.

def load_theme_rules(path: Path):
    if not path.exists():
        sys.exit(
            f"ERROR: theme rules not found at {path}.\n"
            f"Copy scripts/themes.example.toml to scripts/themes.toml and edit it, "
            f"or pass --config."
        )
    with open(path, "rb") as f:
        cfg = tomllib.load(f)

    themes = []
    for t in cfg.get("themes", []):
        chats = []
        for c in t.get("chats", []):
            if isinstance(c, str):
                chats.append({"id": c, "label": None})
            else:
                chats.append({"id": c["id"], "label": c.get("label")})
        code_paths = [str(Path(p).expanduser()) for p in t.get("code_paths", [])]
        themes.append({"name": t["name"], "chats": chats, "code_paths": code_paths})
    return themes, list(cfg.get("skip_project_dirs", []))


# ── Assembly ──────────────────────────────────────────────────────────────────

def assemble(theme_rules, chat_items, code_items):
    result = []
    for theme in theme_rules:
        items = []
        for chat in theme["chats"]:
            cid = next((c for c in chat_items if c.startswith(chat["id"])), None)
            if cid:
                it = dict(chat_items[cid])
                if chat["label"]:
                    it["title"] = chat["label"]
                items.append(it)
        for path in theme["code_paths"]:
            if path in code_items:
                items.append(dict(code_items[path]))
        result.append((theme["name"], items))
    return result


# ── MD generator ─────────────────────────────────────────────────────────────

def generate_md(themes_data):
    lines = [
        "# Activity Themes",
        "",
        "Lookup table mapping project activity to themes for blog post planning.",
        "Themes sorted by earliest item start date. Items sorted by first active date within each theme.",
        "",
        "**Sources:** Chat = Anthropic export (`initiative_ideas.json`);",
        "Code = Claude Code local sessions (`<Claude config dir>/projects/`)",
        "",
    ]

    def theme_start(td):
        _, items = td
        ds = [i["first_active"] for i in items if i.get("first_active")]
        return min(ds) if ds else "9999"

    themes_data = sorted(themes_data, key=theme_start)

    for i, (theme_name, items) in enumerate(themes_data, 1):
        items.sort(key=lambda x: x.get("first_active") or "9999")

        chat_its  = [it for it in items if it["source"] == "Chat"]
        code_its  = [it for it in items if it["source"] == "Code"]

        all_fa = [it["first_active"] for it in items if it.get("first_active")]
        all_la = [it["last_active"]  for it in items if it.get("last_active")]
        period = f"{min(all_fa)} - {max(all_la)}" if all_fa and all_la else "-"

        chat_turns    = sum(it["turns"]             for it in chat_its)
        chat_words    = sum(it["words_out"]          for it in chat_its)
        code_sessions = sum(it.get("sessions", 0)   for it in code_its)
        code_words    = sum(it["words_out"]          for it in code_its)

        parts = [f"Period: {period}"]
        if chat_its:
            parts.append(f"Chat: {chat_turns} turns, {fmt_kw(chat_words)} words")
        if code_its:
            parts.append(f"Code: {code_sessions} sessions, {fmt_kw(code_words)} words")

        lines.append(f"## {i}. {theme_name}")
        lines.append("_" + "  |  ".join(parts) + "_")
        lines.append("")
        lines.append("| Item | Source | ID | Ref | First Active | Last Active | Turns | Words Out |")
        lines.append("|------|--------|----|-----|--------------|-------------|-------|-----------|")

        for it in items:
            fa      = it.get("first_active") or "-"
            la      = it.get("last_active")  or "-"
            turns   = fmt_n(it["turns"])
            words   = fmt_n(it["words_out"])
            ref_str = f"`{it['ref']}`" if it["ref"] != "-" else "-"
            lines.append(
                f"| {it['title']} | {it['source']} | `{it['id']}` | {ref_str}"
                f" | {fa} | {la} | {turns} | {words} |"
            )

        lines.append("")

    return "\n".join(lines)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Generate the themes table (Markdown).")
    parser.add_argument("--config", type=Path, default=CONFIG_F, help="Theme rules TOML file")
    parser.add_argument("--data", type=Path, help="Path to the export directory")
    parser.add_argument("--initiatives", type=Path, default=INITIATIVES, help="initiative_ideas.json")
    parser.add_argument("--code-stats", type=Path, default=CODE_STATS_F, help="ClaudeCode_stats.json")
    parser.add_argument("--out", type=Path, default=OUTPUT_MD, help="Output Markdown file")
    args = parser.parse_args()

    theme_rules, skip_dirs = load_theme_rules(args.config)
    print(f"Loaded {len(theme_rules)} themes from {args.config}")

    data_dir = args.data or find_data_dir()
    print(f"Using export: {data_dir}")

    print("Building path -> folder map...")
    folder_map = path_to_folder_map(skip_dirs)

    print("Building Chat items...")
    chat_items = build_chat_items(data_dir, args.initiatives)
    print(f"  {len(chat_items)} Chat items loaded")

    print("Building Code items (scanning JSONL)...")
    code_items = build_code_items(folder_map, args.code_stats)
    print(f"  {len(code_items)} Code paths loaded")

    print("Assembling themes...")
    themes_data = assemble(theme_rules, chat_items, code_items)

    print("Generating MD...")
    md = generate_md(themes_data)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(md)
    print(f"Written: {args.out}")


if __name__ == "__main__":
    main()
