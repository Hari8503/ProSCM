#!/usr/bin/env python3
"""
Fetch case history for a customer: previous cases for root cause analysis.
CLI: python fetch_history.py "<customer_name>" <current_case_id>
"""

import json
import sys
from datetime import datetime
from shared import setup_credentials_path, validate_credentials

setup_credentials_path()
validate_credentials(skip_enjo=True)

from security_layer import SecureSalesforceClient
from salesforce_client import SalesforceClient


def escape_soql_string(value):
    """Escape single quotes in SOQL string literals."""
    return value.replace("'", "''")


def fetch_customer_history(customer_name, current_case_id):
    """Fetch previous cases for a customer (excluding the current case)."""
    client = SalesforceClient()
    secure_client = SecureSalesforceClient(client)

    errors = []
    result = {
        "customer": customer_name,
        "current_case_id": current_case_id,
        "fetched_at": datetime.utcnow().isoformat(),
        "prior_cases": [],
        "total_found": 0,
        "errors": errors
    }

    # Escape customer name for SOQL
    escaped_customer = escape_soql_string(customer_name)

    # Query: Fetch prior cases for this customer
    history_query = f"""
    SELECT Id, CaseNumber, Subject, Status, CreatedDate, QS_Severity__c, Description,
           Support_Product__c, Product_Version_Name__c,
           (SELECT Id, Name, Title__c, Type__c, RecordType.Name, Status__c,
                   Status_Reason__c, TFS_Id__c, TFS_URL__c, Target_Release__c,
                   Integrated_Build__c FROM Development_Requests__r)
    FROM Case
    WHERE Customer__c = '{escaped_customer}'
      AND Id != '{current_case_id}'
      AND ITAR_Restricted__c = false
    ORDER BY CreatedDate DESC
    LIMIT 15
    """

    history_result = secure_client.query(history_query)
    if not history_result.get("success"):
        errors.append(f"History query failed: {history_result.get('error', 'Unknown error')}")
        return result

    prior_cases = history_result.get("records", [])
    result["prior_cases"] = prior_cases
    result["total_found"] = len(prior_cases)

    return result


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python fetch_history.py \"<customer_name>\" <current_case_id>")
        sys.exit(1)

    customer_name = sys.argv[1]
    current_case_id = sys.argv[2]
    history = fetch_customer_history(customer_name, current_case_id)
    print(json.dumps(history, indent=2, default=str))
