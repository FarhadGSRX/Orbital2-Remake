---
Type: Code-Project
Workspace: Node
Date Created: 2026-08-30
Last Updated: 2026-12-28 17:51
Tags: [code, python, windows, input-device, orbital2]
Status: ✅
---
# Orbital2-Remake

> Mouse engine for the BRAIN MAGIC Orbital2 — drives the tilt stick as plain XY cursor movement,
> which the vendor software cannot do.

The repo is public: https://github.com/FarhadGSRX/Orbital2-Remake. The local folder is still `Code/Fg-Orbital`, its name before it was published.

## Goals

- [x] Recover the Orbital2 serial protocol from the vendor app
- [x] Joystick → cursor, dial → scroll, dial press → click, ring → right-click
- [x] Calibrate against the physical stick
- [ ] Decide whether this earns autostart and a permanent place

## Thoughts / Ideas

The vendor app ships a `MODE_MOUSE` whose handler is an empty stub — the mouse mode was designed,
half-wired, and abandoned. That is why no amount of clicking through its settings finds one.

Only one program can hold the Orbital2's COM port, so this and Orbital2 Core are mutually
exclusive. Worth deciding whether the ring/dial macro bindings are worth keeping the vendor app
around for, or whether this should grow keystroke output and replace it entirely.

## Task Dashboard
```tasks
not done
(path includes {{query.file.folder}}) AND ((path does not include /_ws/) OR (path includes /_ws/worklist/))
priority is above low
sort by priority
sort by due
```
