# History

Chronological changelog — what changed and when. **Append only.**

## 2026-08-30

- Project created. Established that Orbital2 Core's `MODE_MOUSE` is a stub, so no amount of
  configuring the vendor app produces XY cursor movement.
- Recovered the serial protocol from the vendor's `app.asar` — CP2103 on a COM port at 9600 8E1,
  `<cmd><payload>;` framing, five frame types. Written up in `_refs/protocol.md`.
- Built the engine: `winio` (Win32 serial + `SendInput`), `protocol` (framing + decode), `engine`
  (tilt → cursor velocity, dial → wheel, switches → buttons), `__main__` (CLI).
- Verified on hardware: handshake sent, `OK;` received. Also established the device is
  event-driven — six seconds at rest produced no further bytes — which is why motion is
  clock-driven rather than frame-driven.
- 21 tests passing.
- **Calibrated against the hardware.** fg ran `probe`: every frame type decodes correctly, all
  eight ring positions report, both dial directions, dial press edges clean. Stick reaches
  magnitude 80 reliably (flickable to 88) and rests around 4. Defaults changed to
  `full_tilt=80`, `speed=2800` (~1.8 s to cross his 5120 px desktop). Only the axis *sense*
  (+x right, +y up) is still taken from the vendor's code rather than measured.
- **Fixed: `SendInput` was never actually reachable.** First real run crashed on the first cursor
  move — `_send` passed `byref(arr)` where the `POINTER(INPUT)` argtype wants the array itself
  (ctypes decays an array, but `byref()` of one is an `LP_INPUT_Array` and is rejected). Every
  test mocked `winio`, so nothing had ever executed the output path. Added three tests that call
  `SendInput` for real without moving the pointer. Verified end to end: a +60/+40 request moves
  the cursor exactly 60/40 and restores exactly.
- **Axis sense confirmed correct** in real use — +x right, +y up, no flags needed. That closes the
  last unverified piece of the protocol.
- First customisation pass, to fg's spec: flat-ring left half (8, 1, 2) left-clicks, right half
  (4, 5, 6) right-clicks, top and bottom (3, 7) unbound. `Config.ring_button` (one button for the
  whole ring) became `Config.ring_map`, a `{position: button}` dict; `--ring-button` dropped with
  it. Dial direction set so clockwise scrolls down, `--invert-scroll` flips it.
- 36 tests.

- **Published.** Public MIT repo at https://github.com/FarhadGSRX/Orbital2-Remake, for sharing
  on Reddit to find collaborators. Package renamed `fg_orbital` -> `orbital2`, CLI `fg-orbital`
  -> `orbital2`. The **local folder is still `Code/Fg-Orbital`** — the running driver held it
  and it could not be renamed; harmless, since the folder name never leaves the machine.
  Per the public-repo convention, `+Intro.md` and this log moved to `Code/Orbital2-Remake-notes/`;
  Architecture / How-It-Works / Decisions / Roadmap ship publicly, as they are contributor docs
  with nothing private in them.
- **Outbound protocol recovered**, which the earlier notes said was missing: `T` sets the glow
  ring to one RGB triple, `M` pulses the vibration motor, `R` resets position. Outbound framing
  differs from inbound — single letter, every byte NUL-padded. Glow ring implemented
  (`solid` / `breathe` / `off`, colour, brightness, 20 Hz cap). **Not yet verified on hardware.**
- 45 tests.

## 2026-12-28

- These notes moved into the repo, under `_ws/`, with `+Intro.md` at the root. fg decided on 2026-10-18 that every project keeps its notes in its own repo, public ones included. `Next-Steps.md` became `_ws/worklist/tasks.md`.
