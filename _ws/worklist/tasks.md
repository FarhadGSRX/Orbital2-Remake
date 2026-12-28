---
Type: info
Date Created: 2026-08-30
Last Updated: 2026-12-28 17:51
---
# Tasks

What's left to do, worked down by priority. The release arc is in `docs/Roadmap.md`. The project is finished for now, so the open lines are ideas for when it's picked up again.

- [x] Calibrate against the real stick (`_ws/handoff/History.md`) #task ✅ 2026-08-30
- [x] Confirm the axis sense in use: no flags needed #task ✅ 2026-08-30
- [x] First flat-ring binding: the left half left-clicks, the right half right-clicks #task ✅ 2026-08-30
- [ ] Tune `speed` and `curve` from real use. The current defaults are reasoned, not felt #task/fg ⏬ ➕ 2026-08-30
- [ ] Think up further ring and dial bindings. `ring_map` will probably outgrow "position → mouse button", since a value could also be a keystroke or a modifier. Hold off on a `--ring-map` CLI flag until the value type settles, or it would have to be rebuilt #task/fg ⏬ ➕ 2026-08-30
- [ ] Keystroke output, which most ring ideas need first: `SendInput` with `INPUT_KEYBOARD` in `winio`, a second union member and a `KEYBDINPUT` struct, with no new dependency #task/cc ⏬ ➕ 2026-08-30
- [ ] Settle whether tuning is saved to a config file, or stays as CLI flags plus a shortcut #task/fg ⏬ ➕ 2026-08-30
- [ ] Autostart, if this earns a permanent place. The vendor's `auto_launch` is currently false #task/fg ⏬ ➕ 2026-08-30
- [ ] After an Orbital2 Core update, recheck `_refs/protocol.md` against the vendor app. The protocol was read from build 1.11.0, and nothing guarantees it stays the same #task/cc ⏬ ➕ 2026-08-30
