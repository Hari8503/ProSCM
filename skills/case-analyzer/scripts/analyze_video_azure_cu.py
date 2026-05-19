#!/usr/bin/env python3
"""
Analyze video attachments using Azure Content Understanding SDK.
Extracts transcript, keyframes, timing info, and video metadata.

Usage:
    from analyze_video_azure_cu import analyze_video_file
    result = analyze_video_file(video_path, case_id)
"""

import json
import os
import sys
import time
import tempfile
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, timezone, timedelta
import uuid

# Auto-load .env so COMPUTERVISION_* and CONTENTUNDERSTANDING_* are populated
try:
    import load_env  # noqa: F401
except ImportError:
    pass

_HAS_AZURE_CU = True
try:
    from azure.ai.contentunderstanding import ContentUnderstandingClient
    from azure.core.credentials import AzureKeyCredential
    from azure.ai.contentunderstanding.models import AnalysisInput
except ImportError as e:
    _HAS_AZURE_CU = False
    ContentUnderstandingClient = None
    AnalysisInput = None

_HAS_BLOB_STORAGE = True
try:
    from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions
except ImportError:
    _HAS_BLOB_STORAGE = False
    BlobServiceClient = None

# Centralised config loader from salesforce-query-tool — same pattern used by
# analyze_video_azure.py. Ensures CA_AZURE_* env vars and config-file lookup
# stay consistent across the plugin.
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "salesforce-query-tool" / "scripts"))
try:
    from config_loader import load_azure_config as _load_azure_config_from_loader
except ImportError:
    _load_azure_config_from_loader = None


def _load_azure_config():
    """Return (endpoint, api_key) for Azure Content Understanding.

    Resolution order:
      1. CA_AZURE_ENDPOINT / CA_AZURE_KEY env vars (preferred plugin convention).
      2. azure_storage.config.json sitting beside this script (case-analyzer
         scripts folder — explicit path so we don't depend on config_loader's
         walk-up, which starts from salesforce-query-tool and never reaches
         here).
      3. azure_storage.config.json discovered by config_loader's walk-up
         (works when config lives at repo root or salesforce-query-tool).
      4. CONTENTUNDERSTANDING_ENDPOINT / CONTENTUNDERSTANDING_KEY env vars
         (legacy names kept for compatibility with existing .env files).
    """
    # Step 2: explicit local path next to this script.
    local_cfg = Path(__file__).parent / "azure_storage.config.json"
    if _load_azure_config_from_loader is not None and local_cfg.exists():
        try:
            cfg = _load_azure_config_from_loader(config_path=str(local_cfg))
            endpoint = cfg.get("contentunderstanding_endpoint")
            api_key = cfg.get("contentunderstanding_key")
            if endpoint and api_key:
                return endpoint, api_key
        except Exception:
            pass

    # Step 3: config_loader walk-up (legacy fallback).
    if _load_azure_config_from_loader is not None:
        try:
            cfg = _load_azure_config_from_loader()
            endpoint = cfg.get("contentunderstanding_endpoint")
            api_key = cfg.get("contentunderstanding_key")
            if endpoint and api_key:
                return endpoint, api_key
        except FileNotFoundError:
            pass
        except Exception:
            pass

    # Step 4: legacy env vars.
    return (
        os.getenv("CONTENTUNDERSTANDING_ENDPOINT"),
        os.getenv("CONTENTUNDERSTANDING_KEY"),
    )


ENDPOINT, API_KEY = _load_azure_config()


def _load_vision_config() -> Tuple[Optional[str], Optional[str]]:
    """Load Azure Computer Vision credentials. Falls back to CU credentials if not set,
    since the multi-service Foundry resource exposes both APIs under one key."""
    endpoint = os.getenv("COMPUTERVISION_ENDPOINT") or ENDPOINT
    key = os.getenv("COMPUTERVISION_KEY") or API_KEY
    return endpoint, key


VISION_ENDPOINT, VISION_KEY = _load_vision_config()
_VISION_FEATURES = "read,caption,objects,tags,people"
_VISION_API_VERSION = "2024-02-01"
_ERROR_KEYWORDS = (
    "error", "failed", "failure", "exception", "timeout", "timed out",
    "denied", "unauthorized", "permission", "cannot", "unable",
    "not allowed", "forbidden", "invalid",
)
_UI_TAG_HINTS = (
    "button", "dialog", "menu", "checkbox", "dropdown", "toolbar",
    "icon", "tab", "form", "table", "grid", "list", "field", "input",
    "text box", "scroll bar", "navigation", "header", "footer", "modal",
    "popup", "tooltip", "screenshot", "user interface", "application",
)


def _analyze_image_bytes(image_bytes: bytes) -> Optional[Dict[str, Any]]:
    """Call Azure Image Analysis 4.0 on raw image bytes. Returns parsed JSON or None on failure."""
    if not VISION_ENDPOINT or not VISION_KEY:
        return None

    url = (
        f"{VISION_ENDPOINT.rstrip('/')}/computervision/imageanalysis:analyze"
        f"?api-version={_VISION_API_VERSION}&features={_VISION_FEATURES}"
    )
    req = urllib.request.Request(
        url,
        data=image_bytes,
        method="POST",
        headers={
            "Ocp-Apim-Subscription-Key": VISION_KEY,
            "Content-Type": "application/octet-stream",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        print(f"[!] Vision HTTP {e.code} {e.reason}: {body}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"[!] Vision call failed: {type(e).__name__}: {e}", file=sys.stderr)
        return None


def _vision_to_keyframe_fields(vision: Dict[str, Any]) -> Dict[str, Any]:
    """Convert Image Analysis 4.0 response into the keyframe field shape that
    analyze_videos_per_file.py expects (description, text_ocr, objects_detected,
    ui_elements, ui_state, tags, anomalies)."""
    out: Dict[str, Any] = {
        "description": "",
        "ui_state": "Unknown UI state",
        "ui_elements": [],
        "objects_detected": [],
        "text_ocr": [],
        "anomalies": [],
        "tags": [],
        "colors": {},
        "brands": [],
        "faces": [],
    }

    caption = (vision.get("captionResult") or {}).get("text") or ""
    if caption:
        out["description"] = caption
        out["ui_state"] = caption

    read = vision.get("readResult") or {}
    ocr_lines: List[str] = []
    for block in read.get("blocks", []) or []:
        for line in block.get("lines", []) or []:
            text = (line.get("text") or "").strip()
            if text:
                ocr_lines.append(text)
    out["text_ocr"] = ocr_lines

    objects = []
    ui_elements = []
    for obj in (vision.get("objectsResult") or {}).get("values", []) or []:
        tags = obj.get("tags") or []
        name = tags[0].get("name") if tags else (obj.get("name") or "object")
        confidence = tags[0].get("confidence") if tags else obj.get("confidence")
        bbox = obj.get("boundingBox") or {}
        entry = {
            "name": name,
            "confidence": confidence,
            "position": {
                "x": bbox.get("x", 0),
                "y": bbox.get("y", 0),
                "w": bbox.get("w", 0),
                "h": bbox.get("h", 0),
            },
        }
        objects.append(entry)
        if any(hint in (name or "").lower() for hint in _UI_TAG_HINTS):
            ui_elements.append(entry)
    out["objects_detected"] = objects

    tag_values = []
    for tag in (vision.get("tagsResult") or {}).get("values", []) or []:
        tag_name = tag.get("name") or ""
        tag_values.append({"name": tag_name, "confidence": tag.get("confidence")})
        if any(hint in tag_name.lower() for hint in _UI_TAG_HINTS):
            if not any(u.get("name") == tag_name for u in ui_elements):
                ui_elements.append({"name": tag_name, "confidence": tag.get("confidence"), "position": None})
    out["tags"] = tag_values
    out["ui_elements"] = ui_elements

    people = (vision.get("peopleResult") or {}).get("values", []) or []
    out["faces"] = [
        {"confidence": p.get("confidence"), "boundingBox": p.get("boundingBox")}
        for p in people
    ]

    haystack = (caption + " " + " ".join(ocr_lines)).lower()
    anomalies = [kw for kw in _ERROR_KEYWORDS if kw in haystack]
    if anomalies:
        snippet = next(
            (line for line in ocr_lines if any(kw in line.lower() for kw in anomalies)),
            None,
        )
        out["anomalies"] = [f"{kw} detected" + (f": {snippet}" if snippet else "") for kw in anomalies[:3]]

    return out

# Video file type detection
_VIDEO_EXTS = {".mp4", ".mov", ".avi", ".webm", ".mkv", ".flv", ".wmv", ".m4v"}
_MAX_VIDEO_SIZE_MB = 100  # 100 MB limit for analysis
_POLLING_TIMEOUT_SECONDS = 300  # 5 minutes max wait

# Blob Storage configuration
_BLOB_CONFIG_PATH = Path(__file__).parent / "azure_storage.config.json"
_BLOB_SAS_EXPIRY_HOURS = 2


def _get_file_extension(filename: str) -> str:
    """Get file extension in lowercase."""
    return Path(filename).suffix.lower()


def _extract_webvtt_from_markdown(markdown_text: str) -> str:
    """Extract WebVTT content from markdown code block. Returns WebVTT text or empty string."""
    lines = markdown_text.split('\n')
    webvtt_start = -1
    webvtt_end = -1

    # Find opening ``` that precedes WEBVTT
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped == '```':
            # Check if next line starts with WEBVTT
            if i + 1 < len(lines) and lines[i + 1].strip().startswith('WEBVTT'):
                webvtt_start = i + 1  # Start from the WEBVTT line, not the backticks
                break

    # If no opening found, return empty
    if webvtt_start == -1:
        return ""

    # Find closing ```
    for i in range(webvtt_start + 1, len(lines)):
        if lines[i].strip() == '```':
            webvtt_end = i
            break

    # If no closing found, go to end of document
    if webvtt_end == -1:
        webvtt_end = len(lines)

    # Extract WebVTT content (excluding the backticks)
    webvtt_content = '\n'.join(lines[webvtt_start:webvtt_end])
    return webvtt_content


def _parse_webvtt_transcript(webvtt_text: str) -> Dict[str, Any]:
    """Parse WebVTT transcript into structured format with timing."""
    lines = webvtt_text.split('\n')
    phrases = []

    # Find first timestamp line to skip all headers/metadata regardless of format
    first_timestamp_idx = -1
    for i, line in enumerate(lines):
        if " --> " in line:
            first_timestamp_idx = i
            break

    if first_timestamp_idx == -1:
        return {"phrases": [], "total_phrases": 0, "format": "WebVTT (parsed)"}

    current_phrase = {
        "text": "",
        "start_time_ms": 0,
        "end_time_ms": 0,
        "speaker": "Speaker"
    }

    def time_to_ms(time_str):
        """Convert timestamp to milliseconds. Handles HH:MM:SS.mmm or MM:SS.mmm formats."""
        try:
            parts = time_str.split(":")
            if len(parts) == 3:
                # HH:MM:SS.mmm
                hours = int(parts[0])
                minutes = int(parts[1])
                seconds = float(parts[2])
                return int((hours * 3600 + minutes * 60 + seconds) * 1000)
            elif len(parts) == 2:
                # MM:SS.mmm or M:SS.mmm
                minutes = int(parts[0])
                seconds = float(parts[1])
                return int((minutes * 60 + seconds) * 1000)
            else:
                # Unknown format, log and return 0
                print(f"[!] Unexpected timestamp format: '{time_str}' (parts: {len(parts)})", file=sys.stderr)
                return 0
        except (ValueError, IndexError) as e:
            print(f"[!] Failed to parse timestamp '{time_str}': {e}", file=sys.stderr)
            return 0

    # Process only from first timestamp onwards
    for line in lines[first_timestamp_idx:]:
        line = line.strip()

        if not line:
            continue

        # Parse timestamp lines (HH:MM:SS.mmm --> HH:MM:SS.mmm)
        if " --> " in line:
            if current_phrase["text"].strip():
                phrases.append(current_phrase)

            parts = line.split(" --> ")
            if len(parts) == 2:
                try:
                    current_phrase = {
                        "text": "",
                        "start_time_ms": time_to_ms(parts[0].strip()),
                        "end_time_ms": time_to_ms(parts[1].strip()),
                        "speaker": "Speaker"
                    }
                except Exception as e:
                    print(f"[!] Failed to parse timestamp: {e}", file=sys.stderr)
        # Collect text content
        elif not line.startswith("NOTE"):
            if line.startswith("<v "):
                speaker_end = line.find(">")
                if speaker_end > 0:
                    current_phrase["speaker"] = line[3:speaker_end]
                    current_phrase["text"] += line[speaker_end+1:].strip() + " "
            elif line.startswith("[") and "]" in line:
                speaker_end = line.find("]")
                current_phrase["speaker"] = line[1:speaker_end]
                current_phrase["text"] += line[speaker_end+1:].strip() + " "
            else:
                current_phrase["text"] += line + " "

    # Add last phrase
    if current_phrase["text"].strip():
        phrases.append(current_phrase)

    return {
        "phrases": phrases,
        "total_phrases": len(phrases),
        "format": "WebVTT (parsed)"
    }


def _ms_to_timestamp(ms: int) -> str:
    """Convert milliseconds to HH:MM:SS.mmm format."""
    total_seconds = ms / 1000
    hours = int(total_seconds // 3600)
    minutes = int((total_seconds % 3600) // 60)
    seconds = total_seconds % 60
    return f"{hours:02d}:{minutes:02d}:{seconds:06.3f}"


def _load_blob_config() -> Optional[Dict[str, str]]:
    """Load Azure Blob Storage config from BLOB_* env vars or azure_storage.config.json."""
    account_name = os.environ.get("BLOB_ACCOUNT_NAME")
    account_key  = os.environ.get("BLOB_ACCOUNT_KEY")
    container    = os.environ.get("BLOB_CONTAINER_NAME")
    endpoint     = os.environ.get("BLOB_ENDPOINT")

    if account_name and account_key and container:
        cfg: Dict[str, str] = {
            "account_name":   account_name,
            "account_key":    account_key,
            "container_name": container,
        }
        if endpoint:
            cfg["endpoint"] = endpoint
        return cfg

    if not _BLOB_CONFIG_PATH.exists():
        return None
    try:
        with open(_BLOB_CONFIG_PATH) as f:
            config = json.load(f)
        required = {"account_name", "account_key", "container_name"}
        if not all(config.get(k) and not str(config.get(k, "")).startswith("YOUR_") for k in required):
            print(f"[!] Config file incomplete: {_BLOB_CONFIG_PATH}", file=sys.stderr)
            return None
        return config
    except Exception as e:
        print(f"[!] Failed to load blob config: {e}", file=sys.stderr)
        return None


def _upload_to_blob(video_path: str, blob_config: Dict[str, str]) -> Tuple[Optional[str], Optional[str]]:
    """Upload video to Azure Blob Storage and generate SAS URL. Returns (blob_name, sas_url) or (None, None)."""
    if not _HAS_BLOB_STORAGE:
        print("[!] Azure Storage Blob SDK not installed", file=sys.stderr)
        return None, None

    try:
        account_name = blob_config["account_name"]
        account_key = blob_config["account_key"]
        container_name = blob_config["container_name"]

        # Generate unique blob name to avoid conflicts
        filename = Path(video_path).name
        blob_name = f"case-analyzer/{uuid.uuid4().hex}/{filename}"

        # Create blob service client with extended timeout for large uploads
        blob_service_client = BlobServiceClient(
            account_url=f"https://{account_name}.blob.core.windows.net",
            credential=account_key,
            connection_timeout=120,
            read_timeout=120
        )

        # Create container if it doesn't exist
        try:
            blob_service_client.create_container(name=container_name)
            print(f"[*] Created container: {container_name}", file=sys.stderr)
        except Exception:
            pass  # Container likely already exists

        # Upload blob with extended timeout for large files (30 minutes) with proper retry.
        blob_client = blob_service_client.get_blob_client(container=container_name, blob=blob_name)
        try:
            with open(video_path, "rb") as data:
                blob_client.upload_blob(data, overwrite=True, timeout=1800)
        except TimeoutError as timeout_err:
            print(f"[!] Blob upload timeout (first attempt): {timeout_err}. Retrying with longer timeout...", file=sys.stderr)
            # Retry with a fresh file handle (don't try to seek on a potentially closed stream)
            try:
                with open(video_path, "rb") as data_retry:
                    blob_client.upload_blob(data_retry, overwrite=True, timeout=3600)
                print(f"[✓] Retry succeeded with extended timeout", file=sys.stderr)
            except TimeoutError as timeout_err_retry:
                print(f"[!] Blob upload failed after retry: {timeout_err_retry}", file=sys.stderr)
                return None, None

        # Generate SAS token (read-only, 2-hour expiry)
        start_time = datetime.now(timezone.utc)
        expiry_time = start_time + timedelta(hours=_BLOB_SAS_EXPIRY_HOURS)

        sas_token = generate_blob_sas(
            account_name=account_name,
            container_name=container_name,
            blob_name=blob_name,
            account_key=account_key,
            permission=BlobSasPermissions(read=True),
            expiry=expiry_time,
            start=start_time
        )

        sas_url = f"https://{account_name}.blob.core.windows.net/{container_name}/{blob_name}?{sas_token}"
        print(f"[✓] Video uploaded to blob: {blob_name}", file=sys.stderr)
        return blob_name, sas_url
    except Exception as e:
        print(f"[!] Blob upload failed: {e}", file=sys.stderr)
        return None, None


def _delete_blob(blob_name: str, blob_config: Dict[str, str]) -> None:
    """Delete blob from storage after analysis (cleanup)."""
    if not _HAS_BLOB_STORAGE or not blob_name:
        return
    try:
        account_name = blob_config["account_name"]
        account_key = blob_config["account_key"]
        container_name = blob_config["container_name"]

        blob_service_client = BlobServiceClient(
            account_url=f"https://{account_name}.blob.core.windows.net",
            credential=account_key
        )
        blob_client = blob_service_client.get_blob_client(container=container_name, blob=blob_name)
        blob_client.delete_blob()
        print(f"[✓] Cleaned up blob: {blob_name}", file=sys.stderr)
    except Exception as e:
        print(f"[!] Blob cleanup failed (non-fatal): {e}", file=sys.stderr)


def _fetch_transcript_via_cu(
    video_path: str,
    blob_config: Dict[str, str],
) -> Tuple[Dict[str, Any], List[str]]:
    """Optional: upload to Blob, run Azure Content Understanding, return parsed
    transcript + raw markdown. Returns ({...}, errors[]). Never raises."""
    errors: List[str] = []
    if not _HAS_AZURE_CU:
        return {}, ["azure-ai-contentunderstanding SDK not installed"]
    if not ENDPOINT or not API_KEY:
        return {}, ["CA_AZURE_ENDPOINT / CA_AZURE_KEY not set"]

    blob_name = None
    try:
        try:
            client = ContentUnderstandingClient(endpoint=ENDPOINT, credential=AzureKeyCredential(API_KEY))
        except Exception as e:
            return {}, [f"CU client init failed: {e}"]

        print(f"[*] Uploading video to Blob for CU transcript fetch...", file=sys.stderr)
        blob_name, sas_url = _upload_to_blob(video_path, blob_config)
        if not sas_url:
            return {}, ["Blob upload failed"]

        try:
            poller = client.begin_analyze(
                analyzer_id="prebuilt-videoSearch",
                inputs=[AnalysisInput(url=sas_url)],
            )
            start_time = time.time()
            elapsed = 0.0
            while not poller.done() and elapsed < _POLLING_TIMEOUT_SECONDS:
                elapsed = time.time() - start_time
                time.sleep(2)
            if elapsed >= _POLLING_TIMEOUT_SECONDS:
                return {}, [f"CU analysis timed out after {_POLLING_TIMEOUT_SECONDS}s"]
            analysis_result = poller.result()
        except Exception as e:
            return {}, [f"CU begin_analyze failed: {e}"]

        if not hasattr(analysis_result, "contents") or not analysis_result.contents:
            return {}, ["CU returned no contents"]

        video_content = analysis_result.contents[0]
        out: Dict[str, Any] = {}
        if hasattr(video_content, "markdown"):
            md = getattr(video_content, "markdown", "")
            out["markdown"] = md
            if md:
                webvtt = _extract_webvtt_from_markdown(md)
                if webvtt:
                    out["transcript"] = _parse_webvtt_transcript(webvtt)
        return out, errors
    finally:
        if blob_name:
            _delete_blob(blob_name, blob_config)


def analyze_video_file(video_path: str, case_id: str) -> Dict[str, Any]:
    """Analyse a video for case-analyzer.

    Primary keyframe source: OpenCV change-detection sampling (extract_change_frames.py)
    so we get coverage across the FULL video duration instead of Azure CU's
    first-23-seconds clustering.

    Per-keyframe enrichment: Azure AI Vision / Image Analysis 4.0 (caption, OCR,
    objects, tags) — required for the OCR-driven reproduction step synthesis.

    Optional enrichment: Azure Content Understanding for the WebVTT transcript.
    Skipped (with a logged note) if Blob/CU credentials are absent — the rest
    of the pipeline still runs.
    """
    result: Dict[str, Any] = {
        "case_id": case_id,
        "file_path": video_path,
        "analyzed_at": datetime.utcnow().isoformat(),
        "type": "video",
        "status": "success",
        "video_metadata": {},
        "transcript": {},
        "keyframes": [],
        "markdown": "",
        "errors": [],
    }

    file_path = Path(video_path)
    if not file_path.exists():
        result["status"] = "error"
        result["errors"].append(f"Video file not found: {video_path}")
        return result

    file_size_mb = file_path.stat().st_size / (1024 * 1024)
    if file_size_mb > _MAX_VIDEO_SIZE_MB:
        result["status"] = "skipped"
        result["errors"].append(f"Video too large ({file_size_mb:.1f}MB > {_MAX_VIDEO_SIZE_MB}MB)")
        return result

    # ---- 1. PRIMARY: OpenCV change-detection keyframe extraction --------
    try:
        from extract_change_frames import extract_change_frames
    except ImportError as e:
        result["status"] = "error"
        result["errors"].append(f"extract_change_frames import failed: {e}")
        return result

    print(f"[*] Analyzing video: {file_path.name} ({file_size_mb:.1f}MB)", file=sys.stderr)
    print(f"[*] Running OpenCV change-detection keyframe extraction...", file=sys.stderr)

    extraction = extract_change_frames(video_path, case_id)
    if extraction.get("status") != "success":
        result["status"] = "error"
        result["errors"].extend(extraction.get("errors") or ["change-detection extraction failed"])
        return result

    result["video_metadata"] = extraction.get("video_metadata", {})
    result["keyframes"] = extraction.get("keyframes", [])

    print(
        f"[OK] Extracted {len(result['keyframes'])} change-detection keyframes "
        f"covering {result['video_metadata'].get('duration_formatted', '?')} "
        f"(budget {result['video_metadata'].get('max_frames_budget')})",
        file=sys.stderr,
    )

    if not result["keyframes"]:
        result["status"] = "error"
        result["errors"].append("change-detection returned 0 keyframes")
        return result

    # ---- 2. Per-frame Azure AI Vision (Image Analysis 4.0) -------------
    vision_ready = bool(VISION_ENDPOINT and VISION_KEY)
    if not vision_ready:
        print(f"[!] COMPUTERVISION_ENDPOINT/KEY not set — skipping per-frame Vision analysis", file=sys.stderr)
    else:
        print(f"[*] Running Image Analysis on {len(result['keyframes'])} keyframes...", file=sys.stderr)
        for kf in result["keyframes"]:
            saved_path = kf.get("saved_path")
            if not saved_path or not Path(saved_path).exists():
                kf["vision_error"] = "frame image missing"
                continue
            try:
                with open(saved_path, "rb") as f:
                    kf_bytes = f.read()
            except Exception as e:
                kf["vision_error"] = f"read failed: {e}"
                continue
            vision_json = _analyze_image_bytes(kf_bytes)
            if vision_json:
                kf.update(_vision_to_keyframe_fields(vision_json))
                print(
                    f"  [OK] Vision analyzed {kf['timestamp_formatted']} "
                    f"(ocr_lines={len(kf.get('text_ocr', []))}, "
                    f"objects={len(kf.get('objects_detected', []))}, "
                    f"change={kf.get('change_ratio', 0):.3f})",
                    file=sys.stderr,
                )
            else:
                kf["vision_error"] = "Image Analysis returned no result"

    # ---- 3. Azure Content Understanding for transcript (always attempted) ----
    # Some recordings have spoken narration that materially aids root-cause
    # analysis — never assume a video lacks audio. Misconfiguration is a real
    # error, not a silent skip; runtime failures degrade gracefully so a
    # transient cloud issue doesn't lose the OCR work above.
    blob_config = _load_blob_config()
    missing_components: List[str] = []
    if not blob_config:
        missing_components.append("Azure Blob Storage (azure_storage.config.json)")
    if not _HAS_AZURE_CU:
        missing_components.append("azure-ai-contentunderstanding SDK")
    if not ENDPOINT:
        missing_components.append("CA_AZURE_ENDPOINT")
    if not API_KEY:
        missing_components.append("CA_AZURE_KEY")

    if missing_components:
        msg = (
            "Transcript fetch unavailable — required component(s) not configured: "
            + ", ".join(missing_components)
            + ". Configure these so videos with audio narration can be transcribed."
        )
        print(f"[ERROR] {msg}", file=sys.stderr)
        result["errors"].append(msg)
    else:
        print("[*] Fetching transcript via Azure Content Understanding...", file=sys.stderr)
        try:
            cu_out, cu_errors = _fetch_transcript_via_cu(video_path, blob_config)
        except Exception as e:
            result["errors"].append(f"Transcript fetch failed: {e}")
        else:
            if cu_out.get("markdown"):
                result["markdown"] = cu_out["markdown"]
            if cu_out.get("transcript"):
                result["transcript"] = cu_out["transcript"]
                print(
                    f"[OK] Transcript fetched ({result['transcript'].get('total_phrases', 0)} phrases)",
                    file=sys.stderr,
                )
            else:
                # CU returned successfully but no transcript content — that's
                # genuinely "video has no audio narration", which is fine.
                print("[OK] Transcript fetch completed; video had no spoken content", file=sys.stderr)
            for err in cu_errors:
                result["errors"].append(f"Transcript fetch warning: {err}")

    print(f"[✓] Video analysis complete: {len(result['keyframes'])} keyframes, {result['transcript'].get('total_phrases', 0)} transcript phrases", file=sys.stderr)

    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python analyze_video_azure_cu.py <video_path> [case_id]")
        sys.exit(1)

    video_path = sys.argv[1]
    case_id = sys.argv[2] if len(sys.argv) > 2 else "test-case"

    result = analyze_video_file(video_path, case_id)
    print(json.dumps(result, indent=2, default=str))
