# Orbital2 serial protocol

Recovered 2026-08-30 from the vendor application, not from a datasheet — BRAIN MAGIC publish no
protocol documentation. Treat everything here as observed behaviour of Orbital2 Core **1.11.0**
(`resources/app.asar` → `dist/main/main.js`), which is webpack-minified but not obfuscated.

## Where it came from

```
C:\Users\<user>\AppData\Local\Programs\Orbital2 Core\resources\app.asar
  dist/main/main.js
    O2Driver          -- port discovery, line settings, handshake, framing
    O2Controller      -- _receiveO2Data, _orbitalEngine, _convertJoystickPosition
```

The asar is a plain archive (4-byte pickle header, JSON directory, then concatenated file data);
a ~20-line stdlib Python extractor is enough to open it.

## Transport

The device is a **Silicon Labs CP2103 USB-UART bridge** on a virtual COM port.

| | |
|---|---|
| Standard model | `VID_10C4` / `PID_EA60` |
| Entry model | `VID_3525` / `PID_0001` (untested — none on hand) |
| Light model | `VID_3525` / `PID_0002` (untested — none on hand) |
| Line settings | 9600 baud, 8 data bits, **even** parity, 1 stop bit |
| Flow control | none (`xon`/`xoff`/`xany` all off) |

The COM port is exclusive: whatever opens it first keeps it.

## Framing

```
<2-byte command><fixed-length payload>;
```

The payload length is a property of the command and is **not** on the wire, so a parser must
carry the table. On an unrecognised head, discard through the next `;` and resynchronise — the
vendor's own parser does exactly this.

| Command | Payload | Meaning |
|---|---|---|
| `OK` | 0 | handshake acknowledgement |
| `JS` | 4 | joystick / tilt stick position |
| `RE` | 2 | rotary encoder — the dial on the stick tip |
| `SW` | 3 | flat ring switches — the 8 positions around the base |
| `RC` | 3 | rotary encoder centre switch — pressing the dial in |

Note that `;` (0x3B) is a legal payload byte, so scanning for the separator without first
matching a known command length will split frames incorrectly.

## Handshake

On open, write these six bytes exactly:

```
4F 00 00 00 3B 00        "O", 0, 0, 0, ";", 0
```

The device answers `OK;`. **Verified on hardware** 2026-08-30: six seconds after the handshake,
with the device untouched, the stream contained exactly `4f 4b 3b` and nothing else. The device
only speaks when something changes.

## Outbound commands

Host-to-device framing is **not** the same as device-to-host. The command is a *single* ASCII
letter, not two, and every byte — letter, payload and separator alike — is followed by a NUL, as
though the device were reading UTF-16LE:

```
<letter> 00  [<byte> 00]...  3B 00
```

That is why the handshake is six bytes rather than three. All four commands the vendor app sends:

| | Bytes | Meaning |
|---|---|---|
| `O` | `4F 00 00 00 3B 00` | identify — the device answers `OK;` |
| `T` | `54 00 R 00 G 00 B 00 3B 00` | **set the glow ring** to one RGB colour |
| `M` | `4D 00 <digit> 00 3B 00` | pulse the vibration motor |
| `R` | `52 00 00 00 3B 00` | reset the joystick position |

**`T` is the entire LED interface.** There is no brightness channel, no pattern generator, no
per-segment addressing — one colour for the whole ring, and `0,0,0` turns it off. Everything the
vendor app's glow-ring settings offer is built on top of this one command: brightness is the RGB
values scaled before sending, and any animation is the host re-sending colours over time.

Bear in mind the link is 9600 baud and shared with the joystick's own traffic, so an animation
driven at input rates will starve the input. This project caps LED updates at 20 Hz.

**`M`**'s payload is an ASCII *digit*, not a number: `0x30 + level`, where the vendor's four
sensitivity settings map to levels `0, 4, 7, 9`. It is gated on the standard model.

**`T` verified on hardware** 2026-08-30: red, green, blue, a dimmed blue and a 20 Hz fade were
all sent to a standard-model unit and the ring followed every one, including going dark on
`0,0,0`. The device sends nothing back to acknowledge an LED write.

`M` and `R` are still unverified — decoded correctly from the vendor app, never sent.

One incidental finding from that run: the `OK;` handshake reply arrived split across two reads
(`O`, then `K;`). Anything talking to this device needs to reassemble frames rather than assume
one read is one message.

## Payloads

All four verified on hardware 2026-08-30 (a standard-model unit): every frame type decoded
cleanly, all eight ring positions reported, both dial directions, dial press edges.

**`JS`** — `x = payload[1]`, `y = payload[3]`. Both are single bytes, centred on **127**. Bytes 0
and 2 are always zero; the axes look like 16-bit big-endian fields whose high byte is unused.
`y` is **positive-up**, i.e. the opposite sense to screen coordinates.

Measured range: the stick reaches magnitude **80** reliably in every direction, and can be flicked
to ~88. It rests around 4, not 0, so a deadzone is not optional. Note that these are *this* unit's
numbers — recalibrate on any other device.

**`RE`** — payload is `-R` (clockwise) or `-L` (counter-clockwise), one per detent.

**`SW`** — `payload[0]` is an ASCII digit `1`–`8` naming the ring position; `payload[2]` is ASCII
`1` for pressed, otherwise released. The vendor then rotates that label by the user's
`deviceRotation` setting before use; this project reports the raw position.

**`RC`** — `payload[2]` is ASCII `1` for pressed, otherwise released.

## The two "8 directions" are not the same thing

The device offers eight directions twice over, and they are unrelated in hardware.

| | Flat ring (`SW`) | Joystick tilt (`JS`) |
|---|---|---|
| Signal | discrete — which switch, pressed or released | continuous — two analogue bytes |
| Eight-ness | **in the hardware**: eight physical switches | **in software**: `atan2` quantised to 45° sectors |
| Numbering | `1`–`8` on the wire | none on the wire; computed |
| Winding | 1=left, 2=upLeft, 3=up … — clockwise from 9 o'clock | 0=right, 1=upRight, 2=up … — counter-clockwise from 3 o'clock |
| Rest state | nothing sent | nothing sent, but the axes idle near centre, not at it |

So the ring genuinely *is* eight buttons, while the stick's eight directions exist only inside
Orbital2 Core:

```js
// direction = which 45-degree sector the analogue vector falls in
const r = Math.atan2(e.y, e.x);
s = Math.floor((4 * (r + 2 * Math.PI) / Math.PI + 0.5) % 8);
```

That quantisation is the whole reason this project is possible: the analogue vector was always on
the wire, and the vendor threw it away one step later.

`_calcDirection` also refuses to pick when the angle lands within 2° of a sector boundary,
returning `-1` ("no direction") rather than flickering between two neighbours. Only the
orbital-engine path asks for that guard; the pointer guide passes `false` and takes every angle.

**They do interact, but only in software.** `_flatRing` drops flat-ring input entirely while the
stick is tilted, unless the global `switchFollowUp.follow_up` is on (default **off**, added in a
later schema migration) *and* the device is the standard model.

One further oddity: the ring's "flick menu" mode does not read the stick at all. It polls
`screen.getCursorScreenPoint()` on an interval and measures how far the **system mouse pointer**
has travelled from where the ring was pressed, against the `flickSetting.inner` / `outer` radii.
A ring gesture is therefore steered by whatever moves the cursor — which, with this project
running, would be the stick, by a route the vendor never intended.

## Things the vendor app does that we deliberately don't

- **Vibration motor.** `hasVibrationMotor(deviceType)` gates a pulse on each direction change.
  The command is decoded (`M`, above) and `protocol.vibrate()` builds it, but nothing calls it —
  there are no discrete directions in a continuous cursor to buzz on.
- **Device rotation.** A global setting that rotates both the joystick vector and the ring labels
  so the puck can sit at an angle. Exposed here as the simpler `--swap-xy` / `--invert-*` flags.
- **Slide sensitivity / interrupt timers.** A stack of debounce timers whose purpose is to make an
  8-way selector feel decisive. Nothing to debounce when the stick drives a continuous cursor.
