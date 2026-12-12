"""Track RSS separately from timing measurements in a longer controls run."""
import argparse
import csv
import os
from pathlib import Path
import subprocess

OUT = Path("target/results")


def memory(kind, frames):
    metrics = OUT / f"long-{kind}.handles"
    metrics.unlink(missing_ok=True)
    env = dict(os.environ, FERRON_NATIVE_HANDLE_METRICS_PATH=str(metrics.absolute()))
    args = ["target/ui-bench", kind, "16", str(frames)]
    with subprocess.Popen(args, env=env, stdout=subprocess.PIPE, text=True) as proc:
        rows = csv.DictReader(line for line in proc.stdout if not line.startswith("#"))
        for row in rows:
            frame = int(row["frame"])
            if frame < 0 or frame % 25 != 0:
                continue
            status = Path(f"/proc/{proc.pid}/status").read_text()
            values = {s.split(":")[0]: int(s.split()[1]) for s in status.splitlines()
                      if s.startswith(("VmRSS:", "VmHWM:", "RssAnon:", "RssFile:"))}
            yield [kind, frame, row["managed_live"], row["cached_runs"], row["instances"],
                   values["VmRSS"], values["VmHWM"], values["RssAnon"], values["RssFile"]]
    if proc.returncode or "live_handles=0" not in metrics.read_text().splitlines():
        raise SystemExit(f"{kind} failed or did not release resources")
    print(f"{kind} completed with zero live handles")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", type=int, default=1200)
    args = parser.parse_args()
    if args.frames < 100 or args.frames > 10000 or args.frames % 25 != 0:
        parser.error("frames must be a multiple of 25 between 100 and 10000")
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "memory.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["workload", "frame", "managed_live", "cached_runs", "instances",
                         "rss_kib", "peak_rss_kib", "anonymous_kib", "file_kib"])
        for kind in ("cpu-controls", "controls"):
            writer.writerows(memory(kind, args.frames))


if __name__ == "__main__":
    main()
