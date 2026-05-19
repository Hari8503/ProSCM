#!/usr/bin/env python3
"""
Fetch full case context: case details + conversations (CaseComment + EmailMessage).
CLI: python fetch_case_context.py <case_id>
"""

import json
import sys
from datetime import datetime
from shared import setup_credentials_path, validate_credentials

setup_credentials_path()
validate_credentials(skip_enjo=True)

from security_layer import SecureSalesforceClient
from salesforce_client import SalesforceClient


def fetch_case_context(case_id):
    """Fetch case details, comments, and emails for a given case ID."""
    client = SalesforceClient()
    secure_client = SecureSalesforceClient(client)

    errors = []
    result = {
        "case_id": case_id,
        "fetched_at": datetime.utcnow().isoformat(),
        "case_not_found": False,
        "itar_restricted": False,
        "case": None,
        "comments": [],
        "emails": [],
        "attachments": [],
        "attachment_count": 0,
        "conversation_count": 0,
        "errors": errors
    }

    # Query 1: Fetch full case record
    case_query = f"""
    SELECT Id, CaseNumber, Subject, Status, Origin,
           CreatedDate, LastModifiedDate, Description,
           Priority, Customer__c, Account_Manager__c,
           Annual_Recurring_Revenue__c, Age__c, QS_Severity__c,
           Support_Product__c, Product_Version_Name__c,
           Support_Hold__c, Sub_Status__c, ITAR_Restricted__c, Type,
           (SELECT Id, Name, Title__c, Type__c, RecordType.Name, Status__c,
                   Status_Reason__c, TFS_Id__c, TFS_URL__c, Target_Release__c,
                   Integrated_Build__c FROM Development_Requests__r),
           (SELECT Id, RelatedIssueId FROM CaseRelatedIssues WHERE RelatedEntityType = 'Incident' LIMIT 1)
    FROM Case
    WHERE Id = '{case_id}'
    LIMIT 1
    """

    case_result = secure_client.query(case_query)
    if not case_result.get("success"):
        errors.append(f"Case query failed: {case_result.get('error', 'Unknown error')}")
        result["case_not_found"] = True
        return result

    if case_result.get("totalSize", 0) == 0:
        result["case_not_found"] = True
        return result

    # Extract case record
    case_record = case_result.get("records", [{}])[0]
    result["case"] = case_record

    # Check ITAR restriction
    if case_record.get("ITAR_Restricted__c"):
        result["itar_restricted"] = True
        # Do not fetch comments/emails for ITAR cases
        return result

    # Query 2: Fetch case comments
    comment_query = f"""
    SELECT Id, CommentBody, CreatedDate, CreatedBy.Name, IsPublished
    FROM CaseComment
    WHERE ParentId = '{case_id}'
    ORDER BY CreatedDate ASC
    """

    comment_result = secure_client.query(comment_query)
    if comment_result.get("success"):
        result["comments"] = comment_result.get("records", [])
    else:
        errors.append(f"CaseComment query failed: {comment_result.get('error', 'Unknown error')}")

    # Query 3: Fetch email messages
    email_query = f"""
    SELECT Id, Subject, TextBody, FromAddress, ToAddress, MessageDate
    FROM EmailMessage
    WHERE ParentId = '{case_id}'
    ORDER BY MessageDate ASC
    LIMIT 30
    """

    email_result = secure_client.query(email_query)
    if email_result.get("success"):
        result["emails"] = email_result.get("records", [])
    else:
        errors.append(f"EmailMessage query failed: {email_result.get('error', 'Unknown error')}")

    # Query 4: Fetch attachment metadata (case-level attachments only)
    attachment_query = f"""
    SELECT ContentDocumentId, ContentDocument.Title, ContentDocument.FileExtension,
           ContentDocument.ContentSize, ContentDocument.CreatedDate
    FROM ContentDocumentLink
    WHERE LinkedEntityId = '{case_id}'
    """

    attachment_result = secure_client.query(attachment_query)
    if attachment_result.get("success"):
        result["attachments"] = attachment_result.get("records", [])
        result["attachment_count"] = len(result["attachments"])
    else:
        errors.append(f"ContentDocumentLink query failed: {attachment_result.get('error', 'Unknown error')}")

    # Count total conversation items
    result["conversation_count"] = len(result["comments"]) + len(result["emails"])

    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python fetch_case_context.py <case_id>")
        sys.exit(1)

    case_id = sys.argv[1]
    context = fetch_case_context(case_id)
    print(json.dumps(context, indent=2, default=str))
