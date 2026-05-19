#!/usr/bin/env python3
"""
Optimized Video Frame Extraction and Analysis
- Change-detection frame sampling (only meaningful UI changes)
- Batch processing (8 frames per API call)
- Parallel async processing with GPT-4.1
- Image detail: low (85 tokens vs 1000+)
"""

import json
import sys
import os
import tempfile
import asyncio
import base64
from pathlib import Path
from typing import Dict, Any, List, Tuple
from datetime import datetime, timezone

# Load .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # Fallback: manual .env loading
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ[key.strip()] = value.strip()

try:
    import cv2
    import numpy as np
    _HAS_OPENCV = True
except ImportError:
    _HAS_OPENCV = False

try:
    from openai import AzureOpenAI
    _HAS_AZURE_OPENAI = True
except ImportError:
    _HAS_AZURE_OPENAI = False


_VIDEO_EXTS = {".mp4", ".mov", ".avi", ".webm", ".mkv", ".flv", ".wmv", ".m4v"}
_CHANGE_THRESHOLD = 0.02  # 2% pixel change = meaningful UI event
_BATCH_SIZE = 8  # Frames per API call
_JPEG_QUALITY = 70  # Lower quality for faster processing
_IMAGE_DETAIL = "high"  # "low" (85 tokens), "high" (1000+ tokens for maximum accuracy)


def _extract_changeframes(video_path: str, diff_threshold: float = _CHANGE_THRESHOLD) -> List[Tuple[float, bytes]]:
    """
    Extract only frames where screen content meaningfully changed.
    Uses Gaussian blur + frame diff to detect UI interactions.

    Returns:
        List of (timestamp_seconds, jpeg_bytes) tuples
        Typically 30-80 frames for a 15-min UI recording (vs 900 for 1fps)
    """
    if not _HAS_OPENCV:
        return []

    try:
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            print(f"[!] Failed to open video: {video_path}", file=sys.stderr)
            return []

        fps = cap.get(cv2.CAP_PROP_FPS)
        keyframes = []
        prev_gray = None
        frame_idx = 0

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            # Convert to grayscale and blur (reduces noise)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray_blurred = cv2.GaussianBlur(gray, (21, 21), 0)

            # Compare with previous frame
            if prev_gray is not None:
                diff = cv2.absdiff(prev_gray, gray_blurred)
                changed_pixels = np.count_nonzero(diff > 25)
                changed_ratio = changed_pixels / diff.size

                # Only keep frames with meaningful change
                if changed_ratio > diff_threshold:
                    timestamp = frame_idx / fps
                    # Encode as JPEG bytes
                    ret, jpeg_bytes = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, _JPEG_QUALITY])
                    if ret:
                        keyframes.append((timestamp, jpeg_bytes.tobytes()))

            prev_gray = gray_blurred
            frame_idx += 1

        cap.release()
        return keyframes

    except Exception as e:
        print(f"[!] Frame extraction failed: {e}", file=sys.stderr)
        return []


def _frame_to_base64(frame_bytes: bytes) -> str:
    """Convert JPEG bytes to base64 string."""
    return base64.b64encode(frame_bytes).decode('utf-8')


def _format_timestamp(seconds: float) -> str:
    """Convert seconds to MM:SS format."""
    mins, secs = divmod(int(seconds), 60)
    return f"{mins:02d}:{secs:02d}"


async def _analyze_batch_async(client: AzureOpenAI, batch: List[Tuple[float, bytes]]) -> List[Dict[str, Any]]:
    """
    Analyze a batch of frames (up to 8) in a single API call.
    Compares consecutive frames to detect ACTUAL changes.
    Uses medium detail for better text reading accuracy.
    """
    # Build message content with timestamps and images
    content = []

    for idx, (timestamp, frame_bytes) in enumerate(batch):
        # Add timestamp label
        content.append({
            "type": "text",
            "text": f"[Frame {idx+1} at {_format_timestamp(timestamp)}]"
        })
        # Add image with medium detail for better accuracy
        content.append({
            "type": "image_url",
            "image_url": {
                "url": f"data:image/jpeg;base64,{_frame_to_base64(frame_bytes)}",
                "detail": _IMAGE_DETAIL
            }
        })

    # Add detailed analysis prompt - report ALL actions with confidence levels
    content.append({
        "type": "text",
        "text": """You are analyzing sequential ERP screen captures. Report ALL visible actions with confidence levels.

ACCURACY FIRST - READ TEXT EXACTLY:
- Tag numbers: Read precisely (e.g., "852", "867", "868")
- Part numbers: Every character (e.g., "E002-MB600S", "E002-LFE10220V")
- Quantities: Exact decimals (e.g., "5.00", "0.20", "6.00")
- Location/Bin codes: As shown (e.g., "01", "OSE")
- If text is blurry/unclear: note in confidence level

REPORT ALL ACTIONS:
1. Clicked on field/cell → {"action": "clicked", "element": "field_name + identifier"}
2. Typed/entered value → {"action": "entered_text", "element": "field_name", "value": "EXACT_VALUE"}
3. Selected from dropdown → {"action": "selected", "element": "dropdown", "value": "OPTION"}
4. Selected grid row → {"action": "selected_row", "element": "Tag XXX or identifier"}
5. Dialog open/close → {"action": "dialog_opened/closed", "element": "dialog_name"}
6. Navigation/page change → {"action": "navigation", "element": "page_name"}

ALWAYS INCLUDE CONFIDENCE LEVEL:
- "confidence": "high" = clearly visible, text readable
- "confidence": "medium" = partially visible, mostly readable
- "confidence": "low" = obscured/unclear but action detected
- "confidence": "uncertain" = action unclear, include "note": "reason why"

Return JSON array with ALL interactions detected:
[
  {"timestamp": "MM:SS", "action": "clicked", "element": "Quantity field (Tag 852)", "confidence": "high"},
  {"timestamp": "MM:SS", "action": "entered_text", "element": "Quantity (Tag 852)", "value": "5.00", "confidence": "high"},
  {"timestamp": "MM:SS", "action": "selected_row", "element": "Tag 867", "confidence": "high"},
  {"timestamp": "MM:SS", "action": "entered_text", "element": "Lot Number (Tag 867)", "value": "09060002", "confidence": "high"},
  {"timestamp": "MM:SS", "action": "none", "element": "screen", "details": "No visible action, screen stable", "confidence": "high"}
]"""
    })

    try:
        # Call GPT-4.1 with low detail images
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model="gpt-4.1-1",
            messages=[{"role": "user", "content": content}],
            max_tokens=1500,
            temperature=0.3,
            response_format={"type": "json_object"}
        )

        response_text = response.choices[0].message.content

        # Parse JSON response
        try:
            result = json.loads(response_text)
            if isinstance(result, dict):
                # Try multiple possible keys for the interactions array
                if "actions" in result:
                    return result["actions"]
                elif "interactions" in result:
                    interactions = result["interactions"]
                    return interactions if isinstance(interactions, list) else []
                elif "analysis" in result:
                    analysis = result["analysis"]
                    return analysis if isinstance(analysis, list) else []
                else:
                    return []
            elif isinstance(result, list):
                return result
            else:
                return []
        except json.JSONDecodeError:
            return []

    except Exception as e:
        print(f"[!] Batch analysis failed: {e}", file=sys.stderr)
        return []


async def _analyze_video_async(video_path: str, case_id: str) -> Dict[str, Any]:
    """
    Optimized async video analysis:
    1. Change-detection frame extraction (~30-80 frames for 15min video)
    2. Batch processing (8 frames per API call)
    3. Parallel chunk processing
    """
    result = {
        "case_id": case_id,
        "file_path": video_path,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "type": "video",
        "status": "success",
        "video_metadata": {},
        "frames_analyzed": 0,
        "ui_interactions": [],
        "errors": []
    }

    if not _HAS_OPENCV:
        result["status"] = "error"
        result["errors"].append("OpenCV not installed")
        return result

    # Validate file
    file_path = Path(video_path)
    if not file_path.exists():
        result["status"] = "error"
        result["errors"].append(f"Video file not found: {video_path}")
        return result

    # Extract change-detected frames
    print(f"[*] Extracting change-detected frames from: {file_path.name}", file=sys.stderr)
    keyframes = _extract_changeframes(video_path, diff_threshold=_CHANGE_THRESHOLD)

    if not keyframes:
        result["status"] = "error"
        result["errors"].append("Failed to extract frames")
        return result

    print(f"[*] Extracted {len(keyframes)} change-detected frames (vs ~{int(file_path.stat().st_size / 1024 / 1024 * 30)} at 1fps)", file=sys.stderr)

    # Initialize Azure OpenAI client
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    api_key = os.getenv("AZURE_OPENAI_KEY")

    if not endpoint or not api_key:
        result["status"] = "error"
        result["errors"].append("AZURE_OPENAI_ENDPOINT / AZURE_OPENAI_KEY not configured")
        return result

    try:
        client = AzureOpenAI(
            api_key=api_key,
            api_version="2024-02-15-preview",
            azure_endpoint=endpoint
        )
    except Exception as e:
        result["status"] = "error"
        result["errors"].append(f"Failed to initialize Azure OpenAI: {str(e)}")
        return result

    # Batch frames into chunks
    chunks = [keyframes[i:i+_BATCH_SIZE] for i in range(0, len(keyframes), _BATCH_SIZE)]
    print(f"[*] Processing {len(chunks)} batches of up to {_BATCH_SIZE} frames each (parallel)...", file=sys.stderr)

    # Process all chunks in parallel
    try:
        tasks = [_analyze_batch_async(client, chunk) for chunk in chunks]
        batch_results = await asyncio.gather(*tasks)

        # Flatten results
        all_interactions = []
        for batch_result in batch_results:
            if isinstance(batch_result, list):
                all_interactions.extend(batch_result)

        result["ui_interactions"] = all_interactions
        result["frames_analyzed"] = len(keyframes)

        result["video_metadata"] = {
            "frames_extracted": len(keyframes),
            "batches_processed": len(chunks),
            "analysis_method": "Change-detection + frame comparison + GPT-4.1 medium detail",
            "image_detail": f"{_IMAGE_DETAIL} (better text accuracy, conservative reporting)",
            "confidence_levels": "Track before/after values with accuracy confidence"
        }

        print(f"[✓] Video analysis complete: {len(keyframes)} frames, {len(all_interactions)} interactions detected", file=sys.stderr)

    except Exception as e:
        result["status"] = "error"
        result["errors"].append(f"Batch processing failed: {str(e)}")

    return result


def analyze_video_locally(video_path: str, case_id: str) -> Dict[str, Any]:
    """
    Sync wrapper for async video analysis.
    Runs analysis directly without progress monitoring.
    """
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(_analyze_video_async(video_path, case_id))
        return result
    finally:
        loop.close()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python analyze_video_local.py <VIDEO_PATH> <CASE_ID>")
        sys.exit(1)

    video_path = sys.argv[1]
    case_id = sys.argv[2]

    result = analyze_video_locally(video_path, case_id)
    print(json.dumps(result, indent=2))
