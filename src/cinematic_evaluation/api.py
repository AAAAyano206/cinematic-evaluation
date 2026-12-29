"""Independent frame-clock, framing, temporal and physical-state checks."""

import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np

POLICY = "cpu-previs-v1"
COVERAGE_MIN = 0.9
CUT_LUMA_DELTA = 32
FREEZE_LUMA_DELTA = 0.05
MAX_FROZEN_RUN = 4
MAX_ORIENTATION_ERROR_DEG = 25
MAX_POSITION_ERROR_M = 1.0


def _media(video):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("ffmpeg and ffprobe are required")
    try:
        raw = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height,avg_frame_rate,time_base",
                "-of",
                "json",
                str(video),
            ],
            stderr=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as exc:
        raise ValueError("ffprobe could not inspect video") from exc
    streams = json.loads(raw)["streams"]
    if len(streams) != 1:
        raise ValueError("one selected video stream is required")
    return streams[0]


def temporal_metrics(video):
    """Inspect each decoded frame at 96x54, using adjacent luma contrast."""
    pixels = 96 * 54
    previous = None
    changes = []
    count = 0
    command = [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-threads",
        "1",
        "-i",
        str(video),
        "-map",
        "0:v:0",
        "-fps_mode",
        "passthrough",
        "-filter_threads",
        "1",
        "-vf",
        "scale=96:54",
        "-pix_fmt",
        "gray",
        "-threads",
        "1",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        while raw := process.stdout.read(pixels):
            if len(raw) != pixels:
                raise ValueError("decoded video ended mid-frame")
            frame = np.frombuffer(raw, np.uint8).astype(np.int16)
            if previous is not None:
                changes.append(float(np.abs(frame - previous).mean()))
            previous = frame
            count += 1
        if process.wait():
            raise ValueError("FFmpeg failed while decoding the video")
    if count < 2:
        raise ValueError("at least two decoded frames are required")
    return count, changes


def _issue(code, stage, frame, detail):
    return {"code": code, "stage": stage, "first_frame": frame, "detail": detail}


def _orientation_deg(left, right):
    # q and -q encode the same rotation. The absolute dot gives the shortest arc.
    return np.degrees(
        2 * np.arccos(np.clip(np.abs(np.sum(left * right, axis=-1)), 0, 1))
    )


def _roll_deg(q):
    w, x, y, z = q.T
    return np.degrees(np.arctan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)))


def compare_states(reference, candidate, instance_id):
    """Use independent reference poses on the same clock. No model import."""
    if len(reference) != len(candidate) or not reference:
        raise ValueError(
            "reference and candidate state counts must be identical and positive"
        )
    for a, b in zip(reference, candidate):
        if a["frame"] != b["frame"] or abs(a["t_s"] - b["t_s"]) > 1e-9:
            raise ValueError("state sequences are not on the same frame/time clock")

    def primary(states):
        records = [
            next(row for row in frame["instances"] if row["id"] == instance_id)
            for frame in states
        ]
        positions = np.asarray([row["position_m"] for row in records])
        orientations = np.asarray([row["rotation_wxyz"] for row in records])
        if not np.isfinite(positions).all() or not np.allclose(
            np.linalg.norm(orientations, axis=1), 1
        ):
            raise ValueError("invalid positions or orientations in state comparison")
        return positions, orientations

    a_xyz, a_q = primary(reference)
    b_xyz, b_q = primary(candidate)
    translation = np.linalg.norm(a_xyz - b_xyz, axis=1)
    rotation = _orientation_deg(a_q, b_q)
    gate = (translation > MAX_POSITION_ERROR_M) | (rotation > MAX_ORIENTATION_ERROR_DEG)
    a_inverted = abs(_roll_deg(a_q)[-1]) > 150
    b_inverted = abs(_roll_deg(b_q)[-1]) > 150
    issues = []
    if gate.any():
        index = int(np.flatnonzero(gate)[0])
        issues.append(
            _issue(
                "pose-divergence",
                "world-model",
                candidate[index]["frame"],
                f"position {translation[index]:.3f} m; orientation {rotation[index]:.2f} deg",
            )
        )
    if a_inverted != b_inverted:
        issues.append(
            _issue(
                "terminal-inversion",
                "world-model",
                candidate[-1]["frame"],
                "reference and prediction differ on the 150 degree absolute roll criterion",
            )
        )
    return {
        "mean_position_error_m": float(translation.mean()),
        "max_position_error_m": float(translation.max()),
        "mean_orientation_error_deg": float(rotation.mean()),
        "max_orientation_error_deg": float(rotation.max()),
        "reference_final_roll_deg": float(_roll_deg(a_q)[-1]),
        "candidate_final_roll_deg": float(_roll_deg(b_q)[-1]),
    }, issues


def evaluate(video, coverage, expected, instance_id, reference=None, candidate=None):
    """Assess the diagnostic gate. Automated checks cannot grant visual acceptance."""
    meta = _media(Path(video))
    count, changes = temporal_metrics(video)
    issues = []
    if (
        count != expected["frame_count"]
        or Fraction(meta["avg_frame_rate"]) != expected["fps"]
        or [meta["width"], meta["height"]] != [expected["width"], expected["height"]]
    ):
        issues.append(
            _issue(
                "media-clock",
                "production",
                None,
                "frame count, fps or dimensions differ",
            )
        )
    if len(coverage) != count or any(
        row["frame"] != i for i, row in enumerate(coverage)
    ):
        raise ValueError("coverage receipt must enumerate the decoded frames in order")
    ratios = np.array([row["coverage"][instance_id] for row in coverage], dtype=float)
    if not np.isfinite(ratios).all() or np.any((ratios < 0) | (ratios > 1)):
        raise ValueError("coverage values must be finite fractions")
    clipped = np.flatnonzero(ratios < COVERAGE_MIN)
    if clipped.size:
        index = int(clipped[0])
        issues.append(
            _issue(
                "framing",
                "production",
                index,
                f"{ratios[index]:.1%} projected supports inside image",
            )
        )
    frozen_run = 0
    for transition, change in enumerate(changes, start=1):
        frozen_run = frozen_run + 1 if change <= FREEZE_LUMA_DELTA else 0
        if frozen_run == MAX_FROZEN_RUN:
            issues.append(
                _issue(
                    "freeze",
                    "render",
                    transition - frozen_run,
                    "four near-identical transitions",
                )
            )
        if change > CUT_LUMA_DELTA:
            issues.append(
                _issue(
                    "cut-candidate",
                    "production",
                    transition,
                    f"luma change {change:.2f}",
                )
            )
    metrics = {
        "decoded_frames": count,
        "min_primary_coverage": float(ratios.min()),
        "coverage_failure_frames": int(clipped.size),
        "max_luma_delta": max(changes),
    }
    if (reference is None) != (candidate is None):
        raise ValueError("state comparison requires both reference and candidate")
    if reference is not None:
        comparison, model_issues = compare_states(reference, candidate, instance_id)
        metrics.update(comparison)
        issues.extend(model_issues)
    return {
        "kind": "EvaluationReport",
        "version": "1.0.0",
        "id": expected["id"],
        "policy": POLICY,
        "status": "fail" if issues else "pass",
        "metrics": metrics,
        "issues": issues,
        "visual_acceptance": "not-reviewed",
    }


def run(data, out):
    video = data.get("video")
    if video is None:
        metrics, issues = compare_states(
            data["reference"], data["candidate"], data["instance_id"]
        )
        return {
            "kind": "EvaluationReport",
            "version": "1.0.0",
            "id": "state-comparison",
            "policy": POLICY,
            "status": "fail" if issues else "pass",
            "metrics": metrics,
            "issues": issues,
            "visual_acceptance": "not-reviewed",
        }
    return evaluate(
        video,
        data["coverage"],
        data["expected"],
        data["instance_id"],
        data.get("reference"),
        data.get("candidate"),
    )
