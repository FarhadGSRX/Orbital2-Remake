# Orbital2-Remake

A replacement mouse engine for the BRAIN MAGIC Orbital2, because the vendor software's own
`MODE_MOUSE` is a stub and it only reads the analogue stick as an 8-way selector.

Windows only. Python ≥3.11 via `uv`. **No third-party dependencies** — the serial port and the
mouse are both Win32 through `ctypes`. Keep it that way unless there is a real reason not to;
`pyserial` and `pynput` would only wrap calls this project already makes directly.

## Where to find things

→ **`docs/Index.md`** is the map. If this file doesn't answer your question, check there.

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

## Repo layout for agents

- `docs/` — the reasoning: architecture, runtime walkthrough, decisions, roadmap. Read
  `docs/Index.md` first.
- `_refs/protocol.md` — the device protocol. **Read it before touching `protocol.py`.**
- `_ws/` — the maintainer's working notes: the task list (`_ws/worklist/tasks.md`) and the history
  (`_ws/handoff/History.md`). Nothing in `docs/` depends on them.

## Local Amendments

- `_refs/` stays at the repo root, not under `_ws/` (`legacy-layout`): it documents the device for
  anyone who clones this, and `README.md` and `docs/` link to it (`docs/File-System.md`).
