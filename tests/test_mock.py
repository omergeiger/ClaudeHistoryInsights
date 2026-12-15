"""End-to-end tests on the fictional mock data in examples/.

Runs the stats and themes scripts on the mock export (not initiative_ideas.py,
which calls Claude), then renders every viewer page with
streamlit's AppTest, plus the small-export edge cases (one conversation, no
tool calls, no projects, missing generated files, no Claude Code folder).

HOME and CLAUDE_CONFIG_DIR point at temp folders, so nothing from the real
~/.claude is read. Run: pytest tests/
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
MOCK = ROOT / "examples" / "mock-export" / "data-00000000-0000-4000-8000-000000000000-batch-0000"
MOCK_CLAUDE = ROOT / "examples" / "mock-claude"
APP = str(ROOT / "viewer" / "app.py")

PAGES = {
    "Common section": ["Themes"],
    "Claude Chat section": ["Stats", "Conversations", "Memories", "Projects", "Users", "Initiative Ideas"],
    "Claude Code section": ["Projects", "Sessions"],
}


def run(script, *args, env):
    subprocess.run([sys.executable, str(ROOT / "scripts" / script), *map(str, args)],
                   check=True, env=env, cwd=ROOT, capture_output=True, text=True)


@pytest.fixture(autouse=True)
def clear_streamlit_cache():
    # st.cache_data is process-wide: without this, one test would see another's data
    st.cache_data.clear()
    yield
    st.cache_data.clear()


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    e = {**os.environ, "HOME": str(home), "CLAUDE_CONFIG_DIR": str(MOCK_CLAUDE)}
    for k in ("HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.setenv(k, e[k])
    return e


def write_config(tmp_path, batch_dir, out, monkeypatch):
    cfg = tmp_path / "config.toml"
    cfg.write_text(f"""
[data]
batch_dir = "{batch_dir}"
[outputs]
chat_stats = "{out / 'chat.json'}"
cc_stats = "{out / 'cc.json'}"
initiative_ideas = "{out / 'ideas.json'}"
themes = "{out / 'themes.md'}"
""")
    monkeypatch.setenv("VIEWER_CONFIG", str(cfg))


def render_all_pages():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    for label, options in PAGES.items():
        radio = next(r for r in at.radio if r.label == label)
        for option in options:
            radio.set_value(option)
            at.run()
            assert not at.exception, (label, option, at.exception)
    return at


def test_scripts_and_viewer_on_mock(tmp_path, env, monkeypatch):
    out = tmp_path / "out"
    run("ClaudeChat/ClaudeChat_stats.py", "--data", MOCK, "--out", out / "chat.json", "--tz", "UTC", env=env)
    run("ClaudeCode/ClaudeCode_stats.py", "--out", out / "cc.json", "--tz", "UTC", env=env)
    run("themes.py", "--config", ROOT / "scripts" / "themes.example.toml", "--data", MOCK,
        "--initiatives", ROOT / "examples" / "initiative_ideas.json",
        "--code-stats", out / "cc.json", "--out", out / "themes.md", env=env)
    shutil.copy(ROOT / "examples" / "initiative_ideas.json", out / "ideas.json")

    chat = json.loads((out / "chat.json").read_text())["conversations"]
    assert chat["total_conversations"] == 5
    assert json.loads((out / "cc.json").read_text())["count"] == 2
    themes_md = (out / "themes.md").read_text()
    assert "PlantPing" not in themes_md and "Plant watering reminders" in themes_md  # label applied
    assert "plantping" in themes_md  # code project matched

    write_config(tmp_path, MOCK, out, monkeypatch)
    at = render_all_pages()
    subheaders = [h.value for h in at.subheader]
    assert "1. Home & Garden" in subheaders  # Themes tab rendered the generated table
    assert not at.info, [i.value for i in at.info]  # no "file not found" hints


def test_viewer_small_export(tmp_path, env, monkeypatch):
    """One conversation, no tool calls, no files, no projects, no Claude Code folder."""
    export = tmp_path / "data-00000000-0000-4000-8000-000000000001-batch-0000"
    export.mkdir()
    convos = json.loads((MOCK / "conversations.json").read_text())
    one = convos[1]  # the sourdough chat: no tools, no files
    (export / "conversations.json").write_text(json.dumps([one]))
    (export / "memories.json").write_text(json.dumps([{"conversations_memory": "", "project_memories": {}}]))
    (export / "users.json").write_text((MOCK / "users.json").read_text())

    env["CLAUDE_CONFIG_DIR"] = str(tmp_path / "no-claude")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", env["CLAUDE_CONFIG_DIR"])
    out = tmp_path / "out"
    run("ClaudeChat/ClaudeChat_stats.py", "--data", export, "--out", out / "chat.json", env=env)
    run("ClaudeCode/ClaudeCode_stats.py", "--out", out / "cc.json", env=env)

    write_config(tmp_path, export, out, monkeypatch)
    render_all_pages()


def test_viewer_missing_outputs(tmp_path, env, monkeypatch):
    """Fresh setup: no stats, no initiative ideas, no themes generated yet."""
    write_config(tmp_path, MOCK, tmp_path / "nothing-here", monkeypatch)
    render_all_pages()


def test_viewer_older_config_without_themes_key(tmp_path, env, monkeypatch):
    cfg = tmp_path / "config.toml"
    cfg.write_text(f"""
[data]
batch_dir = "{MOCK}"
[outputs]
chat_stats = "{tmp_path / 'a.json'}"
cc_stats = "{tmp_path / 'b.json'}"
initiative_ideas = "{tmp_path / 'c.json'}"
""")
    monkeypatch.setenv("VIEWER_CONFIG", str(cfg))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception


def test_session_structured_tool_result_in_full(tmp_path, env, monkeypatch):
    """Tool results given as a list of blocks render, and long results are not cut."""
    proj = tmp_path / "claude" / "projects" / "-home-demo-projects-longrun"
    proj.mkdir(parents=True)
    long_text = "line of output\n" * 300  # over 4000 characters
    sid = "00000000-0000-4000-8000-00000000c009"
    lines = [
        {"type": "user", "sessionId": sid, "timestamp": "2026-01-10T10:00:00Z", "cwd": "/home/demo/projects/longrun",
         "message": {"role": "user", "content": "Run the build"}},
        {"type": "assistant", "sessionId": sid, "timestamp": "2026-01-10T10:00:05Z",
         "message": {"role": "assistant", "content": [
             {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "make"}}]}},
        {"type": "user", "sessionId": sid, "timestamp": "2026-01-10T10:00:09Z",
         "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": [
             {"type": "text", "text": long_text}, {"type": "image", "source": {}}]}]}},
    ]
    (proj / f"{sid}.jsonl").write_text("\n".join(json.dumps(l) for l in lines) + "\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    write_config(tmp_path, MOCK, tmp_path / "nothing-here", monkeypatch)

    at = AppTest.from_file(APP, default_timeout=60).run()
    next(r for r in at.radio if r.label == "Claude Code section").set_value("Sessions")
    at.run()
    assert not at.exception, at.exception
    texts = [t.value for t in at.text]
    assert any(t.startswith(long_text) and t.endswith("[image]") for t in texts), [t[:80] for t in texts]
