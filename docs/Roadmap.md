# Roadmap

Release arc — what ships in which version. (Immediate dev queue → `_ws/worklist/tasks.md`.)

## v0.1 — current

- Joystick drives the cursor: deadzone, response curve, sub-pixel carry, acceleration-free
  absolute positioning across the whole virtual desktop.
- Dial scrolls, dial press left-clicks, flat ring right-clicks.
- `probe` mode for calibration; `ports` for detection; `--stop-vendor` to take the port.
- Reconnects when the device is unplugged and replugged.

## v0.2 — planned

- Calibration confirmed against hardware, with measured defaults.
- Per-position flat-ring bindings, if the placeholder proves too blunt.
- Persisted tuning.

## Backlog / Someday

- A hold-to-modify precision mode (slow the cursor while a ring position is held).
- Keyboard output, so ring positions can send keystrokes the way the vendor app does.
- The vibration motor — needs the outbound command format, which was not read out of the asar.
- Coexistence with Orbital2 Core. Currently impossible: one COM port, one owner. Would need a
  filter driver or a shim that re-broadcasts frames to both.
