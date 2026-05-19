#!/usr/bin/env python3
"""
Change-detection keyframe extraction for screen-recording videos.

Uses OpenCV to walk the local MP4 and pick frames where the screen content
actually changed (clicks, navigations, screen transitions, error popups,
auto-refresh wipes). Replaces the heuristic Azure CU keyframe picker, which
was clustering all samples in the first ~25 seconds for longer videos and
missing the actual trigger moments.

Algorithm:
  1. Walk the video at a downsampled rate (default 5 fps) so we don't pay
     full pixel-diff cost for every frame.
  2. For each candidate frame:
       gray = grayscale(frame), then Gaussian blur to suppress noise.
       diff = absdiff(gray, last_kept_gray)
       change_ratio = count(diff > 25) / total_pixels
     If change_ratio > diff_threshold AND time_since_last_kept >= min_gap,
     keep this frame.
  3. Always keep the first frame; always keep the last frame.
  4. If we end up with more than max_frames, downsample uniformly so coverage
     stays even across the whole video.
  5. Save each kept frame as JPEG at the expected
     %TEMP%/video-keyframes-<case_id>/keyframe_<ms>.jpg path so the rest
     of the pipeline (Image Analysis, synthesis) keeps working unchanged.

Returns metadata describing every kept frame so the caller can construct the
keyframes list and downstream OCR.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
    _HAS_CV2 = True
except ImportError:
    cv2 = None  # type: ignore
    np = None  # type: ignore
    _HAS_CV2 = False


def _ms_to_timestamp(ms: int) -> str:
    total = ms / 1000.0
    h = int(total // 3600)
    m = int((total % 3600) // 60)
    s = total % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def _scale_max_frames(duration_seconds: float) -> int:
    """Roughly 1.5 frames per second up to a hard cap, with a sane minimum
    for very short videos."""
    if duration_seconds <= 0:
        return 30
    target = int(duration_seconds * 1.5)
    return max(20, min(80, target))


def extract_change_frames(
    video_path: str,
    case_id: str,
    *,
    diff_threshold: float = 0.02,
    min_gap_seconds: float = 0.5,
    sample_fps: float = 5.0,
    pixel_diff_threshold: int = 25,
    max_frames: Optional[int] = None,
) -> Dict[str, object]:
    """Extract change-detection keyframes from a local MP4.

    Returns:
        {
            "status": "success" | "error",
            "video_metadata": {
                "duration_ms": int,
                "duration_formatted": "HH:MM:SS.mmm",
                "fps": float,
                "frame_count": int,
                "width_pixels": int,
                "height_pixels": int,
            },
            "keyframes": [
                {
                    "index": int,
                    "timestamp_ms": int,
                    "timestamp_formatted": "HH:MM:SS.mmm",
                    "saved_path": str,
                    "change_ratio": float,  # 0.0 for the seed frame
                    "path": str,            # logical id used by downstream
                },
                ...
            ],
            "errors": [...],
        }
    """
    result: Dict[str, object] = {
        "status": "success",
        "video_metadata": {},
        "keyframes": [],
        "errors": [],
    }

    if not _HAS_CV2:
        result["status"] = "error"
        result["errors"].append("opencv-python (cv2) not installed")
        return result

    src = Path(video_path)
    if not src.exists():
        result["status"] = "error"
        result["errors"].append(f"video not found: {video_path}")
        return result

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        result["status"] = "error"
        result["errors"].append(f"cv2 could not open: {video_path}")
        return result

    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    duration_seconds = (frame_count / fps) if fps > 0 else 0.0
    duration_ms = int(duration_seconds * 1000)

    result["video_metadata"] = {
        "duration_ms": duration_ms,
        "duration_formatted": _ms_to_timestamp(duration_ms),
        "fps": fps,
        "frame_count": frame_count,
        "width_pixels": width,
        "height_pixels": height,
    }

    if max_frames is None:
        max_frames = _scale_max_frames(duration_seconds)
    if fps <= 0 or frame_count <= 0:
        result["status"] = "error"
        result["errors"].append("video metadata unreadable (fps/frame_count == 0)")
        cap.release()
        return result

    sample_step = max(1, int(round(fps / sample_fps)))
    min_gap_ms = int(min_gap_seconds * 1000)

    keyframes_dir = Path(tempfile.gettempdir()) / f"video-keyframes-{case_id}"
    keyframes_dir.mkdir(parents=True, exist_ok=True)

    last_kept_gray = None
    last_kept_ms = -10_000
    candidates: List[Dict[str, object]] = []

    frame_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        if frame_idx % sample_step != 0:
            frame_idx += 1
            continue

        ts_ms = int((frame_idx / fps) * 1000) if fps > 0 else frame_idx
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (21, 21), 0)

        keep = False
        change_ratio = 0.0
        if last_kept_gray is None:
            keep = True
        else:
            if (ts_ms - last_kept_ms) >= min_gap_ms:
                diff = cv2.absdiff(last_kept_gray, gray)
                if diff.size:
                    changed = int((diff > pixel_diff_threshold).sum())
                    change_ratio = changed / diff.size
                    if change_ratio >= diff_threshold:
                        keep = True

        if keep:
            candidates.append({
                "frame_idx": frame_idx,
                "timestamp_ms": ts_ms,
                "timestamp_formatted": _ms_to_timestamp(ts_ms),
                "change_ratio": float(change_ratio),
                "_frame": frame,
            })
            last_kept_gray = gray
            last_kept_ms = ts_ms

        frame_idx += 1

    cap.release()

    # Always include the final frame (some bugs only show up at the end —
    # error popups, frozen state, etc.) if the natural sampling missed it.
    if frame_count > 0 and fps > 0:
        last_ts_ms = int(((frame_count - 1) / fps) * 1000)
        if not candidates or (last_ts_ms - int(candidates[-1]["timestamp_ms"])) > 1000:
            cap2 = cv2.VideoCapture(str(src))
            cap2.set(cv2.CAP_PROP_POS_FRAMES, frame_count - 1)
            ret, frame = cap2.read()
            cap2.release()
            if ret:
                candidates.append({
                    "frame_idx": frame_count - 1,
                    "timestamp_ms": last_ts_ms,
                    "timestamp_formatted": _ms_to_timestamp(last_ts_ms),
                    "change_ratio": 0.0,
                    "_frame": frame,
                })

    # Cap to max_frames by uniform downsample (keeps coverage even).
    if len(candidates) > max_frames:
        kept_indices = set()
        # always keep first and last
        kept_indices.add(0)
        kept_indices.add(len(candidates) - 1)
        # evenly distributed picks
        step = (len(candidates) - 1) / (max_frames - 1)
        for i in range(max_frames):
            kept_indices.add(round(i * step))
        candidates = [c for i, c in enumerate(candidates) if i in kept_indices]
        candidates.sort(key=lambda c: c["timestamp_ms"])

    # Persist images and build the public keyframe list.
    keyframes = []
    for i, cand in enumerate(candidates):
        ts_ms = int(cand["timestamp_ms"])
        out_path = keyframes_dir / f"keyframe_{ts_ms}.jpg"
        ok = cv2.imwrite(
            str(out_path),
            cand["_frame"],  # type: ignore
            [int(cv2.IMWRITE_JPEG_QUALITY), 80],
        )
        if not ok:
            continue
        keyframes.append({
            "index": i,
            "timestamp_ms": ts_ms,
            "timestamp_formatted": cand["timestamp_formatted"],
            "saved_path": str(out_path),
            "change_ratio": float(cand["change_ratio"]),
            "path": f"keyframes/{ts_ms}",
        })

    result["keyframes"] = keyframes
    result["video_metadata"]["frames_kept"] = len(keyframes)
    result["video_metadata"]["max_frames_budget"] = max_frames
    result["video_metadata"]["sample_fps"] = sample_fps
    result["video_metadata"]["diff_threshold"] = diff_threshold
    return result


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: python extract_change_frames.py <video_path> <case_id>")
        return 1

    video_path = sys.argv[1]
    case_id = sys.argv[2]
    res = extract_change_frames(video_path, case_id)
    import json
    print(json.dumps(res, indent=2, default=str))
    return 0 if res["status"] == "success" else 2


if __name__ == "__main__":
    sys.exit(main())
