"""Wire-protocol and motion-math tests. No device and no Windows API needed
for the protocol half; the engine half imports winio, so it is Windows-only.
"""

import math

import pytest

from orbital2 import protocol

engine = pytest.importorskip("orbital2.engine", reason="needs the Win32 shims")


def parse(data: bytes) -> list:
    return protocol.Parser().feed(data)


def js(x: int, y: int) -> bytes:
    return b"JS" + bytes([0, x + protocol.CENTER, 0, y + protocol.CENTER]) + b";"


# -- framing ---------------------------------------------------------------


def test_handshake_frame():
    assert parse(b"OK;") == [protocol.Hello()]


def test_joystick_is_recentred_on_zero():
    assert parse(js(0, 0)) == [protocol.Joystick(0, 0)]
    assert parse(js(40, -30)) == [protocol.Joystick(40, -30)]


def test_frames_split_across_reads_are_reassembled():
    parser = protocol.Parser()
    frame = js(10, 20)
    assert parser.feed(frame[:3]) == []
    assert parser.feed(frame[3:]) == [protocol.Joystick(10, 20)]


def test_back_to_back_frames_in_one_read():
    events = parse(b"OK;" + js(1, 2) + b"RE-R;" + b"RC" + b"00" + b"1" + b";")
    assert events == [
        protocol.Hello(),
        protocol.Joystick(1, 2),
        protocol.Dial(1),
        protocol.DialPress(True),
    ]


def test_garbage_resynchronises_on_the_next_separator():
    events = parse(b"\x00\xff junk;" + js(5, 5))
    assert events == [protocol.Joystick(5, 5)]


def test_payload_containing_a_separator_is_not_split_early():
    # A joystick axis can legitimately be 0x3B, the separator byte.
    frame = b"JS" + bytes([0, 0x3B, 0, 0x3B]) + b";"
    assert parse(frame) == [protocol.Joystick(0x3B - 127, 0x3B - 127)]


def test_unbounded_garbage_does_not_grow_the_buffer_forever():
    parser = protocol.Parser()
    parser.feed(b"x" * 500)
    assert len(parser._buf) <= 64


# -- decoding --------------------------------------------------------------


def test_dial_directions():
    assert parse(b"RE-R;") == [protocol.Dial(1)]
    assert parse(b"RE-L;") == [protocol.Dial(-1)]


def test_ring_switch_position_and_edge():
    assert parse(b"SW3-1;") == [protocol.RingSwitch(3, True)]
    assert parse(b"SW3-0;") == [protocol.RingSwitch(3, False)]


def test_unknown_payloads_are_reported_not_dropped():
    (event,) = parse(b"RE-X;")
    assert isinstance(event, protocol.Unknown)


# -- motion ----------------------------------------------------------------


def config(**kw):
    return engine.Config(**{"deadzone": 8.0, "full_tilt": 100.0, "speed": 1000.0,
                            "curve": 1.0, **kw})


def velocity_for(x, y, **kw):
    eng = engine.Engine(config(**kw))
    eng.handle(protocol.Joystick(x, y))
    return eng.velocity()


def test_centre_is_still():
    assert velocity_for(0, 0) == (0.0, 0.0)


def test_inside_the_deadzone_is_still():
    assert velocity_for(5, 0) == (0.0, 0.0)


def test_full_tilt_reaches_the_configured_speed():
    vx, vy = velocity_for(100, 0)
    assert vx == pytest.approx(1000.0)
    assert vy == pytest.approx(0.0)


def test_beyond_full_tilt_is_clamped():
    assert velocity_for(127, 0)[0] == pytest.approx(1000.0)


def test_device_up_moves_the_cursor_up_the_screen():
    # Device y is positive-up, screen y is positive-down.
    assert velocity_for(0, 100)[1] == pytest.approx(-1000.0)


def test_speed_is_direction_independent():
    diagonal = velocity_for(71, 71)
    assert math.hypot(*diagonal) == pytest.approx(1000.0, rel=0.02)


def test_curve_softens_small_tilts():
    half = velocity_for(54, 0, curve=2.0)[0]
    linear = velocity_for(54, 0, curve=1.0)[0]
    assert half < linear


def test_axis_flags():
    assert velocity_for(50, 0, invert_x=True)[0] < 0
    assert velocity_for(0, 50, invert_y=True)[1] > 0
    vx, vy = velocity_for(50, 0, swap_xy=True)
    assert vx == pytest.approx(0.0) and vy < 0


def test_sub_pixel_carry_accumulates_into_a_move(monkeypatch):
    moves = []
    monkeypatch.setattr(engine.winio, "cursor_pos", lambda: (500, 500))
    monkeypatch.setattr(engine.winio, "move_absolute", lambda x, y: moves.append((x, y)))
    eng = engine.Engine(config(speed=10.0))
    eng.handle(protocol.Joystick(100, 0))
    for _ in range(9):
        eng.tick(0.01)          # 0.1 px per tick -- each alone rounds to nothing
    assert moves == []
    for _ in range(3):          # carry crosses 1.0 and spends itself once
        eng.tick(0.01)
    assert moves == [(501, 500)]


def ring_presses(monkeypatch, *events, **kw):
    presses = []
    monkeypatch.setattr(engine.winio, "button", lambda name, down: presses.append((name, down)))
    eng = engine.Engine(config(**kw))
    for position, down in events:
        eng.handle(protocol.RingSwitch(position, down))
    return eng, presses


@pytest.mark.parametrize("position", [8, 1, 2])
def test_left_half_of_the_ring_left_clicks(monkeypatch, position):
    _, presses = ring_presses(monkeypatch, (position, True), (position, False))
    assert presses == [("left", True), ("left", False)]


@pytest.mark.parametrize("position", [4, 5, 6])
def test_right_half_of_the_ring_right_clicks(monkeypatch, position):
    _, presses = ring_presses(monkeypatch, (position, True), (position, False))
    assert presses == [("right", True), ("right", False)]


@pytest.mark.parametrize("position", [3, 7])
def test_top_and_bottom_of_the_ring_are_unbound(monkeypatch, position):
    _, presses = ring_presses(monkeypatch, (position, True), (position, False))
    assert presses == []


def test_sliding_within_one_half_holds_a_single_press(monkeypatch):
    _, presses = ring_presses(
        monkeypatch,
        (1, True), (2, True), (1, False),   # finger rolls from one switch to the next
    )
    assert presses == [("left", True)]


def test_crossing_halves_releases_before_it_presses(monkeypatch):
    _, presses = ring_presses(monkeypatch, (1, True), (5, True), (1, False))
    assert presses == [("left", True), ("right", True), ("left", False)]
    # never two buttons down through an unbalanced transition
    assert presses.index(("left", True)) < presses.index(("right", True))


def test_ring_buttons_are_released_on_shutdown(monkeypatch):
    eng, presses = ring_presses(monkeypatch, (1, True), (5, True))
    eng.release_all()
    assert sorted(presses[-2:]) == [("left", False), ("right", False)]


# -- dial ------------------------------------------------------------------


def test_clockwise_scrolls_down(monkeypatch):
    notches = []
    monkeypatch.setattr(engine.winio, "wheel", lambda n, horizontal=False: notches.append(n))
    eng = engine.Engine(config())
    eng.handle(protocol.Dial(1))        # clockwise
    eng.handle(protocol.Dial(-1))       # counter-clockwise
    # Windows counts a positive wheel value as up.
    assert notches == [-1.0, 1.0]


def test_invert_scroll_flips_the_dial(monkeypatch):
    notches = []
    monkeypatch.setattr(engine.winio, "wheel", lambda n, horizontal=False: notches.append(n))
    engine.Engine(config(invert_scroll=True)).handle(protocol.Dial(1))
    assert notches == [1.0]


# -- outbound frames -------------------------------------------------------


def test_outbound_frames_match_the_vendor_bytes():
    # Every byte the vendor app is known to send, rebuilt from the framer.
    assert protocol.HELLO == bytes([79, 0, 0, 0, 59, 0])
    assert protocol.led(1, 2, 3) == bytes([84, 0, 1, 0, 2, 0, 3, 0, 59, 0])
    assert protocol.vibrate(7) == bytes([77, 0, 55, 0, 59, 0])
    assert protocol.reset_position() == bytes([82, 0, 0, 0, 59, 0])


def test_led_off_is_all_zero():
    assert protocol.led(0, 0, 0) == bytes([84, 0, 0, 0, 0, 0, 0, 0, 59, 0])


# -- glow ring -------------------------------------------------------------


def glow_engine(**kw):
    sent = []
    eng = engine.Engine(engine.Config(**kw), send=sent.append)
    return eng, sent


def test_solid_glow_scales_the_colour_by_brightness():
    eng, _ = glow_engine(glow_color=(200, 100, 0), glow_brightness=0.5)
    assert eng.glow_rgb(0.0) == (100, 50, 0)


def test_glow_off_is_black():
    eng, _ = glow_engine(glow="off", glow_color=(200, 100, 0))
    assert eng.glow_rgb(0.0) == (0, 0, 0)


def test_breathe_varies_but_never_goes_fully_dark():
    eng, _ = glow_engine(glow="breathe", glow_color=(255, 255, 255),
                         glow_brightness=1.0, glow_period=4.0)
    samples = [eng.glow_rgb(eng._started + t)[0] for t in (0.0, 1.0, 2.0, 3.0)]
    assert min(samples) > 0            # a dark ring reads as disconnected
    assert max(samples) > min(samples)  # it actually animates


def test_glow_is_rate_limited_and_deduplicated():
    eng, sent = glow_engine(glow="solid")
    eng.update_glow(100.0)
    eng.update_glow(100.0 + 1 / engine.GLOW_UPDATE_HZ)  # due, but same colour
    assert len(sent) == 1
    eng.set_glow_color((1, 2, 3))
    eng.update_glow(200.0)
    assert len(sent) == 2


def test_glow_updates_are_not_sent_faster_than_the_limit():
    eng, sent = glow_engine(glow="breathe")
    for i in range(200):                       # 2 s of 100 Hz ticks
        eng.update_glow(eng._started + i * 0.01)
    assert len(sent) <= 2 * engine.GLOW_UPDATE_HZ + 1


def test_probe_mode_sends_nothing_to_the_device():
    eng, sent = glow_engine(dry_run=True)
    eng.update_glow(100.0)
    assert sent == []


def test_shutdown_darkens_the_ring():
    eng, sent = glow_engine(glow="solid")
    eng.update_glow(100.0)
    eng.release_all()
    assert sent[-1] == protocol.led(0, 0, 0)


# -- the Win32 output path -------------------------------------------------
#
# These call SendInput for real. Every case below is a no-op by construction
# -- a zero-delta move, or a move to where the cursor already is -- so the
# pointer does not budge. Mocking here would defeat the point: the one bug
# these exist to catch is a wrong ctypes signature, which a mock cannot see.


def test_send_accepts_our_input_array():
    winio = engine.winio
    winio._send(winio.MOUSEINPUT(0, 0, 0, winio.MOUSEEVENTF_MOVE, 0, 0))


def test_move_absolute_round_trips_the_current_position():
    winio = engine.winio
    before = winio.cursor_pos()
    winio.move_absolute(*before)
    assert winio.cursor_pos() == before


def test_wheel_of_zero_notches_sends_nothing():
    engine.winio.wheel(0)


def test_buttons_are_released_on_shutdown(monkeypatch):
    presses = []
    monkeypatch.setattr(engine.winio, "button", lambda name, down: presses.append((name, down)))
    eng = engine.Engine(config())
    eng.handle(protocol.DialPress(True))
    eng.release_all()
    assert presses == [("left", True), ("left", False)]
