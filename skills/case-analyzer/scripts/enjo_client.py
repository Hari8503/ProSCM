#!/usr/bin/env python3
"""
Enjo AI Knowledge Base Client for Case Analyzer.
Queries Enjo's knowledge base for contextual insights during case analysis.

API: https://api.enjo.ai/v1/agentassist.knowledge.query
Authentication: Bearer token (encrypted in enjo.config.json)
"""

import json
import sys
import os
import urllib.request
import urllib.error
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "salesforce-query-tool" / "scripts"))
from config_loader import load_enjo_config

_MAX_QUERY_CHARS = 2000
_MAX_CONTEXT_LENGTH = 4000


def _load_encrypted_token():
    """Load Enjo API token from CA_ENJO_API_TOKEN env var or enjo.config.json."""
    try:
        config_path = Path(__file__).parent.parent / "enjo.config.json"
        enjo_config = load_enjo_config(config_path=str(config_path) if config_path.exists() else None)
        token = enjo_config.get("api_token")
        if not token or token == "YOUR_ENJO_API_TOKEN_HERE":
            return None, "No valid api_token in config or CA_ENJO_API_TOKEN env var"
        return token, None
    except FileNotFoundError as e:
        return None, str(e)
    except Exception as e:
        return None, f"Config read failed: {str(e)}"


def query_enjo(case_id, sf_url=""):
    """
    Query Enjo knowledge base for relevant insights using case ID.

    Args:
        case_id: Salesforce case ID
        sf_url: Salesforce instance URL (optional, e.g., https://aptean.my.salesforce.com)

    Returns:
        {
            "success": bool,
            "data": {...},  # Raw Enjo response
            "error": str (if failed)
        }
    """
    token, error = _load_encrypted_token()
    if error:
        return {
            "success": False,
            "data": {},
            "error": error
        }

    # Build query with case ID as parameter
    url = "https://api.enjo.ai/v1/agentassist.knowledge.query"
    params = {"caseId": case_id}
    if sf_url:
        params["domain[salesforceUrl]"] = sf_url

    query_string = urllib.parse.urlencode(params)
    full_url = f"{url}?{query_string}"

    # Call Enjo API (GET request)
    try:
        req = urllib.request.Request(
            full_url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json"
            },
            method="GET"
        )

        with urllib.request.urlopen(req, timeout=10) as resp:
            response_data = json.loads(resp.read().decode('utf-8'))
            return {
                "success": True,
                "data": response_data,
                "error": None
            }

    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8') if e.fp else ""
        try:
            error_json = json.loads(error_body)
        except:
            error_json = {"raw_error": error_body}
        return {
            "success": False,
            "data": error_json,
            "error": f"HTTP {e.code}"
        }
    except urllib.error.URLError as e:
        return {
            "success": False,
            "data": {},
            "error": f"Connection failed: {str(e)}"
        }
    except Exception as e:
        return {
            "success": False,
            "data": {},
            "error": f"Enjo query failed: {str(e)}"
        }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python enjo_client.py '<search_query>' [subject] [description] [product]")
        sys.exit(1)

    search = sys.argv[1]
    subject = sys.argv[2] if len(sys.argv) > 2 else ""
    desc = sys.argv[3] if len(sys.argv) > 3 else ""
    product = sys.argv[4] if len(sys.argv) > 4 else ""

    result = query_enjo(search, subject, desc, product)
    print(json.dumps(result, indent=2, default=str))
