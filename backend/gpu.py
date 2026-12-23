"""Optional, read-only Windows PDH telemetry scoped to the Lc0 subprocess."""

import ctypes as ct
import sys
from ctypes import wintypes as win


class Value(ct.Structure):
    _fields_ = [("status", win.DWORD), ("percent", ct.c_double)]


class Item(ct.Structure):
    _fields_ = [("name", ct.c_wchar_p), ("value", Value)]


def active(samples, pid):
    # Only an observed compute engine qualifies. Ignore copy/display activity.
    return [
        name
        for name, percent in samples
        if name.startswith(f"pid_{pid}_") and "_engtype_compute" in name.lower() and percent > 0
    ]


class Monitor:
    def __init__(self, pid):
        self.pid = pid
        self.query = win.HANDLE()
        self.counter = win.HANDLE()
        self.ready = False
        if sys.platform != "win32":
            return
        try:
            self.lib = ct.WinDLL("pdh.dll", winmode=0x800)
            if self.lib.PdhOpenQueryW(None, 0, ct.byref(self.query)):
                return
            path = r"\GPU Engine(*)\Utilization Percentage"
            if self.lib.PdhAddEnglishCounterW(self.query, path, 0, ct.byref(self.counter)):
                return
            self.ready = self.lib.PdhCollectQueryData(self.query) == 0
        except (OSError, AttributeError):
            self.close()

    def sample(self):
        if not self.ready:
            return []
        try:
            if self.lib.PdhCollectQueryData(self.query):
                return []
            size, n = win.DWORD(), win.DWORD()

            def read(buf):
                return self.lib.PdhGetFormattedCounterArrayW(
                    self.counter, 0x200, ct.byref(size), ct.byref(n), buf
                )

            read(None)
            if not 0 < size.value <= 4194304:
                return []
            buf = ct.create_string_buffer(size.value)
            if read(buf) or n.value * ct.sizeof(Item) > len(buf):
                return []
            items = (Item * n.value).from_buffer(buf)
            return active(
                [(i.name, i.value.percent) for i in items if i.name and i.value.status in (0, 1)],
                self.pid,
            )
        except (OSError, AttributeError):
            return []

    def close(self):
        if self.query:
            self.lib.PdhCloseQuery(self.query)
            self.query = win.HANDLE()
        self.ready = False
