"""Measure review candidates from decoded video frames and optional endpoint masks."""
import argparse
import hashlib
from itertools import islice, pairwise, zip_longest
import json
from pathlib import Path

import cv2
import numpy as np

MIN_TRACK_POINTS = 3


def frames(path):
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f"Cannot open video: {path.name}")
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            yield frame
    finally:
        capture.release()


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def audit_temporal(images, crop_rows=0, cuts=(), cut_threshold=32., freeze_threshold=.05):
    """Frame i denotes the transition from i-1 to i, except single-frame flashes."""
    previous = two_back = None
    changes, flashes, frozen = [], [], []
    freeze_start = None
    expected = set(cuts)
    size = None
    for index, image in enumerate(images):
        height, width = image.shape[:2]
        if size is None:
            size = (width, height)
        if (width, height) != size or crop_rows < 0 or 2 * crop_rows >= height:
            raise ValueError("Invalid temporal crop or changing decoded dimensions")
        if crop_rows:
            image = image[crop_rows:-crop_rows]
        small = cv2.resize(image, (192, 108), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        if previous is not None:
            diff = round(float(cv2.absdiff(gray, previous).mean()), 3)
            changes.append((index, diff))
            if diff <= freeze_threshold and freeze_start is None:
                freeze_start = index - 1
            if diff > freeze_threshold and freeze_start is not None:
                frozen.append([freeze_start, index - 1])
                freeze_start = None
            if two_back is not None and not ({index, index - 1} & expected):
                enter = changes[-2][1]
                return_diff = float(cv2.absdiff(gray, two_back).mean())
                if min(enter, diff) > cut_threshold and return_diff <= .25 * min(enter, diff):
                    flashes.append(index - 1)
        two_back, previous = previous, gray
    if not changes:
        raise ValueError("At least two decoded frames are required")
    if freeze_start is not None:
        frozen.append([freeze_start, len(changes)])
    if expected - set(range(1, len(changes) + 1)):
        raise ValueError("Expected cut outside decoded transitions")
    hard = [i for i, diff in changes if diff > cut_threshold]
    return {
        "frames": len(changes) + 1,
        "size": list(size),
        "cut_threshold": cut_threshold,
        "freeze_threshold": freeze_threshold,
        "crop_rows_each_side": crop_rows,
        "expected_cuts": sorted(expected),
        "top_luma_changes": sorted(changes, key=lambda pair: -pair[1])[:10],
        "cut_candidates": hard,
        "unexpected_cut_candidates": [i for i in hard if i not in expected],
        "single_frame_flash_candidates": flashes,
        "near_static_runs_inclusive": frozen,
        "median_luma_change": float(np.median([diff for _, diff in changes])),
    }


def pair_deltas(base, candidate, threshold=12, crop_rows=0, max_frames=None):
    """Compare corresponding decoded frames in native color coordinates."""
    if crop_rows < 0 or (max_frames is not None and max_frames < 1):
        raise ValueError("Invalid comparison crop or length")
    rows = []
    pairs = islice(zip_longest(base, candidate), max_frames)
    for index, (left, right) in enumerate(pairs):
        if left is None or right is None or left.shape != right.shape:
            raise ValueError(f"Pair differs in frame count or shape at frame {index}")
        if 2 * crop_rows >= left.shape[0]:
            raise ValueError("Pair crop would remove the complete frame")
        if crop_rows:
            left, right = left[crop_rows:-crop_rows], right[crop_rows:-crop_rows]
        delta = np.abs(left.astype(np.int16) - right.astype(np.int16)).max(axis=2)
        rows.append((index, float(delta.mean()), int((delta > threshold).sum()), bool(delta.any())))
    if not rows or (max_frames is not None and len(rows) < max_frames):
        raise ValueError("Video pair has fewer than the requested decoded frames")
    return dict(
        frames=len(rows), threshold=threshold, crop_rows_each_side=crop_rows,
        first_different_frame=next((i for i, _, _, changed in rows if changed), None),
        first_frame_over_threshold=next((i for i, _, count, _ in rows if count), None),
        identical_frames=sum(not changed for _, _, _, changed in rows),
        highest_changed_pixel_count=max(rows, key=lambda row: row[2])[2],
        measurements=[dict(frame=i, mean_channel_max_abs=avg, pixels_over_threshold=count)
                      for i, avg, count, _ in rows],
    )


def track_pass(images, labels, identities):
    """Sparse Lucas–Kanade with forward/backward validation and per-object median."""
    groups, boxes = [], []
    for identity in identities:
        mask = np.uint8(labels == identity) * 255
        box = cv2.boundingRect(mask)
        points = cv2.goodFeaturesToTrack(images[0], 60, .006, 3, mask=mask, blockSize=5)
        if points is None or len(points) < MIN_TRACK_POINTS:
            raise ValueError(f"Fewer than {MIN_TRACK_POINTS} trackable corners for label {identity}")
        groups.append(points.reshape(-1, 2))
        boxes.append(box)
    boxes = np.asarray(boxes)
    centers = boxes[:, :2] + boxes[:, 2:] / 2
    positions = [centers.copy()]
    supports = []
    options = dict(winSize=(17, 17), maxLevel=2,
                   criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 15, .01))
    for before, after in pairwise(images):
        seeds = np.vstack(groups)
        forward, status, _ = cv2.calcOpticalFlowPyrLK(before, after, seeds, None, **options)
        reverse, back_status, _ = cv2.calcOpticalFlowPyrLK(after, before, forward, None, **options)
        valid = (status.ravel() > 0) & (back_status.ravel() > 0)
        valid &= np.linalg.norm(reverse - seeds, axis=1) < 1.4
        start, support = 0, []
        for i, points in enumerate(groups):
            end = start + len(points)
            updated = forward[start:end]
            step = updated - points
            good = valid[start:end] & (np.linalg.norm(step, axis=1) < 15)
            velocity = np.median(step[good], axis=0) if good.any() else np.zeros(2)
            good &= np.linalg.norm(step - velocity, axis=1) < 1.75
            if good.any():
                velocity = np.median(step[good], axis=0)
            centers[i] += velocity
            groups[i] = np.where(good[:, None], updated, points + velocity).astype(np.float32)
            support.append(int(good.sum()))
            start = end
        positions.append(centers.copy())
        supports.append(support)
    return np.asarray(positions), np.asarray(supports), boxes[:, 2:]


def audit_motion(images, first, last, edge_margin=3., min_displacement=2.):
    if len(images) < 2:
        raise ValueError("At least two decoded frames are required")
    height, width = images[0].shape
    if first is None or last is None or first.shape != (height, width) or last.shape != (height, width):
        raise ValueError("Endpoint masks must match the native grayscale video dimensions")
    identities = sorted(set(map(int, np.unique(first))) - {0})
    if not identities or identities != sorted(set(map(int, np.unique(last))) - {0}):
        raise ValueError("Endpoint masks must share the same nonzero instance labels")

    forward, support_fwd, size_fwd = track_pass(images, first, identities)
    backward, support_rev, size_rev = track_pass(images[::-1], last, identities)
    backward = backward[::-1]
    separation = np.linalg.norm(forward - backward, axis=2)
    box_size = np.minimum(size_fwd, size_rev)
    good = separation < .35 * box_size[None, :, 0]
    good[1:] &= support_fwd >= MIN_TRACK_POINTS
    good[:-1] &= support_rev[::-1] >= MIN_TRACK_POINTS
    mean = (forward + backward) / 2
    if len(identities) > 1:
        dist = np.linalg.norm(mean[:, :, None] - mean[:, None, :], axis=-1)
        dist[:, np.arange(len(identities)), np.arange(len(identities))] = np.inf
        good &= dist.min(axis=2) > .5 * box_size[None, :, 0]
    results = {}
    for idx, identity in enumerate(identities):
        reliable_steps = good[1:, idx] & good[:-1, idx]
        coverage = float(reliable_steps.mean())
        steps = np.diff(forward[:, idx], axis=0)
        dx, dy = steps[reliable_steps].sum(axis=0)
        direction = "undetermined"
        if coverage >= .8:
            direction = "right" if dx >= min_displacement else "left" if dx <= -min_displacement else "near_static_x"
        half_width, half_height = np.maximum(size_fwd[idx], size_rev[idx]) / 2
        x, y = mean[:, idx].T
        border = {
            "left": x - half_width <= edge_margin,
            "right": x + half_width >= width - edge_margin,
            "top": y - half_height <= edge_margin,
            "bottom": y + half_height >= height - edge_margin,
        }
        results[str(identity)] = dict(
            horizontal_direction=direction, supported_step_fraction=coverage,
            supported_displacement_xy=[round(float(dx), 3), round(float(dy), 3)],
            reliable_frames=int(good[:, idx].sum()),
            median_forward_reverse_px=round(float(np.median(separation[:, idx])), 3),
            border_risk_frames={side: np.flatnonzero(check & good[:, idx]).tolist()
                                for side, check in border.items()},
            uncertain_frames=np.flatnonzero(~good[:, idx]).tolist(),
        )
    return dict(frames=len(images), size=[width, height], edge_margin_px=edge_margin, tracks=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    temporal = modes.add_parser("temporal")
    temporal.add_argument("video", type=Path)
    temporal.add_argument("--crop-rows", type=int, default=0)
    temporal.add_argument("--cut", type=int, action="append", default=[])
    temporal.add_argument("--cut-threshold", type=float, default=32.)
    motion = modes.add_parser("motion")
    motion.add_argument("video", type=Path)
    motion.add_argument("first_mask", type=Path)
    motion.add_argument("last_mask", type=Path)
    motion.add_argument("--edge-margin", type=float, default=3.)
    paired = modes.add_parser("pair")
    paired.add_argument("video", type=Path, help="baseline")
    paired.add_argument("candidate", type=Path)
    paired.add_argument("--crop-rows", type=int, default=0)
    paired.add_argument("--max-frames", type=int)
    args = parser.parse_args()
    cv2.setNumThreads(3)
    if args.mode == "temporal":
        result = audit_temporal(frames(args.video), args.crop_rows, args.cut, args.cut_threshold)
    elif args.mode == "motion":
        images = [cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) for image in frames(args.video)]
        result = audit_motion(images, cv2.imread(str(args.first_mask), cv2.IMREAD_GRAYSCALE),
                              cv2.imread(str(args.last_mask), cv2.IMREAD_GRAYSCALE), args.edge_margin)
        result["mask_sha256"] = [sha256(args.first_mask), sha256(args.last_mask)]
    else:
        result = pair_deltas(frames(args.video), frames(args.candidate),
                             crop_rows=args.crop_rows, max_frames=args.max_frames)
        result["candidate_sha256"] = sha256(args.candidate)
    result["video_sha256"] = sha256(args.video)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
