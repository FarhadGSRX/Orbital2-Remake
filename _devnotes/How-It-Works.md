# How It Works

The **runtime** narrative — what happens when Orbital2-Remake runs, step by step.
(Static structure → `Architecture.md`.)

## Entry point

`orbital2.__main__:main`, exposed as the `orbital2` script.

## Flow

1. **`ports` mode** short-circuits here: print what was detected, exit.
2. **`--stop-vendor`**, if given, force-kills `Orbital2 Core.exe` and waits 2 s for Windows to
   release the port. Without this the next step fails with `PortBusy`.
3. **DPI awareness** is declared before any cursor call. Skipping it makes `GetCursorPos` return
   virtualised coordinates on a scaled display, and the cursor lands somewhere other than aimed.
4. **Port resolution** — `--port` if given, else the first Orbital2 found by walking
   `HKLM\SYSTEM\CurrentControlSet\Enum\USB` for the known VID/PID pairs and reading each device's
   `PortName`.
5. **Timer precision** is raised to 1 ms (`timeBeginPeriod`). Windows' default scheduling quantum
   is ~15.6 ms, which would quantise a 120 Hz tick into visible stutter.
6. **`run()`** opens the port at 9600 8E1, writes the six-byte handshake, and enters the loop.
7. **The loop**, forever:
   - `serial.read()` — returns whatever has arrived, or nothing after a 4 ms timeout.
   - Any bytes go through `Parser.feed()`, and each decoded event through `Engine.handle()`,
     which stores the tilt vector or acts on a button or dial edge.
   - If at least one tick interval has passed, `Engine.tick(dt)` runs with the *measured* elapsed
     time, capped at 100 ms so a scheduling stall cannot fling the cursor.
8. **`tick`** converts tilt to velocity — deadzone, normalise against `full_tilt`, apply the
   `curve` exponent, scale by `speed` — adds the carried fraction, and if that comes to at least
   one whole pixel, reads the current cursor position and emits an absolute move to
   `current + delta`.
9. **On exit** (Ctrl+C, or the device going away) `release_all()` runs from a `finally`, so a
   button held at the moment of exit is not left stuck down.
10. **If the device disappears** mid-run, the `OSError` is caught, the port is re-resolved, and
    the loop reconnects after 2 s. `PortBusy` is re-raised instead — reconnecting cannot fix
    another process owning the port.

## State / side effects

- Reads and writes one COM port, exclusively, for as long as it runs.
- Injects synthetic mouse input system-wide via `SendInput`.
- Raises the process-wide timer resolution while running, and lowers it on exit.
- With `--stop-vendor`, terminates `Orbital2 Core.exe`.
- Writes no files and reads no configuration. Everything tunable is a CLI flag.
