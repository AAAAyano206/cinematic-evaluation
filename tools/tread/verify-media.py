#!/usr/bin/env python3
"""Audit normal.mp4 and slow.mp4 in each directory. Output is one JSON object."""
import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

SHA256 = re.compile(r"[0-9a-f]{64}")


class AuditError(Exception):
    pass


class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        raise AuditError(message)


def fraction(value):
    try:
        return Fraction(str(value))
    except (ValueError, ZeroDivisionError):
        return None


def integer(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def run(executable, arguments):
    command = [executable, *arguments]
    try:
        result = subprocess.run(
            command, check=False, capture_output=True, text=True,
            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
            env={**os.environ, "LC_ALL": "C"},
        )
    except OSError as error:
        raise AuditError(f"{executable}: {error}") from error
    if result.returncode or result.stderr.strip():
        detail = result.stderr.strip()[-3000:] or f"exit {result.returncode}"
        raise AuditError(f"{executable}: {detail}")
    return result.stdout


def sha_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sequence_digest(hashes):
    return hashlib.sha256(b"".join(map(bytes.fromhex, hashes))).hexdigest()


def file_identity(path):
    info = path.stat()
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def probe(path):
    result = run("ffprobe", [
        "-v", "error", "-threads", "1", "-protocol_whitelist", "file",
        "-select_streams", "v:0", "-show_streams", "-show_frames", "-show_packets",
        "-show_data_hash", "sha256", "-show_entries",
        "stream=codec_name,time_base,avg_frame_rate,r_frame_rate,start_pts,duration_ts,"
        "nb_frames,width,height,pix_fmt:frame=best_effort_timestamp,pts,duration,pkt_duration,"
        "width,height,pix_fmt:packet=pts,dts,duration,data_hash",
        "-of", "json", str(path),
    ])
    data = json.loads(result)
    streams = data.get("streams", [])
    if len(streams) != 1:
        raise AuditError("missing first video stream")
    combined = data.get("packets_and_frames")
    if combined is None:
        frames, packets = data.get("frames", []), data.get("packets", [])
    else:
        frames = [row for row in combined if row.get("type") == "frame"]
        packets = [row for row in combined if row.get("type") == "packet"]
    return streams[0], frames, packets


def decode_hashes(path):
    result = run("ffmpeg", [
        "-nostdin", "-v", "error", "-xerror", "-threads", "1",
        "-protocol_whitelist", "file", "-err_detect", "explode", "-noautorotate",
        "-copyts", "-i", str(path), "-map", "0:v:0", "-an", "-sn", "-dn",
        "-fps_mode", "passthrough", "-enc_time_base", "demux", "-c:v", "rawvideo",
        "-pix_fmt", "+", "-threads:v", "1", "-f", "framehash", "-hash", "sha256",
        "pipe:1",
    ])
    base = None
    rows = []
    for line in result.splitlines():
        if line.startswith("#tb 0:"):
            base = fraction(line.split(":", 1)[1])
        elif line and not line.startswith("#"):
            fields = [field.strip() for field in line.split(",")]
            if len(fields) != 6 or not SHA256.fullmatch(fields[5]):
                raise AuditError("unexpected FFmpeg framehash row")
            rows.append((int(fields[2]), fields[5]))
    if not rows or not base or base <= 0:
        raise AuditError("no decoded frame hashes or no framehash time base")
    return base, rows


def summarize_duplicates(hashes, include_frames):
    first_seen = {}
    previous = None
    repeated, adjacent = [], []
    for index, digest in enumerate(hashes):
        # A later repeat can be adjacent or separated by intervening motion.
        if digest in first_seen:
            repeated.append([first_seen[digest], index])
        else:
            first_seen[digest] = index
        if digest == previous:
            adjacent.append(index)
        previous = digest
    return {
        "unique_frames": len(first_seen),
        "repeated_frames": len(repeated),
        "adjacent_repeats": len(adjacent),
        "first_repeat_pairs": repeated if include_frames else repeated[:20],
        "adjacent_repeat_indices": adjacent if include_frames else adjacent[:20],
    }


def inspect(path, include_frames):
    if not path.is_file():
        raise AuditError("missing regular file")
    before = file_identity(path)
    file_sha256 = sha_file(path)
    stream, frames, packets = probe(path)
    hash_base, hashed_rows = decode_hashes(path)
    if before != file_identity(path):
        raise AuditError("file changed during audit")
    time_base = fraction(stream.get("time_base"))
    if not time_base or time_base <= 0 or not frames:
        raise AuditError("no frame timing data or invalid stream time base")

    hashes = [digest for _, digest in hashed_rows]
    pts = [
        integer(frame.get("best_effort_timestamp", frame.get("pts")))
        for frame in frames
    ]
    frame_pts = [integer(frame.get("pts")) for frame in frames]
    durations = [integer(frame.get("duration", frame.get("pkt_duration"))) for frame in frames]
    packet_hashes = [str(packet.get("data_hash", "")).split(":")[-1].lower() for packet in packets]
    packets_hashed = bool(packet_hashes) and all(SHA256.fullmatch(digest) for digest in packet_hashes)
    missing = [i for i, stamp in enumerate(pts) if stamp is None]
    missing_original_pts = [i for i, stamp in enumerate(frame_pts) if stamp is None]
    changed_original_pts = [
        i for i, (original, best) in enumerate(zip(frame_pts, pts))
        if original is not None and best is not None and original != best
    ]
    steps = [b - a if a is not None and b is not None else None for a, b in zip(pts, pts[1:])]
    nonincreasing = [i for i, delta in enumerate(steps, 1) if delta is not None and delta <= 0]
    distinct_steps = sorted({delta for delta in steps if delta is not None})
    count_matches = len(frames) == len(hashed_rows)
    pts_disagreements = [
        i for i, (stamp, (decoded, _)) in enumerate(zip(pts, hashed_rows))
        if stamp is not None and stamp * time_base != decoded * hash_base
    ]
    declared = integer(stream.get("nb_frames"))
    stream_duration = integer(stream.get("duration_ts"))
    last_duration = durations[-1]
    if last_duration is not None and last_duration <= 0:
        last_duration = None
    if last_duration is None and len(distinct_steps) == 1 and distinct_steps[0] > 0:
        last_duration = distinct_steps[0]

    geometry = [(f.get("width"), f.get("height"), f.get("pix_fmt")) for f in frames]
    checks = {
        "frame_count_matches_decode": count_matches,
        "frame_count_matches_container": None if declared is None else declared == len(frames),
        "all_presentation_timestamps_present": not missing and not missing_original_pts,
        "original_pts_match_presentation_order": not missing and not missing_original_pts and not changed_original_pts,
        "presentation_timestamps_strictly_increasing": not missing and not nonincreasing,
        "presentation_timestamps_match_decoder": count_matches and not missing and not pts_disagreements,
        "all_video_packets_hashed": packets_hashed,
    }
    duration = (
        (pts[-1] - pts[0] + last_duration) * time_base
        if pts[0] is not None and pts[-1] is not None and last_duration is not None
        else stream_duration * time_base if stream_duration is not None else None
    )
    report = {
        "path": str(path),
        "ok": all(value is not False for value in checks.values()),
        "size_bytes": before[2],
        "sha256": file_sha256,
        "stream": {
            "codec": stream.get("codec_name"),
            "width": stream.get("width"),
            "height": stream.get("height"),
            "pixel_format": stream.get("pix_fmt"),
            "average_fps": stream.get("avg_frame_rate"),
            "nominal_fps": stream.get("r_frame_rate"),
            "declared_frames": declared,
        },
        "frame_count": len(frames),
        "decoded_hash_count": len(hashes),
        "packet_count": len(packets),
        "ordered_decoded_frame_sha256": sequence_digest(hashes),
        "ordered_video_packet_sha256": sequence_digest(packet_hashes) if packets_hashed else None,
        "timing": {
            "time_base": str(time_base),
            "first_pts": pts[0],
            "last_pts": pts[-1],
            "last_frame_duration_ticks": last_duration,
            "container_duration_ticks": stream_duration,
            "duration_seconds": float(duration) if duration is not None else None,
            "duration_exact": str(duration) if duration is not None else None,
            "constant_pts_step_ticks": distinct_steps[0] if len(distinct_steps) == 1 else None,
            "distinct_pts_step_count": len(distinct_steps),
            "first_missing_pts_indices": missing[:20],
            "first_missing_original_pts_indices": missing_original_pts[:20],
            "first_original_pts_disagreement_indices": changed_original_pts[:20],
            "first_nonincreasing_pts_indices": nonincreasing[:20],
            "first_decoder_pts_disagreement_indices": pts_disagreements[:20],
        },
        "duplicates": summarize_duplicates(hashes, include_frames),
        "checks": checks,
    }
    if include_frames:
        report["frames"] = [
            {"index": i, "pts": pts[i], "original_pts": frame_pts[i],
             "duration_ticks": durations[i], "sha256": digest}
            for i, digest in enumerate(hashes[:len(pts)])
        ]
        report["packets"] = packets
    return report, {
        "hashes": hashes, "packet_hashes": packet_hashes if packets_hashed else None,
        "pts": pts, "base": time_base, "duration": duration, "geometry": geometry,
    }


def compare_timing(normal, slow, expected_factor):
    first, second = normal["pts"], slow["pts"]
    ready = (
        len(first) == len(second) and all(x is not None for x in first)
        and all(x is not None for x in second)
    )
    if not ready:
        return {"ok": False, "reason": "frame timestamps cannot be paired"}

    normal_time = [(stamp - first[0]) * normal["base"] for stamp in first]
    slow_time = [(stamp - second[0]) * slow["base"] for stamp in second]
    normal_duration, slow_duration = normal["duration"], slow["duration"]
    observed = (
        slow_time[-1] / normal_time[-1] if normal_time[-1] > 0
        else slow_duration / normal_duration if normal_duration and slow_duration is not None
        else None
    )
    factor = expected_factor if expected_factor is not None else observed
    if factor is None or factor <= 1:
        return {"ok": False, "reason": "no playback slowdown",
                "observed_factor": str(observed) if observed is not None else None}

    # Compare in presentation order. Allow one timestamp tick of each clock.
    tolerance = slow["base"] + factor * normal["base"]
    errors = [abs(b - factor * a) for a, b in zip(normal_time, slow_time)]
    mismatches = [i for i, error in enumerate(errors) if error > tolerance]
    duration_error = (
        abs(slow_duration - factor * normal_duration)
        if normal_duration is not None and slow_duration is not None else None
    )
    interval_ok = duration_error is not None and duration_error <= tolerance
    observed_slower = observed is not None and observed > 1
    return {
        "ok": observed_slower and not mismatches and interval_ok,
        "factor": str(factor),
        "factor_source": "argument" if expected_factor is not None else "observed_timestamp_span",
        "observed_factor": str(observed) if observed is not None else None,
        "quantization_tolerance_seconds": float(tolerance),
        "max_frame_time_error_seconds": float(max(errors)),
        "frame_timing_mismatch_count": len(mismatches),
        "first_frame_timing_mismatch_indices": mismatches[:20],
        "duration_error_seconds": float(duration_error) if duration_error is not None else None,
        "duration_scales": interval_ok,
    }


def audit_directory(directory, include_frames, expected_factor):
    report = {"directory": str(directory), "ok": False}
    details = {}
    for variant in ("normal", "slow"):
        path = directory / (variant + ".mp4")
        try:
            report[variant], details[variant] = inspect(path, include_frames)
        except (AuditError, OSError, ValueError) as error:
            report[variant] = {"ok": False, "path": str(path), "error": str(error)}
    if len(details) != 2:
        report["same_source"] = None
        return report

    normal, slow = details["normal"], details["slow"]
    first, second = normal["hashes"], slow["hashes"]
    same_count = len(first) == len(second) and report["normal"]["frame_count"] == report["slow"]["frame_count"]
    mismatches = [i for i, (a, b) in enumerate(zip(first, second)) if a != b]
    decoded_match = same_count and not mismatches and normal["geometry"] == slow["geometry"]
    timing = compare_timing(normal, slow, expected_factor)
    packet_match = (
        normal["packet_hashes"] == slow["packet_hashes"]
        if normal["packet_hashes"] is not None and slow["packet_hashes"] is not None else None
    )
    report["same_source"] = {
        "ok": decoded_match and timing["ok"] and report["normal"]["ok"] and report["slow"]["ok"],
        "same_frame_count": same_count,
        "decoded_frames_identical_in_order": decoded_match,
        "decoded_frame_mismatch_count": len(mismatches) + abs(len(first) - len(second)),
        "first_paired_frame_mismatch_indices": mismatches[:20],
        "encoded_video_packets_identical_in_order": packet_match,
        "timing": timing,
    }
    report["ok"] = report["same_source"]["ok"]
    return report


def main():
    parser = JsonParser(description=__doc__, add_help=False)
    parser.add_argument("directories", type=Path, nargs="*")
    parser.add_argument("--frames", action="store_true", help="include every frame and packet")
    parser.add_argument("--slow-factor", metavar="RATIO", help="require a slowdown factor, for example 5 or 5/2")
    parser.add_argument("-h", "--help", action="store_true", help="show help as JSON")
    try:
        args = parser.parse_args()
        if args.help:
            print(json.dumps({"help": parser.format_help()}, ensure_ascii=False))
            return 0
        if not args.directories:
            raise AuditError("provide one or more directories")
        expected = fraction(args.slow_factor)
        if args.slow_factor is not None and (expected is None or expected <= 1):
            raise AuditError("--slow-factor must be a rational number greater than 1")
    except AuditError as error:
        print(json.dumps({"schema_version": 1, "ok": False, "error": str(error)}, ensure_ascii=False))
        return 2

    runs = [
        audit_directory(path, args.frames, expected)
        for path in (directory.absolute() for directory in args.directories)
    ]
    passed = all(result["ok"] for result in runs)
    output = {"schema_version": 1, "ok": passed, "decode_threads": 1, "directories": runs}
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
