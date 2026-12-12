"""Run each workload in a fresh Linux process and summarize the measured frames."""
import argparse
import csv
import json
import math
import os
import platform
import statistics
from pathlib import Path

WORKLOADS = ("panel", "controls", "virtual", "meters")
PHASES = ("build_ns", "layout_ns", "paint_ns", "prepare_ns", "record_ns", "gpu_ns")
OUT = Path("target/results")


def run(kind, warm, count):
    raw = OUT / f"{kind}.csv"
    handles = OUT / f"{kind}.handles"
    handles.unlink(missing_ok=True)
    binary = "target/ui-bench"
    args = [binary, kind, str(warm), str(count)]
    env = dict(os.environ, FERRON_NATIVE_HANDLE_METRICS_PATH=str(handles.absolute()))
    with raw.open("w") as stream:
        pid = os.posix_spawn(binary, args, env, file_actions=[(os.POSIX_SPAWN_DUP2, stream.fileno(), 1)])
        _, status, usage = os.wait4(pid, 0)
    if status:
        raise SystemExit(f"{kind} exited with {os.waitstatus_to_exitcode(status)}")
    if "live_handles=0" not in handles.read_text().splitlines():
        raise SystemExit(f"{kind} has live resource handles")
    with raw.open() as file:
        gpu = file.readline().strip().removeprefix("# ")
        rows = list(csv.DictReader(file))
    if [int(row["frame"]) for row in rows] != list(range(-warm, count)):
        raise SystemExit(f"{kind} did not emit the intended number of frames")
    return {"gpu": gpu, "peak_rss_kib": usage.ru_maxrss, "metrics": summarize(kind, rows, warm, count)}


def summarize(kind, rows, warm, count):
    columns = {}
    for row in rows:
        row["cpu_ns"] = sum(int(row[key]) for key in PHASES[:-1])
    for key in rows[0]:
        if key == "frame":
            continue
        data = [float(row[key]) for row in rows[warm:]]
        if any(not math.isfinite(v) or v < 0 for v in data):
            raise SystemExit(f"invalid {kind} measurement for {key}")
        columns[key] = {
            "median": statistics.median(data),
            "p95": sorted(data)[math.ceil(count * 0.95) - 1],
            "first": float(rows[0][key]),
        }
    if columns["gpu_ns"]["median"] <= 0 or columns["draws"]["median"] <= 0:
        raise SystemExit(f"{kind} lacks a GPU measurement or draws")
    return columns


def pair(result, name):
    m = result["metrics"][name]
    return f"{m['median'] / 1000:.1f} / {m['p95'] / 1000:.1f}"


def value(result, name, stat="median"):
    return f"{result['metrics'][name][stat]:,.0f}"


def markdown(report):
    data = report["samples"]
    lines = [
        f"{report['cpu']} · {report['kernel']} · {report['compiler']}",
        "", data["panel"]["gpu"], "",
        f"{report['warmup']} warmup frames and {report['count']} measured frames per process.",
        "", "Median / p95 in microseconds", "",
        "| Workload | Build | Layout | Paint | Prepare | Record | CPU total | GPU |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, result in data.items():
        times = " | ".join(pair(result, key) for key in (*PHASES[:-1], "cpu_ns", "gpu_ns"))
        lines.append(f"| {name} | {times} |")
    lines += [
        "", "Per-frame medians and peak process RSS", "",
        "| Workload | Allocations | Draws | Instances | Upload B | Misses | Atlas B | Layer B | Peak RSS MiB |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    fields = ("allocs", "draws", "instances", "uploaded_bytes", "atlas_misses", "atlas_bytes", "layer_bytes")
    for name, result in data.items():
        values = " | ".join(value(result, key) for key in fields)
        lines.append(f"| {name} | {values} | {result['peak_rss_kib'] / 1024:.1f} |")
    lines += ["", "First frame before warmup", "",
              "| Workload | Upload B | Atlas misses |", "|---|---:|---:|"]
    for name, result in data.items():
        uploaded = value(result, "uploaded_bytes", "first")
        missed = value(result, "atlas_misses", "first")
        lines.append(f"| {name} | {uploaded} | {missed} |")
    return "\n".join(lines) + "\n"


def verify():
    """Check the committed report against every original frame sample."""
    folder = Path("results")
    report = json.loads((folder / "summary.json").read_text())
    if markdown(report) not in Path("README.md").read_text():
        raise SystemExit("the published table differs from the measurements")
    for kind in WORKLOADS:
        with (folder / f"{kind}.csv").open() as file:
            if file.readline().strip() != "# " + report["samples"][kind]["gpu"]:
                raise SystemExit(f"{kind} device metadata changed")
            rows = list(csv.DictReader(file))
        n = report["count"]
        if [int(row["frame"]) for row in rows] != list(range(-report["warmup"], n)):
            raise SystemExit(f"{kind} frame sequence changed")
        for row in rows:
            row["cpu_ns"] = sum(int(row[key]) for key in PHASES[:-1])
        for name, stats in report["samples"][kind]["metrics"].items():
            numbers = sorted(float(row[name]) for row in rows[-n:])
            if (float(rows[0][name]) != stats["first"] or
                    statistics.median(numbers) != stats["median"] or
                    numbers[(95 * n + 99) // 100 - 1] != stats["p95"]):
                raise SystemExit(f"{kind} {name} summary mismatch")
    with (folder / "memory.csv").open() as file:
        samples = list(csv.DictReader(file))
    for kind in ("cpu-controls", "controls"):
        rows = [r for r in samples if r["workload"] == kind]
        if [int(r["frame"]) for r in rows] != list(range(0, 1200, 25)):
            raise SystemExit(f"{kind} memory samples incomplete")
        for metric in ("managed_live", "cached_runs", "instances"):
            if len({row[metric] for row in rows}) != 1:
                raise SystemExit(f"{kind} changed {metric} across memory samples")
    for kind in (*WORKLOADS, "long-cpu-controls", "long-controls"):
        if "live_handles=0" not in (folder / f"{kind}.handles").read_text().splitlines():
            raise SystemExit(f"live resource handles after {kind}")
    print("Verified README, CSV statistics, memory snapshots and handle counts")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--warmup", type=int, default=16)
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--verify", action="store_true", help="verify committed CSVs and README")
    args = parser.parse_args()
    if args.verify:
        verify()
        return
    if not 1 <= args.warmup <= 1000 or not 1 <= args.samples <= 10000:
        parser.error("choose 1..1000 warmup frames and 1..10000 samples")
    OUT.mkdir(parents=True, exist_ok=True)
    cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name")), platform.machine())
    data = {
        "warmup": args.warmup, "count": args.samples,
        "cpu": cpu, "kernel": platform.release(),
        "compiler": Path("target/bench-toolchain.txt").read_text().strip(),
        "samples": {kind: run(kind, args.warmup, args.samples) for kind in WORKLOADS},
    }
    if len({r["gpu"] for r in data["samples"].values()}) != 1:
        raise SystemExit("GPU changed between runs")
    (OUT / "summary.json").write_text(json.dumps(data, indent=2) + "\n")
    report = markdown(data)
    (OUT / "summary.md").write_text(report)
    print(report, end="")


if __name__ == "__main__":
    main()
