# Orbital2-Remake

A replacement mouse engine for the BRAIN MAGIC Orbital2, because the vendor software's own
`MODE_MOUSE` is a stub and it only reads the analogue stick as an 8-way selector.

Windows only. Python ≥3.11 via `uv`. **No third-party dependencies** — the serial port and the
mouse are both Win32 through `ctypes`. Keep it that way unless there is a real reason not to;
`pyserial` and `pynput` would only wrap calls this project already makes directly.

## Where to find things

→ **`_devnotes/Index.md`** is the map. If this file doesn't answer your question, check there.

→ **`_refs/protocol.md`** is the device protocol. Read it before touching `protocol.py`.

## Working on this

- **The device is exclusive.** It is a virtual COM port; Orbital2 Core and this engine cannot both
  hold it. Anything that touches the port needs the vendor app closed (`--stop-vendor`), and
  should leave it as it found it.
- **Back up `%APPDATA%\o2app` before force-killing the vendor app.** Those are the user's profiles
  and settings, not ours.
- **`protocol.py` must not import `winio`.** Framing and decoding stay testable without a device
  or a Windows API; that boundary is the reason the suite runs at all.
- **Route new output through `Config.dry_run`.** It is what makes `probe` a configuration rather
  than a parallel code path, and what lets the engine's maths be tested.
- **The device only speaks when something changes.** Never make cursor motion depend on a frame
  arriving — that is what `Engine.tick` is for.
- **Set `argtypes`/`restype` on every new Win32 function**, *and* exercise the call for real once.
  Both halves cost a debugging round already: without a `restype` ctypes assumes a C `int` and
  silently truncates 64-bit handles; and `argtypes` are only checked at call time, so a signature
  mismatch sits invisible until something actually calls it. Mocked tests cannot see either.
  `tests/test_orbital.py` keeps three no-op calls through `SendInput` for exactly this reason —
  don't mock them away.

## Worktree Rules

When dispatching agents to git worktrees (via `using-git-worktrees`, `dispatching-parallel-agents`, `subagent-driven-development`, or `Agent` with `isolation: "worktree"`):

1. **Worktree agents must NOT edit shared project files.** These files are owned by the main orchestrator session:
- `CLAUDE.md`
- `_devnotes/` (except `_devnotes/_pending/`)
- `_refs/`
- `.claude/skills/`
- `memory/`

2. **If a worktree agent has observations for shared files**, write them to `_devnotes/_pending/{branch-name}.md`. The main session reconciles after merge.

3. **Include this instruction in every worktree agent prompt:**
> Do not edit CLAUDE.md, _devnotes/ (except _pending/), .claude/skills/, or memory/.
> If you have proposed changes for these files, write/append them to `_devnotes/_pending/{branch-name}.md`.

4. **Worktree detection:** `test -f .git` returns true in worktrees.

5. **Only the main session runs metadata skills** (wrap-up-session, end-of-day-review, revise-claude-md) — never from within a worktree.
