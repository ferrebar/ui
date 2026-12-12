# UI frame benchmarks

The runner builds real `ui.view.Surface` trees, shapes text through `ui_text`,
prepares `ui_vk.Painter` and draws into a 1,280 × 800 sRGB Vulkan target.
A cold frame is read back to check that the target contains rendered pixels.
The suite verifies the number of visible controls against the semantic tree.

## Reproduce

Use the registry packages pinned in `anvil.lock`, the development libraries
and fonts listed in [ui_text](https://github.com/ferrebar/ui-text/blob/main/README.md), Linux, Python 3.9+,
a Vulkan loader and a graphics queue that supports timestamp queries.
No window or desktop session is required for the GPU benchmarks.

```sh
anvil fmt --check
anvil check --locked
anvil test --locked pkg
./run --warmup 16 --samples 100
python3 report.py --verify
```

The default `./run` uses these same counts. Each workload starts a fresh
release process. The runner checks that it exits with zero live handles and
writes one CSV per workload, `summary.json` and `summary.md` under
`target/results/`. The JSON includes the median, nearest-rank p95 and first
frame of each metric. Negative frame numbers in the CSV are warmup frames.
Run `python3 report.py --verify` to compare the published tables and saved
CSV samples. For a quick timing check use `./run --warmup 2 --samples 3`.

## Workloads

- **Panel** rebuilds the shared desktop mixer, including its preset field,
  unchanged on every iteration. This measures rebuild cost. An idle desktop
  does not need to produce these frames.
- **Controls** paints 1,000 visible buttons in 40 rows of 25. Each has a
  unique numeric label. Backgrounds and glyphs alternate in paint order.
- **Virtual** scrolls the 100,000-row list one row per frame. Rows are 25 px
  tall. With 32 visible rows and overscan of three on both sides, 38 rows
  are built after warmup. Wheel dispatch precedes the measured interval.
- **Meters** paints 200 instances of the meter shader in 10 rows of 20.
  Every sixth frame changes all target levels. The UI animation clock advances
  by 1/60 second per frame, independent of benchmark throughput.

## Measurement boundaries

Each column measures a separate interval with Ferron's monotonic clock.
Build includes requesting a fresh view and publishing the tree. Layout includes
animation sampling and measurement. Paint includes creating an ordered scene.
Prepare covers changed atlas snapshots, painter scheduling, mapped instance
writes, and recording texture transfers. Record covers the render pass and
the painter's draw commands. CPU total sums these five phases within
each frame before calculating percentiles. Command reset, submit, fence wait, output,
readback and visibility checks are outside the CPU columns.

GPU duration comes from [Vulkan timestamp queries](https://docs.vulkan.org/refpages/latest/refpages/source/vkCmdWriteTimestamp.html)
at top of pipe before preparation and bottom of pipe after the render pass.
The benchmark waits for one submission at a time and then reads both results.
It converts tick deltas using the device's timestamp period and queue-family
counter width. The GPU column includes recorded transfers and the framebuffer
clear. This setup excludes presentation and deliberately serializes frames.

Allocations count managed allocations on the current thread across the five
CPU phases using `std.runtime.allocations()`. Driver and native allocations
are outside this counter. Upload bytes cover instance data and transferred
images. Atlas misses count glyph raster cache misses including spaces. Atlas
bytes count CPU RGBA pages. Layer bytes are resident offscreen color
allocations reported by the painter. Peak RSS comes from Linux `wait4` for
the entire process including driver mappings, cold readback and setup.
Use separate GPU instrumentation to measure total device memory.

## Release results

Recorded 2026-12-12 with framebuffer scale 1 and NVIDIA driver 620.85.02.
The [measurements](results/) include all raw frame samples and summary data.
The table describes this host and workload mix. Scheduling, drivers, power
state and installed fonts can affect both medians and tails.

AMD Ryzen 9 7900X3D 12-Core Processor · 7.3.6-17-omarchy · anvil 0.11.0-alpha.5

NVIDIA GeForce RTX 4090 | driver 2601861248 | 1 ns/tick | 64 bits | 1280x800

16 warmup frames and 100 measured frames per process.

Median / p95 in microseconds

| Workload | Build | Layout | Paint | Prepare | Record | CPU total | GPU |
|---|---:|---:|---:|---:|---:|---:|---:|
| panel | 31.3 / 36.7 | 38.6 / 44.3 | 13.9 / 14.2 | 12.3 / 12.8 | 15.6 / 17.2 | 112.1 / 120.4 | 7.4 / 8.0 |
| controls | 1136.0 / 1272.4 | 2223.6 / 2492.2 | 1878.8 / 2101.3 | 1079.7 / 1297.8 | 1939.6 / 1974.2 | 8310.9 / 9137.7 | 62.9 / 63.5 |
| virtual | 48.0 / 57.4 | 93.1 / 101.4 | 74.2 / 81.3 | 53.3 / 78.3 | 67.6 / 70.9 | 339.8 / 379.2 | 13.7 / 15.1 |
| meters | 255.6 / 308.4 | 433.5 / 474.2 | 35.6 / 36.4 | 39.5 / 64.1 | 7.3 / 7.9 | 770.3 / 883.7 | 12.0 / 12.6 |

Per-frame medians and peak process RSS

| Workload | Allocations | Draws | Instances | Upload B | Misses | Atlas B | Layer B | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| panel | 1,497 | 9 | 51 | 13,056 | 0 | 4,194,304 | 0 | 155.9 |
| controls | 123,276 | 2,000 | 3,890 | 995,840 | 0 | 4,194,304 | 0 | 256.7 |
| virtual | 4,987 | 64 | 257 | 65,792 | 0 | 4,194,304 | 0 | 157.2 |
| meters | 12,399 | 1 | 200 | 51,200 | 0 | 4,194,304 | 0 | 161.2 |

First frame before warmup

| Workload | Upload B | Atlas misses |
|---|---:|---:|
| panel | 4,207,364 | 41 |
| controls | 5,190,148 | 10 |
| virtual | 4,257,540 | 16 |
| meters | 4,245,508 | 0 |

The 1,000 labels fit the bounded layout cache. The grid still issues 2,000
draws per frame as each button switches from surface to text. In contrast,
all 200 meters share one shader and merge into a single draw. No workload
uses isolated layers. The first frame uploads a white texture and one RGBA
atlas page, including for the meter-only case.

## Memory over a longer run

After `./run`, use `python3 memory.py` to run the 1,000-control workload for
1,200 more frames per process after 16 warmup frames. One process stops
after CPU paint. The other records commands and submits to Vulkan. The
runner samples Linux `/proc/<pid>/status` every 25 frames and writes
`target/results/memory.csv`. These extra processes are separate from the
timing table.

| Path | Initial RSS MiB | RSS range from frame 500, MiB | Last sampled RSS MiB | Live managed allocations |
|---|---:|---:|---:|---:|
| CPU paint only | 37.5 | 58.7–343.4 | 273.1 | 23,951 |
| CPU and Vulkan | 166.9 | 194.7–456.2 | 401.8 | 24,023 |

[Process snapshots](results/memory.csv) show substantial variation in
resident memory on both paths. The initial growth did not continue at
a constant rate. The live managed allocation count (allocations minus
frees), 1,000 cached runs and 3,890 instances remained constant in all
48 samples per process. Both programs ended with zero live handles.
These counts do not account for all native memory or establish a bound
on RSS. The cause of the high transient usage remains unconfirmed.

## Desktop idle check

Measured separately using the release desktop mixer with `--mute`. A private
1,200 × 900 Xvfb server hosted a 460 × 480 window with lavapipe and Vulkan
validation. The process used `NO_AT_BRIDGE=1`, `GIO_USE_VFS=local` and
`GTK_IM_MODULE=gtk-im-context-simple`. Captures one second after startup and
five seconds later matched. Escape then closed the window.

| Frames | Waits | Idle wakeups | Image uploads | Draws | Live handles at exit |
|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 0 | 2 | 9 | 0 |

This idle check excluded accessibility traffic and user navigation.
The offscreen runner has no event loop and does not measure wakeups.
