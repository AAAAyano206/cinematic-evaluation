#!/usr/bin/env python3
"""Diagnose tracking residuals against fixed cameras in a static vehicle orbit."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess

for variable in ("OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import cv2 as cv
import numpy as np

cv.setNumThreads(1)
STEP = 4
WINDOW = 13
TRAIN = np.array([0, 1, 2, 10, 11, 12])
TEST = np.array([4, 5, 6, 7, 8])
# Fixed at native-pixel scale before looking at the diagnostic.
FB_MAX, ERROR_MIN, PATCH_MIN, LUMA_MAX = 0.75, 3.0, 0.82, 20.0


def camera_matrices(records, width, height, sensor):
    matrix = []
    for record in records:
        focal = record["lens"] * width / sensor
        cx = (width - 1) / 2 - record.get("shiftx", 0) * width
        cy = (height - 1) / 2 + record.get("shifty", 0) * width
        pinhole = np.array([[focal, 0, -cx], [0, -focal, -cy], [0, 0, -1.]])
        matrix.append(pinhole @ np.linalg.inv(record["pose"])[:3])
    return np.array(matrix)


def project(projection, points):
    camera = points @ projection[:, :3].T + projection[:, 3]
    return camera[:, :2] / camera[:, 2:], camera[:, 2]


def triangulate(projections, positions):
    p = projections[:, None, :, :]
    rows = positions[:, :, :, None] * p[:, :, 2:3, :] - p[:, :, :2, :]
    rows = rows / np.maximum(np.linalg.norm(rows, axis=-1, keepdims=True), 1e-12)
    rows = rows.transpose(1, 0, 2, 3).reshape(positions.shape[1], -1, 4)
    vectors = np.linalg.svd(rows, full_matrices=False)[2][:, -1]
    with np.errstate(divide="ignore", invalid="ignore"):
        return vectors[:, :3] / vectors[:, 3:]


def patch_metrics(before, after, points, tracked):
    result = []
    for p, q in zip(points, tracked):
        a = cv.getRectSubPix(before, (11, 11), tuple(p)).astype(np.float32).ravel()
        b = cv.getRectSubPix(after, (11, 11), tuple(q)).astype(np.float32).ravel()
        luma = abs(float(b.mean() - a.mean()))
        a -= a.mean()
        b -= b.mean()
        norm = float(np.linalg.norm(a) * np.linalg.norm(b))
        result.append((float(a @ b) / norm if norm > 15 else 0, luma))
    return np.array(result)


def track(images, seed):
    xy = [seed[:, 0].copy()]
    valid = [np.ones(len(seed), bool)]
    loop = [np.zeros(len(seed))]
    photo = [np.array([[1., 0.]] * len(seed))]
    current = seed.copy()
    for before, after in zip(images, images[1:]):
        target, forward, _ = cv.calcOpticalFlowPyrLK(before, after, current, None, winSize=(21, 21))
        back, backward, _ = cv.calcOpticalFlowPyrLK(after, before, target, None, winSize=(21, 21))
        discrepancy = np.linalg.norm(back[:, 0] - current[:, 0], axis=1)
        good = forward[:, 0].astype(bool) & backward[:, 0].astype(bool)
        good &= np.isfinite(discrepancy) & np.isfinite(target[:, 0]).all(axis=1)
        target[~good] = current[~good]
        xy.append(target[:, 0].copy())
        valid.append(good)
        loop.append(np.where(good, discrepancy, np.inf))
        photo.append(patch_metrics(before, after, current[:, 0], target[:, 0]))
        current = target
    return tuple(np.array(part) for part in (xy, valid, loop, photo))



def match_end(images, seed, projections, eye, bounds):
    """Match the anchor blocks directly, without tracking through testing frames."""
    start, end = images[0], images[-1]
    source = seed[:, 0]
    rays = np.column_stack((source, np.ones(len(source)))) @ np.linalg.inv(projections[0, :, :3]).T
    with np.errstate(divide="ignore", invalid="ignore"):
        limits = (bounds[None] - eye) / rays[:, None, :]
    near = np.max(np.min(limits, axis=1), axis=1)
    far = np.min(np.max(limits, axis=1), axis=1)
    available = (near < far) & (near > 0) & np.isfinite(near + far)
    near, far = np.where(available, near, 1.), np.where(available, far, 1.)
    best, best_cost = seed.copy(), np.full(len(seed), np.inf)
    near_pixels, _ = project(projections[-1], eye + rays * near[:, None])
    far_pixels, _ = project(projections[-1], eye + rays * far[:, None])
    segment = far_pixels - near_pixels
    segment_length = np.maximum(np.linalg.norm(segment, axis=1), 1e-8)
    for fraction in (0., .25, .65):
        guess, _ = project(projections[-1], eye + rays * (near + fraction * (far - near))[:, None])
        guess = np.array(guess, dtype=np.float32, order="C").reshape(-1, 1, 2).copy()
        target, ok, _ = cv.calcOpticalFlowPyrLK(start, end, seed, guess, winSize=(23, 23),
                                                flags=cv.OPTFLOW_USE_INITIAL_FLOW)
        back, back_ok, _ = cv.calcOpticalFlowPyrLK(end, start, target, seed.copy(), winSize=(23, 23),
                                                    flags=cv.OPTFLOW_USE_INITIAL_FLOW)
        fb = np.linalg.norm(back[:, 0] - source, axis=1)
        vector = target[:, 0] - near_pixels
        offset = abs(segment[:, 0] * vector[:, 1] - segment[:, 1] * vector[:, 0]) / segment_length
        photo = patch_metrics(start, end, source, target[:, 0])
        cost = fb + offset + 2 * (1 - photo[:, 0])
        good = available & ok[:, 0].astype(bool) & back_ok[:, 0].astype(bool)
        good &= (fb <= FB_MAX) & (offset < 1.5) & (photo[:, 0] >= .65) & (cost < best_cost)
        best[good], best_cost[good] = target[good], cost[good]
    return best, np.isfinite(best_cost)


def quantiles(values):
    values = np.array(values, dtype=float)
    return None if not len(values) else np.percentile(values, [50, 90, 95]).round(4).tolist()


def translation_cv(projection, points, residual, folds):
    """Fit one world translation per held-out time. Score only unseen spatial tiles."""
    uv, depth = project(projection, points)
    jac = (projection[:2, :3][None] - uv[:, :, None] * projection[2, :3]) / depth[:, None, None]
    scores = []
    for fold in (0, 1):
        learn = folds != fold
        test = ~learn
        if min(learn.sum(), test.sum()) < 12:
            continue
        a, b = jac[learn].reshape(-1, 3), residual[learn].reshape(-1)
        delta = np.linalg.lstsq(a, b, rcond=None)[0]
        for _ in range(4):
            err = np.linalg.norm(jac[learn] @ delta - residual[learn], axis=1)
            weight = np.repeat(np.sqrt(np.minimum(1, 2.0 / np.maximum(err, 1e-8))), 2)
            delta = np.linalg.lstsq(a * weight[:, None], b * weight, rcond=None)[0]
        err = np.linalg.norm(jac[test] @ delta - residual[test], axis=1)
        base = np.linalg.norm(residual[test], axis=1)
        base90, after90 = np.percentile(base, 90), np.percentile(err, 90)
        scores.append(dict(fold=fold, train=int(learn.sum()), test=int(test.sum()),
                           baseline_p90_px=float(base90), corrected_p90_px=float(after90),
                           relative_p90_gain=float(1 - after90 / max(base90, 1e-8)),
                           translation_m=delta.tolist(), condition=float(np.linalg.cond(a))))
    return scores


def classify(usable, visible, loop, photo, error, edge):
    broken = ~usable | (loop > FB_MAX)
    light = (photo[:, 0] < PATCH_MIN) | (photo[:, 1] > LUMA_MAX)
    labels = np.full(len(error), "consistent", dtype=object)
    labels[error > ERROR_MIN] = "rigid_residual_unexplained"
    labels[light & (error > ERROR_MIN)] = "appearance_candidate"
    labels[broken] = "tracking_outlier"
    labels[(broken | (light & (error > ERROR_MIN))) & edge & visible] = "occlusion_candidate"
    labels[~visible] = "outside_support"
    return labels


def inspect(images, projection, start, eyes, bounds, max_corners):
    width, height = images[0].shape[::-1]
    mask = np.zeros((height, width), np.uint8)
    extent = np.array(np.meshgrid(*bounds.T)).reshape(3, -1).T
    for_corner, _ = project(projection[0], extent)
    cv.fillConvexPoly(mask, cv.convexHull(np.rint(for_corner).astype(np.int32)), 255)
    seed = cv.goodFeaturesToTrack(images[0], max_corners, .005, 9, mask=mask)
    if seed is None:
        return dict(start=start, error="no corners"), [], []
    xy, valid, loops, photo = track(images, seed)
    endpoint, direct = match_end(images, seed, projection, eyes[0], bounds)
    back_xy, back_valid, back_loop, _ = track(images[-1:-4:-1], endpoint)
    fit = direct & valid[:3].all(axis=0) & (loops[:3] <= FB_MAX).all(axis=0)
    fit &= back_valid.all(axis=0) & (back_loop <= FB_MAX).all(axis=0)
    anchor_xy = np.concatenate((xy[:3], back_xy[::-1]))
    ids = np.flatnonzero(fit)
    if not len(ids):
        return dict(start=start, initial=len(seed), error="no anchor tracks"), [], []
    x = triangulate(projection[TRAIN], anchor_xy[:, ids])
    feasible = np.isfinite(x).all(axis=1)
    feasible &= ((x >= bounds[0]) & (x <= bounds[1])).all(axis=1)
    v0, v1 = x - eyes[0], x - eyes[-1]
    cosine = np.einsum("ij,ij->i", v0, v1) / np.maximum(1e-9, np.linalg.norm(v0, axis=1) * np.linalg.norm(v1, axis=1))
    feasible &= cosine < np.cos(np.deg2rad(2))
    anchor_pred = [project(projection[t], x) for t in TRAIN]
    anchor_error = np.linalg.norm(np.array([r[0] for r in anchor_pred]) - anchor_xy[:, ids], axis=2)
    feasible &= (np.array([r[1] for r in anchor_pred]) > 0).all(axis=0)
    feasible &= np.median(anchor_error, axis=0) <= 1.1
    ids, x = ids[feasible], x[feasible]
    if not len(ids):
        return dict(start=start, initial=len(seed), tracked_anchors=int(fit.sum()), error="no in-box anchors"), [], []
    # Whole 96-pixel tiles go to one fold. Split is fixed across the five test frames.
    tiles = np.floor(xy[0, ids] / 96).astype(int)
    folds = (tiles[:, 0] + tiles[:, 1]) % 2
    output, test_results, controls = [], [], []
    for t in TEST:
        expected, depth = project(projection[t], x)
        residual = xy[t, ids] - expected
        error = np.linalg.norm(residual, axis=1)
        visible = ((expected >= 6) & (expected <= np.array([width, height]) - 6)).all(axis=1) & (depth > 0)
        # Sparse nearer points near the ray are a depth-edge cue, not a visibility mask.
        distance = np.sum((expected[:, None, :] - expected[None, :, :]) ** 2, axis=2)
        edge = ((distance < 25 ** 2) & (depth[:, None] - depth[None, :] > .18)).any(axis=1)
        quality = valid[t, ids] & valid[t + 1, ids]
        loop = np.maximum(loops[t, ids], loops[t + 1, ids])
        metrics = np.column_stack((np.minimum(photo[t, ids, 0], photo[t + 1, ids, 0]),
                                   np.maximum(photo[t, ids, 1], photo[t + 1, ids, 1])))
        labels = classify(quality, visible, loop, metrics, error, edge)
        stable = quality & visible & (loop <= FB_MAX) & (metrics[:, 0] >= PATCH_MIN) & (metrics[:, 1] <= LUMA_MAX)
        cv_scores = translation_cv(projection[t], x[stable], residual[stable], folds[stable])
        if stable.sum() >= 24:
            moved, _ = project(projection[t], x[stable] + np.array([.035, -.025, .025]))
            injected = moved - expected[stable] + residual[stable]
            trial = translation_cv(projection[t], x[stable], injected, folds[stable])
            # Balanced opposite motion across points has similar error magnitude but no shared translation.
            signs = np.random.default_rng(start + t).choice([-1., 1.], size=len(injected))
            negative = translation_cv(projection[t], x[stable], injected * signs[:, None], folds[stable])
            if len(trial) == len(negative) == 2:
                controls.append((trial, negative))
        cv_pass = len(cv_scores) == 2 and all(
            row["condition"] < 100 and row["baseline_p90_px"] >= ERROR_MIN
            and row["relative_p90_gain"] >= .25 for row in cv_scores
        )
        if cv_pass:
            labels[(labels == "rigid_residual_unexplained") & stable] = "coherent_3d_candidate"
        counts = {str(label): int((labels == label).sum()) for label in np.unique(labels)}
        diagnostic = np.flatnonzero(labels != "consistent")
        if len(diagnostic) > 16:
            diagnostic = diagnostic[np.argsort(error[diagnostic])[-16:]]
        examples = [dict(track=int(ids[k]), origin=xy[0,ids[k]].tolist(), x=float(xy[t, ids[k], 0]), y=float(xy[t, ids[k], 1]),
                         predicted_xy=expected[k].tolist(), residual_px=float(error[k]),
                         fb_px=float(loop[k]) if np.isfinite(loop[k]) else None,
                         patch_ncc=float(metrics[k, 0]), luma_delta=float(metrics[k, 1]),
                         near_depth_edge=bool(edge[k]), label=str(labels[k])) for k in diagnostic]
        output.append(dict(frame=int(start + t * STEP), counts=counts, stable_quantiles_px=quantiles(error[stable]),
                           common_translation_cv=cv_scores, coherent_frame=cv_pass, examples=examples))
        test_results.extend(zip(labels.tolist(), error.tolist()))
    return dict(start=start, stop=start + STEP * (WINDOW - 1), initial=len(seed),
                tracked_anchors=int(fit.sum()), in_box_anchors=len(ids), holdout=output), test_results, controls


def media_info(video):
    completed = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                "-show_entries", "stream=width,height,nb_frames,avg_frame_rate",
                                "-of", "json", str(video)], check=True, capture_output=True)
    return json.loads(completed.stdout)["streams"][0]


def image_windows(video, width, height, count):
    command = ["ffmpeg", "-v", "error", "-nostdin", "-threads", "1", "-i", str(video),
               "-map", "0:v:0", "-an", "-filter_threads", "1",
               "-vf", f"select=not(mod(n\\,{STEP}))", "-fps_mode", "passthrough",
               "-pix_fmt", "gray", "-threads", "1", "-f", "rawvideo", "pipe:1"]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as decoder:
        images = []
        decoded = 0
        for i in range(0, count, STEP):
            data = decoder.stdout.read(width * height)
            if len(data) != width * height:
                raise RuntimeError(f"video ended before frame {i}")
            decoded += 1
            images.append(np.frombuffer(data, np.uint8).reshape(height, width))
            if len(images) == WINDOW:
                yield i - STEP * (WINDOW - 1), images
                images = []
        if decoder.stdout.read(1) or decoder.wait() != 0:
            raise RuntimeError(f"video and camera record differ after {decoded} sampled frames")


def controls_summary(trials):
    labels = classify(np.array([True, True, False, False, True]), np.ones(5, bool),
                      np.array([.1, .1, 5., 5., .1]), np.array([[.95, 3], [.50, 35], [.95, 4],
                      [.45, 35], [.95, 4]]), np.array([.5, 5., 5., 5., 5.]),
                      np.array([False, False, True, False, False]))
    gain = [min(row["relative_p90_gain"] for row in trial) for trial, _ in trials]
    negative_gain = [min(row["relative_p90_gain"] for row in negative) for _, negative in trials]
    control_error = [np.linalg.norm(np.array(row["translation_m"]) - [.035, -.025, .025])
                     for trial, _ in trials for row in trial]
    return dict(injected_translation_frames=len(trials), injected_translation_worst_fold_gain=quantiles(gain),
                random_sign_worst_fold_gain=quantiles(negative_gain),
                injected_translation_estimate_error_m=quantiles(control_error),
                injected_translation_m=[.035, -.025, .025],
                synthetic_rule_labels=labels.tolist(),
                expected_rule_labels=["consistent", "appearance_candidate", "occlusion_candidate",
                                      "tracking_outlier", "rigid_residual_unexplained"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("camera", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sensor-mm", type=float, default=36.)
    parser.add_argument("--bounds", type=float, nargs=6, default=[-2.49, -1.01, .06, 2.49, 1.01, 1.55],
                        metavar=("X0", "Y0", "Z0", "X1", "Y1", "Z1"))
    parser.add_argument("--max-corners", type=int, default=560)
    args = parser.parse_args()
    records = json.loads(gzip.decompress(args.camera.read_bytes()) if args.camera.suffix == ".gz" else args.camera.read_bytes())
    if [r["i"] for r in records] != list(range(len(records))):
        parser.error("Camera i must be consecutive starting at zero, in decoded presentation order.")
    info = media_info(args.video)
    if int(info.get("nb_frames", len(records))) != len(records):
        parser.error("Video frame count and camera length differ.")
    if len(records) < STEP * (WINDOW - 1) + 1 or args.max_corners < 12 or args.sensor_mm <= 0:
        parser.error("Need at least 49 frames, a positive sensor width and 12 corners.")
    width, height = info["width"], info["height"]
    bounds = np.array(args.bounds).reshape(2, 3)
    if not np.all(bounds[0] < bounds[1]):
        parser.error("Lower vehicle bounds must be below upper bounds.")
    matrix = camera_matrices(records, width, height, args.sensor_mm)
    eyes = np.array([r["pose"] for r in records])[:, :3, 3]
    windows, measurements, controls = [], [], []
    for start, images in image_windows(args.video, width, height, len(records)):
        frame_ids = start + np.arange(WINDOW) * STEP
        window, candidates, injected = inspect(images, matrix[frame_ids], start,
                                                eyes[frame_ids], bounds, args.max_corners)
        windows.append(window)
        measurements.extend(candidates)
        controls.extend(injected)
    categories = {label: dict(count=sum(l == label for l, _ in measurements),
                              quantiles_px=quantiles([e for l, e in measurements if l == label]))
                  for label in sorted({label for label, _ in measurements})}
    output = dict(schema=1, video=str(args.video), camera=str(args.camera), media=info,
                  video_sha256=hashlib.sha256(args.video.read_bytes()).hexdigest(),
                  camera_sha256=hashlib.sha256(args.camera.read_bytes()).hexdigest(),
                  settings=dict(bounds=bounds.tolist(), sensor_mm=args.sensor_mm, step=STEP,
                                anchor_offsets=(TRAIN * STEP).tolist(), holdout_offsets=(TEST * STEP).tolist(),
                                max_corners=args.max_corners, fb_max_px=FB_MAX, min_residual_px=ERROR_MIN,
                                min_patch_ncc=PATCH_MIN, max_patch_luma_delta=LUMA_MAX),
                  complete_windows=len(windows), measured_windows=sum("holdout" in row for row in windows),
                  observations=len(measurements), categories=categories, controls=controls_summary(controls),
                  coherent_frames=sum(row["coherent_frame"] for w in windows for row in w.get("holdout", [])),
                  windows=windows)
    args.out.write_text(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: output[key] for key in ("complete_windows", "measured_windows", "observations",
                                                   "categories", "controls", "coherent_frames")}, indent=2))


if __name__ == "__main__":
    main()
