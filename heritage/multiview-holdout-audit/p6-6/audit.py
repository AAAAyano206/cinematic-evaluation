#!/usr/bin/env python3
"""Read-only audit of exported solver samples and optional renderer logs."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {18: "load", 19: "load", 16: "side", 17: "side", 22: "impact", 20: "search"}
REAR = {18, 19, 22}
TAKES = ("rim", "open-0", "out", "runoff", "holdout", "under", "slate",
         "detailer", "miss", "safe", "tied", "unhurt", "clear-0", "clear-1")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(newline="") as source:
        return [{key: float(value) for key, value in row.items()}
                for row in csv.DictReader(source)]


def measures(rows, key, first, last):
    values = [row[key] for row in rows]
    return {
        "initial": values[0], "peak": max(values), "final": values[-1],
        "preload_deviation": max(abs(v - values[0]) for v in values[:first]),
        "postload_change_from_last_positive": values[-1] - values[last],
        "postload_span": max(values[last + 1:]) - min(values[last + 1:]),
        "largest_drop_from_running_peak": max(
            math.fsum((peak, -value)) for peak, value in zip(running_max(values), values)),
    }


def running_max(values):
    peak = -math.inf
    for value in values:
        peak = max(peak, value)
        yield peak


def load_case(number):
    base = ROOT / GROUPS[number]
    paths = {part: base / f"{number}{part}.csv" for part in ("a", "b", "pulse", "structure")}
    states = {part: read_csv(path) for part, path in paths.items()}
    structure, pulse = states["structure"], states["pulse"]
    times = [row["t"] for row in structure]
    assert len(times) == 4801
    for stream in states.values():
        assert len(stream) == len(times)
        assert all(abs(row.get("t", row.get("time")) - frame / 1200) < 1e-9
                   and all(map(math.isfinite, row.values())) for frame, row in enumerate(stream))
    positive = [i for i, row in enumerate(structure) if row["force"] > 1e-6]
    first, last = positive[0], positive[-1]
    rear = number in REAR
    structure_keys = ("near", "far", "beam", "clip", "work") if rear else (
        "door", "front", "pillar", "sill", "permanent", "work")
    result = {
        "sha256": {key: digest(path) for key, path in paths.items()},
        "positive_force_s": [times[first], times[last]],
        "positive_force_episodes": 1 + sum(b != a + 1 for a, b in zip(positive, positive[1:])),
        "positive_force_frames": [i // 10 for i in positive if i % 10 == 0],
        "postload_samples": len(times) - last - 1,
        "peak_force_n": max(row["force"] for row in structure),
        "sum_force_over_1200_ns": math.fsum(row["force"] for row in structure[:-1]) / 1200,
        "structure": {key: measures(structure, key, first, last) for key in structure_keys},
        "pulse": {key: measures(pulse, key, first, last) for key in (
            ("a_total", "b_total", "a_plastic", "b_plastic", "pad_gap") if rear else
            ("a_depth", "b_depth"))},
    }
    if rear:
        result["clip_changes_s"] = [[times[i], row["clip"]] for i, row in enumerate(structure)
                                    if i and row["clip"] != structure[i - 1]["clip"]]
        result["last_positive_structure_force_s"] = max(
            row["time"] for row in pulse if row["structure_force"] > 1e-6)
        result["feedback_vs_structure_tail_ns"] = math.fsum(
            row["structure_force"] for row in pulse[last + 1:-1]) / 1200
        unloaded = [row for row in structure if row["t"] > result["last_positive_structure_force_s"]]
        result["post_structure_unload_spans"] = {
            key: max(row[key] for row in unloaded) - min(row[key] for row in unloaded)
            for key in structure_keys
        }
        result["final_center_x_distance_m"] = states["a"][-1]["x"] - states["b"][-1]["x"]
    else:
        eligible = [row for row in structure
                    if row["pillar"] >= .029 and row["force"] > 0 and row["work"] > 0]
        event = json.loads((base / "events.json").read_text())[str(number)][0]
        result["side_event_s"] = event["t"]
        result["normal_impulse_event_ns"] = event["jn"]
        result["window_trigger_s"] = eligible[0]["t"] if eligible else None
    return states, result


def world_velocity(row):
    c, s = math.cos(row["yaw"]), math.sin(row["yaw"])
    return (row["vx"] * c - row["vy"] * s, row["vx"] * s + row["vy"] * c)


def compare(left, right, cases, results):
    time = max(results[n]["positive_force_s"][1] for n in (left, right))
    index = round(time * 1200) + 1
    result = {"first_sample_after_both_unloaded_s": cases[left]["a"][index]["t"]}
    for car in "ab":
        a, b = cases[left][car], cases[right][car]
        result[car] = {
            "first_different_sample_s": next(x["t"] for x, y in zip(a, b) if x != y),
            "initial_rows_equal": a[0] == b[0],
            "world_velocity_delta_ms": [x - y for x, y in zip(world_velocity(a[index]),
                                                              world_velocity(b[index]))],
            "position_delta_at_4s_m": [a[-1][key] - b[-1][key] for key in ("x", "y")],
        }
    return result


def frame_runs(mask):
    result = []
    for i, yes in enumerate(mask):
        if yes:
            if result and result[-1][-1] == i - 1:
                result[-1][-1] = i
            else:
                result.append([i, i])
    return result


def render_log(path, cases, results):
    payload = json.loads(path.read_bytes())
    frames = payload["frames"]
    assert len(frames) == 480 and all(abs(row["time"] - i / 120) < 1e-9
                                      for i, row in enumerate(frames))
    windows = [row["a"].get("window", {}) for row in frames]
    lips = [row["b"].get("lip", {}) for row in frames]
    clips = [row.get("open", 0) for row in lips]
    chunks = [row["fragment_xyz"] for row in frames]
    stage = payload["stage"]
    result = {
        "sha256": digest(path),
        "stage": stage, "mode": payload["mode"], "view": payload["view"],
        "window_trigger_s": windows[0].get("trigger"),
        "window_final_cells": {key: windows[-1].get(key, 0) for key in ("cracked", "free")},
        "window_frame_runs": {key: frame_runs(row.get(key, 0) > 0 for row in windows)
                              for key in ("cracked", "free", "visible")},
        "lip_clip_changes": [[i, v] for i, v in enumerate(clips) if i and v != clips[i - 1]],
        "lip_free_frames": frame_runs(row.get("free", False) for row in lips),
        "lip_visible_frames": frame_runs(row.get("pixels", 0) > 0 for row in lips),
        "lip_free_ground_frames": frame_runs(row.get("free", False) and abs(row["min_y"]) < 1e-8
                                              for row in lips),
        "lip_min_height_m": min((row["min_y"] for row in lips if row), default=None),
        "lip_travel_x_after_release_m": (
            lips[-1]["center"][2] - next(row["center"][2] for row in lips if row.get("free"))
            if lips[-1].get("free") else None),
        "lip_centroid_speed_in_final_interval_ms": (
            120 * math.dist(lips[-2]["center"], lips[-1]["center"])
            if lips[-1].get("free") else None),
        "small_fragment_frames": frame_runs(bool(row) for row in chunks),
        "small_fragment_at_floor_frames": frame_runs(any(z <= .008 for _, _, z in row)
                                                     for row in chunks),
        "force_n_max": max(row["a"]["normal_force_n"] for row in frames),
        "reported_positive_force_frames": frame_runs(row["a"]["normal_force_n"] > 1e-6
                                                     for row in frames),
    }
    if stage in cases:
        source, case = cases[stage], results[stage]
        result["force_max_diff_from_sampled_csv_n"] = max(
            abs(row["a"]["normal_force_n"] - state["force"])
            for row, state in zip(frames, source["structure"][::10]))
        result["pose_max_diff_from_shifted_sampled_csv_m"] = max(
            math.hypot(row[car]["X"] - (state["x"] + .168 * math.cos(state["yaw"])),
                       row[car]["Y"] - (state["y"] + .168 * math.sin(state["yaw"])))
            for car in "ab" for row, state in zip(frames, source[car][::10]))
        if stage in REAR:
            result["clip_mismatch_frames"] = sum(v != state["clip"]
                                                 for v, state in zip(clips, source["structure"][::10]))
        else:
            result["eligible_window_trigger_s_in_csv"] = case["window_trigger_s"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, help="directory with local renderer JSON logs")
    args = parser.parse_args()
    cases, results = {}, {}
    for number in GROUPS:
        cases[number], results[number] = load_case(number)
    output = {
        "solver": results,
        "coupled_minus_control": {f"{a}-{b}": compare(a, b, cases, results)
                                  for a, b in ((18, 19), (16, 17))},
    }
    if args.runtime:
        output["renderer"] = {name: render_log(args.runtime / f"{name}.json", cases, results)
                              for name in TAKES if (args.runtime / f"{name}.json").is_file()}
        output["missing_renderer_logs"] = [name for name in TAKES if name not in output["renderer"]]
    print(json.dumps(output, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
