# Architecture

The **static** structure of Orbital2-Remake — what it *is*. (Runtime behavior → `How-It-Works.md`.)

## Components

- **`orbital2/winio.py`** — every Win32 call in the project, and the only module that knows
  Windows exists. Owns port discovery (walking the PnP registry for the CP210x), the serial port
  wrapper, and the `SendInput` mouse surface.
- **`orbital2/protocol.py`** — the Orbital2 wire format. Frame table, incremental `Parser`, and
  the decode to typed events (`Joystick`, `Dial`, `DialPress`, `RingSwitch`, `Hello`, `Unknown`).
  Pure data; imports nothing.
- **`orbital2/engine.py`** — policy. `Config` (all the tunables), `Engine` (events → cursor
  velocity, wheel, buttons), and `run()` (the loop that joins port to engine).
- **`orbital2/__main__.py`** — argument parsing, the `run` / `probe` / `ports` modes, and the
  reconnect and error-message layer.

## Layers / boundaries

```
__main__  ->  engine  ->  protocol   (pure)
                     \->  winio      (all Win32)
```

`protocol` is the bottom of the stack and depends on nothing, so the framing and decoding are
testable without a device or a Windows API. `engine` depends on `winio` only for output, and
routes every one of those calls through `Config.dry_run`, so its maths is testable too.

Nothing outside `winio` calls `ctypes`. A port of the output side to another OS is a second
`winio`.

## Data flow

```
CP210x COM port
  -> SerialPort.read()          bytes
  -> Parser.feed()              frames -> typed events
  -> Engine.handle()            events -> engine state (tilt vector, held buttons)
  -> Engine.tick(dt)            state + elapsed time -> pixel delta
  -> winio.move_absolute()      SendInput
```

The break between `handle` and `tick` is the important one. Frames arrive only when something
changes; motion has to continue while nothing does. `handle` therefore only ever *stores* the
tilt, and `tick` is what moves the cursor.

## Key abstractions

- **Event dataclasses** (`protocol`) — the seam. Everything downstream is written against these,
  not against bytes.
- **`Config`** (`engine`) — one frozen-in-practice bundle of tunables, built once from CLI flags.
  `dry_run` on it is what makes `probe` mode a configuration rather than a separate code path.
- **Sub-pixel carry** (`_State.carry_x/carry_y`) — the fractional pixel left over from each tick,
  added to the next. Without it, any velocity below one pixel per tick truncates to zero and slow
  precise movement is impossible.
