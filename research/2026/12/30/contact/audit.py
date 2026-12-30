"""Read-only audit of two-car Coupled motion packages. Print one JSON result."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import BadZipFile

import numpy as np

SCAN = Path(__file__).resolve().parents[1] / "2026-12-29-coupled/scan.json"
CARS = ("A", "B")
WHEELS = ("FL", "FR", "RL", "RR")
HUB = np.array([[1.47, .775, -.25], [1.47, -.775, -.25],
                [-1.28, .775, -.25], [-1.28, -.775, -.25]])
CG = .56
ORIGIN = np.array([63.91308799983359, -.4953785852695046, 0.])
ANGLE = .7926187471506534
SPAN, DEPTH, HEIGHT, BEVEL = .981117198022133, .46701759108334673, .37731352270115165, .615
RADIUS, HALF_WIDTH = .322, .106
EPS = 1e-7
INVERTED_DEG = 175.


def array(pack, key, shape, *, optional=False):
    if optional and key not in pack:
        return None
    values = np.asarray(pack[key], dtype=float)
    if values.shape != shape or not np.isfinite(values).all():
        raise ValueError(f"{key} must have shape {shape} and finite numeric values")
    return values


def scalar(value, name):
    values = np.asarray(value, dtype=float)
    if values.shape != () or not np.isfinite(values):
        raise ValueError(f"{name} must be a finite number")
    return float(values)


def metadata(path):
    sidecar = path.with_name("solve.json")
    if not sidecar.is_file():
        return {}
    result = json.loads(sidecar.read_text())
    if not isinstance(result, dict):
        raise ValueError("solve.json must be a JSON object")
    return result


def clock(pack, meta, override):
    fps = scalar(pack.get("fps", meta.get("fps", 120)), "fps")
    if fps <= 0:
        raise ValueError("fps must be positive")
    hz, source = None, None
    for value, label in ((override, "argument"), (pack.get("hz"), "motion"),
                         (meta.get("hz"), "solve.json")):
        if value is not None:
            hz, source = scalar(value, "hz"), label
            break
    if hz is not None and (hz < fps or not np.isclose(hz / fps, round(hz / fps), atol=1e-9, rtol=0)):
        raise ValueError("hz must be a positive integer multiple of fps")
    return fps, hz, source


def curb_config(pack, meta, n, height_override):
    if height_override is not None:
        height = scalar(height_override, "curb height")
    elif "curb_height" in pack:
        height = scalar(pack["curb_height"], "curb_height")
    else:
        height = HEIGHT + scalar(meta.get("height", 0), "solve.json height offset")
    if height <= 0:
        raise ValueError("curb height must be positive")
    angle = scalar(pack.get("angle", meta.get("angle", ANGLE)), "curb angle")
    origin = array(pack, "curb_origin", (3,)) if "curb_origin" in pack else ORIGIN
    origins = np.broadcast_to(origin, (n, 3)).copy()
    if "block" in pack:
        displacement = np.asarray(pack["block"], dtype=float)
        if displacement.shape not in ((3,), (n, 3)) or not np.isfinite(displacement).all():
            raise ValueError("block must be a finite displacement of shape (3,) or (frames, 3)")
        origins += displacement
    return origins, height, angle


def pose(states):
    cy, cp, cr = np.moveaxis(np.cos(states[..., 3:6]), -1, 0)
    sy, sp, sr = np.moveaxis(np.sin(states[..., 3:6]), -1, 0)
    rotation = np.stack([
        cy * cp, -cy * sp * sr - sy * cr, -cy * sp * cr + sy * sr,
        sy * cp, -sy * sp * sr + cy * cr, -sy * sp * cr - cy * sr,
        sp, cp * sr, cp * cr,
    ], axis=-1).reshape(*states.shape[:2], 3, 3)
    centers = states[..., :3] + [0., 0., CG]
    return rotation, centers


def tread_clearances(rotation, centers, mounts, origins, height, angle):
    angular, side = np.meshgrid(np.arange(96) * (2 * np.pi / 96), np.linspace(-1, 1, 5),
                                indexing="ij")
    radial = RADIUS - .009 * side**4
    ring = np.stack([radial * np.cos(angular), HALF_WIDTH * side,
                     radial * np.sin(angular)], axis=-1).reshape(-1, 3)
    weight = np.clip((radial.reshape(-1) - .194) / .104, 0., 1.)
    side = side.reshape(-1)
    along = np.array([np.cos(angle), np.sin(angle), 0.])
    inward = np.array([along[1], -along[0], 0.])
    up = np.array([0., 0., 1.])
    front = -inward + BEVEL * up
    front /= np.linalg.norm(front)
    normals = np.stack([front, inward, along, -along, up, -up])
    bounds = origins @ normals.T + [0., DEPTH, SPAN, SPAN, height, 0.]
    hubs = (HUB + mounts) @ rotation.swapaxes(-1, -2) + centers[:, :, None]
    road = np.empty(hubs.shape[:-1])
    curb = np.empty_like(road)
    for frame in range(len(road)):
        for car in range(len(CARS)):
            mat = rotation[frame, car]
            tire = ring @ mat.T + hubs[frame, car, :, None, :]
            # Recreate the archive's display tread compliance, including the two caps.
            lift = np.clip(-tire[..., 2], 0., .069) * weight
            tire += ((.22 * side * lift)[..., None] * mat[:, 1])
            tire[..., 2] += lift
            if np.min(abs(tire[..., 0] - origins[frame, 0])) < 2.:
                planes = tire @ normals.T - bounds[frame]
                face = planes.argmax(axis=-1)
                crush = np.clip(-planes.max(axis=-1), 0., .080) * weight
                tire += crush[..., None] * normals[face]
            road[frame, car] = tire[..., 2].min(axis=-1)
            curb[frame, car] = (tire @ normals.T - bounds[frame]).max(axis=-1).min(axis=-1)
    return road, curb


def roof_points(rotation, centers, nodes, deformation):
    body = np.broadcast_to(nodes, (*rotation.shape[:2], len(nodes), 3)).copy()
    body[..., 2] -= CG + deformation
    return body @ rotation.swapaxes(-1, -2) + centers[:, :, None]


def minimum(series, fps, sites=None):
    ix = np.unravel_index(series.argmin(), series.shape)
    below = (series < -EPS).reshape(len(series), -1).any(axis=1)
    changes = np.diff(np.r_[False, below, False].astype(np.int8))
    record = dict(minimum_mm=float(series[ix] * 1000), frame=int(ix[0]), time_s=ix[0] / fps,
                  frames_below_zero=int(below.sum()),
                  intervals=[[int(a), int(b)] for a, b in zip(np.flatnonzero(changes == 1),
                                                                np.flatnonzero(changes == -1))])
    if sites is not None:
        record["site"] = sites[ix[1]]
    return record


def damage(values, preceding_supported):
    delta = np.diff(values, axis=0)
    growth = delta > EPS
    shrink = delta < -EPS
    return dict(peak_mm=float(values.max() * 1000), final_peak_mm=float(values[-1].max() * 1000),
                growth_frames=(np.flatnonzero(growth.reshape(len(delta), -1).any(axis=1)) + 1).tolist(),
                shrink_frames=(np.flatnonzero(shrink.reshape(len(delta), -1).any(axis=1)) + 1).tolist(),
                unsupported_growth_frames=(
                    None if preceding_supported is None else
                    (np.flatnonzero((growth & ~preceding_supported).reshape(len(delta), -1).any(axis=1))
                     + 1).tolist()))


def slide(positions, tilt, support, fps):
    qualifies = tilt >= INVERTED_DEG
    eligible = qualifies.copy()
    eligible[:-1] &= qualifies[1:]
    if support is not None:
        eligible &= support
    failures = np.flatnonzero(~eligible)
    start = int(failures[-1] + 1) if len(failures) else 0
    if start == len(eligible):
        return dict(start_frame=None, last_pose_frame=None, net_m=0., path_m=0., pose_span_s=0.)
    xy = positions[start:, :2]
    return dict(start_frame=start, start_s=start / fps, last_pose_frame=len(eligible) - 1,
                net_m=float(np.linalg.norm(xy[-1] - xy[0])),
                path_m=float(np.linalg.norm(np.diff(xy, axis=0), axis=1).sum()),
                pose_span_s=(len(xy) - 1) / fps)


def audit(path, scan, hz_override=None, height_override=None):
    meta = metadata(path)
    motion_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    if "motion_sha256" in meta and meta["motion_sha256"] != motion_hash:
        raise ValueError("motion digest does not match the adjacent solve.json")
    with np.load(path, allow_pickle=False) as pack:
        n = len(pack["teacher"])
        if n < 2:
            raise ValueError("motion package must contain at least two frame-start poses")
        poses = array(pack, "teacher", (n, 28))
        states = np.stack([poses[:, :10], poses[:, 10:20]], axis=1)
        mounts = np.stack([array(pack, key, (n, 4, 3)) for key in ("mounts", "mounts_b")], axis=1)
        loads = array(pack, "loads", (n, 20), optional=True)
        duty = [array(pack, key, (n, 3), optional=True) for key in ("duty", "duty_b")]
        cap = array(pack, "cap", (n, 2, 16), optional=True)
        surface = array(pack, "surface", (n, 2, 16), optional=True)
        roof_data = array(pack, "roof", (n, 2, 16, 16), optional=True)
        fps, hz, hz_source = clock(pack, meta, hz_override)
        origins, curb_height, curb_angle = curb_config(pack, meta, n, height_override)
    model = json.loads(scan.read_text())
    nodes = array(model, "nodes", (16, 4))[:, :3]
    rotation, centers = pose(states)
    road, curb = tread_clearances(rotation, centers, mounts, origins, curb_height, curb_angle)
    surface_source = "surface" if surface is not None else None
    if surface is None and roof_data is not None:
        initial = cap[0] if cap is not None else np.zeros((2, 16))
        surface = np.concatenate([initial[None], roof_data[:-1, :, :, 5]])
        surface_source = "previous_roof_window_final_total_initial_cap_or_zero"
    if cap is not None and np.any(cap < -EPS):
        raise ValueError("cap contains negative permanent deformation")
    if surface is not None and (np.any(surface < -EPS) or
                                (cap is not None and np.any(surface < cap - EPS))):
        raise ValueError("surface is negative or below the same-frame permanent deformation")
    roof_world = roof_points(rotation, centers, nodes, surface) if surface is not None else None

    failures, incomplete, cars = [], [], {}
    wheel_surfaces = {"ground": road, "curb": curb}
    for i, car in enumerate(CARS):
        wheels = {wheel: {name: minimum(field[:, i, j], fps) for name, field in wheel_surfaces.items()}
                  for j, wheel in enumerate(WHEELS)}
        contacts = {name: minimum(field[:, i], fps, WHEELS) for name, field in wheel_surfaces.items()}
        failures.extend(f"{car}.tread_{name}" for name, data in contacts.items() if data["frames_below_zero"])
        roof = minimum(roof_world[:, i, :, 2], fps, list(range(16))) if roof_world is not None else None
        if roof is None:
            incomplete.append(f"{car}.roof_surface")
        else:
            roof["world_xyz_m"] = roof_world[roof["frame"], i, roof["site"]].tolist()
            if roof["frames_below_zero"]:
                failures.append(f"{car}.roof_ground")

        pair = loads[:-1, 10 * i + 3] > 0. if loads is not None else None
        door = damage(poses[:, 20], pair) if i == 0 else None
        if door is not None:
            reference = int(np.ceil(177 * fps / 120))
            door.update(freeze_reference_frame=reference if reference < n else None,
                        freeze_reference_requested_s=177 / 120,
                        spread_from_reference_mm=(float(np.ptp(poses[reference:, 20]) * 1000)
                                                  if reference < n else None))
            if pair is None:
                incomplete.append(f"{car}.door_load_alignment")
            if door["shrink_frames"] or door["unsupported_growth_frames"]:
                failures.append(f"{car}.door_damage_history")
        if cap is not None:
            support = None
            scope = None
            if roof_data is not None:
                support = roof_data[:-1, i, :, 0] > 0.
                scope = "individual_roof_nodes"
            elif loads is not None:
                support = (loads[:-1, 10 * i + 1] > 0.)[:, None]
                scope = "car_roof_load"
            permanent = damage(cap[:, i], support)
            permanent["support_scope"] = scope
            if support is None:
                incomplete.append(f"{car}.roof_damage_load_alignment")
            if permanent["shrink_frames"] or permanent["unsupported_growth_frames"]:
                failures.append(f"{car}.roof_damage_history")
        else:
            permanent = None
            incomplete.append(f"{car}.permanent_roof_damage")
        tilt = np.degrees(np.arccos(np.clip(rotation[:, i, 2, 2], -1., 1.)))
        supported = None
        if duty[i] is not None and hz is not None:
            counts = duty[i][:, 0]
            full_count = round(hz / fps)
            if np.any((counts < 0) | (counts > full_count) | (counts != np.rint(counts))):
                raise ValueError(f"{car} roof duty does not match hz/fps")
            if loads is not None and np.any((counts > 0) != (loads[:, 10 * i + 1] > 0)):
                raise ValueError(f"{car} roof duty and roof load disagree")
            supported = counts == full_count
        else:
            incomplete.append(f"{car}.supported_inverted_slide")
        cars[car] = dict(tread=contacts, by_wheel=wheels, roof_lowest_node=roof, door_damage=door,
                         door_channel="teacher[:,20]" if door is not None else "not_exported",
                         permanent_roof_damage=permanent,
                         pose_inverted_slide=slide(centers[:, i], tilt, None, fps),
                         supported_inverted_slide=slide(centers[:, i], tilt, supported, fps)
                         if supported is not None else None, max_top_axis_tilt_deg=float(tilt.max()),
                         last_top_axis_tilt_deg=float(tilt[-1]))
    return dict(schema="contact-motion-audit-v1",
                decision="reject" if failures else "incomplete" if incomplete else "review",
                failures=failures, missing_evidence=incomplete,
                motion_sha256=motion_hash,
                scan_sha256=hashlib.sha256(scan.read_bytes()).hexdigest(),
                frames=n, fps=fps, duration_s=n / fps, hz=hz, hz_source=hz_source,
                pose_sampling="window_start", load_sampling="following_half_open_window",
                tread_model="coupled_display_tread_96x5_with_bounded_compliance",
                clearance_tolerance_mm=EPS * 1000, inverted_min_top_axis_tilt_deg=INVERTED_DEG,
                same_frame_roof_source=surface_source, curb_height_m=curb_height,
                curb_angle_rad=curb_angle, cars=cars)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("motion", type=Path)
    parser.add_argument("--scan", type=Path, default=SCAN, help="archived roof-landmark JSON")
    parser.add_argument("--hz", type=float, help="integration rate override for roof-duty verification")
    parser.add_argument("--curb-height", type=float, help="absolute curb height in meters")
    args = parser.parse_args()
    try:
        report = audit(args.motion, args.scan, args.hz, args.curb_height)
    except (OSError, KeyError, ValueError, TypeError, BadZipFile, EOFError) as error:
        print(json.dumps(dict(decision="invalid_input", error=str(error)), ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
