"""The Orbital2 serial wire protocol.

Reverse-engineered from BRAIN MAGIC's own Orbital2 Core (Electron) app, whose
``app.asar`` ships an unminified-enough ``O2Driver`` / ``O2Controller``. See
``_devnotes/Decisions.md`` for where each fact came from.

Line settings: 9600 baud, 8 data bits, EVEN parity, 1 stop bit, no flow control.

Framing: ``<2-byte command><fixed-length payload>;``. The payload length is a
property of the command, not something on the wire, so a parser has to know
the table below. Anything unrecognised is resynchronised on the next ``;``.
"""

from __future__ import annotations

from dataclasses import dataclass

SEPARATOR = b";"

#: command -> payload length in bytes.
FRAMES = {
    b"OK": 0,  # handshake acknowledgement
    b"JS": 4,  # joystick / tilt stick position
    b"RE": 2,  # rotary encoder (the dial on the stick tip)
    b"SW": 3,  # flat ring switches (the 8 positions around the base)
    b"RC": 3,  # rotary encoder centre switch (pressing the dial in)
}

def command(letter: bytes, payload: bytes = b"\x00") -> bytes:
    """Build an outbound frame.

    Outbound framing is not the same as inbound. The command is a *single*
    ASCII letter rather than two, and every byte -- letter, payload and
    separator alike -- is followed by a NUL, as though the device were reading
    UTF-16LE. Verified against all four commands the vendor app sends.
    """
    return bytes(b for byte in letter + payload + SEPARATOR for b in (byte, 0))


#: Sent once on open; the device answers ``OK;``.
HELLO = command(b"O")


def led(red: int, green: int, blue: int) -> bytes:
    """Set the glow ring to one RGB colour. ``0, 0, 0`` turns it off.

    This is the *entire* LED interface the device exposes -- there is no
    brightness channel and no pattern engine on the hardware. Both are done
    by scaling the values and by re-sending this over time.
    """
    return command(b"T", bytes((red & 0xFF, green & 0xFF, blue & 0xFF)))


#: The vibration strengths the vendor app offers, as its four settings.
VIBRATION_LEVELS = (0, 4, 7, 9)


def vibrate(level: int) -> bytes:
    """Pulse the vibration motor. ``level`` is one of ``VIBRATION_LEVELS``.

    Standard model only; the vendor app checks the device type before sending.
    The wire value is the ASCII digit, not the number.
    """
    return command(b"M", bytes((0x30 + level,)))


def reset_position() -> bytes:
    """Re-zero the joystick. The vendor app sends this; what the device does
    with it is unconfirmed."""
    return command(b"R")

#: The joystick rests here on both axes. Raw range is a byte, 0..255.
CENTER = 127

_DOWN = 0x31  # ASCII "1"


@dataclass(frozen=True)
class Joystick:
    """Tilt-stick position, already re-centred on zero.

    ``y`` is positive-up, matching the device rather than the screen.
    """

    x: int
    y: int


@dataclass(frozen=True)
class Dial:
    """One detent of the tip dial. ``delta`` is +1 clockwise, -1 counter."""

    delta: int


@dataclass(frozen=True)
class DialPress:
    down: bool


@dataclass(frozen=True)
class RingSwitch:
    """One of the 8 flat-ring positions. ``position`` is the raw 1..8 label
    the device reports, before any device-rotation setting is applied."""

    position: int
    down: bool


@dataclass(frozen=True)
class Hello:
    """The device answered the handshake."""


@dataclass(frozen=True)
class Unknown:
    """A frame we recognised the shape of but not the meaning."""

    command: bytes
    payload: bytes


def decode(command: bytes, payload: bytes):
    """Turn one raw frame into an event, or None if it is not decodable."""
    if command == b"OK":
        return Hello()
    if command == b"JS":
        # Bytes 0 and 2 are always zero in practice -- the axes look like
        # 16-bit big-endian fields whose high byte is never used.
        return Joystick(payload[1] - CENTER, payload[3] - CENTER)
    if command == b"RE":
        if payload == b"-R":
            return Dial(1)
        if payload == b"-L":
            return Dial(-1)
        return Unknown(command, payload)
    if command == b"RC":
        return DialPress(payload[2] == _DOWN)
    if command == b"SW":
        position = payload[0] - 0x30
        if 1 <= position <= 8:
            return RingSwitch(position, payload[2] == _DOWN)
        return Unknown(command, payload)
    return Unknown(command, payload)


class Parser:
    """Incremental framer. Feed it bytes, get back decoded events.

    Mirrors the vendor's own delimiter parser: try to match a known command at
    the head of the buffer and check that its fixed-length payload is followed
    by the separator; if that fails, drop everything up to the next separator
    and try again. That resync step is what keeps a garbled frame from
    desynchronising the whole stream.
    """

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, data: bytes) -> list:
        self._buf += data
        events = []
        while self._buf:
            head = bytes(self._buf[:2])
            length = FRAMES.get(head)
            if length is not None:
                end = 2 + length
                if len(self._buf) < end + 1:
                    break  # incomplete frame, wait for more bytes
                if self._buf[end : end + 1] == SEPARATOR:
                    events.append(decode(head, bytes(self._buf[2:end])))
                    del self._buf[: end + 1]
                    continue
            index = self._buf.find(SEPARATOR)
            if index == -1:
                if len(self._buf) > 64:  # nothing sane can be this long
                    del self._buf[:-8]
                break
            del self._buf[: index + 1]
        return events
