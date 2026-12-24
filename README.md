# xresume

> Resume any coding-agent conversation in the CLI it came from, or carry it into another one.

xresume puts every conversation you have had in **Claude Code**, **Codex CLI**,
**Antigravity CLI (agy)**, **OpenCode**, **Grok CLI** and **Hermes Agent** into one searchable list. Press Enter
to resume one where it lives, or press Right and pick another CLI to continue it there with its history intact:
messages, tool calls and tool results.

You can also search the local chat lists from **ChatGPT** and the **Claude desktop app**.
Enter reopens the original chat. To preview or import its text, add a data export.

[Project website](https://eekebin.github.io/xresume/) | [Report an issue](https://github.com/EEkebin/xresume/issues)

---

## Contents

- [Install](#install)
- [Uninstall](#uninstall)
- [Features](#features)
- [Usage](#usage)
- [ChatGPT and the Claude app](#chatgpt-and-the-claude-app)
- [How it works](#how-it-works)
- [Limits](#limits)
- [License](#license)

---

## Install

**macOS and Linux**

```sh
curl -fsSL https://eekebin.github.io/xresume/install.sh | bash
```

**Windows (PowerShell)**

```powershell
irm https://eekebin.github.io/xresume/install.ps1 | iex
```

Both install a standalone executable, so nothing else is needed, on Windows x64, Linux x64 and
arm64, and macOS on Apple Silicon. On other systems they install the Python version, which needs
Python 3.8 or newer. Run the same command again to update.

You can also download an executable yourself from the
[latest release](https://github.com/EEkebin/xresume/releases/latest).

---

## Uninstall

macOS and Linux:

```sh
rm -rf ~/.local/bin/xresume ~/.xresume
```

Windows (PowerShell):

```powershell
irm https://eekebin.github.io/xresume/uninstall.ps1 | iex
```

These remove xresume and `~/.xresume`, including links, backups and any exports you put there. Sessions xresume
created stay in each CLI's own history.

---

## Features

- **One list for every CLI.** Newest first, colour-coded per tool, searchable by title, folder or id.
- **Move a conversation between CLIs.** A real import into the other CLI's own session format, not a pasted summary.
- **One session per CLI.** Move a conversation back later and only the new turns are added to the copy already there.
- **Comes back when you quit.** Leave a CLI and the list reopens, ready for the next one.
- **Preview before you open.** A side panel shows the last few messages of the selected conversation.
- **Skip-permissions toggle.** One key launches the CLI with its no-prompts flags.
- **Keyboard and mouse.** Arrows, `/` to search, a menu for choosing the CLI, click, double-click and wheel.
- **Backups first.** Any session xresume adds to is copied to `~/.xresume/backups` beforehand.
- **Nothing to set up.** A standalone executable per platform; the source is one Python file with no dependencies.

---

## Usage

Run `xresume`. There are no subcommands or options; everything happens in the list.

Quit the CLI you opened and you are back in the list, so switching a conversation from one CLI
to another is: quit, press Right, pick the CLI, press Enter.

| Key | What it does |
| --- | --- |
| **Up / Down**, PgUp / PgDn, Home / End | Move |
| **/** | Search by tool, title, folder or id; Esc cancels the search |
| **Enter** | Reopen the conversation in its CLI, app or browser |
| **Right** | Open the conversation in another CLI: a menu lists them with the current one first; Up / Down choose, Enter opens, Esc closes the menu |
| **Space** or **p** | Show or hide the preview panel (**Ctrl+P** while searching) |
| **Tab** | Turn skip-permissions on or off for the launch |
| **Esc** | Exit |
| **Ctrl+C** twice | Exit |
| **Mouse** | Hover marks a row, click selects, double-click opens, wheel scrolls |

Conversations without a title are not listed. The preview panel needs a window at least 90 columns wide.

Tab launches with these flags, shown in the footer before you press Enter:

| CLI | Flags |
| --- | --- |
| Claude Code | `--dangerously-skip-permissions` |
| Codex CLI | `--yolo --no-daemon` |
| Antigravity CLI | `--dangerously-skip-permissions` |
| OpenCode | `--auto` |
| Grok CLI | `--always-approve` |
| Hermes Agent | `--yolo` |

Only CLIs found on your PATH are offered in the menu.

---

## ChatGPT and the Claude app

Search for `chatgpt` or `claudeai` to find desktop chats. Claude Code still appears as `claude`.
On Windows, Enter uses the installed ChatGPT or Claude app when available. Otherwise it opens
the original conversation URL in your browser. Sign in to the same account to see the chat.

**Catalog only** means xresume has a title and ID. ChatGPT's desktop catalog lives in
`~/.codex/sqlite/codex.db` (or under `CODEX_HOME`). Claude Desktop caches a recent chat list
in IndexedDB. Both are read locally, can be incomplete and can change with app updates.
xresume never signs in or fetches messages from either account.

**Exported text** enables Space to preview and Right to import into an installed CLI.
Copy the downloaded ZIP or the conversation JSON files into the matching folder and restart xresume.

| Source | Folder |
| --- | --- |
| [ChatGPT data export](https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data) | `~/.xresume/exports/chatgpt/` |
| [Claude data export](https://support.claude.com/en/articles/9450526-export-your-claude-data) | `~/.xresume/exports/claude/` |

xresume reads `conversations.json` and numbered parts in ZIPs without extracting files.
Keep your own copy of the export somewhere private outside `~/.xresume`. The transcript
is a snapshot. **Older export** means the app shows a more recent update. Replace the
export to include newer replies. Imports use the folder where
you ran xresume and include visible user and assistant text only. Attachments and app tools
stay in the original chat. Desktop apps cannot receive imports. The original chat stays
accessible on a separate row when you continue in a CLI.

---

## How it works

- **Enter** runs the CLI's own resume in the conversation's folder or reopens a desktop chat.
- **Right** reads the conversation, writes it as a real session in the other CLI's own format and opens it there. The model gets the earlier messages, tool calls and results as its own history, and the original is left as it was.
- **Moving it again** only adds the new turns to the copy that CLI already has, after backing it up. Linked copies show as one row.
- **OpenCode and Hermes are the exceptions:** xresume never writes to their databases. It hands the conversation to `opencode session import`, or to Hermes's own gateway.
- **Hermes profiles** are all listed. A conversation moved into Hermes goes to the profile you used last.

---

## Limits

- **Antigravity's format is undocumented.** Support follows what agy 1.5 writes, so an agy update can break it.
- **Grok support follows Grok CLI 1.0.** Grok documents where it keeps sessions but not every field in them, so a Grok update can break it.
- **Hermes support follows Hermes Agent 1.0.** It uses the same internal import call as Hermes's own commands, so a Hermes update can break it. Hermes takes at most 10,000 messages or 5 MB per conversation.
- **OpenCode and Hermes cannot add turns to an existing session.** Moving a conversation back into one of them after it has grown creates a new session there; the earlier one stays in that CLI's history but is no longer listed by xresume.
- **Hidden reasoning is not carried over.**
- **Codex shows imported messages but not imported tool calls.** The model still has the tool calls and their results; they are just not redrawn on Codex's screen.
- **Long tool outputs are trimmed** to 6,000 characters each when a conversation is moved.
- **Compacted or separately continued copies cannot be merged.** xresume starts a fresh copy in the target CLI instead.
- **Close the target session first.** Do not move a conversation into a CLI that has that same session open.
- **Tested on Windows and Linux.** macOS shares the Linux code but has not been tested by hand.
- **The executables are not code-signed.** If you download one in a browser, Windows or macOS may warn before running it. The install commands above do not trigger that.

---

## License

[MIT](LICENSE)
