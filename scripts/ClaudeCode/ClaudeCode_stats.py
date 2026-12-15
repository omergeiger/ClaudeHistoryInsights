"""
List Claude Code projects from <Claude config dir>/projects/ with session metadata.

The Claude config dir is $CLAUDE_CONFIG_DIR if set, else ~/.claude.
Excludes background agent (homunculus) entries. Decodes project paths by
matching against the real filesystem rather than naive string replacement,
which handles project names that contain hyphens.

Usage:
    python scripts/ClaudeCode/ClaudeCode_stats.py [--tz <IANA name>] [--out <output-file>]

Times are shown in the timezone from --tz, else [display] timezone in
viewer/config.toml, else UTC.

Output: scripts/outputs/ClaudeCode/ClaudeCode_stats.json
"""

import argparse
import json
import os
import sys
import tomllib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
PROJECTS_DIR = CLAUDE_DIR / "projects"
OUTPUT_FILE = Path(__file__).parent.parent / "outputs" / "ClaudeCode" / "ClaudeCode_stats.json"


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


def find_real_path(encoded: str) -> str | None:
    """Reconstruct the real filesystem path from a Claude Code folder name.

    The encoding replaces '/' and '.' with '-', making naive reversal ambiguous
    for paths like /projects/my-cool-app. This function greedily
    matches segments against the actual filesystem to resolve ambiguities.
    """
    parts = [p for p in encoded.lstrip("-").split("-") if p]

    def search(idx: int, path: Path) -> Path | None:
        if idx == len(parts):
            return path
        # Try longest match first so 'my-cool-app' beats 'my'
        for end in range(len(parts), idx, -1):
            component = "-".join(parts[idx:end])
            candidate = path / component
            if candidate.exists():
                result = search(end, candidate)
                if result:
                    return result
        return None

    result = search(0, Path("/"))
    return str(result) if result else None


def get_project_info(folder: Path, tz) -> dict:
    jsonl_files = list(folder.glob("*.jsonl"))

    last_active = None
    if jsonl_files:
        newest_mtime = max(f.stat().st_mtime for f in jsonl_files)
        dt = datetime.fromtimestamp(newest_mtime, tz=tz)
        last_active = dt.strftime("%Y-%m-%d %H:%M:%S %Z")

    real_path = find_real_path(folder.name)
    display_path = real_path or folder.name.replace("-", "/")
    project_name = Path(display_path).name

    return {
        "name": project_name,
        "path": display_path,
        "sessions": len(jsonl_files),
        "last_active": last_active,
    }


def main():
    parser = argparse.ArgumentParser(description="List Claude Code projects with session metadata.")
    parser.add_argument("--tz", help="IANA timezone for dates (default: viewer config, else UTC)")
    parser.add_argument("--out", type=Path, default=OUTPUT_FILE, help="Output JSON file path")
    args = parser.parse_args()
    tz = load_timezone(args.tz)

    projects = []
    if not PROJECTS_DIR.is_dir():
        print(f"WARNING: {PROJECTS_DIR} not found - writing an empty project list.", file=sys.stderr)
    else:
        for folder in sorted(PROJECTS_DIR.iterdir()):
            if not folder.is_dir():
                continue
            if "homunculus" in folder.name:
                continue
            projects.append(get_project_info(folder, tz))

    projects.sort(key=lambda p: p["last_active"] or "", reverse=True)

    output = {
        "generated_at": datetime.now(tz=tz).strftime("%Y-%m-%d %H:%M:%S %Z"),
        "count": len(projects),
        "projects": projects,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2))
    print(f"{len(projects)} projects written to: {args.out}")


if __name__ == "__main__":
    main()
