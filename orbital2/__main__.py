"""Command line front door.

    orbital2            # default: joystick drives the mouse
    orbital2 probe      # print decoded device events, inject nothing
    orbital2 ports      # list detected Orbital2 COM ports
"""

from __future__ import annotations

import argparse
import dataclasses
import subprocess
import sys
import time

from . import protocol, winio
from .engine import Config, run

VENDOR_PROCESS = "Orbital2 Core.exe"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orbital2",
        description="Use the Orbital2 joystick as a plain mouse.",
    )
    parser.add_argument("mode", nargs="?", default="run", choices=["run", "probe", "ports"])
    parser.add_argument("--port", help="COM port to use (default: auto-detect)")
    parser.add_argument(
        "--stop-vendor",
        action="store_true",
        help="ask Orbital2 Core to quit first; it holds the port exclusively",
    )

    tuning = parser.add_argument_group("tuning")
    defaults = Config()
    tuning.add_argument("--speed", type=float, default=defaults.speed,
                        help=f"cursor pixels/second at full tilt (default {defaults.speed:g})")
    tuning.add_argument("--deadzone", type=float, default=defaults.deadzone,
                        help=f"ignore tilt below this raw magnitude (default {defaults.deadzone:g})")
    tuning.add_argument("--full-tilt", type=float, default=defaults.full_tilt,
                        help=f"raw magnitude counted as full tilt (default {defaults.full_tilt:g})")
    tuning.add_argument("--curve", type=float, default=defaults.curve,
                        help=f"response exponent, 1 is linear (default {defaults.curve:g})")
    tuning.add_argument("--rate", type=float, default=defaults.rate,
                        help=f"motion updates/second (default {defaults.rate:g})")
    tuning.add_argument("--scroll", type=float, default=defaults.scroll,
                        help=f"wheel notches per dial detent (default {defaults.scroll:g})")
    tuning.add_argument("--invert-scroll", action="store_true",
                        help="clockwise scrolls up instead of down")

    orient = parser.add_argument_group("orientation")
    orient.add_argument("--invert-x", action="store_true")
    orient.add_argument("--invert-y", action="store_true")
    orient.add_argument("--swap-xy", action="store_true")

    binds = parser.add_argument_group("buttons")
    binds.add_argument("--dial-button", choices=sorted(winio.BUTTONS),
                       default=defaults.dial_button,
                       help="pressing the dial in (default %(default)s)")

    glow = parser.add_argument_group("glow ring")
    glow.add_argument("--glow", choices=["solid", "breathe", "off"], default=defaults.glow,
                      help="ring pattern (default %(default)s)")
    glow.add_argument("--glow-color", type=_hex_color, default=defaults.glow_color,
                      metavar="RRGGBB", help="ring colour as hex, e.g. ff8800")
    glow.add_argument("--glow-brightness", type=float, default=defaults.glow_brightness,
                      metavar="0-1", help=f"(default {defaults.glow_brightness:g})")
    glow.add_argument("--glow-period", type=float, default=defaults.glow_period,
                      metavar="SECONDS", help=f"breathe cycle (default {defaults.glow_period:g})")

    parser.add_argument("--debug", action="store_true", help="print every decoded event")
    return parser


def _hex_color(text: str) -> tuple[int, int, int]:
    value = text.lstrip("#")
    if len(value) != 6:
        raise argparse.ArgumentTypeError(f"expected six hex digits, got {text!r}")
    try:
        packed = int(value, 16)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not hex: {text!r}") from None
    return (packed >> 16 & 0xFF, packed >> 8 & 0xFF, packed & 0xFF)


def _config_from(args: argparse.Namespace) -> Config:
    return Config(
        deadzone=args.deadzone,
        full_tilt=args.full_tilt,
        speed=args.speed,
        curve=args.curve,
        rate=args.rate,
        scroll=args.scroll,
        invert_scroll=args.invert_scroll,
        invert_x=args.invert_x,
        invert_y=args.invert_y,
        swap_xy=args.swap_xy,
        dial_button=args.dial_button,
        glow=args.glow,
        glow_color=args.glow_color,
        glow_brightness=args.glow_brightness,
        glow_period=args.glow_period,
        debug=args.debug,
    )


def _stop_vendor() -> None:
    """Close Orbital2 Core, which holds the COM port exclusively.

    /F is needed: a polite close puts up the app's own "really quit?" dialog
    and nothing happens. Killing it is safe -- profiles and settings live in
    %APPDATA%\\o2app and are written when they change, not on exit.
    """
    subprocess.run(
        ["taskkill", "/F", "/IM", VENDOR_PROCESS],
        capture_output=True,
        check=False,
    )
    time.sleep(2.0)


def _resolve_port(explicit: str | None) -> str:
    if explicit:
        return explicit
    ports = winio.find_ports()
    if not ports:
        raise SystemExit(
            "No Orbital2 found. Check it is plugged in, or pass --port COMn.\n"
            "Run 'orbital2 ports' to see what was detected."
        )
    return ports[0][0]


def _print_ports() -> int:
    ports = winio.find_ports()
    if not ports:
        print("No Orbital2 detected.")
        return 1
    for name, label in ports:
        print(f"{name}\t{label}")
    return 0


def _probe(port: str, config: Config) -> None:
    """Print what the device sends. Injects no input, so it is safe to run
    while you work out orientation and calibration."""
    print(f"Probing {port}. Move the stick, turn and press the dial, touch the ring.")
    print("Ctrl+C to stop.\n")
    engine_box = {}

    def show(event) -> None:
        if isinstance(event, protocol.Joystick):
            print(f"\rjoystick x={event.x:+5d} y={event.y:+5d}   ", end="", flush=True)
            engine_box["peak"] = max(engine_box.get("peak", 0.0),
                                     (event.x**2 + event.y**2) ** 0.5)
        else:
            print(f"\r{event}" + " " * 20)

    probe_config = dataclasses.replace(config, dry_run=True)
    try:
        run(port, probe_config, on_event=show)
    except KeyboardInterrupt:
        pass
    finally:
        peak = engine_box.get("peak")
        if peak:
            print(f"\n\nPeak tilt magnitude seen: {peak:.0f}")
            print(f"If you tilted fully in every direction, use --full-tilt {peak:.0f}")


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.mode == "ports":
        return _print_ports()

    if args.stop_vendor:
        _stop_vendor()

    winio.set_dpi_aware()
    port = _resolve_port(args.port)
    config = _config_from(args)

    try:
        if args.mode == "probe":
            _probe(port, config)
            return 0

        on_event = print if config.debug else None
        winio.begin_timer_precision()
        print(f"orbital2 on {port}. Ctrl+C to stop.")
        try:
            while True:
                try:
                    run(port, config, on_event=on_event)
                except OSError as exc:
                    if isinstance(exc, winio.PortBusy):
                        raise
                    print(f"Device lost ({exc}); reconnecting...", file=sys.stderr)
                    time.sleep(2.0)
                    port = _resolve_port(args.port)
        finally:
            winio.end_timer_precision()
    except winio.PortBusy as exc:
        print(exc, file=sys.stderr)
        print("Tip: --stop-vendor closes it for you.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
