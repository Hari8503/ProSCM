#!/usr/bin/env python3
"""
Enjo-Enhanced Case Analysis.
Queries Enjo knowledge base for known solutions relevant to a Salesforce case.

This script runs AFTER fetch_case_context.py to add contextual knowledge
from Enjo AI knowledge base, helping identify root causes faster.

Usage: python analyze_with_enjo.py <case_id>
"""

import json
import sys
from pathlib import Path
from datetime import datetime

# Add current directory to path
sys.path.insert(0, str(Path(__file__).parent))

# Validate credentials before proceeding
from shared import setup_credentials_path, validate_credentials
setup_credentials_path()
validate_credentials(skip_enjo=False)

from enjo_client import query_enjo


def format_kb_results(kb_response):
    """Parse Enjo KB response and extract insights."""
    insights = []
    recommendations = []
    knowledge_gaps = []

    if not kb_response.get("success"):
        error = kb_response.get("error", "Unknown error")
        knowledge_gaps.append(f"Enjo KB query failed: {error}")
        return insights, recommendations, knowledge_gaps

    # Parse KB articles from response
    data = kb_response.get("data", {})

    if data.get("success"):
        # Extract relevant KB articles
        relevant_kbs = data.get("relevantKbs", "")
        if relevant_kbs:
            insights.append({
                "type": "knowledge_base_articles",
                "content": relevant_kbs
            })
            # Extract KB titles/summaries as recommendations
            kb_lines = relevant_kbs.split('\n')
            for line in kb_lines[:5]:
                if line.strip():
                    recommendations.append(line.strip())
    else:
        msg = data.get("message") or "No matching knowledge base articles found"
        knowledge_gaps.append(msg)

    # Parse AI answer if available
    if data.get("aiAnswer"):
        insights.append({
            "type": "ai_answer",
            "content": data.get("aiAnswer", "")
        })

    return insights, recommendations, knowledge_gaps


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python analyze_with_enjo.py <case_id>")
        sys.exit(1)

    case_id = sys.argv[1]

    # Get Salesforce URL from credentials
    sys.path.insert(0, str(Path(__file__).parent.parent.parent / "salesforce-query-tool" / "scripts"))
    try:
        from salesforce_client import SalesforceClient
        client = SalesforceClient()
        sf_url = client.instance_url
    except:
        # Fallback: use default Aptean Salesforce instance
        sf_url = "https://aptean.my.salesforce.com"

    # Query Enjo knowledge base with case ID
    # Enjo will fetch the case from Salesforce using the case ID and SF URL
    enjo_result = query_enjo(case_id, sf_url)

    # Parse results
    enjo_insights, recommendations, knowledge_gaps = format_kb_results(enjo_result)

    # Output structured result
    output = {
        "case_id": case_id,
        "analyzed_at": datetime.utcnow().isoformat(),
        "enjo_insights": enjo_insights,
        "recommendations_from_knowledge_base": recommendations,
        "knowledge_gaps": knowledge_gaps,
        "raw_enjo_response": enjo_result.get("data", {})
    }

    print(json.dumps(output, indent=2, default=str))
