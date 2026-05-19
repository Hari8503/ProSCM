#!/usr/bin/env python3
"""
Query Salesforce Cases - High-level interface with security enforcement
"""

import json
import sys
from pathlib import Path
from salesforce_client import SalesforceClient, format_as_json, format_as_csv, format_as_table
from security_layer import SecureSalesforceClient, ReadOnlyEnforcer

def build_case_query(
    case_id: str = None,
    case_number: str = None,
    status: list = None,
    severity: list = None,
    product: str = "Made2Manage",
    product_version: str = None,
    customer: str = None,
    order_by: str = "LastModifiedDate DESC",
    limit: int = 50,
    include_dev_requests: bool = True
) -> str:
    """
    Build a SOQL query for cases with flexible filters.

    Args:
        case_id: Specific case ID
        case_number: Specific case number
        status: List of statuses to match (e.g., ['Needs Action', 'Assigned'])
        severity: List of severities (e.g., ['Critical', 'High'])
        product: Product name or ID (default: 'Made2Manage')
        product_version: Product version (e.g., '8.1', '8.%')
        customer: Customer name (partial match)
        order_by: ORDER BY clause
        limit: LIMIT clause
        include_dev_requests: Include nested development requests

    Returns:
        SOQL query string
    """
    fields = [
        "Id", "CaseNumber", "Subject", "Status", "Origin",
        "CreatedDate", "LastModifiedDate", "Description",
        "Priority", "Customer__c", "Account_Manager__c",
        "Annual_Recurring_Revenue__c", "Age__c", "QS_Severity__c",
        "Support_Product__c", "Product_Version_Name__c",
        "Support_Hold__c", "Sub_Status__c", "ITAR_Restricted__c", "Type"
    ]

    if include_dev_requests:
        fields.append(
            "(SELECT Id, Name, Title__c, Type__c, RecordType.Name, Status__c, "
            "Status_Reason__c, TFS_Id__c, TFS_URL__c, Target_Release__c, "
            "Integrated_Build__c FROM Development_Requests__r)"
        )

    fields.append(
        "(SELECT Id, RelatedIssueId FROM CaseRelatedIssues WHERE RelatedEntityType = 'Incident' LIMIT 1)"
    )

    select_clause = ", ".join(fields)

    where_clauses = []

    # Specific ID
    if case_id:
        where_clauses.append(f"Id = '{case_id}'")
    elif case_number:
        where_clauses.append(f"CaseNumber = '{case_number}'")
    else:
        # Default filters (always applied to narrow results)
        where_clauses.append("ITAR_Restricted__c = false")
        where_clauses.append("Type <> 'Services'")

        # Product filter (can be overridden)
        if product:
            where_clauses.append(f"Support_Product__c = '{product}'")

        # Optional filters
        if status:
            status_str = "', '".join(status)
            where_clauses.append(f"Status IN ('{status_str}')")

        if severity:
            severity_str = "', '".join(severity)
            where_clauses.append(f"QS_Severity__c IN ('{severity_str}')")

        if product_version:
            # Handle wildcard versions like '8.%'
            if '%' in product_version:
                where_clauses.append(f"Product_Version_Name__c LIKE '{product_version}'")
            else:
                where_clauses.append(f"Product_Version_Name__c = '{product_version}'")

        if customer:
            where_clauses.append(f"Customer__c LIKE '%{customer}%'")

    where_clause = " AND ".join(where_clauses)
    order_clause = f"ORDER BY {order_by}" if order_by else ""
    limit_clause = f"LIMIT {limit}"

    query = f"SELECT {select_clause} FROM Case WHERE {where_clause}"
    if order_clause:
        query += f" {order_clause}"
    if limit_clause:
        query += f" {limit_clause}"

    return query


def query_case_by_id(case_id: str, output_format: str = "json") -> str:
    """Fetch a single case by ID."""
    client = SalesforceClient()
    secure_client = SecureSalesforceClient(client)
    query = build_case_query(case_id=case_id, limit=1)
    result = secure_client.query(query)

    if output_format == "csv":
        return format_as_csv(result)
    elif output_format == "table":
        return format_as_table(result)
    else:
        return format_as_json(result)


def query_cases(
    status: list = None,
    severity: list = None,
    product: str = "Made2Manage",
    customer: str = None,
    output_format: str = "json",
    limit: int = 50
) -> str:
    """Query cases with filters."""
    client = SalesforceClient()
    secure_client = SecureSalesforceClient(client)
    query = build_case_query(
        status=status,
        severity=severity,
        product=product,
        customer=customer,
        limit=limit
    )
    result = secure_client.query(query)

    if output_format == "csv":
        return format_as_csv(result)
    elif output_format == "table":
        return format_as_table(result)
    else:
        return format_as_json(result)


def query_custom(soql: str, output_format: str = "json") -> str:
    """Execute a custom SOQL query with read-only enforcement."""
    client = SalesforceClient()
    secure_client = SecureSalesforceClient(client)
    result = secure_client.query(soql)

    if output_format == "csv":
        return format_as_csv(result)
    elif output_format == "table":
        return format_as_table(result)
    else:
        return format_as_json(result)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python query_cases.py case_id <ID> [json|csv|table]")
        print("  python query_cases.py search [status:Open,In Progress] [severity:Critical,High] [json|csv|table]")
        print("  python query_cases.py custom '<SOQL>' [json|csv|table]")
        sys.exit(1)

    command = sys.argv[1]
    output_format = "json"

    # Check for output format at the end
    if sys.argv[-1] in ["json", "csv", "table"]:
        output_format = sys.argv[-1]

    if command == "case_id" and len(sys.argv) >= 3:
        case_id = sys.argv[2]
        print(query_case_by_id(case_id, output_format))

    elif command == "search":
        status = None
        severity = None
        for arg in sys.argv[2:]:
            if arg.startswith("status:"):
                status = arg.replace("status:", "").split(",")
            elif arg.startswith("severity:"):
                severity = arg.replace("severity:", "").split(",")

        print(query_cases(status=status, severity=severity, output_format=output_format))

    elif command == "custom" and len(sys.argv) >= 3:
        soql = sys.argv[2]
        print(query_custom(soql, output_format))

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)
