#!/usr/bin/env python3
"""
Security Layer for Salesforce Read-Only Access
Enforces read-only operations and audit logging.
"""

import re
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Tuple

# Setup audit logging
AUDIT_LOG_FILE = ".salesforce.audit.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[
        logging.FileHandler(AUDIT_LOG_FILE),
        logging.StreamHandler()
    ]
)
audit_log = logging.getLogger("salesforce_audit")


class ReadOnlyEnforcer:
    """Enforces read-only access to Salesforce."""

    # Dangerous keywords that indicate non-SELECT operations
    DANGEROUS_KEYWORDS = {
        'UPDATE', 'DELETE', 'INSERT', 'UPSERT', 'MERGE',
        'PATCH', 'POST', 'PUT'
    }

    @staticmethod
    def validate_soql(soql: str) -> Tuple[bool, str]:
        """
        Validate that SOQL is a SELECT-only query (read-only).

        Args:
            soql: SOQL query string

        Returns:
            Tuple of (is_valid, error_message)
        """
        if not soql or not soql.strip():
            return False, "Query cannot be empty"

        # Normalize whitespace and uppercase for checking
        normalized = ' '.join(soql.split()).upper()

        # Must start with SELECT (ignore comments)
        normalized_stripped = re.sub(r'--.*?$', '', normalized, flags=re.MULTILINE).strip()
        if not normalized_stripped.startswith('SELECT'):
            return False, "Only SELECT queries are allowed (read-only access)"

        # Check for dangerous keywords
        for keyword in ReadOnlyEnforcer.DANGEROUS_KEYWORDS:
            # Use word boundaries to avoid matching partial words
            if re.search(rf'\b{keyword}\b', normalized):
                return False, f"Operation '{keyword}' is not allowed (read-only access)"

        # Check for system commands
        dangerous_patterns = [
            r'\bEXEC\b',
            r'\bEXECUTE\b',
            r'\bCALL\b',
            r'<script',
            r'javascript:',
        ]

        for pattern in dangerous_patterns:
            if re.search(pattern, normalized):
                return False, "Suspicious operation detected"

        return True, ""

    @staticmethod
    def log_query(query: str, result: dict, user: str = "system") -> None:
        """
        Log a query execution for audit trail.

        Args:
            query: SOQL query executed
            result: Query result (success/failure)
            user: User/process executing the query
        """
        status = "SUCCESS" if result.get("success") else "FAILED"
        returned = result.get("returned", 0)
        total = result.get("totalSize", 0)
        error = result.get("error", "")
        execution_time = result.get("executionTime", "N/A")

        # Truncate long queries for logging
        query_log = query[:200] + "..." if len(query) > 200 else query

        log_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "user": user,
            "status": status,
            "query": query_log,
            "returned": returned,
            "total": total,
            "execution_time": execution_time,
            "error": error
        }

        audit_log.info(json.dumps(log_entry))

    @staticmethod
    def log_security_event(event: str, details: str = "", severity: str = "WARNING") -> None:
        """Log a security event (blocked query, invalid operation, etc.)."""
        log_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "event": event,
            "details": details,
            "severity": severity
        }
        audit_log.warning(json.dumps(log_entry))


def create_secure_client(encrypted_creds=True):
    """
    Factory function to create a Salesforce client with security layers.

    Args:
        encrypted_creds: If True, use encrypted credentials. If False, use plaintext config.

    Returns:
        Wrapped SalesforceClient with read-only enforcement
    """
    from salesforce_client import SalesforceClient
    from credential_manager import CredentialManager

    if encrypted_creds:
        try:
            creds = CredentialManager.decrypt_credentials()
        except FileNotFoundError:
            raise RuntimeError(
                "Encrypted credentials not found.\n"
                "Run: python credential_manager.py encrypt salesforce.config.json"
            )
    else:
        # Fallback to plaintext (for backward compatibility, but logged as security warning)
        ReadOnlyEnforcer.log_security_event(
            "PLAINTEXT_CREDENTIALS",
            "Using plaintext credentials - INSECURE!",
            "CRITICAL"
        )
        raise RuntimeError(
            "⚠️  Plaintext credentials detected!\n"
            "Encrypt your credentials first:\n"
            "  python credential_manager.py encrypt salesforce.config.json"
        )

    # Create client with decrypted credentials
    client = SalesforceClient()
    client.config = creds
    client._token = None
    client._token_expiry = __import__('datetime').datetime.min

    return client


class SecureSalesforceClient:
    """Wrapper around SalesforceClient that enforces read-only access."""

    def __init__(self, client):
        self.client = client

    def query(self, soql: str) -> dict:
        """
        Execute a SOQL query with read-only enforcement.

        Args:
            soql: SOQL query

        Returns:
            Query result
        """
        # Validate query is read-only
        is_valid, error_msg = ReadOnlyEnforcer.validate_soql(soql)
        if not is_valid:
            ReadOnlyEnforcer.log_security_event(
                "BLOCKED_QUERY",
                error_msg,
                "CRITICAL"
            )
            return {
                "success": False,
                "error": error_msg,
                "message": "⛔ Query blocked: " + error_msg,
                "query": soql
            }

        # Execute query
        result = self.client.query(soql)

        # Log the query
        ReadOnlyEnforcer.log_query(soql, result)

        return result


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "test":
        # Test security validation
        test_queries = [
            ("SELECT Id FROM Case LIMIT 1", True),
            ("SELECT Id FROM Case; DELETE FROM Case", False),
            ("UPDATE Case SET Status='Closed'", False),
            ("INSERT INTO Case VALUES(...)", False),
            ("DROP TABLE Case", False),
        ]

        print("Testing query validation:\n")
        for query, should_pass in test_queries:
            is_valid, error = ReadOnlyEnforcer.validate_soql(query)
            status = "✅" if is_valid == should_pass else "❌"
            print(f"{status} {query[:50]}")
            if error:
                print(f"   → {error}\n")

        print(f"\n📋 Audit log: {AUDIT_LOG_FILE}")
