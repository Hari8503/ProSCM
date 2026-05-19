#!/usr/bin/env python3
"""
Enhanced attachment fetcher - removes 5MB limit and fixes download issues
"""

import json
import sys
import os
import io
import zipfile
import urllib.request
import urllib.error
import tempfile
import base64
from datetime import datetime
from pathlib import Path

from shared import setup_credentials_path, validate_credentials
setup_credentials_path()
validate_credentials(skip_enjo=True)

from security_layer import SecureSalesforceClient
from salesforce_client import SalesforceClient

_TEXT_EXTS = {".txt", ".log", ".csv", ".xml", ".json", ".html", ".htm"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".pdf"}
_MAX_INLINE_CHARS = 50000  # Increased from 8000
_MAX_DOWNLOAD_BYTES = 500 * 1024 * 1024  # 500 MB (removed 5MB limit)


def _get_file_extension(filename):
    """Get extension in lowercase."""
    return Path(filename).suffix.lower()


def _download_binary(token, instance_url, path):
    """Download binary content from Salesforce via Bearer token. Returns bytes or None on error."""
    url = f"{instance_url}{path}"
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}"}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            chunks = []
            total = 0
            chunk_size = 65536
            while True:
                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                total += len(chunk)
                if total > _MAX_DOWNLOAD_BYTES:
                    print(f"WARNING: File exceeds {_MAX_DOWNLOAD_BYTES // 1024 // 1024}MB, truncating")
                    return b"".join(chunks)
                chunks.append(chunk)
                if total % (5*1024*1024) == 0:
                    print(f"  Downloaded {total // 1024 // 1024}MB...")
            return b"".join(chunks)
    except Exception as e:
        print(f"ERROR downloading {path}: {str(e)}")
        return None


def fetch_case_attachments(case_id):
    """Fetch and download attachments for a case."""
    client = SalesforceClient()
    secure_client = SecureSalesforceClient(client)

    errors = []
    result = {
        "case_id": case_id,
        "fetched_at": datetime.utcnow().isoformat(),
        "total_found": 0,
        "attachments": [],
        "errors": errors
    }

    # Get instance URL and token
    try:
        token = client.get_token()
    except Exception as e:
        errors.append(f"Failed to get Salesforce token: {str(e)}")
        return result

    instance_url = client.config.get("instance_url", "")
    if not instance_url:
        errors.append("instance_url not found in config")
        return result

    # Query 1: Case-level attachments
    doc_ids = {}

    case_attachment_query = f"""
    SELECT ContentDocumentId, ContentDocument.Title, ContentDocument.FileExtension,
           ContentDocument.ContentSize, ContentDocument.CreatedDate
    FROM ContentDocumentLink
    WHERE LinkedEntityId = '{case_id}'
    """

    case_att_result = secure_client.query(case_attachment_query)
    if case_att_result.get("success"):
        for record in case_att_result.get("records", []):
            doc = record.get("ContentDocument", {})
            doc_id = record.get("ContentDocumentId", "")
            if doc_id:
                doc_ids[doc_id] = {
                    "title": doc.get("Title", "Unknown"),
                    "extension": doc.get("FileExtension", ""),
                    "size_bytes": doc.get("ContentSize", 0),
                    "created_date": doc.get("CreatedDate", "")
                }
    else:
        errors.append(f"Case attachment query failed: {case_att_result.get('error', 'Unknown')}")

    # Query 2: Email-level attachments
    email_attachment_query = f"""
    SELECT ContentDocumentId, ContentDocument.Title, ContentDocument.FileExtension,
           ContentDocument.ContentSize
    FROM ContentDocumentLink
    WHERE LinkedEntityId IN (SELECT Id FROM EmailMessage WHERE ParentId = '{case_id}')
    """

    email_att_result = secure_client.query(email_attachment_query)
    if email_att_result.get("success"):
        for record in email_att_result.get("records", []):
            doc = record.get("ContentDocument", {})
            doc_id = record.get("ContentDocumentId", "")
            if doc_id and doc_id not in doc_ids:
                doc_ids[doc_id] = {
                    "title": doc.get("Title", "Unknown"),
                    "extension": doc.get("FileExtension", ""),
                    "size_bytes": doc.get("ContentSize", 0),
                    "created_date": ""
                }
    else:
        errors.append(f"Email attachment query failed: {email_att_result.get('error', 'Unknown')}")

    result["total_found"] = len(doc_ids)

    # Create temp directory
    temp_dir = Path(tempfile.gettempdir()) / f"case-analyzer-{case_id}"
    if doc_ids:
        temp_dir.mkdir(exist_ok=True)

    # Download each attachment
    for i, (doc_id, metadata) in enumerate(doc_ids.items(), 1):
        print(f"\n[{i}/{len(doc_ids)}] Downloading: {metadata.get('title', 'Unknown')} ({metadata.get('size_bytes', 0) // 1024}KB)...")

        version_query = f"""
        SELECT Id, Title, FileExtension, ContentSize
        FROM ContentVersion
        WHERE ContentDocumentId = '{doc_id}' AND IsLatest = true
        LIMIT 1
        """

        version_result = secure_client.query(version_query)
        if not version_result.get("success") or not version_result.get("records"):
            result["attachments"].append({
                **metadata,
                "type": "error",
                "error": "Could not find ContentVersion"
            })
            continue

        version_record = version_result.get("records", [{}])[0]
        version_id = version_record.get("Id", "")

        if not version_id:
            result["attachments"].append({
                **metadata,
                "type": "error",
                "error": "No version ID"
            })
            continue

        # Download binary
        download_path = f"/services/data/v60.0/sobjects/ContentVersion/{version_id}/VersionData"
        data = _download_binary(token, instance_url, download_path)

        attachment_result = {**metadata}

        if data is None:
            attachment_result["type"] = "error"
            attachment_result["error"] = "Download failed - check network/permissions"
        else:
            print(f"  [OK] Downloaded {len(data) // 1024}KB")

            # Use extension from metadata first
            ext = metadata.get("extension", "")
            if ext:
                ext = "." + ext.lower()
            else:
                ext = _get_file_extension(metadata.get("title", ""))

            # Try ZIP first
            zip_contents = _try_extract_zip(data)
            if zip_contents:
                attachment_result["type"] = "zip_archive"
                attachment_result["zip_contents"] = [
                    {"filename": name, "content": content}
                    for name, content in zip_contents.items()
                ]
            elif ext in _TEXT_EXTS:
                try:
                    content = data.decode("utf-8", errors="replace")
                    content = content[:_MAX_INLINE_CHARS]
                    attachment_result["type"] = "text"
                    attachment_result["content"] = content
                    print(f"  [OK] Decoded as text")
                except Exception as e:
                    attachment_result["type"] = "error"
                    attachment_result["error"] = f"Text decode failed: {str(e)}"
            elif ext in _IMAGE_EXTS or ext == ".mp4":
                try:
                    filename = metadata.get("title", f"attachment{ext}")
                    filepath = temp_dir / filename
                    with open(filepath, "wb") as f:
                        f.write(data)
                    attachment_result["type"] = "image" if ext != ".mp4" else "video"
                    attachment_result["path"] = str(filepath)
                    attachment_result["size_mb"] = len(data) / (1024*1024)
                    print(f"  [OK] Saved to {filepath}")
                except Exception as e:
                    attachment_result["type"] = "error"
                    attachment_result["error"] = f"Save failed: {str(e)}"
            else:
                attachment_result["type"] = "skipped"
                attachment_result["reason"] = f"Unsupported type: {ext}"

        result["attachments"].append(attachment_result)

    return result


def _try_extract_zip(data):
    """Try to decompress data as ZIP."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            result = {}
            for name in sorted(zf.namelist())[:20]:
                ext = _get_file_extension(name)
                if ext in _TEXT_EXTS or ext == "":
                    try:
                        content = zf.read(name).decode("utf-8", errors="replace")
                        content = content[:_MAX_INLINE_CHARS]
                        result[name] = content
                    except:
                        pass
            return result if result else None
    except zipfile.BadZipFile:
        return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python fetch_attachments_enhanced.py <CASE_ID>")
        sys.exit(1)

    case_id = sys.argv[1]
    result = fetch_case_attachments(case_id)
    print("\n\n=== FINAL RESULT ===\n")
    print(json.dumps(result, indent=2))
