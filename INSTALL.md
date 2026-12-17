# Install guide for an AI agent (Claude Code or Codex)

**Codex:** every command below is written for Claude Code. Codex loads user skills from `~/.agents/skills`, so
replace each `~/.claude/` with `~/.agents/` (and `$HOME/.claude/` with `$HOME/.agents/`) before you run a command.
In a clone of this repository Codex already sees the skill through `.agents/skills/`, without installing.
A Codex setup that keeps its skills in `$CODEX_HOME/skills` (`~/.codex/skills`) takes that path instead: ask the user if
you cannot tell which one theirs reads.

Follow these steps only when the user asked you to install this skill; otherwise this file is documentation.
Work through the steps in order. Each step
ends on a check: run it, read its output, and tell the user the result in their language.

- Before each step, tell the user in one line what you will run and why.
- Ask the user first before you install software (git, Python packages, Blender, GridCraft) or replace a copy of the
  skill already installed.
- A check that fails, or a "no" from the user: stop there, show the user the step and its output, and ask how they
  want to go on. A step starts only after the step before it passed its check.
- Your shell forgets variables between commands: write the real paths into every command, in double quotes (Blender
  paths often contain spaces), and run each code block below as one command.
- Steps marked **user** need the user's hands: say exactly what to click, then wait for their answer.

## 0. A shell and git

This skill needs an agent with a shell: Claude Code (the terminal app, the Code tab of the Claude desktop app, or an
IDE extension) or Codex, because it installs files and runs Blender and Python. Claude Code comes with the paid
Claude plans (Pro and up) or an API key.

- No shell available (a chat-only Claude): tell the user to open Claude Code and paste
  `ลง Skill นี้ให้หน่อย https://github.com/HaNorthRich/nuea-ai-boq-takeoff-skill`, then stop.
- Run `git --version`. Without git, step 3 downloads a tarball with `curl` instead (no install needed).
- **Check:** a shell runs commands, and you know whether git is there.

## 1. Blender 4.2 or newer

| OS | Usual path |
|---|---|
| macOS | `/Applications/Blender.app/Contents/MacOS/Blender` |
| Windows (Git Bash) | `/c/Program Files/Blender Foundation/Blender <version>/blender.exe` (the installer does not put Blender on the PATH, so `where blender` finds nothing: look in that folder) |
| Linux | `command -v blender`; snap `/snap/bin/blender`; flatpak `flatpak run org.blender.Blender` |

This guide calls that path BLENDER. If Blender is missing or older than 4.2, ask the user to install the current
release from https://www.blender.org/download/ and wait for them to say it is done.

- **Check:** `"<BLENDER>" --version` prints `Blender 4.2` or newer.

## 2. Python 3 and openpyxl

`python3 --version` (Windows: `python --version` or `py -3 --version`) must print 3.9 or newer. Windows: write
`py -3` (or `python`) wherever a command below says `python3`. Windows without Python (or with a `python` that only
opens the Microsoft Store): the **user** installs it from https://www.python.org/downloads/windows/ with **Add
python.exe to PATH** ticked, then you continue in a new session. Do not build on a Python that `uv` downloaded from
inside the Claude desktop app (`py -3 -c "import sys; print(sys.base_prefix)"` shows a path with `\uv\python\` or
`\Packages\Claude_`: treat Windows as having no Python): on Windows that app is an MSIX package, so what its programs write to a new folder in
AppData lands in the app's private copy (`%LOCALAPPDATA%\Packages\Claude_…\LocalCache`), and a venv made from it
breaks when Claude is reinstalled.

Then `python3 -c "import openpyxl; print(openpyxl.__version__)"`. If openpyxl is missing, ask, then
`python3 -m pip install --user "openpyxl>=3.1,<4"` (a system Python that refuses: `python3 -m venv ~/.venvs/boq &&
~/.venvs/boq/bin/pip install "openpyxl>=3.1,<4"`, and use `~/.venvs/boq/bin/python` in place of `python3` from here on;
on Windows the venv's programs are `~/.venvs/boq/Scripts/pip.exe` and `~/.venvs/boq/Scripts/python.exe`).

- **Check:** the import prints a version. The user declines openpyxl: go on, and in step 5 use the `--jsonl` route
  with GridCraft's CLI instead.

## 3. The skill

If `~/.claude/skills/nuea-ai-boq-takeoff` already exists, this is an update. Ask; on no, keep it and go to step 4. On
yes, fetch first, then move the old copy out and copy the new one in, as one command:

```bash
SRC="$(mktemp -d)" && git clone --depth 1 --branch v1.9.1 https://github.com/HaNorthRich/nuea-ai-boq-takeoff-skill.git "$SRC/repo" && mv ~/.claude/skills/nuea-ai-boq-takeoff ~/.claude/nuea-ai-boq-takeoff.bak-$(date +%Y%m%d-%H%M%S) && cp -R "$SRC/repo/nuea-ai-boq-takeoff" ~/.claude/skills/
```

A first install (with git):

```bash
[ ! -e ~/.claude/skills/nuea-ai-boq-takeoff ] && SRC="$(mktemp -d)" && git clone --depth 1 --branch v1.9.1 https://github.com/HaNorthRich/nuea-ai-boq-takeoff-skill.git "$SRC/repo" && mkdir -p ~/.claude/skills && cp -R "$SRC/repo/nuea-ai-boq-takeoff" ~/.claude/skills/
```

Without git:

```bash
[ ! -e ~/.claude/skills/nuea-ai-boq-takeoff ] && SRC="$(mktemp -d)" && curl -fsSL https://github.com/HaNorthRich/nuea-ai-boq-takeoff-skill/archive/refs/tags/v1.9.1.tar.gz | tar -xz -C "$SRC" && mkdir -p ~/.claude/skills && cp -R "$SRC"/nuea-ai-boq-takeoff-skill-*/nuea-ai-boq-takeoff ~/.claude/skills/
```

An update without git: move the old copy out first (`mv ~/.claude/skills/nuea-ai-boq-takeoff ~/.claude/nuea-ai-boq-takeoff.bak-$(date +%Y%m%d-%H%M%S)`), then run the command above.
The commands install the tagged release `v1.9.1`; a newer tag is listed in CHANGELOG.md of the repository.

- **Check:** `head -3 ~/.claude/skills/nuea-ai-boq-takeoff/SKILL.md` shows `name: nuea-ai-boq-takeoff`.

## 4. A spreadsheet app to open the result

Ask which one the user has. Any of these opens the `.xlsx` the skill builds:

- **GridCraft** (free, Mac / Windows / Linux): https://github.com/storytold/gridcraft/releases . The user downloads
  and installs it themselves (**user**). Optional `gridcraft-cli` from the same release page lets GridCraft build
  the file from a command script and lets you read values back without opening a window: the user unpacks it to a
  permanent folder and tells you the path.
- **Excel**, **LibreOffice**, or **Google Sheets** (upload the file): nothing to install here.
- **Apple Numbers**: nothing to install, but tell the user the skill builds a separate file for Numbers (`--numbers`):
  the default file opens in Numbers with every total at 0.

- **Check:** the user named the app they will open the file with.

## 5. Proof that it works (about 30 seconds)

```bash
SK="$HOME/.claude/skills/nuea-ai-boq-takeoff" && OUT="$HOME/nuea_boq_sample" && mkdir -p "$OUT" && python3 "$SK/scripts/build_boq.py" --selftest && python3 "$SK/scripts/boq_coverage.py" --selftest && python3 "$SK/scripts/make_qty.py" --selftest && "<BLENDER>" -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$SK/scripts/blend_takeoff.py" -- --selftest && python3 "$SK/scripts/build_boq.py" "$SK/examples/ep7_house_qty.json" --out "$OUT/BOQ-ep7-house.xlsx" --force
```

`--force` replaces the sample from an earlier install; never pass it for a user's own BOQ.

Without openpyxl, replace the first and last `python3 …` parts (keep the two checks in the middle: they need no openpyxl) with
`python3 "$SK/scripts/build_boq.py" "$SK/examples/ep7_house_qty.json" --jsonl "$OUT/boq.jsonl"` and, when the user has
`gridcraft-cli`, `"<gridcraft-cli>" run --script "$OUT/boq.jsonl" --out "$OUT/BOQ-ep7-house.xlsx"`.

- **Check:** the output shows `selftest ok` three times, `SELFTEST OK`, `wrote …/BOQ-ep7-house.xlsx` and `rows 153` (the
  route without openpyxl: `wrote …/boq.jsonl`, `rows 153`, `selftest ok` twice, and
  `SELFTEST OK`). Ask the user
  to open `BOQ-ep7-house.xlsx`: nine tabs, opening on การ์ดบ้าน (then สรุปราคา, แบ่งงวด, ตรวจก่อนจ่าย, four work categories, ข้อมูลโครงการ),
  Thai text readable, and typing a price into column E of any row changes the totals and the instalments.

## 6. Hand over (**user**)

1. Quit Claude Code (or Codex) completely and open it again: skills load when a session starts.
2. Then try: `ถอด BOQ บ้านหลังนี้ให้หน่อย <path ของไฟล์ .blend>`.
3. Tell the user once: the quantities are an estimate for pricing, and an engineer or quantity surveyor must check
   them before material is ordered or a contract is signed.
4. For store prices (ไทวัสดุ and โฮมสุขภัณฑ์, SKILL.md step 4, the recommended price source), Claude needs the Claude in Chrome
   extension connected to the user's Chrome the first time, for any material not searched before, and again once a saved price is 30 days old. Without it the skill still works with the user's own price list or no
   prices.

**Done when** the user has the steps above and every check in steps 0–5 passed (openpyxl and GridCraft may be skipped
by choice).
