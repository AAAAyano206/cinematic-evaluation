"""Replay the six archived cases against media in a local copy of the source project."""
import argparse
import json
from pathlib import Path

import cv2

from continuity import audit_motion, audit_temporal, frames, pair_deltas, sha256

DATA = Path(__file__).with_name("data")
CURVE = Path("research/2026-12-14-curve-scale/outputs")
HARBOR = Path("research/2026-12-14-harbor-motion/outputs")
G53 = Path("research/2026-12-24-g53")


def assert_equal(expected, actual, fields):
    for key in fields:
        if expected[key] != actual[key]:
            raise ValueError(f"{key}: expected {expected[key]!r}, found {actual[key]!r}")


def replay(root):
    for name, video in (("curve-high-3", "high-3.mp4"), ("curve-h3-3", "cars-3-6s.mp4")):
        expected = json.loads((DATA / f"{name}.json").read_text())
        source = root / CURVE / video
        masks = [root / CURVE / "high-3/id" / f"{index:03d}.png" for index in (0, 143)]
        images = [cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) for frame in frames(source)]
        result = audit_motion(images, *(cv2.imread(str(mask), 0) for mask in masks))
        result["video_sha256"] = sha256(source)
        result["mask_sha256"] = [sha256(mask) for mask in masks]
        assert_equal(expected, result, ("frames", "size", "video_sha256", "mask_sha256"))
        for label, track in expected["tracks"].items():
            assert_equal(track, result["tracks"][label],
                         ("horizontal_direction", "reliable_frames", "border_risk_frames"))
        print(f"{name}: {result['frames']} frames; {len(result['tracks'])} tracks")

    for name in ("direct", "edit"):
        expected = json.loads((DATA / f"harbor-{name}.json").read_text())
        source = root / HARBOR / f"{name}-6s.mp4"
        result = audit_temporal(frames(source), cuts=expected["expected_cuts"])
        result["video_sha256"] = sha256(source)
        assert_equal(expected, result, ("frames", "size", "video_sha256", "cut_candidates",
                                        "unexpected_cut_candidates", "single_frame_flash_candidates",
                                        "near_static_runs_inclusive"))
        print(f"harbor-{name}: {result['frames']} frames; {len(result['cut_candidates'])} cut candidates")

    pairs = (
        ("g53-pair", "takes", "", 72, 96),
        ("g53-pair-review", "media", "-96", 0, None),
    )
    for name, folder, suffix, crop, limit in pairs:
        expected = json.loads((DATA / f"{name}.json").read_text())
        base = root / G53 / folder / f"g1-base-s2{suffix}.mp4"
        exp = root / G53 / folder / f"g4-jflux-correct-s2{suffix}.mp4"
        result = pair_deltas(frames(base), frames(exp), crop_rows=crop, max_frames=limit)
        result["video_sha256"] = sha256(base)
        result["candidate_sha256"] = sha256(exp)
        assert_equal(expected, result, ("frames", "video_sha256", "candidate_sha256",
                                        "first_different_frame", "first_frame_over_threshold",
                                        "identical_frames"))
        print(f"{name}: first decoded difference F{result['first_different_frame']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(3)
    replay(args.project)
