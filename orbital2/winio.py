"""Thin ctypes shims over the two Win32 surfaces this driver needs.

In:  a CP210x virtual COM port (CreateFile / SetCommState / ReadFile).
Out: synthetic mouse input (SendInput).

Both are platform features, so there is no third-party dependency here --
no pyserial, no pynput.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import winreg

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
winmm = ctypes.WinDLL("winmm", use_last_error=True)

# --------------------------------------------------------------------------
# Port discovery
# --------------------------------------------------------------------------

# The Orbital2 (standard model) is a Silicon Labs CP2103 USB-UART bridge.
# The two 0x3525 ids are the Entry / Light models, taken from the vendor
# app's own device table -- untested here, nobody has one plugged in.
KNOWN_DEVICES = {
    ("10C4", "EA60"): "Orbital2 (standard)",
    ("3525", "0001"): "Orbital2 Entry",
    ("3525", "0002"): "Orbital2 Light",
}

_ENUM_USB = r"SYSTEM\CurrentControlSet\Enum\USB"


def find_ports() -> list[tuple[str, str]]:
    """Return [(port_name, description)] for every attached Orbital2.

    Walks the PnP enumerator in the registry, which is where Windows records
    the COM port name assigned to each USB serial device.
    """
    found: list[tuple[str, str]] = []
    try:
        usb = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _ENUM_USB)
    except OSError:
        return found
    with usb:
        for (vid, pid), label in KNOWN_DEVICES.items():
            try:
                dev = winreg.OpenKey(usb, "VID_" + vid + "&PID_" + pid)
            except OSError:
                continue
            with dev:
                for i in range(winreg.QueryInfoKey(dev)[0]):
                    try:
                        sub = winreg.EnumKey(dev, i) + r"\Device Parameters"
                        with winreg.OpenKey(dev, sub) as params:
                            found.append((winreg.QueryValueEx(params, "PortName")[0], label))
                    except OSError:
                        continue
    return found


# --------------------------------------------------------------------------
# Serial port
# --------------------------------------------------------------------------

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
MAXDWORD = 0xFFFFFFFF
ERROR_ACCESS_DENIED = 5
ERROR_FILE_NOT_FOUND = 2

EVENPARITY = 2
ONESTOPBIT = 0
PURGE_RXCLEAR = 0x0008
PURGE_TXCLEAR = 0x0004


class DCB(ctypes.Structure):
    _fields_ = [
        ("DCBlength", w.DWORD),
        ("BaudRate", w.DWORD),
        ("_flags", w.DWORD),
        ("wReserved", w.WORD),
        ("XonLim", w.WORD),
        ("XoffLim", w.WORD),
        ("ByteSize", w.BYTE),
        ("Parity", w.BYTE),
        ("StopBits", w.BYTE),
        ("XonChar", ctypes.c_char),
        ("XoffChar", ctypes.c_char),
        ("ErrorChar", ctypes.c_char),
        ("EofChar", ctypes.c_char),
        ("EvtChar", ctypes.c_char),
        ("wReserved1", w.WORD),
    ]


class COMMTIMEOUTS(ctypes.Structure):
    _fields_ = [
        ("ReadIntervalTimeout", w.DWORD),
        ("ReadTotalTimeoutMultiplier", w.DWORD),
        ("ReadTotalTimeoutConstant", w.DWORD),
        ("WriteTotalTimeoutMultiplier", w.DWORD),
        ("WriteTotalTimeoutConstant", w.DWORD),
    ]


# Prototypes are not optional here. Without an explicit restype, ctypes
# assumes a C int, which truncates a 64-bit HANDLE to 32 bits: CreateFileW
# then appears to succeed and every later call fails with "invalid handle".
kernel32.CreateFileW.restype = w.HANDLE
kernel32.CreateFileW.argtypes = [
    w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE,
]
kernel32.CloseHandle.argtypes = [w.HANDLE]
kernel32.GetCommState.argtypes = [w.HANDLE, ctypes.POINTER(DCB)]
kernel32.SetCommState.argtypes = [w.HANDLE, ctypes.POINTER(DCB)]
kernel32.SetCommTimeouts.argtypes = [w.HANDLE, ctypes.POINTER(COMMTIMEOUTS)]
kernel32.PurgeComm.argtypes = [w.HANDLE, w.DWORD]
kernel32.ReadFile.argtypes = [
    w.HANDLE, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p,
]
kernel32.WriteFile.argtypes = [
    w.HANDLE, w.LPCVOID, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p,
]


class PortBusy(OSError):
    """The port exists but another process already has it open."""


class SerialPort:
    """Reader for one COM port, configured 9600 8E1.

    Those line settings are the Orbital2's, lifted from the vendor app.
    """

    def __init__(self, name: str, baud: int = 9600, read_timeout_ms: int = 50):
        path = name if name.startswith("\\\\") else "\\\\.\\" + name
        self.name = name
        self.handle = kernel32.CreateFileW(
            path,
            GENERIC_READ | GENERIC_WRITE,
            0,
            None,
            OPEN_EXISTING,
            FILE_ATTRIBUTE_NORMAL,
            None,
        )
        if self.handle == INVALID_HANDLE_VALUE:
            err = ctypes.get_last_error()
            if err == ERROR_ACCESS_DENIED:
                raise PortBusy(
                    name + " is already open in another process -- almost certainly "
                    "Orbital2 Core. Quit it from the tray and try again."
                )
            if err == ERROR_FILE_NOT_FOUND:
                raise OSError(name + " does not exist (device unplugged?)")
            raise ctypes.WinError(err)

        dcb = DCB()
        dcb.DCBlength = ctypes.sizeof(DCB)
        if not kernel32.GetCommState(self.handle, ctypes.byref(dcb)):
            err = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(err)
        dcb.BaudRate = baud
        dcb.ByteSize = 8
        dcb.Parity = EVENPARITY
        dcb.StopBits = ONESTOPBIT
        # fBinary (bit 0) | fDtrControl=ENABLE (bits 4-5) | fRtsControl=ENABLE (bits 12-13).
        # Parity *checking* (fParity, bit 1) stays off so a stray parity error
        # cannot silently swallow a byte mid-frame.
        dcb._flags = 0x1 | (1 << 4) | (1 << 12)
        if not kernel32.SetCommState(self.handle, ctypes.byref(dcb)):
            err = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(err)

        # Return whatever has already arrived; wait at most read_timeout_ms for
        # the first byte. Keeps the reader thread off the CPU when the stick is
        # still, without ever blocking forever on an unplugged device.
        timeouts = COMMTIMEOUTS(MAXDWORD, MAXDWORD, read_timeout_ms, 0, 0)
        kernel32.SetCommTimeouts(self.handle, ctypes.byref(timeouts))
        kernel32.PurgeComm(self.handle, PURGE_RXCLEAR | PURGE_TXCLEAR)

    def read(self, n: int = 256) -> bytes:
        buf = ctypes.create_string_buffer(n)
        got = w.DWORD(0)
        if not kernel32.ReadFile(self.handle, buf, n, ctypes.byref(got), None):
            raise ctypes.WinError(ctypes.get_last_error())
        return buf.raw[: got.value]

    def write(self, data: bytes) -> None:
        got = w.DWORD(0)
        if not kernel32.WriteFile(self.handle, data, len(data), ctypes.byref(got), None):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self) -> None:
        if getattr(self, "handle", None) not in (None, INVALID_HANDLE_VALUE):
            kernel32.CloseHandle(self.handle)
            self.handle = INVALID_HANDLE_VALUE

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# --------------------------------------------------------------------------
# Synthetic mouse input
# --------------------------------------------------------------------------

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
WHEEL_DELTA = 120

BUTTONS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", w.LONG),
        ("dy", w.LONG),
        ("mouseData", w.DWORD),
        ("dwFlags", w.DWORD),
        ("time", w.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", w.DWORD), ("u", _InputUnion)]


user32.SendInput.restype = w.UINT
user32.SendInput.argtypes = [w.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.GetCursorPos.argtypes = [ctypes.POINTER(w.POINT)]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int


def set_dpi_aware() -> None:
    """Without this, GetCursorPos is virtualised on a scaled display and the
    cursor lands somewhere other than where we aimed."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    except (AttributeError, OSError):
        try:
            user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def begin_timer_precision() -> None:
    """Raise the system timer resolution to 1 ms so a ~120 Hz tick is not
    quantised to Windows' default ~15.6 ms, which reads as a stuttering cursor."""
    winmm.timeBeginPeriod(1)


def end_timer_precision() -> None:
    winmm.timeEndPeriod(1)


def virtual_screen() -> tuple[int, int, int, int]:
    metric = user32.GetSystemMetrics
    return (
        metric(SM_XVIRTUALSCREEN),
        metric(SM_YVIRTUALSCREEN),
        metric(SM_CXVIRTUALSCREEN),
        metric(SM_CYVIRTUALSCREEN),
    )


def cursor_pos() -> tuple[int, int]:
    point = w.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    return int(point.x), int(point.y)


def _send(*events: MOUSEINPUT) -> None:
    count = len(events)
    arr = (INPUT * count)()
    for i, mi in enumerate(events):
        arr[i].type = INPUT_MOUSE
        arr[i].mi = mi
    # Pass the array itself, not byref(arr): ctypes decays an INPUT array to
    # POINTER(INPUT), but byref() of one is an LP_INPUT_Array and is rejected.
    user32.SendInput(count, arr, ctypes.sizeof(INPUT))


def move_absolute(x: int, y: int) -> None:
    """Place the cursor at virtual-desktop pixel (x, y).

    Absolute rather than relative on purpose: relative moves are put through
    the system pointer-acceleration curve, which turns a steady joystick tilt
    into a non-linear drift. Absolute bypasses it.
    """
    vx, vy, vw, vh = virtual_screen()
    if vw < 2 or vh < 2:
        return
    ax = round((x - vx) * 65535 / (vw - 1))
    ay = round((y - vy) * 65535 / (vh - 1))
    flags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK
    _send(MOUSEINPUT(ax, ay, 0, flags, 0, 0))


def button(name: str, down: bool) -> None:
    flags = BUTTONS[name][0 if down else 1]
    _send(MOUSEINPUT(0, 0, 0, flags, 0, 0))


def wheel(notches: float, horizontal: bool = False) -> None:
    data = int(round(notches * WHEEL_DELTA))
    if not data:
        return
    flags = MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL
    _send(MOUSEINPUT(0, 0, ctypes.c_uint32(data).value, flags, 0, 0))
