"""The mouse engine: Orbital2 events in, cursor motion out.

One thread, no locks. The serial read has a short timeout, so the same loop
both drains the port and drives a fixed-rate motion tick.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from . import protocol, winio

# Read timeout, in ms. Short enough that the motion tick below stays on
# schedule even when the device is silent (which it is whenever the stick is
# centred and nothing is being pressed).
READ_TIMEOUT_MS = 4


@dataclass
class Config:
    """Everything tunable. The defaults are the "simple mouse" behaviour."""

    #: Ignore tilt smaller than this. Measured: the stick rests around 4.
    deadzone: float = 8.0
    #: Raw magnitude treated as full tilt. Measured on the development unit: the stick
    #: reaches 80 reliably in every direction and can flick to ~88, so 80 tops
    #: out just before the mechanical limit. Recalibrate with ``probe``.
    full_tilt: float = 80.0
    #: Cursor speed at full tilt, pixels per second. ~1.8 s to cross a
    #: 5120 px desktop.
    speed: float = 2800.0
    #: Response curve. 1.0 is linear; higher gives finer control near centre.
    curve: float = 2.2
    #: Motion updates per second.
    rate: float = 120.0
    #: Wheel notches per dial detent.
    scroll: float = 1.0
    #: By default clockwise scrolls *down*, matching how jog dials and
    #: scroll crowns read: clockwise advances through the content. Set this
    #: to flip it.
    invert_scroll: bool = False

    invert_x: bool = False
    invert_y: bool = False
    swap_xy: bool = False

    #: Mouse button for pressing the dial in.
    dial_button: str = "left"

    #: Flat-ring position -> mouse button. The device numbers its eight
    #: switches 1=left, 2=upLeft, 3=up, 4=upRight, 5=right, 6=downRight,
    #: 7=down, 8=downLeft, so this binds the ring's left half to left-click
    #: and its right half to right-click. Top (3) and bottom (7) are left
    #: unbound on purpose — they are the natural resting spots.
    ring_map: dict[int, str] = field(
        default_factory=lambda: {
            8: "left", 1: "left", 2: "left",
            4: "right", 5: "right", 6: "right",
        }
    )

    #: Glow ring pattern: ``solid``, ``breathe`` or ``off``.
    glow: str = "solid"
    #: Glow ring colour at full brightness, as ``(r, g, b)``.
    glow_color: tuple[int, int, int] = (0, 120, 255)
    #: 0.0-1.0, scaled onto ``glow_color``. The device has no brightness
    #: channel of its own, so this is the only way to dim it.
    glow_brightness: float = 0.6
    #: Seconds for one full ``breathe`` cycle.
    glow_period: float = 4.0

    #: Decode and report, but inject nothing. Used by ``probe``.
    dry_run: bool = False
    debug: bool = False


@dataclass
class _State:
    x: float = 0.0
    y: float = 0.0
    # Sub-pixel carry, so a slow tilt still creeps instead of rounding to nothing.
    carry_x: float = 0.0
    carry_y: float = 0.0
    ring_held: set[int] = field(default_factory=set)
    dial_held: bool = False
    ring_buttons: set[str] = field(default_factory=set)
    peak: float = 0.0


#: Glow updates per second. The link is 9600 baud and shared with the
#: joystick's own traffic, so an animation driven at the motion tick rate
#: would starve the input it is meant to decorate.
GLOW_UPDATE_HZ = 20.0


class Engine:
    def __init__(self, config: Config, send=None):
        self.config = config
        self.state = _State()
        #: Callable taking raw bytes to the device, or None for no outbound.
        self._send = send
        self._glow_shown: tuple[int, int, int] | None = None
        self._glow_due = 0.0
        self._started = time.perf_counter()

    # -- glow ring ---------------------------------------------------------

    def glow_rgb(self, now: float) -> tuple[int, int, int]:
        """The colour the ring should be showing at ``now``."""
        cfg = self.config
        if cfg.glow == "off":
            return (0, 0, 0)
        level = max(0.0, min(cfg.glow_brightness, 1.0))
        if cfg.glow == "breathe":
            phase = (now - self._started) / max(cfg.glow_period, 0.1)
            # Never all the way dark -- a ring that fully extinguishes reads
            # as a disconnection rather than an animation.
            level *= 0.15 + 0.85 * (0.5 - 0.5 * math.cos(2 * math.pi * phase))
        red, green, blue = cfg.glow_color
        return (round(red * level), round(green * level), round(blue * level))

    def set_glow_color(self, rgb: tuple[int, int, int]) -> None:
        """Change the ring colour at runtime.

        This is the seam a profile or mode switch would drive -- give each
        profile a colour and call this when it changes. Nothing calls it yet;
        the engine has only one mode.
        """
        self.config.glow_color = tuple(rgb)  # type: ignore[assignment]
        self._glow_shown = None  # force a resend on the next update

    def update_glow(self, now: float) -> None:
        if self._send is None or self.config.dry_run or now < self._glow_due:
            return
        self._glow_due = now + 1.0 / GLOW_UPDATE_HZ
        rgb = self.glow_rgb(now)
        if rgb == self._glow_shown:
            return
        self._glow_shown = rgb
        self._send(protocol.led(*rgb))

    # -- event handling ----------------------------------------------------

    def handle(self, event) -> None:
        cfg, st = self.config, self.state

        if isinstance(event, protocol.Joystick):
            x, y = float(event.x), float(event.y)
            if cfg.swap_xy:
                x, y = y, x
            if cfg.invert_x:
                x = -x
            if cfg.invert_y:
                y = -y
            st.x, st.y = x, y
            st.peak = max(st.peak, math.hypot(x, y))

        elif isinstance(event, protocol.Dial):
            # Windows counts a positive wheel value as scrolling up, and the
            # device reports +1 for clockwise, so the negation is what makes
            # clockwise scroll down.
            sign = 1 if cfg.invert_scroll else -1
            if not cfg.dry_run:
                winio.wheel(sign * event.delta * cfg.scroll)

        elif isinstance(event, protocol.DialPress):
            if event.down != st.dial_held:
                st.dial_held = event.down
                if not cfg.dry_run:
                    winio.button(cfg.dial_button, event.down)

        elif isinstance(event, protocol.RingSwitch):
            if event.down:
                st.ring_held.add(event.position)
            else:
                st.ring_held.discard(event.position)
            self._sync_ring_buttons()

    def _sync_ring_buttons(self) -> None:
        """Hold each button for as long as any position bound to it is down.

        The ring reports its eight switches separately, so a finger resting
        across two of them, or sliding along, would otherwise machine-gun the
        button. Releases run before presses, so crossing from the ring's left
        half to its right half never has both buttons down at once.
        """
        cfg, st = self.config, self.state
        wanted = {cfg.ring_map[p] for p in st.ring_held if p in cfg.ring_map}
        for name in sorted(st.ring_buttons - wanted):
            if not cfg.dry_run:
                winio.button(name, False)
        for name in sorted(wanted - st.ring_buttons):
            if not cfg.dry_run:
                winio.button(name, True)
        st.ring_buttons = wanted

    # -- motion ------------------------------------------------------------

    def velocity(self) -> tuple[float, float]:
        """Cursor velocity in screen pixels/second for the current tilt."""
        cfg, st = self.config, self.state
        magnitude = math.hypot(st.x, st.y)
        if magnitude <= cfg.deadzone:
            return 0.0, 0.0
        span = max(cfg.full_tilt - cfg.deadzone, 1.0)
        tilt = min((magnitude - cfg.deadzone) / span, 1.0)
        speed = cfg.speed * tilt**cfg.curve
        # Device y is positive-up; screen y is positive-down.
        return speed * st.x / magnitude, -speed * st.y / magnitude

    def tick(self, dt: float) -> None:
        st = self.state
        if self.config.dry_run:
            return
        vx, vy = self.velocity()
        if vx == 0.0 and vy == 0.0:
            st.carry_x = st.carry_y = 0.0
            return
        dx = vx * dt + st.carry_x
        dy = vy * dt + st.carry_y
        step_x, step_y = int(dx), int(dy)
        st.carry_x, st.carry_y = dx - step_x, dy - step_y
        if step_x or step_y:
            cx, cy = winio.cursor_pos()
            winio.move_absolute(cx + step_x, cy + step_y)

    def release_all(self) -> None:
        """Never leave a button stuck down after we exit."""
        cfg, st = self.config, self.state
        if st.dial_held:
            if not cfg.dry_run:
                winio.button(cfg.dial_button, False)
            st.dial_held = False
        for name in sorted(st.ring_buttons):
            if not cfg.dry_run:
                winio.button(name, False)
        st.ring_buttons.clear()
        st.ring_held.clear()
        # Dark ring is the visible sign the driver stopped.
        if self._send is not None and self._glow_shown not in (None, (0, 0, 0)):
            self._send(protocol.led(0, 0, 0))
            self._glow_shown = (0, 0, 0)


def run(port: str, config: Config, on_event=None) -> None:
    """Drive the engine from ``port`` until the device goes away or Ctrl+C.

    ``on_event`` gets every decoded event, for ``probe`` and ``--debug``.
    """
    interval = 1.0 / config.rate
    parser = protocol.Parser()

    with winio.SerialPort(port, read_timeout_ms=READ_TIMEOUT_MS) as serial:
        engine = Engine(config, send=serial.write)
        serial.write(protocol.HELLO)
        last = time.perf_counter()
        try:
            while True:
                chunk = serial.read()
                if chunk:
                    for event in parser.feed(chunk):
                        if on_event is not None:
                            on_event(event)
                        engine.handle(event)
                now = time.perf_counter()
                elapsed = now - last
                if elapsed >= interval:
                    last = now
                    # Cap dt so a scheduling stall does not fling the cursor.
                    engine.tick(min(elapsed, 0.1))
                engine.update_glow(now)
        finally:
            engine.release_all()
