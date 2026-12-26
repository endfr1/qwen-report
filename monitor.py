"""System-wide resource sampling. Unavailable counters remain null."""
import ctypes
import os
import subprocess
import threading
from pathlib import Path

latest = dict(cpu=None, ram=None, ram_total=None, gpu=None, vram=None, vram_total=None)
previous = None


def resources():
    if os.name == "nt":
        kernel = ctypes.windll.kernel32
        idle, system, user = (ctypes.c_ulonglong() for _ in range(3))
        if not kernel.GetSystemTimes(*map(ctypes.byref, (idle, system, user))):
            raise OSError()
        memory = (ctypes.c_ulonglong * 8)()
        memory[0] = 64
        if not kernel.GlobalMemoryStatusEx(ctypes.byref(memory)):
            raise OSError()
        return idle.value, system.value + user.value, memory[1], memory[2]
    counters = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    ram = {line.split(":")[0]:int(line.split()[1])*1024 for line in Path("/proc/meminfo").read_text().splitlines()}
    return counters[3]+counters[4], sum(counters), ram["MemTotal"], ram["MemAvailable"]


def sample():
    global previous
    result = dict.fromkeys(latest)
    try:
        idle, total, capacity, available = resources()
        if previous and total > previous[1]:
            result["cpu"] = round(100*(1-(idle-previous[0])/(total-previous[1])),1)
        previous = idle, total
        result.update(ram=(capacity-available)//1048576, ram_total=capacity//1048576)
    except (OSError, KeyError, ValueError):
        pass
    try:
        values = subprocess.check_output(["nvidia-smi","--id=0",
            "--query-gpu=utilization.gpu,memory.used,memory.total","--format=csv,noheader,nounits"],
            timeout=3, text=True, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        gpu, used, total = map(int, values.strip().split(","))
        result.update(gpu=gpu, vram=used, vram_total=total)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    latest.update(result)
    return result


def watch(done, records):
    while True:
        records.append(sample())
        if done.wait(1):
            return


def monitor(records):
    done = threading.Event()
    thread = threading.Thread(target=watch, args=(done,records),daemon=True)
    thread.start()
    return done, thread
