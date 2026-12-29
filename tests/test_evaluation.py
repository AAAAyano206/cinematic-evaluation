import json
import subprocess
from pathlib import Path

import numpy as np
from cinematic_evaluation import api


def test_first_pose_failure_and_hemisphere_equivalence(tmp_path):
    fixture = Path(__file__).parents[1] / "examples/input.json"
    report = api.run(json.loads(fixture.read_text()), tmp_path)
    assert report["status"] == "fail"
    assert report["issues"][0]["first_frame"] == 1
    assert (
        api._orientation_deg(np.array([[1, 0, 0, 0]]), np.array([[-1, 0, 0, 0]])).item()
        == 0
    )


def test_video_decode_detects_freeze(tmp_path):
    video = tmp_path / "freeze.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=gray:s=160x90:r=6",
            "-frames:v",
            "6",
            "-threads",
            "1",
            "-c:v",
            "libx264",
            str(video),
        ],
        check=True,
    )
    report = api.evaluate(
        video,
        [{"frame": i, "coverage": {"car-a": 1.0}} for i in range(6)],
        {"width": 160, "height": 90, "fps": 6, "frame_count": 6, "id": "freeze"},
        "car-a",
    )
    assert report["metrics"]["decoded_frames"] == 6
    assert [(row["code"], row["first_frame"]) for row in report["issues"]] == [
        ("freeze", 0)
    ]
