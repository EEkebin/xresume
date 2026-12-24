"""Tests for xresume. Run: python tests/test_xresume.py

Everything happens in a throwaway folder; no real Claude Code, Codex or agy data is read or written."""
import importlib.util
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time

work = tempfile.mkdtemp(prefix="xr-review-")
os.environ["XRESUME_HOME"] = os.path.join(work, "state")
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("xr", os.path.join(here, "..", "xresume.py"))
xr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(xr)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
A = xr.ADAPTERS
A["chatgpt"].db = xr.Path(work) / "desktop" / "codex.db"
A["claudeai"].roots = [xr.Path(work) / "desktop" / "Claude"]
ok = []


def check(label, good, detail=""):
    ok.append(bool(good))
    print("%s %s %s" % ("PASS" if good else "FAIL", label, detail))


# timestamps
check("iso_now shape", len(xr.iso_now()) == 24 and xr.iso_now().endswith("Z"), xr.iso_now())
check("to_dt 9-digit fraction", xr.to_dt("2026-11-14T10:00:00.123456789Z").microsecond == 123456)
check("to_dt 1-digit fraction", xr.to_dt("2026-11-14T10:00:00.5Z").microsecond == 500000)
check("to_dt naive is utc", xr.to_dt("2026-11-14T10:00:00").utcoffset().total_seconds() == 0)
check("negative varint terminates", len(xr.pb_varint(-1)) == 10)

# fit
check("fit plain", xr.fit("hello", 10) == "hello")
check("fit pad", xr.fit("hello", 8, pad=True) == "hello   ")
check("fit cut", xr.fit("hello world", 8) == "hello w…", repr(xr.fit("hello world", 8)))
check("fit wide", xr.fit("日本語のタイトル", 8) == "日本語…", repr(xr.fit("日本語のタイトル", 8)))
check("fit wide pad is 8 columns", xr.fit("日本語のタイトル", 8, pad=True) == "日本語… ")
check("fit strips escapes", "\x1b" not in xr.fit("a\x1b[2Jb", 20))
check("typed", xr.typed("hi") and not xr.typed("[xresume] note") and not xr.typed("<system-reminder>x") and not xr.typed("  "))

# backups: timestamped, newest five kept
f = os.path.join(work, "abc.jsonl")
open(f, "w").write("{}\n")
real_dt = xr.datetime


class FakeDT(real_dt):
    n = 0

    @classmethod
    def now(cls, tz=None):
        cls.n += 1
        return real_dt(2026, 1, 1, 0, 0, cls.n % 60, tzinfo=tz)


xr.datetime = FakeDT
for _ in range(8):
    xr.append_lines(f, ["{}"])
xr.datetime = real_dt
kept = sorted(os.listdir(os.path.join(work, "state", "backups")))
check("five backups kept", len(kept) == 5, str(kept[-2:]))
check("file appended 8 times", sum(1 for _ in open(f)) == 9)

# Claude: round trip, append onto a huge last line, title rules
A["claude"].root = xr.Path(work) / "claude" / "projects"
ev = [{"k": "user", "text": "first question", "ts": "2026-11-14T10:00:00.000Z"},
      {"k": "assistant", "text": "first answer", "ts": "2026-11-14T10:00:01.000Z"},
      {"k": "call", "id": "call_1", "name": "Bash", "input": {"command": "ls"}, "output": "a.txt", "ts": "2026-11-14T10:00:02.000Z"}]
sid, path = A["claude"].write(ev, work, "My title", "the Codex CLI")
s = A["claude"].sessions()[0]
check("claude write+list", s.id == sid and s.title == "My title")
back = xr.join_calls(A["claude"].read(path), 6000)
check("claude round trip in sync", xr.missing_from(ev, back) == [])
# a 3 MB entry at the end of the chain must still be the point new turns hang from
last_uuid = xr.loads(list(xr.read_lines(path))[-2])["uuid"]
big = xr.dumps({"parentUuid": last_uuid, "isSidechain": False, "type": "attachment", "attachment": "x" * 3000000,
                "uuid": "11111111-1111-4111-8111-111111111111", "cwd": work, "sessionId": sid})
open(path, "a", encoding="utf-8", newline="\n").write(big + "\n")
A["claude"].append(path, [{"k": "user", "text": "second question", "ts": ""}])
lines = list(xr.read_lines(path))
check("append chains from the huge last entry", xr.loads(lines[-2])["parentUuid"] == "11111111-1111-4111-8111-111111111111")
check("append readable", [e["text"] for e in A["claude"].read(path) if e["k"] == "user"][-1] == "second question")
# title falls back past the xresume note; customTitle beats aiTitle
txt = open(path, encoding="utf-8").read().replace('"type":"ai-title"', '"type":"x"').replace('"aiTitle"', '"zz"')
open(path, "w", encoding="utf-8", newline="\n").write(txt)
check("title skips the xresume note", A["claude"].sessions()[0].title == "first question", A["claude"].sessions()[0].title)
open(path, "a", encoding="utf-8", newline="\n").write('{"type":"custom-title","customTitle":"Mine"}\n{"type":"ai-title","aiTitle":"Auto"}\n')
check("custom title wins", A["claude"].sessions()[0].title == "Mine")

# Codex: write, append continues ordinals
A["codex"].home = xr.Path(work) / "codex"
A["codex"].root = A["codex"].home / "sessions"
A["codex"].index = A["codex"].home / "session_index.jsonl"
A["codex"].home.mkdir()
A["codex"]._meta_template = lambda: {}
tid, cpath = A["codex"].write(ev, work, "Codex title", "Claude Code")
before = [xr.loads(l)["ordinal"] for l in xr.read_lines(cpath)]
A["codex"].append(cpath, [{"k": "user", "text": "more", "ts": ""}, {"k": "assistant", "text": "sure", "ts": ""}])
after = [xr.loads(l)["ordinal"] for l in xr.read_lines(cpath)]
check("codex ordinals continuous", after == list(range(len(after))) and len(after) > len(before))
check("codex list+title", A["codex"].sessions()[0].title == "Codex title")
# a helper thread another Codex conversation spawned is not listed: Codex cannot open it on its
# own, and it starts with a copy of its parent's history
sub_dir = A["codex"].root / "2026" / "11" / "08"
sub_dir.mkdir(parents=True, exist_ok=True)
sub_id = "01a1ba89-3a49-7890-ac41-a4c436b5f1c0"
sub_path = sub_dir / ("rollout-2026-11-08T01-41-58-%s.jsonl" % sub_id)
sub_path.write_text("\n".join(json.dumps(o) for o in [
    {"type": "session_meta", "payload": {"id": sub_id, "cwd": work, "source": {"subagent": {"thread_spawn": {"parent_thread_id": tid}}},
                                         "thread_source": "subagent", "parent_thread_id": tid}},
    {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Codex title"}]}}]) + "\n")
check("codex sub-agent threads are not listed", sub_id not in [x.id for x in A["codex"].sessions()] and tid in [x.id for x in A["codex"].sessions()])
check("a linked sub-agent is not a usable copy", not A["codex"].exists(sub_path, sub_id) and A["codex"].exists(cpath, tid))
odd = ["01a1ba89-3a49-7890-ac41-a4c436b5f1c1", "01a1ba89-3a49-7890-ac41-a4c436b5f1c2"]
for n, first in zip(odd, ['{"type":"session_meta","payload":[1,2]}', '{"type":"session_meta","payload":["subagent"]}']):
    (sub_dir / ("rollout-2026-11-08T01-41-59-%s.jsonl" % n)).write_text(first + "\n")
listed = [x.id for x in A["codex"].sessions()]
check("an odd first line skips only that file", tid in listed and not set(odd) & set(listed))
check("codex_meta", xr.codex_meta(json.dumps({"payload": {"cwd": 'C:\\a "b"', "parent_thread_id": None}})) == ('C:\\a "b"', False)
      and xr.codex_meta(json.dumps({"payload": {"cwd": "/x", "parent_thread_id": "p"}})) == (None, True))
check("is_subagent", xr.is_subagent({"thread_source": "subagent"}) and xr.is_subagent({"source": {"subagent": {}}})
      and xr.is_subagent({"parent_thread_id": "x"}) and not xr.is_subagent({"source": "cli", "thread_source": "user", "forked_from_id": "x"}))
check("codex round trip", xr.missing_from(ev + [{"k": "user", "text": "more"}, {"k": "assistant", "text": "sure"}],
                                           xr.join_calls(A["codex"].read(cpath), 6000)) == [])

# agy: write, title when agy renames it after the note, backup via sqlite includes WAL content
A["agy"].home = xr.Path(work) / "agy"
A["agy"].root = A["agy"].home / "conversations"
A["agy"].summaries = A["agy"].home / "conversation_summaries.db"
A["agy"].home.mkdir()
con = sqlite3.connect(str(A["agy"].summaries))
con.execute("create table conversation_summaries (conversation_id text primary key, title text, preview text, step_count integer, "
            "last_modified_time text, workspace_uris text, status text, project_id text, last_user_input_time text, "
            "last_user_input_step_index integer, app_data_dir text, raw_summary blob)")
con.commit()
con.close()
gid, gpath = A["agy"].write(ev, work, "Agy title", "Claude Code")
check("agy write+list", [(s.id, s.title) for s in A["agy"].sessions()] == [(gid, "Agy title")])
con = sqlite3.connect(str(A["agy"].summaries))
con.execute("update conversation_summaries set title = ?, preview = ?", ("[xresume] This conversation was started", "[xresume] x"))
con.commit()
con.close()
check("agy title past the note", A["agy"].sessions()[0].title == "first question", A["agy"].sessions()[0].title)
live = sqlite3.connect(str(gpath))            # like agy holding the file open with unflushed WAL data
live.execute("pragma journal_mode = wal")
live.execute("pragma wal_autocheckpoint = 0")
A["agy"].append(gpath, [{"k": "user", "text": "agy more", "ts": ""}])
bk = [b for b in os.listdir(os.path.join(work, "state", "backups")) if b.endswith(".db")]
n_backup = sqlite3.connect(os.path.join(work, "state", "backups", bk[0])).execute("select count(*) from steps").fetchone()[0]
n_now = live.execute("select count(*) from steps").fetchone()[0]
live.close()
check("agy backup is a valid pre-append database", len(bk) == 1 and n_now == n_backup + 1, "%d -> %d" % (n_backup, n_now))
check("agy round trip", xr.missing_from(ev + [{"k": "user", "text": "agy more"}], xr.join_calls(A["agy"].read(gpath), 6000)) == [])

# handoff: notes are not carried twice; unreadable sibling falls back to a fresh copy
launched = []
xr.launch = lambda cmd, cwd: launched.append(cmd) or 0
xr._installed.update(claude=True, codex=True, agy=True)
# ChatGPT Desktop stores a catalog in SQLite, independent of Codex rollouts.
from unittest.mock import patch
import struct
import zipfile

gpt, app = A["chatgpt"], A["claudeai"]
gpt.db.parent.mkdir(parents=True, exist_ok=True)
chat_id, app_id = str(xr.uuid.uuid4()), str(xr.uuid.uuid4())
db = sqlite3.connect(str(gpt.db))
db.execute("pragma journal_mode = wal")
db.execute("create table local_thread_catalog(thread_id, display_title, source_updated_at, source_kind, missing_candidate)")
db.executemany("insert into local_thread_catalog values(?,?,?,?,?)", [
    (chat_id, "Workshop notebook", 1798000000, "chatgpt", 0),
    (str(xr.uuid.uuid4()), "Gone", 1, "chatgpt", 1),
    (str(xr.uuid.uuid4()), "A CLI thread", 1, "cli", 0),
    ("../other", "Invalid", 1, "chatgpt", 0)])
db.commit()
chats = gpt.sessions()
chat = chats[0]
check("ChatGPT catalog sees committed WAL entries and excludes CLI, removed and invalid rows",
      len(chats) == 1 and chat.id == chat_id and xr.matches(chats, "chatgpt workshop notebook") == [chat])
check("title-only chat can reopen but has no CLI targets", xr.targets_for(chat) == [gpt]
      and xr.load_preview(chat, {}) == [] and "exports/chatgpt" in " ".join(xr.preview_lines(chat, [], 70, 10)))
check("apps are never CLI import destinations", not any(a.desktop for a in xr.targets_for(s)))
with patch.object(gpt, "open_chat") as opened:
    xr.handoff(chat, gpt, ["--yolo"])
    opened.assert_called_once_with(chat_id)
with patch("webbrowser.open", return_value=True) as browser, patch.object(gpt, "open_windows", return_value=False):
    gpt.open_chat(chat_id)
    check("fallback opens the original ChatGPT URL", browser.call_args[0] == ("https://chatgpt.com/c/" + chat_id,))
if os.name == "nt":
    with patch.object(xr.Path, "is_file", return_value=True), patch.object(xr.subprocess, "Popen") as proc:
        gpt.open_chat(chat_id)
        command = proc.call_args[0][0]
        check("Windows ChatGPT app receives a conversation URL", command[0].endswith("chatgpt-desktop.exe")
              and command[1:] == ["https://chatgpt.com/c/" + chat_id])
    with patch.object(os, "startfile") as start:
        app.open_chat(app_id)
        check("Claude app receives its registered link", start.call_args[0] == ("claude://claude.ai/chat/" + app_id,))
for src, target in ((chat, A["claude"]), (s, app)):
    try:
        xr.handoff(src, target)
        check("unsupported handoff rejected", False)
    except RuntimeError:
        check("unsupported handoff rejected", True)


def message(parent, role, text, **fields):
    return {"parent": parent, "message": dict({"author": {"role": role}, "create_time": 1797000000,
            "content": {"content_type": "text", "parts": [text]}}, **fields)}


export = {"conversation_id": chat_id, "title": "Before rename", "update_time": 1797000000,
          "current_node": "answer", "mapping": {
              "root": {"parent": None, "message": None},
              "meta": message("root", "system", "ignore"),
              "q": message("meta", "user", "Question?"),
              "branch": message("q", "assistant", "Other reply"),
              "h": message("q", "user", "hidden", metadata={"is_visually_hidden_from_conversation": True}),
              "tool": message("h", "assistant", "call", recipient="python"),
              "thought": message("tool", "assistant", "reasoning", channel="analysis"),
              "answer": message("thought", "assistant", "Visible answer")}}
exports = xr.STATE_DIR / "exports" / "chatgpt"
exports.mkdir(parents=True)
with zipfile.ZipFile(exports / "download.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("part/conversations-000.json", json.dumps([{}, dict(export, is_archived=True),
                                                        dict(export, extra="x" * 300000)]))
    z.writestr("unrelated.json", "bad data")
(exports / "bad.zip").write_bytes(b"not a zip")
chats = gpt.sessions()
chat = chats[0]
check("export and app share one row with the latest title", len(chats) == 1 and chat.title == "Workshop notebook"
      and not chat.catalog_only and A["claude"] in xr.targets_for(chat))
check("older exported text is marked before importing", xr.folder(chat) == "Older export" and
      "older exported text" in xr.render(chats, 0, 0, "", [gpt, A["claude"]], 100, 15, menu=1))
check("preview follows only the visible branch", [e["text"] for e in xr.load_preview(chat, {})] ==
      ["Question?", "Visible answer"])
check("cyclic parent links are rejected", not list(xr.active_branch({"a": {"parent": "a"}}, "a", "parent")))
chat.cwd = work
xr.handoff(chat, A["claude"])
new_id = launched[-1][-1]
new_path = next(c.path for c in A["claude"].sessions() if c.id == new_id)
check("desktop export imports as a native CLI conversation", [e["text"] for e in xr.own_events(
      A["claude"].read(new_path))] == ["Question?", "Visible answer"])
check("original remains accessible after an import", {r.id for r in xr.all_sessions() if r.id in (chat.id, new_id)}
      == {chat.id, new_id})
db.close()

# Claude's IndexedDB cache: synthetic V8 values and LevelDB writes. No app profile is read.
def vstring(text):
    encoded = text.encode("utf-16le")
    return b"c" + xr.pb_varint(len(encoded)) + encoded


def cache_value():
    data = (b'\xff\x15conversations_v3"\x05stateo"\x04datao"\x05pagesA\x01o"\x04dataa\x01I\x00o'
            b'"\x04uuid"$' + app_id.encode() + b'"\x04name' + vstring("Notebook \u2603")
            + b'"\x0bis_archivedF{\x03@\x01\x01{\x01$\x00\x01{\x01"\x0fdataUpdateCountI\x02'
            b'"\x08queryKeya\x01I\x00"\x16chat_conversation_list')
    n = len(data)
    return b"\x01\xff\x11\x02" + xr.pb_varint(n) + b"\xf0" + bytes([n - 1]) + data


def log_record(seq, value):
    body = (struct.pack("<QI", seq, 1) + bytes([int(bool(value)), len(cache_key)]) + cache_key
            + (xr.pb_varint(len(value)) + value if value else b""))
    return struct.pack("<IHB", 0, len(body), 1) + body


def table_file(seq, value):
    def block(k, v):
        return (b"\0" + xr.pb_varint(len(k)) + xr.pb_varint(len(v)) + k + v
                + struct.pack("<II", 0, 1) + b"\0" * 5)
    key = cache_key + struct.pack("<Q", seq * 256 + 1)
    data = block(key, value)
    index = block(key, b"\0" + xr.pb_varint(len(data) - 5))
    footer = b"\0\0" + xr.pb_varint(len(data)) + xr.pb_varint(len(index) - 5)
    return data + index + footer.ljust(40, b"\0") + b"\x57\xfb\x80\x8b\x24\x75\x47\xdb"


cache_key = b"\0\1\1\1\1\x11" + "react-query-cache".encode("utf-16be")
profile = app.roots[0] / "IndexedDB" / "https_claude.ai_0.indexeddb.leveldb"
profile.mkdir(parents=True)
log = profile / "000003.log"
log.write_bytes(log_record(1, cache_value()))
recent = app.sessions()
check("Claude app reads Unicode chat titles from the current list", len(recent) == 1 and recent[0].catalog_only
      and recent[0].title == "Notebook \u2603" and recent[0].id == app_id)
batch = log_record(2, cache_value())[7:]
prefix = struct.pack("<IHB", 0, 32752, 1) + struct.pack("<QI", 0, 0) + b"\0" * 32740
log.write_bytes(prefix + struct.pack("<IHB", 0, 2, 2) + batch[:2] + struct.pack("<IHB", 0, len(batch)-2, 4) + batch[2:])
check("Claude write split over two log blocks", len(app.sessions()) == 1)
(profile / "000004.ldb").write_bytes(table_file(2, cache_value()))
log.write_bytes(b"")
check("compacted Claude cache", len(app.sessions()) == 1)
log.write_bytes(log_record(3, b"") + log_record(4, cache_value())[:-5])
check("newer delete wins even with a partial next write", app.sessions() == [])
check("Snappy copy can overlap", xr.unsnappy(b"\x08\x04ab\x09\x02") == b"abababab")
try:
    xr.unsnappy(b"\x05\x01\x09")
    check("invalid copy offset rejected", False)
except ValueError:
    check("invalid copy offset rejected", True)
claude_exports = exports.parent / "claude"
claude_exports.mkdir()
record = {"uuid": app_id, "name": "Claude notebook", "updated_at": "2026-11-15T12:00:00Z",
          "chat_messages": [{"sender": "human", "text": "Hello"},
                            {"sender": "assistant", "text": "legacy", "content": [
                                {"type": "thinking", "thinking": "private"}, {"type": "text", "text": "Hi!"}]}]}
(claude_exports / "conversations.json").write_text(json.dumps([record]), encoding="utf-8")
log.write_bytes(b"\0" * 4 + b"\x0c\0\x01" + b"\xff" * 12)
recent = app.sessions()
check("Claude export works without a usable catalog and skips thinking", len(recent) == 1 and
      [e["text"] for e in xr.load_preview(recent[0], {})] == ["Hello", "Hi!"])

src = next(s for s in A["agy"].sessions())
xr.handoff(src, A["codex"])
k2 = launched[-1][-1]
p2 = next(s.path for s in A["codex"].sessions() if s.id == k2)
notes = [e for e in A["codex"].read(p2) if e["k"] == "user" and e["text"].startswith("[xresume]")]
check("one note in the new copy", len(notes) == 1 and "Antigravity" in notes[0]["text"], str(len(notes)))
check("one picker row for the linked pair", len([s for s in xr.all_sessions() if s.id in (gid, k2)]) == 1)
open(p2, "wb").write(b"\xff\xfe garbage")
n_before = len(A["codex"].sessions())
orig_read = A["codex"].read
A["codex"].read = lambda p: (_ for _ in ()).throw(ValueError("corrupt")) if str(p) == str(p2) else orig_read(p)
xr.handoff(src, A["codex"])
A["codex"].read = orig_read
check("unreadable sibling -> new session, no crash", launched[-1][-1] != k2)

# all_sessions survives a broken adapter
A["codex"].sessions = lambda: 1 / 0
check("broken adapter does not hide the others", any(s.tool == "claude" for s in xr.all_sessions()))

# picker logic: switching CLI applies to one row only
rows = [xr.Session("claude", "a" * 8, "p", work, "one", 2), xr.Session("claude", "b" * 8, "p", work, "two", 1)]
keys = iter(["right", "esc", "down", "enter"])
xr.WinConsole.open = staticmethod(lambda *a: type("C", (), {"old": 0, "read": lambda self: next(keys), "close": lambda self: None})())
real_out, sys.stdout = sys.stdout, open(os.devnull, "w", encoding="utf-8")
try:
    got = xr.picker(rows) if os.name == "nt" else None
finally:
    sys.stdout = real_out
if got:
    check("menu opened and closed, then Down, Enter resumes normally", got[0].title == "two" and got[1].name == "claude", got[1].name)
keys = iter(["right", "down", "enter"])
sys.stdout = open(os.devnull, "w", encoding="utf-8")
try:
    got = xr.picker(rows) if os.name == "nt" else None
finally:
    sys.stdout = real_out
if got:
    check("Right, Down, Enter opens it in another CLI", got[0].title == "one" and got[1].name != "claude", got[1].name)

# OpenCode: read from its database. It cannot take turns into an existing session, so a
# conversation moved back to it becomes a new session and the old copy is no longer listed.
import json

O = A["opencode"]
O.db = xr.Path(work) / "oc" / "opencode.db"
O.db.parent.mkdir()
con = sqlite3.connect(str(O.db))
con.execute("create table session_v2 (id text primary key, directory text, title text, time_updated integer, parent_id text, time_archived integer)")
con.execute("create table session_message (id text primary key, session_id text, type text, seq integer, data text)")
con.commit()
con.close()
oc_made = []


def oc_store(sid, title, messages, updated):
    c = sqlite3.connect(str(O.db))
    c.execute("insert into session_v2 values (?,?,?,?,null,null)", (sid, work.replace("\\", "/"), title, updated))
    for i, (kind, data) in enumerate(messages):
        c.execute("insert into session_message values (?,?,?,?,?)", ("%s-m%d" % (sid, i), sid, kind, i, json.dumps(data)))
    c.commit()
    c.close()


def oc_write(ev, cwd, title, src_label):          # stands in for `opencode session import`
    sid = "ses_test%d" % len(oc_made)
    msgs = [("user", {"time": {"created": 1}, "text": xr.note(src_label)})]
    for e in ev:
        if e["k"] == "user":
            msgs.append(("user", {"time": {"created": 2}, "text": e["text"]}))
        elif e["k"] == "assistant":
            msgs.append(("assistant", {"time": {"created": 3}, "content": [{"type": "text", "text": e["text"]}]}))
        else:
            msgs.append(("assistant", {"time": {"created": 3}, "content": [
                {"type": "tool", "id": e["id"], "name": e["name"], "state": {"status": "completed", "input": e["input"],
                                                                         "content": [{"type": "text", "text": e["output"]}]}}]}))
    oc_store(sid, title, msgs, int(time.time() * 1000) + len(oc_made))
    oc_made.append(sid)
    return sid, O.db


O.write = oc_write
oc_store("ses_native", "Native talk", [
    ("user", {"time": {"created": 1794802118199}, "text": "read the note"}),
    ("assistant", {"time": {"created": 1794802118299}, "content": [
        {"type": "reasoning", "text": "thinking"}, {"type": "text", "text": "reading"},
        {"type": "tool", "id": "t1", "name": "read", "state": {"status": "completed", "input": {"path": "n.txt"},
                                                              "content": [{"type": "text", "text": "hello"}]}}]}),
    ("idle", {"time": {"created": 1794802118399}, "outcome": "succeeded"})], 1794802118399)
native = next(s for s in O.sessions() if s.id == "ses_native")
got_ev = xr.join_calls(O.read(native.path, sid=native.id), 6000)
check("opencode list + read", native.title == "Native talk" and [e["k"] for e in got_ev] == ["user", "assistant", "call"]
      and got_ev[2]["output"] == "hello" and got_ev[0]["ts"].startswith("2026-"), [e["k"] for e in got_ev])
check("opencode tail read", len(O.read(native.path, 1, sid=native.id)) == 4)
check("opencode exists()", O.exists(O.db, "ses_native") and not O.exists(O.db, "ses_gone"))

csid, cpath2 = A["claude"].write([dict(e) for e in ev], work, "Hop talk", "x")
hop = next(s for s in A["claude"].sessions() if s.id == csid)
xr.handoff(hop, O)
first_oc = launched[-1][-1]
xr.handoff(hop, O)
check("level copy is reused", launched[-1][-1] == first_oc and len(oc_made) == 1)
A["claude"].append(cpath2, [{"k": "user", "text": "one more", "ts": ""}, {"k": "assistant", "text": "sure thing", "ts": ""}])
xr.handoff(hop, O)
second_oc = launched[-1][-1]
check("behind copy that cannot be appended to is replaced by a new session", second_oc != first_oc and len(oc_made) == 2)
check("the old copy was left as it was", O.exists(O.db, first_oc) and len(O.read(O.db, sid=first_oc)) == 5)
shown = [x for x in xr.all_sessions() if x.id in (csid, first_oc, second_oc)]
check("one row for the conversation, old copy not listed", len(shown) == 1, [(x.tool, x.id) for x in shown])
xr.handoff(hop, O)
check("the new copy is the one reused afterwards", launched[-1][-1] == second_oc and len(oc_made) == 2)

# Grok: a folder per session; Grok's own context lines are skipped, prompts are unwrapped
Gk = A["grok"]
Gk.root = xr.Path(work) / "grok" / "sessions"
native_dir = Gk.root / "C%3A%5Cwork" / "01a1e29a-4231-74f3-b77f-004c36a97be9"
native_dir.mkdir(parents=True)
(native_dir / "summary.json").write_text(json.dumps({"info": {"id": native_dir.name, "cwd": work}, "generated_title": "Grok talk"}))
(native_dir / "chat_history.jsonl").write_text("\n".join(json.dumps(o) for o in [
    {"type": "system", "content": "You are Grok"},
    {"type": "user", "content": [{"type": "text", "text": "<user_info>\nOS: windows\n</user_info>"}]},
    {"type": "user", "content": [{"type": "text", "text": "<system-reminder>skills</system-reminder>"}], "synthetic_reason": "system_reminder"},
    {"type": "user", "content": [{"type": "text", "text": "<user_query>\nread the note\n</user_query>"}], "prompt_index": 0},
    {"type": "reasoning", "summary": [{"type": "summary_text", "text": "thinking"}]},
    {"type": "assistant", "content": "reading", "tool_calls": [{"id": "c1", "name": "read_file", "arguments": "{\"target_file\": \"n.txt\"}"}]},
    {"type": "tool_result", "tool_call_id": "c1", "content": "hello"},
    {"type": "assistant", "content": "it says hello"}]) + "\n")
gs = next(x for x in Gk.sessions() if x.id == native_dir.name)
gev = xr.join_calls(Gk.read(gs.path, sid=gs.id), 6000)
check("grok list + read skips its own context", gs.title == "Grok talk" and [(e["k"], e.get("text")) for e in gev if e["k"] != "call"]
      == [("user", "read the note"), ("assistant", "reading"), ("assistant", "it says hello")] and gev[2]["output"] == "hello", gev)
gsid, gpath = Gk.write([dict(e) for e in ev], work, "Moved to grok", "Claude Code")
check("grok write lists and reads back level", xr.missing_from(ev, xr.join_calls(Gk.read(gpath), 6000)) == []
      and next(x for x in Gk.sessions() if x.id == gsid).title == "Moved to grok")
Gk.append(gpath, [{"k": "user", "text": "next question", "ts": ""}, {"k": "assistant", "text": "next answer", "ts": ""}])
idx = [json.loads(l).get("prompt_index") for l in open(str(gpath / "chat_history.jsonl"), encoding="utf-8")]
check("grok append continues the prompt numbering", [i for i in idx if i is not None] == [0, 1, 2], idx)
check("grok append readable", [e["text"] for e in Gk.read(gpath) if e["k"] == "user"][-1] == "next question")
check("grok summary counts updated", json.load(open(str(gpath / "summary.json")))["num_chat_messages"] == len(idx))
check("grok backups named per session", any(b.startswith(gsid + "-chat_history.") for b in os.listdir(os.path.join(work, "state", "backups"))))

# the "open in" menu sits under the row, or above it near the bottom of the screen
mx, my, inner, items = xr.menu_layout([A["claude"], A["codex"], O], "claude", 6, 100, 30)
check("menu below the row", my == 7 and items[0][1].endswith("(current)") and inner >= len(items[0][1]) + 3)
check("menu above the row near the bottom", xr.menu_layout([A["claude"], A["codex"], O], "claude", 27, 100, 30)[1] == 22)

# works the same whatever the user's language, folder names and clock
check("claude folder names", xr.claude_project_dir("C:\\Users\\Jos\u00e9\\my proj") == "C--Users-Jos--my-proj"
      and xr.claude_project_dir("/home/u/\U0001F600") == "-home-u---")
# long names are cut at 200 and given Claude Code's hash; leading NULs add nothing to that hash, so
# these carry the hashes of "polygenelubricants" (-2147483648) and "hello" (99162322) in base 36
check("claude long folder names", xr.claude_project_dir("\0" * 190 + "polygenelubricants") == "-" * 190 + "polygenelu-zik0zk"
      and xr.claude_project_dir("\0" * 200 + "hello") == "-" * 200 + "-1n1e4y"
      and xr.claude_project_dir("a" * 200) == "a" * 200)
check("marks that sit on a letter take no column", sum(map(xr.char_width, "\u0e01\u0e31\u0915\u0941e\u0301")) == 3
      and xr.char_width("\u4e2d") == 2)
folded = xr.Session("claude", "id", None, "/Users/me/Cafe\u0301", "Stra\u00dfe plan", 0)
check("search ignores accent encoding and case folding", xr.matches([folded], "CAF\u00c9") and xr.matches([folded], "strasse"))
odd_dir = os.path.join(work, "My Jos\u00e9 #1 %20")
check("agy folder addresses round trip", xr.Agy._from_uri(xr.Agy._uri(odd_dir)) == odd_dir and " " not in xr.Agy._uri(odd_dir))
bk = os.path.join(work, "bk.jsonl")
bdir = os.path.join(work, "state", "backups")
os.makedirs(bdir, exist_ok=True)
for n in range(3):                                       # left by an earlier version, local time
    open(os.path.join(bdir, "bk.2099010%d-120000.jsonl" % n), "w").close()
for n in range(4):
    with open(bk, "w") as f:
        f.write("version %d\n" % n)
    xr.backup(bk)
kept = sorted(b for b in os.listdir(bdir) if b.startswith("bk."))
check("backups in the same second are all kept, older names pruned first",
      len(kept) == 5 and sum("T" in b for b in kept) == 4
      and sorted(open(os.path.join(bdir, b)).read() for b in kept if "T" in b) == ["version %d\n" % n for n in range(4)], kept)

# Hermes: one database per profile, read only; conversations go in through Hermes's own Python
Hm = A["hermes"]
Hm.root = xr.Path(work) / "hermes"
check("hermes not installed lists nothing", Hm.sessions() == [])
prof_db = Hm.root / "profiles" / "work" / "state.db"
prof_db.parent.mkdir(parents=True)


def hm_store(db, row, messages, **more):
    c = sqlite3.connect(str(db))
    c.execute("create table if not exists sessions (id text primary key, source text, created_source text, cwd text, title text unique, model_config text, "
              "parent_session_id text, started_at real, end_reason text, message_count integer, archived integer default 0, hidden integer default 0)")
    c.execute("create table if not exists messages (id integer primary key, session_id text, role text, content text, tool_call_id text, "
              "tool_calls text, timestamp real, active integer default 1, display_kind text)")
    row = dict({"source": "cli", "started_at": 1.0, "message_count": len(messages)}, **dict(row, **more))
    c.execute("insert into sessions (%s) values (%s)" % (",".join(row), ",".join("?" * len(row))), list(row.values()))
    for m in messages:
        m = dict({"session_id": row["id"]}, **m)
        c.execute("insert into messages (%s) values (%s)" % (",".join(m), ",".join("?" * len(m))), list(m.values()))
    c.commit()
    c.close()


hi = [{"role": "user", "content": "hi there", "timestamp": 1797064828.5}]
fn = [{"id": "h1", "type": "function", "function": {"name": "terminal", "arguments": '{"command": "ls"}'}}]
hm_store(Hm.root / "state.db", {"id": "plain", "cwd": work, "title": "Plain"}, hi)
hm_store(Hm.root / "state.db", {"id": "cronjob", "cwd": work, "title": "Cron"}, hi, source="cron")
hm_store(Hm.root / "state.db", {"id": "helper", "cwd": work, "title": "Helper"}, hi, model_config='{"_delegate_from": "plain"}')
hm_store(Hm.root / "state.db", {"id": "gone", "cwd": work, "title": "Archived"}, hi, archived=1)
hm_store(Hm.root / "state.db", {"id": "early", "cwd": work, "title": "Long"}, hi, end_reason="compression")
hm_store(Hm.root / "state.db", {"id": "late", "cwd": work, "title": "Long #2"}, hi, parent_session_id="early")
hm_store(prof_db, {"id": "prof", "title": None}, [
    {"role": "user", "content": "\0json:" + json.dumps([{"type": "text", "text": "list the files"}]), "timestamp": 1797064900.25},
    {"role": "user", "content": "rewound", "timestamp": 1797064901, "active": 0},
    {"role": "user", "content": "scaffolding", "timestamp": 1797064901, "display_kind": "hidden"},
    {"role": "assistant", "content": "Looking.", "tool_calls": json.dumps(fn), "timestamp": 1797064902},
    {"role": "tool", "content": "a.txt", "tool_call_id": "h1", "timestamp": 1797064903}])
hs = {s.id: s for s in Hm.sessions()}
check("hermes lists people's conversations from every profile", sorted(hs) == ["late", "plain", "prof"], sorted(hs))
check("hermes untitled session is named by its first message", hs["prof"].title == "list the files" and hs["prof"].mtime == 1797064903)
hev = xr.join_calls(Hm.read(hs["prof"].path, sid="prof"), 6000)
check("hermes read", [(e["k"], e.get("text")) for e in hev[:2]] == [("user", "list the files"), ("assistant", "Looking.")]
      and hev[2]["input"] == {"command": "ls"} and hev[2]["output"] == "a.txt" and len(hev) == 3 and hev[0]["ts"].endswith(".250Z"), hev)
check("hermes resume names the profile", Hm.resume_cmd("prof", ["--yolo"]) == ["hermes", "-p", "work", "--yolo", "--resume", "prof"]
      and Hm.resume_cmd("plain")[:3] == ["hermes", "-p", "default"])
check("hermes new sessions go to the profile used last", Hm._target() == prof_db)


def hm_command(code):                                    # stands in for Hermes's own Python
    return [sys.executable, "-c", "import json, sys; r = json.load(open(sys.argv[1], encoding='utf-8')); "
            "json.dump(r, open(%r, 'w')); print('xresume-imported ' + r['id'])" % os.path.join(work, "sent.json")]


Hm._command = hm_command
hm_store(prof_db, {"id": "taken", "cwd": work, "title": "Moved"}, hi)
hsid, hdb = Hm.write([dict(e) for e in hev] + [{"k": "user", "text": "cut \ud83d", "ts": ""}], work, "Moved", "Claude Code")
sent = json.load(open(os.path.join(work, "sent.json")))
check("hermes import: unique title, calls paired with results", sent["id"] == hsid and sent["title"] == "Moved (2)" and hdb == prof_db
      and [m["role"] for m in sent["messages"]] == ["user", "user", "assistant", "tool", "user"]
      and sent["messages"][2]["tool_calls"][0]["id"] == sent["messages"][3]["tool_call_id"] == "h1", [m["role"] for m in sent["messages"]])
try:
    Hm.write([{"k": "user", "text": "x" * Hm.MAX_BYTES, "ts": ""}], work, "Big", "Claude Code")
    check("hermes refuses a conversation over its limit", False)
except RuntimeError as e:
    check("hermes refuses a conversation over its limit", "too long" in str(e))
del Hm._command
Hm.root = xr.Path(work) / "no-hermes"

# BLAKE3 (Grok names long folders with it), checked against the official test vectors: input
# bytes 0, 1, 2 ... 250, 0, 1 ... of the given lengths, which cover one and several 1 KB chunks
b3_input = lambda n: bytes(i % 251 for i in range(n))
check("blake3", xr.blake3_hex(b"") == "af1349b9f5f9a1a6a0404dea36dcc9499bcb25c9adc112b7cc9a93cae41f3262"
      and [xr.blake3_hex(b3_input(n))[:16] for n in (1, 1024, 1025, 2048)]
      == ["2d3adedff11b61f1", "42214739f095a406", "d00278ae47eb27b3", "e776b6028c7cd22a"])
# Grok's folder names, as Grok itself made them for these paths (on Windows; elsewhere "\" is
# part of a name, so the same rule is checked on a path of that system)
long_posix = "/home/u/" + "e" * 130 + "/" + "f" * 130 + "/Proj Jos\u00e9 x"
check("grok folder names", xr.grok_group("/home/u/My Proj") == "%2Fhome%2Fu%2FMy%20Proj"
      and xr.grok_group(long_posix) == "proj-jos-x-" + xr.blake3_hex(long_posix.encode("utf-8"))[:16]) if os.name != "nt" else \
check("grok folder names", xr.grok_group("C:\\Users\\kebin\\Desktop") == "C%3A%5CUsers%5Ckebin%5CDesktop"
      and xr.grok_group("C:\\Users\\kebin\\AppData\\Local\\Temp\\xr-grok-long\\" + "e" * 95 + "\\" + "f" * 95 + "\\Proj Jos\u00e9 x")
      == "proj-jos-x-0f6d7ba75c7fa5d7"
      and xr.grok_group("C:\\Users\\kebin\\AppData\\Local\\Temp\\xr-grok-long\\" + "e" * 95 + "\\" + "f" * 95 + "\\\u65e5\u672c")
      == "workspace-efa1f4eb77b15cd1"
      and xr.grok_group("C:\\Users\\kebin\\AppData\\Local\\Temp\\xr-grok-long\\" + "e" * 95 + "\\" + "Abc-" * 25 + "Z")
      == "abc-abc-abc-abc-abc-abc-abc-abc-abc-abc--f38d80b31b34ec50")
long_cwd = os.path.join(work, "x" * 120, "y" * 120, "deep")
lsid, lpath = Gk.write([{"k": "user", "text": "hi", "ts": ""}, {"k": "assistant", "text": "hello", "ts": ""}], long_cwd, "Long", "Claude Code")
cwd_file = os.path.join(os.path.dirname(str(lpath)), ".cwd")
check("grok long folder: hashed name and .cwd file", os.path.basename(os.path.dirname(str(lpath))).startswith("deep-")
      and open(cwd_file, encoding="utf-8").read() == long_cwd and lsid in [x.id for x in Gk.sessions()])
check("long_path", (str(xr.long_path("C:\\a")) == "\\\\?\\C:\\a" and str(xr.long_path("\\\\srv\\share\\a")) == "\\\\?\\UNC\\srv\\share\\a")
      if os.name == "nt" else str(xr.long_path("/a/b")) == "/a/b")
# terminals that draw ambiguous-width characters two columns wide get ASCII lines instead
xr.AMBIGUOUS_WIDE = True
frame = xr.render(xr.all_sessions()[:3], 0, 0, "", [], 80, 12, None, "", False, False, None, False, None).translate(xr.NARROW)
check("ambiguous-wide terminals: no box lines left, Cyrillic counts as two",
      not any(ord(c) in xr.NARROW for c in frame) and xr.char_width("\u0430") == 2 and xr.char_width("\u2500") == 1)
xr.AMBIGUOUS_WIDE = None
check("other terminals: Cyrillic counts as one", xr.char_width("\u0430") == 1)

print("RESULT: %d/%d" % (sum(ok), len(ok)))
shutil.rmtree(work, ignore_errors=True)
sys.exit(0 if all(ok) else 1)
