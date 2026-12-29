"""Locally verify the selected R115 and P2.6 media and extract numbered evidence."""

from hashlib import file_digest
from itertools import groupby
import json
import math
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[3]
R115 = ROOT / "research/2026-12-28-rig112/ground/final"
P26 = ROOT / "research/2026-12-28-tracking/p2-6"
OUTPUT = ROOT / ".runtime/recheck/static/reproduce"
FFMPEG = ("ffmpeg", "-nostdin", "-v", "error")
WIDTH, HEIGHT = 1280, 720
# 2 degrees per bin; the visible wheel design repeats approximately every 72 degrees.
ANGLE_BINS, SPOKE_GROUPS = 180, 5
PERIOD = ANGLE_BINS // SPOKE_GROUPS
RAYS = [(math.cos(math.tau * i / ANGLE_BINS), math.sin(math.tau * i / ANGLE_BINS))
        for i in range(ANGLE_BINS)]


def image_hashes(path):
    result = subprocess.check_output(
        (*FFMPEG, "-i", str(path), "-map", "0:v:0", "-f", "framehash", "-"), text=True,
    )
    time_base = next(line.split()[-1] for line in result.splitlines() if line.startswith("#tb "))
    rows = [line.split(",") for line in result.splitlines() if not line.startswith("#")]
    assert [int(row[2]) for row in rows] == list(range(480)), path
    assert all(int(row[3]) == 1 for row in rows), path
    return time_base, [row[-1].strip() for row in rows]


def spoke_profile(frame, wheel):
    x, y, radius, _ = wheel
    profile = [0] * PERIOD
    for fraction in (0.46, 0.56, 0.66, 0.76):
        length = radius * fraction
        for i, (dx, dy) in enumerate(RAYS):
            address = round(x + length * dx) + WIDTH * round(y + length * dy)
            profile[i % PERIOD] += frame[address]
    return profile


def apparent_step(previous, current):
    def loss(offset):
        return sum((value - current[(i + offset) % PERIOD]) ** 2
                   for i, value in enumerate(previous))

    offset = min(range(-PERIOD // 2, PERIOD // 2), key=loss)
    return offset * 360 / ANGLE_BINS


def print_wheel_steps(path):
    trace = json.loads((P26 / "telemetry.json").read_text())["frames"]
    profiles = []
    # The trace locates each wheel. Its expected rotation angle is unused.
    with subprocess.Popen(
        (*FFMPEG, "-i", str(path), "-map", "0:v:0", "-pix_fmt", "gray", "-f", "rawvideo", "-"),
        stdout=subprocess.PIPE,
    ) as source:
        for item in trace:
            frame = source.stdout.read(WIDTH * HEIGHT)
            assert len(frame) == WIDTH * HEIGHT
            profiles.append([spoke_profile(frame, wheel) for wheel in item["projected"]])
        assert not source.stdout.read(1) and source.wait() == 0

    for stride in (1, 2):
        for wheel, name in enumerate(("front", "rear")):
            angles = {i: apparent_step(profiles[i - stride][wheel], profiles[i][wheel])
                      for i in range(stride, len(profiles), stride)}
            positives = [i for i, angle in angles.items() if angle > 0]
            runs = []
            for _, run in groupby(enumerate(positives), key=lambda pair: pair[1] - stride * pair[0]):
                ids = [frame for _, frame in run]
                runs.append((ids[0], ids[-1]))
            print(f"{120 // stride} fps {name}: {min(angles.values())} to {max(angles.values())} deg;"
                  f" reverse {len(positives)}/{len(angles)}, runs {runs},"
                  f" zero {list(angles.values()).count(0)}")


def save_frames(path, label, frames):
    target = OUTPUT / label
    target.mkdir(parents=True, exist_ok=True)
    for frame in frames:
        subprocess.run(
            (*FFMPEG, "-y", "-i", str(path), "-vf", f"select=eq(n\\,{frame})",
             "-frames:v", "1", "-update", "1", str(target / f"f{frame:03d}.png")),
            check=True,
        )


def main():
    for path in (*sorted(R115.glob("0?.png")), P26 / "normal.mp4", P26 / "slow.mp4",
                 P26 / "grade/finewet.mp4", P26 / "grade/finewet-slow.mp4"):
        with path.open("rb") as source:
            print(file_digest(source, "sha256").hexdigest(), path.relative_to(ROOT))
    for fast, slow in (("normal.mp4", "slow.mp4"), ("grade/finewet.mp4", "grade/finewet-slow.mp4")):
        fast_base, fast_frames = image_hashes(P26 / fast)
        slow_base, slow_frames = image_hashes(P26 / slow)
        assert (fast_base, slow_base) == ("1/120", "1/24")
        assert fast_frames == slow_frames and len(set(fast_frames)) == 480
        print(f"{fast}: 480 unique frames, exact ordered pixel match with {slow}")
    print_wheel_steps(P26 / "normal.mp4")
    save_frames(P26 / "normal.mp4", "release",
                (0, 60, 64, 68, 120, 180, 240, 258, 267, 273, 279, 316, 320, 324,
                 360, 420, 422, 424, 456, 460, 464, 476, 477, 478, 479))
    save_frames(P26 / "grade/finewet.mp4", "finewet", (0, 240, 267, 273, 279, 479))
    subprocess.run(
        (*FFMPEG, "-y", "-i", str(P26 / "normal.mp4"), "-vf", r"select=not(mod(n\,2))",
         "-r", "60", "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
         str(OUTPUT / "60fps-sample.mp4")),
        check=True,
    )


if __name__ == "__main__":
    main()
