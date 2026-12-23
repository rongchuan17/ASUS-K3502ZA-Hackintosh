"""Temporarily switch the internal display to its 60 Hz mode."""

import argparse
import time
from ctypes import CDLL, c_bool, c_double, c_int32, c_long, c_uint32, c_void_p


def bind(library, name, result, *arguments):
    function = getattr(library, name)
    function.argtypes = arguments
    function.restype = result
    return function


class Display:
    def __init__(self):
        cg = CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cf = CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        self.identifier = bind(cg, "CGMainDisplayID", c_uint32)()
        self.current = bind(cg, "CGDisplayCopyDisplayMode", c_void_p, c_uint32)
        self.available = bind(cg, "CGDisplayCopyAllDisplayModes", c_void_p, c_uint32, c_void_p)
        self.set = bind(cg, "CGDisplaySetDisplayMode", c_int32, c_uint32, c_void_p, c_void_p)
        self.builtin = bind(cg, "CGDisplayIsBuiltin", c_bool, c_uint32)
        self.count = bind(cf, "CFArrayGetCount", c_long, c_void_p)
        self.entry = bind(cf, "CFArrayGetValueAtIndex", c_void_p, c_void_p, c_long)
        self.release = bind(cf, "CFRelease", None, c_void_p)
        self.mode_id = bind(cg, "CGDisplayModeGetIODisplayModeID", c_uint32, c_void_p)
        self.refresh = bind(cg, "CGDisplayModeGetRefreshRate", c_double, c_void_p)
        self.logical_size = tuple(bind(cg, name, c_long, c_void_p) for name in
                                  ("CGDisplayModeGetWidth", "CGDisplayModeGetHeight"))
        self.pixel_size = tuple(bind(cg, name, c_long, c_void_p) for name in
                                ("CGDisplayModeGetPixelWidth", "CGDisplayModeGetPixelHeight"))

    def description(self, mode):
        pixels = tuple(axis(mode) for axis in self.pixel_size)
        logical = tuple(axis(mode) for axis in self.logical_size)
        return f"id=0x{self.mode_id(mode):08x} pixels={pixels} logical={logical} hz={self.refresh(mode):.2f}"

    def report_current(self, label):
        mode = self.current(self.identifier)
        try:
            print(label, self.description(mode) if mode else "unavailable", flush=True)
        finally:
            if mode:
                self.release(mode)


def run_probe(display, check_only, pause=time.sleep):
    identifier = display.identifier
    if not identifier or not display.builtin(identifier):
        raise RuntimeError("主显示器不是内屏")
    original = display.current(identifier)
    modes = display.available(identifier, None)
    try:
        if not original or not modes:
            raise RuntimeError("CoreGraphics 无法读取内屏模式")
        native_pixels = (2880, 1620)
        if (tuple(axis(original) for axis in display.pixel_size) != native_pixels
                or not 119 <= display.refresh(original) <= 121):
            raise RuntimeError("当前内屏模式并非 2880×1620、120 Hz")
        alternatives = [display.entry(modes, index) for index in range(display.count(modes))]
        alternatives = [mode for mode in alternatives if mode
                        and tuple(axis(mode) for axis in display.pixel_size) == native_pixels
                        and 59 <= display.refresh(mode) <= 61]
        if not alternatives:
            raise RuntimeError("没有原生分辨率的 60 Hz 模式")
        original_size = tuple(axis(original) for axis in display.logical_size)
        target = min(alternatives, key=lambda mode: tuple(axis(mode) for axis in display.logical_size) != original_size)
        print("original:", display.description(original), flush=True)
        print("alternate:", display.description(target), flush=True)
        if check_only:
            return
        switch_result = restore_result = None
        try:
            switch_result = display.set(identifier, target, None)
            print(f"switch to 60 Hz: CGError={switch_result}", flush=True)
            display.report_current("60 Hz readback:")
            if switch_result == 0:
                pause(8)
        finally:
            restore_result = display.set(identifier, original, None)
            print(f"restore original: CGError={restore_result}", flush=True)
            display.report_current("restored readback:")
        if switch_result or restore_result:
            raise RuntimeError("刷新率切换或恢复失败，详见 CoreGraphics 返回值")
    finally:
        if modes:
            display.release(modes)
        if original:
            display.release(original)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "cycle"))
    args = parser.parse_args()
    try:
        run_probe(Display(), check_only=args.action == "check")
    except RuntimeError as error:
        parser.exit(1, f"{error}\n")
