#!/usr/bin/env python3
"""
Salesforce Query Client
Handles OAuth authentication and SOQL query execution
"""

import json
import requests
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List
from urllib.parse import urlencode

from config_loader import load_salesforce_config

class SalesforceClient:
    def __init__(self, use_encrypted: bool = False, config_path: str = "salesforce.config.json", env: str = "prod"):
        """
        Initialize Salesforce client with plaintext or encrypted credentials.

        Args:
            use_encrypted: Use encrypted credentials (optional). Defaults to False for plaintext config.
            config_path: Path to plaintext config file (default: salesforce.config.json)
            env: Environment key in config (default: "prod")
        """
        if use_encrypted:
            try:
                from credential_manager import CredentialManager
                self.config = CredentialManager.decrypt_credentials()
            except FileNotFoundError:
                raise RuntimeError(
                    "Encrypted credentials not found at .salesforce.enc\n"
                    "To use encryption, run:\n"
                    "  python credential_manager.py encrypt salesforce.config.json\n\n"
                    "Or use plaintext config (default):\n"
                    "  SalesforceClient(use_encrypted=False)"
                )
        else:
            self.config = load_salesforce_config(env=env, config_path=config_path)

        self.env = env
        self._token = None
        self._token_expiry = datetime.min

    def get_token(self, force_refresh: bool = False) -> str:
        """Get or refresh OAuth token."""
        now = datetime.utcnow()

        # Use cached token if valid
        if self._token and now < self._token_expiry and not force_refresh:
            return self._token

        # Fetch new token
        token_endpoint = self.config.get("token_endpoint")
        client_id = self.config.get("client_id")
        client_secret = self.config.get("client_secret")

        payload = {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret
        }

        try:
            resp = requests.post(token_endpoint, data=payload, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            self._token = data.get("access_token")
            expires_in = data.get("expires_in", 3600)  # default 1 hour
            self._token_expiry = now + timedelta(seconds=expires_in - 60)  # refresh 60s before expiry

            return self._token
        except Exception as e:
            raise RuntimeError(f"Failed to get Salesforce token: {e}")

    def query(self, soql: str, batch_size: int = 200) -> Dict[str, Any]:
        """
        Execute SOQL query and return all records (handles pagination automatically).

        Args:
            soql: SOQL query string
            batch_size: Records per batch (Salesforce default is 2000, we use 200 for responsiveness)

        Returns:
            Dict with keys: success, totalSize, returned, records, nextUrl, query, message, executionTime
        """
        token = self.get_token()
        instance_url = self.config.get("instance_url")
        api_version = self.config.get("api_version", "v60.0")

        start_time = time.time()
        all_records = []
        total_size = 0
        done = False
        next_url = None

        # Initial query
        query_url = f"{instance_url}/services/data/{api_version}/query"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        params = {"q": soql}

        try:
            resp = requests.get(query_url, headers=headers, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()

            total_size = data.get("totalSize", 0)
            all_records.extend(data.get("records", []))
            done = data.get("done", False)
            next_url = data.get("nextRecordsUrl")

            # Fetch paginated results
            page = 1
            while not done and next_url:
                page += 1
                next_resp = requests.get(
                    f"{instance_url}{next_url}",
                    headers=headers,
                    timeout=30
                )
                next_resp.raise_for_status()
                next_data = next_resp.json()

                all_records.extend(next_data.get("records", []))
                done = next_data.get("done", False)
                next_url = next_data.get("nextRecordsUrl")

            elapsed = time.time() - start_time

            return {
                "success": True,
                "query": soql,
                "totalSize": total_size,
                "returned": len(all_records),
                "records": all_records,
                "nextUrl": next_url,  # null if done, or URL for more records
                "message": f"Fetched {len(all_records)}/{total_size} records in {elapsed:.2f}s",
                "executionTime": f"{elapsed:.2f}s"
            }

        except requests.exceptions.HTTPError as e:
            elapsed = time.time() - start_time
            try:
                error_data = e.response.json()
                error_msg = error_data[0].get("message", str(e)) if isinstance(error_data, list) else str(error_data)
            except:
                error_msg = e.response.text

            return {
                "success": False,
                "query": soql,
                "error": error_msg,
                "message": f"SOQL error: {error_msg}",
                "executionTime": f"{elapsed:.2f}s"
            }

        except Exception as e:
            elapsed = time.time() - start_time
            return {
                "success": False,
                "query": soql,
                "error": str(e),
                "message": f"Query failed: {e}",
                "executionTime": f"{elapsed:.2f}s"
            }


def format_as_json(result: Dict[str, Any], pretty: bool = True) -> str:
    """Format result as JSON."""
    return json.dumps(result, indent=2 if pretty else None, default=str)


def format_as_csv(result: Dict[str, Any]) -> str:
    """Format records as CSV."""
    if not result.get("success"):
        return f"Error: {result.get('error', 'Unknown error')}"

    records = result.get("records", [])
    if not records:
        return "No records returned"

    # Get all keys from first record (excluding 'attributes')
    headers = set()
    for record in records:
        headers.update(k for k in record.keys() if k != "attributes")

    headers = sorted(headers)

    # Build CSV
    lines = [",".join(f'"{h}"' for h in headers)]
    for record in records:
        values = []
        for h in headers:
            val = record.get(h, "")
            # Handle nested objects and lists
            if isinstance(val, dict):
                val = json.dumps(val)
            elif isinstance(val, list):
                val = json.dumps(val)
            else:
                val = str(val)
            # Escape quotes in values
            val = val.replace('"', '""')
            values.append(f'"{val}"')
        lines.append(",".join(values))

    return "\n".join(lines)


def format_as_table(result: Dict[str, Any], max_width: int = 150) -> str:
    """Format records as markdown table."""
    if not result.get("success"):
        return f"Error: {result.get('error', 'Unknown error')}"

    records = result.get("records", [])
    if not records:
        return "No records returned"

    # Get relevant fields (exclude 'attributes' and nested objects)
    headers = []
    for record in records:
        for k in record.keys():
            if k != "attributes" and k not in headers and not isinstance(record[k], dict):
                headers.append(k)
        if len(headers) >= 8:  # Limit columns for readability
            break

    headers = headers[:8]  # Keep first 8 columns

    # Build table
    lines = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|" + "|".join("-" * 10 for _ in headers) + "|")

    for record in records:
        values = []
        for h in headers:
            val = record.get(h, "")
            if isinstance(val, (dict, list)):
                val = "..."
            else:
                val = str(val)[:20]  # Truncate long values
            values.append(val)
        lines.append("| " + " | ".join(values) + " |")

    return "\n".join(lines)


if __name__ == "__main__":
    # Test: Fetch a case
    client = SalesforceClient()
    result = client.query(
        "SELECT Id, CaseNumber, Subject, Status FROM Case LIMIT 1"
    )
    print(json.dumps(result, indent=2, default=str))
