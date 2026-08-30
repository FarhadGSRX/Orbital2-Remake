# Guide

Operator runbook. Quickstart is in `README.md`.

## Calibrating

Do this once, before deciding the engine is badly tuned. The defaults are guesses.

```powershell
uv run orbital2 probe --stop-vendor
```

`probe` decodes and prints; it injects nothing, so the cursor stays yours while you work.

1. **Roll the stick around its full range**, touching the limit in every direction. When you
   Ctrl+C, it prints the peak tilt magnitude it saw. That number is `--full-tilt`.
2. **Let the stick rest** and watch the reported `x`/`y`. If they sit at something other than
   `+0 +0`, the resting offset tells you the `--deadzone` floor — set it a little above the noise.
3. **Tilt right, then up.** Right should print positive `x`; up should print positive `y`. If not,
   you need `--invert-x` / `--invert-y` / `--swap-xy` (see below).
4. **Turn the dial** each way — you should see `Dial(delta=1)` clockwise, `Dial(delta=-1)` back.
5. **Press the dial in** — `DialPress(down=True)` then `False`.
6. **Touch each flat-ring position** — `RingSwitch(position=N, down=...)`, `N` from 1 to 8.

## Orientation

The Orbital2 doesn't have to sit square to the desk, and the vendor app has a `deviceRotation`
setting for exactly that. Here the equivalent is three flags, applied in this order: `--swap-xy`,
then `--invert-x`, then `--invert-y`.

| Cursor does | Use |
|---|---|
| left/right correct, up/down backwards | `--invert-y` |
| up/down correct, left/right backwards | `--invert-x` |
| moves at 90° to the tilt | `--swap-xy` (then fix any remaining flip) |
| exactly opposite in both axes | `--invert-x --invert-y` |

## Tuning feel

Start with `--curve`, not `--speed`. The curve is what makes a stick usable: it sets how much of
the travel is spent on slow, precise movement.

- `--curve 1` — linear. Twitchy near centre, hard to land on a small target.
- `--curve 2.2` — the default. Most of the travel is fine control; full speed only at the limit.
- `--curve 3` and up — very deliberate. Good for detail work, sluggish for crossing a monitor.

At the shipped defaults (`--speed 2800 --curve 2.2 --deadzone 8 --full-tilt 80`) the stick's
travel spends itself like this:

| Tilt | Speed | Feels like |
|---:|---:|---|
| 4 (resting) | 0 | still |
| 12 | 5 px/s | a crawl — sub-pixel nudging |
| 20 | 54 px/s | precise |
| 40 (half) | 470 px/s | working pace |
| 60 | 1370 px/s | crossing a monitor |
| 80 (full) | 2800 px/s | 1.8 s across a 5120 px desktop |
| 88 (past the stop) | 2800 px/s | clamped |

Most of the travel is deliberately slow; the top speed lives in the last quarter. If that feels
like too much dead space, drop to `--curve 1.8` — that roughly doubles the speed at every tilt
below full without changing the top end.

Then set `--speed` from how long it takes to cross your desktop at full tilt. Raise `--deadzone`
if the cursor creeps while your hand rests on the stick.

`--rate` is the motion tick in Hz. 120 is smooth; there is little reason to change it, and going
much above your refresh rate buys nothing.

## When it won't start

**`COM11 is already open in another process`** — Orbital2 Core has the port. Add `--stop-vendor`,
or quit it from the tray. Only one of the two can drive the device.

**`No Orbital2 found`** — run `uv run orbital2 ports`. Empty means Windows doesn't see the
CP210x. Check the cable, then Device Manager under Ports (COM & LPT) for *Silicon Labs CP210x USB
to UART Bridge*. If it's there but not listed here, pass `--port COMn` directly.

**Cursor doesn't move, but `probe` shows joystick events** — almost certainly `--deadzone` above
your actual tilt range, or `--full-tilt` set far higher than the stick reaches. Recalibrate.

**Nothing at all after the handshake** — expected at rest. The device is event-driven and sends
nothing while untouched. Move the stick.

## Getting the vendor app back

Nothing here uninstalls or reconfigures Orbital2 Core; `--stop-vendor` only ends the process.
Relaunch it from the Start menu, or:

```powershell
Start-Process "$env:LOCALAPPDATA\Programs\Orbital2 Core\Orbital2 Core.exe"
```

Its profiles and settings live in `%APPDATA%\o2app` and are untouched.

If you ever see it complain that another instance is already started, check for a duplicate:

```powershell
Get-Process 'Orbital2 Core' | Select-Object Id, StartTime | Sort-Object StartTime
```

One launch shows several processes (Electron), but they all share a start time. Two distinct
start times means two instances.
