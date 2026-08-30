# File-System Conventions

Where things live in this repo and why — paths, naming, directory roles. A deeper-design companion to
`_devnotes/Architecture.md`.

- `orbital2/` — the package. Four modules, split by dependency direction rather than by feature:
  `protocol.py` depends on nothing, `winio.py` on Win32 only, `engine.py` on both, `__main__.py`
  on all of them. Keeping that order acyclic is what keeps most of the code testable.
- `tests/test_orbital.py` — one file. The suite is small and the two halves (framing, motion
  maths) share fixtures; splitting it would cost more than it clarifies.
- `_refs/protocol.md` — the wire protocol. It belongs in `_refs/`, not `_devnotes/`, because it
  documents *the device*, which is outside this codebase and would stay true if this project were
  deleted. `_devnotes/` is for knowledge about our own code.
- `_devnotes/` — authored, code-tied knowledge. Start at `Index.md`.

## Paths this project touches on the machine

- `%LOCALAPPDATA%\Programs\Orbital2 Core\` — the vendor install. `resources/app.asar` is where
  the protocol was read from.
- `%APPDATA%\o2app\` — the vendor's user data: `profiles/`, `settings.json`,
  `global_settings.json`. **Not ours.** Back it up before anything that force-kills the app.
- `HKLM\SYSTEM\CurrentControlSet\Enum\USB\VID_10C4&PID_EA60\*\Device Parameters` — where Windows
  records the assigned `PortName`. This is what port auto-detection reads.
