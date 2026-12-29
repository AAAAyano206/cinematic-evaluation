#!/usr/bin/env python3
"""Measure projected vehicle motion from decoded frames with OpenCV."""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import cv2 as cv
import numpy as np


# Coarse wheel search windows picked from decoded frames, in a 360x202 view.
# Each wheel is x, y, horizontal radius, vertical radius. Front wheel first.
REAR_VIEW = [
    [117, 110, 7, 12, 193, 120, 8, 12],
    [96, 110, 7, 12, 170, 121, 8, 12],
    [54, 109, 8, 12, 130, 121, 8, 12],
    [53, 111, 7, 12, 156, 122, 9, 12],
    [90, 112, 9, 12, 194, 122, 9, 12],
    [140, 111, 8, 12, 234, 122, 9, 12],
    [163, 111, 8, 12, 253, 122, 9, 12],
    [153, 111, 8, 12, 243, 122, 9, 12],
    [116, 110, 8, 12, 204, 122, 8, 12],
]
PROFILES = {
    "press6": REAR_VIEW,
    "post6": REAR_VIEW,
    "scrub3": [
        [94, 110, 8, 13, 171, 126, 9, 14],
        [76, 109, 8, 13, 154, 125, 9, 14],
        [59, 110, 9, 12, 151, 126, 10, 14],
        [71, 111, 9, 13, 188, 126, 10, 14],
        [94, 111, 9, 13, 196, 126, 11, 14],
        [109, 112, 9, 13, 207, 126, 11, 14],
        [113, 112, 9, 13, 207, 126, 11, 14],
        [110, 111, 9, 13, 204, 126, 11, 14],
        [92, 111, 9, 13, 179, 125, 10, 14],
    ],
    "sweep2": [
        [185, 133, 15, 19, 311, 122, 10, 17],
        [186, 133, 15, 19, 308, 122, 10, 17],
        [181, 133, 13, 19, 301, 122, 10, 16],
        [171, 133, 15, 19, 300, 123, 10, 17],
        [162, 134, 15, 19, 292, 123, 10, 16],
        [149, 135, 16, 20, 289, 123, 11, 17],
        [140, 135, 16, 20, 292, 123, 12, 17],
        [133, 136, 17, 20, 296, 125, 13, 17],
        [140, 136, 17, 20, 309, 125, 13, 17],
    ],
}
ANGLES = np.linspace(0, 2 * np.pi, 64, endpoint=False)
COS = np.cos(ANGLES)
SIN = np.sin(ANGLES)


def wheel(gray, seed, previous):
    """Find the dark tire / brighter rim boundary around a coarse search window."""
    x, y, rx, ry = seed
    centers_x = np.arange(-12, 13, 4)
    centers_y = np.arange(-7, 8, 3)
    offsets = np.array(np.meshgrid(centers_x, centers_y, [.65, .85, 1.05, 1.25],
                                   [.85, 1.0, 1.15])).reshape(4, -1).T
    options = offsets * [1, 1, rx, ry] + [x, y, 0, 0]
    if previous is not None and abs(previous[0] - x) < 24:
        prior_offsets = offsets[np.abs(offsets[:, 0]) <= 4]
        options = np.vstack((options, prior_offsets * [1, 1, rx, ry]
                             + [previous[0], previous[1], 0, 0]))

    def fit(candidates):
        cx, cy, a, b, angle = candidates.T[:, :, None]
        theta = np.deg2rad(angle)
        horizontal = a * COS * np.cos(theta) - b * SIN * np.sin(theta)
        vertical = a * COS * np.sin(theta) + b * SIN * np.cos(theta)
        ratios = np.array([.81, .93, 1.04, 1.13])[None, None, :]
        xx = cx[:, :, None] + horizontal[:, :, None] * ratios
        yy = cy[:, :, None] + vertical[:, :, None] * ratios
        values = cv.remap(gray, xx.reshape(-1, 256).astype('f'),
                          yy.reshape(-1, 256).astype('f'), cv.INTER_LINEAR,
                          borderMode=cv.BORDER_REPLICATE).reshape(-1, 64, 4).astype('f')
        contrast = values[:, :, :2].max(axis=2) - values[:, :, 2:].mean(axis=2)
        sectors = np.clip(contrast, -14, 36).reshape(-1, 4, 16).mean(axis=2)
        score = .65 * sectors.mean(axis=1) + .35 * sectors.min(axis=1)
        score -= .14 * np.abs(candidates[:, 0] - x) + .23 * np.abs(candidates[:, 1] - y)
        score -= .55 * np.abs(candidates[:, 3] - ry) + .035 * np.abs(candidates[:, 4])
        if previous is not None:
            score -= .10 * np.abs(candidates[:, 0] - previous[0])
        index = int(np.argmax(score))
        return candidates[index], contrast[index], float(score[index])

    best, _, _ = fit(np.column_stack((options, np.zeros(len(options)))))
    offsets = np.array(np.meshgrid([-2, 0, 2], [-1.5, 0, 1.5], [-1, 0, 1],
                                   [-1, 0, 1], [-12, 0, 12])).reshape(5, -1).T
    best, contrast, score = fit(best + offsets)
    support = float(np.mean(contrast > 9))
    if score < 2 or support < .30 or not (0 < best[2] <= best[3] * 1.15):
        return None, support
    return best, support


def road_warp(old, new, top):
    """Track static asphalt. The warp maps old road pixels into the new image."""
    mask = np.zeros_like(old)
    mask[round(len(old) * top):, 8:-8] = 255
    src = cv.goodFeaturesToTrack(old, 380, .009, 5, mask=mask, blockSize=5)
    if src is None or len(src) < 20:
        return None, 0, None
    lk = dict(winSize=(25, 25), maxLevel=3)
    dst, forward, _ = cv.calcOpticalFlowPyrLK(old, new, src, None, **lk)
    back, backward, _ = cv.calcOpticalFlowPyrLK(new, old, dst, None, **lk)
    good = (forward[:, 0] == 1) & (backward[:, 0] == 1)
    good &= np.linalg.norm(back[:, 0] - src[:, 0], axis=1) < 1.0
    good &= dst[:, 0, 1] >= (top - .015) * len(old)
    src, dst = src[good, 0], dst[good, 0]
    if len(src) < 20:
        return None, 0, None
    warp, inliers = cv.findHomography(src, dst, cv.RANSAC, 1.7)
    if warp is None:
        return None, 0, None
    selected = inliers[:, 0].astype(bool)
    count = int(selected.sum())
    if count < 18 or count < .55 * len(src):
        return None, count, None
    road = src[selected]
    if np.ptp(road[:, 0]) < .35 * old.shape[1] or np.ptp(road[:, 1]) < .10 * old.shape[0]:
        return None, count, None
    prediction = cv.perspectiveTransform(road[None], warp)[0]
    error = float(np.median(np.linalg.norm(prediction - dst[selected], axis=1)))
    return warp, count, error


def select_profile(video, args):
    if args.seeds:
        rows = np.asarray(json.loads(Path(args.seeds).read_text()), dtype=float)
        if (rows.ndim != 2 or rows.shape[1] != 9 or len(rows) < 1
                or not np.isfinite(rows).all() or np.any(np.diff(rows[:, 0]) <= 0)
                or not np.all((rows[:, 0] >= 0) & (rows[:, 0] <= 1))
                or not np.all((rows[:, 1:] > 0) & (rows[:, 1:] <= 2))
                or np.any(rows[:, [3, 4, 7, 8]] > .2)
                or np.any(rows[:, [1, 2, 5, 6]] > 1)):
            raise ValueError("seeds must contain ordered [fraction, fx,fy,frx,fry, bx,by,brx,bry] rows")
        rows[:, 1:] *= [1, 202 / 360, 1, 202 / 360] * 2
        return "custom", rows
    key = args.profile or video.stem.removesuffix("-slow")
    if key in PROFILES:
        values = np.array(PROFILES[key]) / 360
        return key, np.column_stack((np.linspace(0, 1, len(values)), values))
    return "unconfigured", None


def scalar(value):
    return round(float(value), 5)


def vector(value):
    return [scalar(v) for v in value]


def smooth_rates(samples, sample_hz):
    fields = ("road_speed_axles_s", "road_forward_axles_s", "road_lateral_axles_s")
    span = max(2, round(.2 * sample_hz))
    for index, row in enumerate(samples):
        if fields[0] not in row:
            continue
        start = max(1, index - span // 2)
        end = min(len(samples), index + (span + 1) // 2)
        window = [item for item in samples[start:end] if fields[0] in item]
        if len(window) < max(2, math.ceil((end - start) * .67)):
            continue
        for field in fields:
            row[field + "_smoothed"] = scalar(np.mean([item[field] for item in window]))


def summary(samples, sample_hz):
    result = {}
    for field in ("nose_image_deg", "front_rim_minor_major", "rear_rim_minor_major",
                  "front_minus_rear_rim_ratio", "road_speed_axles_s", "road_forward_axles_s",
                  "road_lateral_axles_s"):
        sample_field = field + "_smoothed" if field.startswith("road_") else field
        pairs = [(row["t_s"], row[sample_field]) for row in samples if sample_field in row]
        if not pairs:
            continue
        times, values = np.array(pairs).T
        if field == "nose_image_deg":
            angles = np.deg2rad(values)
            center = np.rad2deg(np.arctan2(np.sin(angles).mean(), np.cos(angles).mean()))
            values = center + (values - center + 180) % 360 - 180
        result[field] = {"n": len(values), "p10": scalar(np.quantile(values, .1)),
                         "median": scalar(np.median(values)), "p90": scalar(np.quantile(values, .9))}
        if field == "road_forward_axles_s":
            for key, mask in (("first_0_5s", times <= .5),
                              ("last_0_5s", times >= samples[-1]["t_s"] - .5)):
                if np.count_nonzero(mask) >= max(3, math.ceil(.5 * sample_hz * .5)):
                    result[field][key] = scalar(np.median(values[mask]))
            windows = [(t, values[np.abs(times - t) <= .25]) for t in times
                       if .5 <= t <= samples[-1]["t_s"] - .5]
            medians = [(np.median(v), t) for t, v in windows if len(v) >= max(4, math.ceil(.5 * sample_hz * .5))]
            if medians:
                minimum, center = min(medians)
                result[field]["middle_min_0_5s"] = scalar(minimum)
                result[field]["middle_min_center_s"] = scalar(center)
    return result


def measure(video, args):
    started = time.monotonic()
    cv.setNumThreads(1)
    cv.setRNGSeed(0)
    cap = cv.VideoCapture(str(video))
    fps = cap.get(cv.CAP_PROP_FPS)
    total = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv.CAP_PROP_FRAME_HEIGHT))
    if not cap.isOpened() or fps <= 0 or total < 2 or width <= 0 or height <= 0:
        cap.release()
        raise ValueError("video must decode and expose a valid frame rate and duration")
    stride = max(1, round(fps / args.hz))
    profile, seeds = select_profile(video, args)
    grid_width = args.width
    grid_height = round(height * grid_width / width)
    samples = []
    old_gray = old_ground = old_index = old_position = None
    previous = [None, None]
    for index in range(total):
        if not cap.grab():
            break
        if index % stride:
            continue
        ok, frame = cap.retrieve()
        if not ok:
            continue
        gray = cv.cvtColor(cv.resize(frame, (grid_width, grid_height),
                                     interpolation=cv.INTER_AREA), cv.COLOR_BGR2GRAY)
        row = {"frame": index, "t_s": scalar(index / fps)}
        ground = None
        if seeds is not None:
            expected = [np.interp(index / (total - 1), seeds[:, 0], col) * grid_width
                        for col in seeds[:, 1:].T]
            front, fs = wheel(gray, expected[:4], previous[0])
            rear, rs = wheel(gray, expected[4:], previous[1])
            previous = [front, rear]
            for name, fit, support in (("front", front, fs), ("rear", rear, rs)):
                row[f"{name}_rim_support"] = scalar(support)
                if fit is not None:
                    row[f"{name}_rim_xy_rx_ry_px"] = vector(fit[:4] * width / grid_width)
                    ratio = min(fit[2:4]) / max(fit[2:4])
                    row[f"{name}_rim_minor_major"] = scalar(ratio)
                    if ratio <= .88:
                        axis = fit[4] + (90 if fit[3] > fit[2] else 0)
                        row[f"{name}_rim_major_axis_image_deg_mod_180"] = scalar(axis % 180)
            if front is not None and rear is not None:
                direction = front[:2] - rear[:2]
                length = np.linalg.norm(direction)
                if length > .08 * grid_width:
                    position = (front[:2] + rear[:2]) / 2
                    ground = position + [0, 1.22 * (front[3] + rear[3]) / 2]
                    row["body_midpoint_px"] = vector(position * width / grid_width)
                    row["nose_image_deg"] = scalar(math.degrees(math.atan2(*direction[::-1])))
                    row["front_minus_rear_rim_ratio"] = scalar(
                        row["front_rim_minor_major"] - row["rear_rim_minor_major"])
                    if old_position is not None:
                        row["body_image_step_px"] = vector((position - old_position) * width / grid_width)
        if old_gray is not None and ground is not None and old_ground is not None:
            # Keep the fit region below the car; use one shared cutoff per pair.
            top = max(args.road_top, (max(ground[1], old_ground[1]) + .025 * grid_height) / grid_height)
            warp, inliers, error = road_warp(old_gray, gray, top)
            row["road_inliers"] = inliers
            row["road_fit_median_px"] = None if error is None else scalar(error * width / grid_width)
            if warp is not None:
                projected = cv.perspectiveTransform(old_ground.astype("f").reshape(1, 1, 2), warp)[0, 0]
                shift = ground - projected
                dt = (index - old_index) / fps
                if np.linalg.norm(projected - old_ground) < .25 * grid_width:
                    row["road_relative_step_px"] = vector(shift * width / grid_width)
                    row["road_speed_axles_s"] = scalar(np.linalg.norm(shift) / (length * dt))
                    forward = np.dot(shift, direction)
                    lateral = direction[0] * shift[1] - direction[1] * shift[0]
                    row["road_forward_axles_s"] = scalar(forward / (length ** 2 * dt))
                    row["road_lateral_axles_s"] = scalar(lateral / (length ** 2 * dt))
        samples.append(row)
        old_gray, old_ground, old_index = gray, ground, index
        old_position = position if ground is not None else None
    cap.release()
    if not samples:
        raise ValueError("no frames decoded")
    with video.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    smooth_rates(samples, fps / stride)
    aggregate = summary(samples, fps / stride)
    return {
        "schema": "parallax-image-motion-v1", "video": video.name, "sha256": digest,
        "width": width, "height": height, "fps_nominal": fps, "frames_metadata": total,
        "profile": profile, "stride": stride, "sample_hz": scalar(fps / stride),
        "opencv": cv.__version__, "analysis_width": grid_width, "road_top_min_fraction": args.road_top,
        "elapsed_s": scalar(time.monotonic() - started),
        "status": ("needs_wheel_seeds" if seeds is None
                   else "measured" if "road_speed_axles_s" in aggregate else "partial"),
        "sample_count": len(samples),
        "road_step_count": sum("road_relative_step_px" in row for row in samples),
        "summary": aggregate, "samples": samples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--profile", choices=PROFILES, help="reuse matching wheel search windows")
    parser.add_argument("--seeds", help="JSON file of wheel search windows in normalized image coordinates")
    parser.add_argument("--road-top", type=float, default=.69, help="minimum y fraction of asphalt ROI")
    parser.add_argument("--hz", type=float, default=60, help="target sample rate")
    parser.add_argument("--width", type=int, default=720, help="analysis width in pixels")
    args = parser.parse_args()
    if not (0 < args.road_top < .9 and 1 <= args.hz <= 60 and 360 <= args.width <= 1280):
        parser.error("expected 0 < --road-top < .9, 1 <= --hz <= 60, 360 <= --width <= 1280")
    if args.profile and args.seeds:
        parser.error("choose one of --profile and --seeds")
    try:
        result = measure(args.video, args)
    except (ValueError, OSError, cv.error) as exc:
        print(json.dumps({"status": "error", "error_type": type(exc).__name__}))
        return 1
    print(json.dumps(result, allow_nan=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
