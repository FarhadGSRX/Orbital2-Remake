# Orbital2-Remake

**An open driver for the [BRAIN MAGIC Orbital2](https://brainmagicproduct.com/en-us/) that makes
the joystick work as an actual mouse.**

Windows. Python ≥3.11. No third-party dependencies.

> Not affiliated with or endorsed by BRAIN MAGIC Inc. This is an independent, interoperability
> project by an owner of the device.

---

## The problem

The Orbital2's stick is a real two-axis analogue joystick. The stock **Orbital2 Core** software
only reads it as an **8-way selector**: tilt to pick a direction, then turn or press the dial to
fire the macro bound to that direction. You cannot use it to move the pointer.

If you have gone looking for a mouse mode and come up empty, you were not missing a setting.
Orbital2 Core has a `mouseSensitivity` slider in its preferences and a `MODE_MOUSE` constant in
its code, and the handler behind them is an empty stub:

```js
this._mouseModeAction = () => {
  const { globalSetting: e } = this.props;
  Number.parseInt(e.mouseSensitivity)   // reads the value, does nothing with it
}
```

The feature was designed, half-wired, and abandoned. There is no configuration that turns it on.

## What this does

Talks the same serial protocol Orbital2 Core talks, and maps the device to pointer control:

| Control | Action |
|---|---|
| **Tilt stick** | move the cursor — direction and speed follow the tilt |
| **Dial (turn)** | scroll wheel; clockwise scrolls down |
| **Dial (press in)** | left click |
| **Flat ring, left half** (positions 8, 1, 2) | left click |
| **Flat ring, right half** (positions 4, 5, 6) | right click |
| **Flat ring, top & bottom** (3, 7) | unbound — where your finger rests |
| **Glow ring** | your colour, solid or breathing |

The cursor uses a configurable response curve, so most of the stick's travel is fine, slow,
precise movement and full speed lives in the last quarter of the throw. It bypasses Windows
pointer acceleration entirely, which otherwise turns a held tilt into an unpredictable drift.

## Requirements

- **Windows.** The input and output layers are both Win32.
- **Python ≥3.11** and [`uv`](https://docs.astral.sh/uv/).
- An Orbital2. Developed against the **standard model**; see *Compatibility* below.

## Install and run

```powershell
git clone https://github.com/FarhadGSRX/Orbital2-Remake
cd Orbital2-Remake
uv sync
uv run orbital2 --stop-vendor
```

`--stop-vendor` closes Orbital2 Core first, and it has to. **The two cannot run at the same
time** — the device is a virtual COM port, and Windows gives it to exactly one process. Closing
this and relaunching Orbital2 Core gets you back to stock; nothing is installed, patched or
uninstalled.

### Calibrate first

```powershell
uv run orbital2 probe --stop-vendor
```

`probe` prints decoded events and injects nothing, so it is safe to leave running. Roll the stick
around its full range and it reports the peak magnitude it saw — pass that as `--full-tilt`. The
shipped defaults come from one unit (full tilt 80, resting near 4) and yours will differ.

If the cursor moves the wrong way, add `--invert-x`, `--invert-y`, or `--swap-xy` — the puck does
not have to sit square to your desk.

### Tuning

```powershell
uv run orbital2 --speed 2800 --curve 1.8 --deadzone 8
```

- `--curve` — response exponent. `1` is linear and twitchy; higher gives finer control near
  centre without lowering the top speed. **Change this before `--speed`.**
- `--speed` — pixels/second at full tilt.
- `--deadzone` — tilt below this counts as centred. Raise it if the cursor creeps at rest.
- `--scroll` / `--invert-scroll` — wheel notches per detent, and which way clockwise goes.

### Glow ring

```powershell
uv run orbital2 --glow breathe --glow-color ff2200 --glow-brightness 0.4
```

`--glow` takes `solid`, `breathe` or `off`. The ring goes dark when the driver stops, so its state
tells you whether the driver is live.

Worth knowing if you are building on this: the hardware's entire LED interface is *one RGB
triple*. There is no brightness channel and no pattern engine on the device. `--glow-brightness`
scales the colour before sending, and `breathe` is this program re-sending a new colour 20 times
a second. Any pattern you can imagine is available — it is just an animation loop — but it costs
link bandwidth shared with the joystick, which is why the update rate is capped.

`uv run orbital2 --help` lists everything. `Guide.md` has a calibration walkthrough, a feel-tuning
table, and troubleshooting.

## The protocol

**[`_refs/protocol.md`](_refs/protocol.md) documents the Orbital2 wire protocol** — line settings,
framing, every message type, and the payload layouts. BRAIN MAGIC publish none of this; it was
recovered from the vendor application's own `app.asar`, which is minified but not obfuscated.

That file is probably the most reusable thing here. If you want to build something else for this
device — a Linux driver, a different mapping engine, a plugin bridge — start there and ignore the
rest of this repo.

Short version: the device is a Silicon Labs CP2103 USB-UART bridge (`VID_10C4`/`PID_EA60`) on a
COM port at 9600 8E1, framing `<2-byte command><fixed payload>;`, five message types. The stick
sends its analogue position on every change; the eight "directions" exist only inside the vendor's
software, as an `atan2` quantised into 45° sectors.

## Compatibility

Tested on **one standard-model Orbital2 on Windows 11.** Everything below is unverified and I
would welcome reports:

- **Orbital2 Entry / Light.** Their USB ids are in the code, lifted from the vendor's device
  table, but no one has plugged one in. The Light model may not send `RE` frames at all — the
  vendor app skips dial handling for it.
- **Other Windows versions.** Nothing used here is new, so 10 should be fine.
- **macOS / Linux.** The protocol is platform-neutral and the vendor ships a Mac build, so the
  device side should just work. Only `winio.py` is Windows-specific: a serial port and a way to
  synthesise mouse input. A port is a well-scoped piece of work.

## Help wanted

Open to contributions. The most useful things right now:

- **Reports from other units** — run `probe`, tell me your peak tilt, resting offset, and whether
  the ring positions number the way `_refs/protocol.md` says.
- **A macOS or Linux backend.** Replace `winio.py`; nothing else needs to change.
- **Keystroke output.** The ring can only send mouse buttons today. Sending keys needs
  `INPUT_KEYBOARD` support in `winio.py` — one struct and one union member, no new dependency —
  and unlocks most of the interesting bindings.
- **Profiles.** The glow ring can already be any colour at runtime
  (`Engine.set_glow_color`), which is the obvious way to show which profile is active — but there
  is no profile concept yet to drive it.
- **Coexistence with Orbital2 Core.** Currently impossible; one COM port, one owner. If you know
  a sane way around that, say so.

The outbound command set — LED colour, vibration motor, position reset — is documented in
`_refs/protocol.md`. The LED command is confirmed working on hardware; the vibration motor is
decoded but has never been sent.

Issues and PRs welcome. There is no CI yet; run `uv run pytest` before you send one.

## How it works

- `orbital2/winio.py` — the Win32 layer: COM port in, `SendInput` out. The only Windows-specific
  file.
- `orbital2/protocol.py` — framing and message decoding. Pure, dependency-free, testable.
- `orbital2/engine.py` — tilt → cursor velocity, dial → wheel, switches → buttons.
- `orbital2/__main__.py` — CLI.
- `_devnotes/` — architecture, runtime walkthrough, and the reasoning behind the design choices.
- `tests/` — `uv run pytest`. No device needed.

## License

MIT — see [LICENSE](LICENSE).
