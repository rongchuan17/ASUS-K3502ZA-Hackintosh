"""Observe AppleACPIButton while the computer is awake."""

from datetime import datetime
from pathlib import Path
import re
import subprocess
import tempfile
import time


def read_button():
    result = subprocess.check_output(
        ["/usr/sbin/ioreg", "-l", "-w0", "-r", "-c", "AppleACPIButton", "-d", "1"],
        text=True, timeout=3,
    )
    devices = [
        device for device in result.split("+-o AppleACPIButton ")
        if re.search(r'"IONameMatched" = "PNP0C0C"', device)
    ]
    if len(devices) != 1:
        raise RuntimeError("未找到唯一的 AppleACPIButton 电源键计数器")
    counters = dict(re.findall(r'"(ButtonEvents|ButtonDownMS)" = (\d+)', devices[0]))
    if "ButtonEvents" not in counters or "ButtonDownMS" not in counters:
        raise RuntimeError("AppleACPIButton 未公布电源键计数或时长")
    return int(counters["ButtonEvents"]), int(counters["ButtonDownMS"])


def main():
    baseline = read_button()
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", prefix="s0ix-awake-power-button.",
        dir=Path.home() / "Desktop", delete=False,
    ) as log:
        def record(message):
            print(message, flush=True)
            print(f"{datetime.now().astimezone().isoformat(timespec='milliseconds')} {message}",
                  file=log, flush=True)

        record(f"采集文件 {log.name}")
        previous = baseline
        for seconds, prompt in (
            (4, "先不碰电源键。"),
            (7, "现在短按一次电源键，立刻松开。"),
            (7, "现在按住电源键约 1.5 秒后松开。"),
        ):
            record(prompt)
            record(f"阶段起始 ButtonEvents={previous[0]} ButtonDownMS={previous[1]}")
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                state = read_button()
                if state != previous:
                    record(f"读回变化 ButtonEvents={state[0]} ButtonDownMS={state[1]}")
                    previous = state
                time.sleep(0.10)
            record(f"阶段结束 ButtonEvents={previous[0]} ButtonDownMS={previous[1]}")


if __name__ == "__main__":
    main()
