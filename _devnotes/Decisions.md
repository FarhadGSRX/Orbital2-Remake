# Decisions

Why this project is built the way it is. **Append entries; don't rewrite history.** Record the choice,
the alternatives considered, and the reasoning — especially for anything costly to reverse.

## 2026-08-30 — Build a replacement engine rather than configure the vendor app

The Orbital2 stick is a two-axis analogue joystick, but Orbital2 Core only reads it as an 8-way
selector. Its settings hold a `mouseSensitivity` value and its controller has a `MODE_MOUSE`
constant, but the handler is a stub:

```js
this._mouseModeAction = () => {
  const { globalSetting: e } = this.props;
  Number.parseInt(e.mouseSensitivity)   // computed, discarded
}
```

`MODE_MOUSE` also appears as a bare no-op expression at the end of the dial-press switch. So the
mode exists in name only. There is no configuration that produces XY cursor movement, which is
why owners go looking for the setting and come up empty. A replacement engine was the only route.

## 2026-08-30 — Talk the vendor's serial protocol, not raw USB

The device presents as a Silicon Labs CP2103 USB-UART bridge (`VID_10C4` / `PID_EA60`) on a
virtual COM port, not as a HID device — so there is no HID report descriptor to read, and no
possibility of a passive listener. The protocol was recovered from `app.asar` in the vendor
install (`resources/app.asar` → `dist/main/main.js`, classes `O2Driver` and `O2Controller`);
it is webpack-minified but not obfuscated. See `_refs/protocol.md`.

**Consequence, and the one real cost of this design:** a COM port is exclusive. Orbital2 Core and
this engine cannot both hold it. Only one can run at a time. Alternatives considered:

- *A kernel filter driver / usbipd shim so both can read.* Far more work, needs signing, and
  would still leave two engines fighting over the same stick.
- *Drive the vendor app's own automation surfaces.* It exposes a Lightroom plugin and a local
  server, but both are for sending actions *to* the app, not for reading the stick.

Accepted the exclusivity. `--stop-vendor` makes the swap one flag instead of a tray hunt.

## 2026-08-30 — Python + ctypes, no third-party dependencies

Rust would give a single .exe, but the protocol was unverified when this started and iteration
speed mattered more than startup time. A 120 Hz cursor tick is nowhere near Python's ceiling.

Both halves of the job are Win32 calls anyway — `CreateFile`/`SetCommState`/`ReadFile` for the
port, `SendInput` for the mouse — so `ctypes` covers it and `pyserial` / `pynput` would only wrap
what we are already calling. Zero dependencies also means it runs from a bare system Python if
the venv is ever in the way.

## 2026-08-30 — Absolute cursor positioning, not relative

`MOUSEEVENTF_MOVE` without `MOUSEEVENTF_ABSOLUTE` is put through the system pointer-acceleration
curve, which turns a *steady* joystick tilt into a non-linear drift — acceleration is tuned for
the impulsive motion of a hand on a mouse, not for a held deflection. So each tick reads
`GetCursorPos`, adds our own velocity delta, and emits an absolute move with
`MOUSEEVENTF_VIRTUALDESK` (needed for multi-monitor setups; without it the coordinate space
is the primary display only).

Reading the cursor each tick rather than tracking our own position means the physical mouse and
the Orbital2 compose instead of fighting.

## 2026-08-30 — Single thread, short serial timeout

The device is event-driven: it sends a `JS` frame when the stick *moves* and nothing at all while
it rests (verified — six seconds at rest produced zero bytes after the handshake). So motion has
to be driven by a clock, not by arriving data, or the cursor would stop the moment you held the
stick still.

Rather than a reader thread plus a tick thread plus a lock, the serial read timeout is set to
4 ms and one loop does both: drain whatever arrived, then tick if enough time has passed. Motion
uses measured elapsed time, so tick jitter changes smoothness, never speed.

## 2026-08-30 — Glow ring animation lives in software, capped at 20 Hz

The device's whole LED interface is one command carrying one RGB triple (`T`, see
`_refs/protocol.md`). No brightness channel, no pattern generator, no per-segment addressing. So
`--glow-brightness` is the colour scaled before sending, and `breathe` is the host re-sending a
new colour on a timer. Any pattern is expressible; none of them are free.

The cap matters. The link is 9600 baud and shared with the joystick's own frames, and each `T` is
ten bytes on the wire. Driving the animation from the 120 Hz motion tick would spend roughly a
quarter of the link on decoration and add latency to the input it decorates. 20 Hz is smooth to
the eye for a slow fade and leaves the link mostly free; `update_glow` also drops any frame whose
colour is unchanged, so a `solid` ring costs one write for the whole session.

`breathe` never fades fully to black — a ring that extinguishes reads as a disconnected device
rather than an animation.

## 2026-08-30 — `--stop-vendor` force-kills

`taskkill` without `/F` does nothing: the app answers `WM_CLOSE` with its own "really quit?"
dialog and waits. Verified that a forced kill is safe — profiles and settings live in
`%APPDATA%\o2app` and are written when they change, not on exit; a force-kill and relaunch left
`profiles/` byte-identical.
