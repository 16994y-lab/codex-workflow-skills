"""Read-only local resource inventory. No ML imports, training or installation."""
import argparse
import csv
import ctypes
import importlib.metadata
import io
import json
import math
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys


def memory_mib(value):
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) and number >= 0 else None


def query_gpu(runner=subprocess.run, finder=shutil.which):
    try:
        executable = finder("nvidia-smi")
        if not executable:
            return {"status": "unavailable", "reason": "nvidia-smi not found", "devices": None}
        result = runner(
            [executable, "--query-gpu=name,memory.total,memory.free,driver_version",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=False,
        )
        if result.returncode:
            return {"status": "error", "reason": "nvidia-smi failed", "devices": None}
        devices = []
        for row in csv.reader(io.StringIO(result.stdout), strict=True, skipinitialspace=True):
            if not row:
                continue
            if len(row) != 4:
                raise ValueError("unexpected GPU fields")
            name, total, free, driver = (v.strip() for v in row)
            devices.append({"name": name, "total_mib": memory_mib(total),
                            "free_mib": memory_mib(free), "driver": driver})
        return {"status": "ok" if devices else "unknown", "devices": devices or None}
    except (OSError, ValueError, csv.Error, subprocess.TimeoutExpired) as exc:
        return {"status": "error", "reason": type(exc).__name__, "devices": None}


def memory_bytes():
    try:
        if platform.system() == "Windows":
            class MemoryStatus(ctypes.Structure):
                _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
                    (name, ctypes.c_uint64) for name in
                    ("total", "available", "page_total", "page_available",
                     "virtual_total", "virtual_available", "extended")]
            state = MemoryStatus()
            state.length = ctypes.sizeof(state)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
                raise OSError("memory query failed")
            return {"total": state.total, "available": state.available}
        size = os.sysconf("SC_PAGE_SIZE")
        pages = os.sysconf("SC_PHYS_PAGES")
        if size <= 0 or pages <= 0:
            raise ValueError("unknown physical memory")
        try:
            free_pages = os.sysconf("SC_AVPHYS_PAGES")
            available = size * free_pages if free_pages >= 0 else None
        except (OSError, ValueError):
            available = None
        return {"total": size * pages, "available": available}
    except (OSError, ValueError, AttributeError):
        return {"total": None, "available": None}


def decode_power(ac, flag, percent, seconds, saver):
    present = None if flag == 255 else not bool(flag & 128)
    return {
        "status": "ok", "ac_connected": {0: False, 1: True}.get(ac),
        "battery_present": present,
        "battery_percent": percent if present is not False and 0 <= percent <= 100 else None,
        "charging": bool(flag & 8) if present is True else None,
        "battery_low": bool(flag & 6) if present is True else None,
        "remaining_seconds": seconds if present is True and seconds != 0xffffffff else None,
        "battery_saver": {0: False, 1: True}.get(saver),
    }


def query_power():
    unknown = {"status": "unknown", "ac_connected": None, "battery_present": None,
               "battery_percent": None, "charging": None, "battery_low": None,
               "remaining_seconds": None, "battery_saver": None}
    if platform.system() != "Windows":
        return {**unknown, "reason": "No power probe implemented for this platform"}
    try:
        class PowerStatus(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ubyte) for name in ("ac", "flag", "percent", "saver")] + [
                (name, ctypes.c_uint32) for name in ("seconds", "full_seconds")]
        state = PowerStatus()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(state)):
            raise OSError("power query failed")
        return decode_power(state.ac, state.flag, state.percent, state.seconds, state.saver)
    except (OSError, AttributeError):
        return {**unknown, "reason": "Power query unavailable"}


def collect(disk_path, gpu_query=query_gpu, power_query=query_power, *, include_paths=False):
    name = os.fspath(disk_path).replace("\\", "/")
    if not name or name.startswith("//") or "://" in os.path.splitdrive(name)[1]:
        raise ValueError("local directory required")
    target = Path(disk_path).resolve(strict=True)
    if not target.is_dir():
        raise ValueError("disk-path must be an existing directory")
    disk = shutil.disk_usage(target)
    versions = {}
    for package in ("torch", "numpy", "Pillow", "tensorflow", "jax"):
        try:
            versions[package] = importlib.metadata.version(package)
        except (importlib.metadata.PackageNotFoundError, OSError, ValueError, KeyError):
            versions[package] = None
    return {
        "schema_version": 1,
        "mode": "read-only-inventory-not-benchmark",
        "system": platform.system(), "machine": platform.machine(),
        "python_version": platform.python_version(),
        "python_executable": sys.executable if include_paths else None,
        "logical_cpu_count": os.cpu_count(), "memory_bytes": memory_bytes(),
        "disk_bytes": {"path": str(target) if include_paths else None,
                       "total": disk.total, "free": disk.free},
        "installed_packages": versions, "nvidia_gpu": gpu_query(),
        "power": power_query(),
        "workload_fit": "unknown: requires authorized workload-specific benchmark",
        "cloud_quota": "not_checked",
        "warnings": ["Missing package metadata is not evidence of unsuitable hardware.",
                     "GPU inventory does not establish framework CUDA compatibility.",
                     "Available resources are an instantaneous snapshot."],
    }


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("invalid arguments")


def main(argv=None):
    parser = Parser(prog="probe_resources.py", description=__doc__, allow_abbrev=False)
    parser.add_argument("--disk-path", required=True, help="Existing local project directory")
    parser.add_argument("--include-paths", action="store_true",
                        help="Include absolute project and interpreter paths for local use")
    try:
        args = parser.parse_args(argv)
    except ValueError:
        print(json.dumps({"error": "invalid_arguments", "reason": "See --help"}))
        return 2
    try:
        report = collect(args.disk_path, include_paths=args.include_paths)
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({"error": type(exc).__name__, "reason": "Invalid or unreadable disk-path"}))
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
