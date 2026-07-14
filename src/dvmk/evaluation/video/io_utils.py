"""Shared video I/O utilities used by video evaluation metrics."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from dvmk.core.deps import ensure_import


def resolve_video_path(row: Dict[str, Any]) -> Optional[Path]:
    """Resolve a video path from common manifest fields."""
    for key in ("path", "video_path", "file_path", "uri"):
        value = row.get(key)
        if not value:
            continue
        path = Path(str(value)).expanduser()
        if path.exists():
            return path
    return None


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        value = float(value)
        if math.isnan(value) or math.isinf(value):
            return default
        return value
    except (TypeError, ValueError):
        return default


def safe_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def sample_records(data: List[Dict[str, Any]], max_items: Optional[int] = None) -> List[Dict[str, Any]]:
    if max_items is None or max_items <= 0 or len(data) <= max_items:
        return list(data)
    step = max(1, len(data) // max_items)
    return list(data[::step])[:max_items]


def ffprobe_metadata(video_path: Path) -> Dict[str, Any]:
    """Return ffprobe JSON metadata for a local video file."""
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe binary not found in PATH")

    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_format",
        "-show_streams",
        "-print_format", "json",
        str(video_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"ffprobe failed for {video_path}")
    return json.loads(proc.stdout or "{}")


def parse_fps(rate: str | None) -> float:
    if not rate or rate == "0/0":
        return 0.0
    if "/" in rate:
        num, den = rate.split("/", 1)
        den_f = safe_float(den, 0.0)
        return safe_float(num, 0.0) / den_f if den_f else 0.0
    return safe_float(rate, 0.0)


def metadata_from_ffprobe(video_path: Path) -> Dict[str, Any]:
    meta = ffprobe_metadata(video_path)
    streams = meta.get("streams", []) or []
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    fmt = meta.get("format", {}) or {}

    duration = safe_float(video_stream.get("duration"), 0.0) or safe_float(fmt.get("duration"), 0.0)

    return {
        "width": safe_int(video_stream.get("width")),
        "height": safe_int(video_stream.get("height")),
        "fps": parse_fps(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate")),
        "duration_sec": duration,
        "codec": video_stream.get("codec_name") or "",
        "pix_fmt": video_stream.get("pix_fmt") or "",
        "has_audio": bool(audio_stream),
        "audio_sample_rate": safe_int(audio_stream.get("sample_rate")),
        "format_name": fmt.get("format_name") or "",
        "bit_rate": safe_int(fmt.get("bit_rate")),
    }


def metadata_from_opencv(video_path: Path) -> Dict[str, Any]:
    cv2 = ensure_import("cv2", "opencv-python")
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return {"openable": False}

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
    duration = frame_count / fps if fps > 0 else 0.0

    out = {
        "openable": True,
        "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0),
        "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0),
        "fps": fps,
        "duration_sec": duration,
        "frame_count": int(frame_count),
    }
    cap.release()
    return out


def get_video_metadata(row: Dict[str, Any]) -> Dict[str, Any]:
    """Get metadata from ffprobe/OpenCV when a file path exists, else from manifest."""
    path = resolve_video_path(row)

    if path is None:
        return {
            "openable": bool(row.get("openable", True)),
            "width": safe_int(row.get("width")),
            "height": safe_int(row.get("height")),
            "fps": safe_float(row.get("fps")),
            "duration_sec": safe_float(row.get("duration_sec")),
            "codec": str(row.get("codec", "")),
            "has_audio": bool(row.get("has_audio", False)),
            "audio_sample_rate": safe_int(row.get("audio_sample_rate")),
        }

    try:
        meta = metadata_from_ffprobe(path)
        meta["openable"] = True
        return meta
    except Exception:
        return metadata_from_opencv(path)


def iter_sampled_frames(
    video_path: Path,
    *,
    max_frames: int = 32,
    resize_width: Optional[int] = 320,
) -> Iterable[Tuple[int, Any]]:
    """Yield approximately uniformly sampled BGR frames with OpenCV."""
    cv2 = ensure_import("cv2", "opencv-python")
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return

    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if frame_count <= 0:
        frame_indices = list(range(max_frames))
    else:
        step = max(1, frame_count // max_frames)
        frame_indices = list(range(0, frame_count, step))[:max_frames]

    for idx in frame_indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue

        if resize_width and frame.shape[1] > resize_width:
            scale = resize_width / float(frame.shape[1])
            frame = cv2.resize(frame, (resize_width, int(frame.shape[0] * scale)))

        yield idx, frame

    cap.release()


def clip01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))