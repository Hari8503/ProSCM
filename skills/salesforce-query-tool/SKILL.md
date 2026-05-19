---
name: salesforce-query-tool
description: Query and fetch data from Salesforce using SOQL. Use this skill whenever the user wants to retrieve case details, search for cases, fetch customer information, or execute custom SOQL queries against Salesforce. Supports filtering by case ID, status, product, customer, or any Salesforce field. Returns structured data (JSON, CSV, markdown tables). Read-only operations only—no modifications to Salesforce data.
compatibility: Python 3.8+, requests library
---

# Salesforce Query Tool

Fetch and analyze Salesforce data using SOQL queries. This skill handles OAuth authentication, query execution, pagination, and result formatting.

## Quick Start

### 1. Configure Salesforce Credentials

Create `salesforce.config.json` in your working directory:

```json
{
  "prod": {
    "auth_type": "client_credentials",
    "client_id": "YOUR_CLIENT_ID",
    "client_secret": "YOUR_CLIENT_SECRET",
    "token_endpoint": "YOUR_TOKEN_ENDPOINT",
    "instance_url": "YOUR_INSTANCE_URL",
    "api_version": "v60.0"
  }
}
```

### 2. Common Tasks

#### Fetch a case by ID
```
Query Salesforce case ID 5000h000023K7jAAE to get full details including severity, customer, product, and development requests
```

#### Search cases by status
```
Find all active cases for Made2Manage product with Status = 'Needs Action' or 'Assigned', return case number, subject, severity, and customer
```

#### Get case with related records
```
Fetch case 5000h000023K7jAAE and include all related development requests, issues, and attachments
```

---

## Query Types

### Query Cases (Most Common)

Use the default case query template to fetch cases with standard fields:

**Fields included:**
- Core: `Id, CaseNumber, Subject, Status, Origin, CreatedDate, LastModifiedDate`
- Custom: `Description, Priority, QS_Severity__c (Severity), Support_Product__c (Product), Product_Version_Name__c (Version), Sub_Status__c`
- Customer: `Customer__c, Account_Manager__c, Annual_Recurring_Revenue__c (ARR)`
- Status: `Support_Hold__c, ITAR_Restricted__c`
- Related: `Development_Requests__r, CaseRelatedIssues`

**Example query:**
```soql
SELECT Id, CaseNumber, Subject, Status, Priority, QS_Severity__c, Support_Product__c, Customer__c
FROM Case
WHERE Support_Product__c = 'Made2Manage' AND Status IN ('Needs Action', 'Assigned')
ORDER BY LastModifiedDate DESC
LIMIT 50
```

### Custom SOQL Queries

Execute any valid SOQL query against Salesforce:

```
Execute this SOQL: SELECT Id, Name, Email FROM Contact WHERE AccountId = 'xxx' LIMIT 100
```

---

## How the Skill Works

### Step 1: OAuth Authentication
- Uses **client_credentials** flow (service-to-service)
- Exchanges ClientId + ClientSecret for bearer token
- Tokens cached for 1 hour (auto-refresh on expiry)
- No user login required

### Step 2: SOQL Query Execution
- Sends HTTP GET request to Salesforce Query API
- Supports pagination (batches of 200 records)
- Handles `nextRecordsUrl` for large result sets
- Returns raw JSON from Salesforce

### Step 3: Result Formatting

**JSON** (default, raw API response):
```json
{
  "totalSize": 42,
  "done": true,
  "records": [
    {
      "attributes": { "type": "Case", "url": "/services/data/v60.0/sobjects/Case/5000h..." },
      "Id": "5000h...",
      "CaseNumber": "00001234",
      "Subject": "...",
      ...
    }
  ]
}
```

**CSV Export:**
```
Id,CaseNumber,Subject,Status,Priority,Customer__c,QS_Severity__c
5000h...,00001234,Subject text,Open,High,Acme Corp,Critical
```

**Markdown Table:**
```
| Case # | Subject | Status | Severity | Customer |
|--------|---------|--------|----------|----------|
| 00001234 | Subject | Open | Critical | Acme Corp |
```

---

## Output Format

All results include:

```json
{
  "success": true,
  "query": "SELECT Id, CaseNumber... FROM Case...",
  "totalSize": 42,
  "returned": 42,
  "records": [...],
  "executionTime": "0.34s",
  "nextUrl": null,  // null if all records fetched; URL if more pages available
  "message": "Fetched 42 cases"
}
```

**On error:**
```json
{
  "success": false,
  "error": "INVALID_FIELD: field 'BadField__c' does not exist",
  "query": "...",
  "message": "SOQL syntax or field error"
}
```

---

## Common Filters

### By Case ID
```
WHERE Id = '5000h000023K7jAAE'
```

### By Case Number
```
WHERE CaseNumber = '00001234'
```

### By Status
```
WHERE Status IN ('Needs Action', 'Assigned', 'In Progress', 'Escalated')
```

### By Product
```
WHERE Support_Product__c = 'Made2Manage' AND Product_Line__c = 'Made2Manage'
```

### By Severity
```
WHERE QS_Severity__c IN ('Critical', 'High')
```

### By Customer
```
WHERE Customer__c LIKE '%Acme%'
```

### By Date Range
```
WHERE CreatedDate >= 2024-01-01T00:00:00Z AND CreatedDate < 2024-02-01T00:00:00Z
```

### Combine Filters
```
WHERE Product_Line__c = 'Made2Manage'
  AND QS_Severity__c = 'Critical'
  AND Status <> 'Closed'
  AND ITAR_Restricted__c = false
ORDER BY LastModifiedDate DESC
LIMIT 100
```

---

## Related Records

The case query includes **nested subqueries** for related data:

### Development Requests
Access via `Development_Requests__r`:
```
(SELECT Id, Name, Title__c, Type__c, RecordType.Name, Status__c, TFS_Id__c, TFS_URL__c FROM Development_Requests__r)
```

### Related Cases/Incidents
Access via `CaseRelatedIssues`:
```
(SELECT Id, RelatedIssueId FROM CaseRelatedIssues WHERE RelatedEntityType = 'Incident' LIMIT 1)
```

**Example processing:**
```python
for case in results:
    print(f"Case {case['CaseNumber']}: {case['Subject']}")
    for dev_req in case.get('Development_Requests__r', {}).get('records', []):
        print(f"  → Dev Request {dev_req['Name']}: {dev_req.get('Title__c', 'N/A')}")
```

---

## Troubleshooting

### Error: `INVALID_FIELD`
**Cause:** Field name doesn't exist or is misspelled  
**Fix:** Verify field name (check Salesforce field list or check custom field names end with `__c`)

### Error: `INVALID_SOQL`
**Cause:** Query syntax is malformed  
**Fix:** Check SELECT/FROM/WHERE syntax, quote string values, verify subqueries

### Error: `401 Unauthorized`
**Cause:** OAuth token expired or credentials invalid  
**Fix:** Verify credentials in `salesforce.config.json`, check token endpoint

### No records returned
**Cause:** Query filters are too restrictive  
**Fix:** Remove some WHERE clauses, check field values actually exist

### Large result set taking too long
**Cause:** Query returns >10k records and pagination is slow  
**Fix:** Add more restrictive WHERE clauses, use LIMIT to cap results

---

## Best Practices

**Always filter to avoid timeout:**
- Never query all cases without restrictive WHERE clauses
- At minimum, use: `Status IN (...)` or `CreatedDate >= 2026-XX-XXT00:00:00Z`
- Default Made2Manage product filter is applied automatically — override only if needed

**Optimize performance:**
- **Order by** `LastModifiedDate DESC` to get recent cases first
- **Use LIMIT** (50–500) to control response size and pagination
- **First query:** ~1s (includes OAuth), subsequent queries <500ms (cached token)
- **Large datasets:** May trigger pagination warnings if >10k records

**Field name conventions:**
- Custom fields end with `__c` (e.g., `QS_Severity__c`, `Support_Product__c`)
- Relationships end with `__r` (e.g., `Development_Requests__r`)
- Escape single quotes in values: `WHERE Customer__c LIKE '%O''Reilly%'`

**Avoid these mistakes:**
- ❌ `SELECT * FROM Case` (no filters) → timeout or 10k+ records
- ❌ Typos in Status values → 0 results (use correct values: Needs Action, Assigned, etc.)
- ❌ Forgetting ITAR_Restricted__c = false → sensitive data leaks
- ✅ `SELECT ... FROM Case WHERE Status IN ('Needs Action') AND Product_Line__c = 'Made2Manage' LIMIT 50`

---

## Reference: Case Fields

| Logical Name | Display Name | Type | Notes |
|---|---|---|---|
| `Id` | Record ID | Text | Unique Salesforce ID (18 chars) |
| `CaseNumber` | Case Number | Auto | Human-readable number |
| `Subject` | Subject | Text | Case title |
| `Status` | Status | Picklist | Needs Action, Assigned, In Progress, Escalated, Closed, etc. |
| `Sub_Status__c` | Sub Status | Picklist | Custom substatus |
| `Priority` | Priority | Picklist | Low, Medium, High, Urgent |
| `QS_Severity__c` | Severity | Picklist | Critical, High, Medium, Low |
| `Origin` | Origin | Picklist | Phone, Email, Web, Chat |
| `Support_Product__c` | Product | Lookup | Which product |
| `Product_Line__c` | Product Line | Text | e.g., Made2Manage, JobOps |
| `Product_Version_Name__c` | Version | Text | e.g., 8.1, 9.0 |
| `Customer__c` | Customer | Lookup | Account name |
| `Account_Manager__c` | Account Manager | Text | AM name |
| `Annual_Recurring_Revenue__c` | ARR | Currency | Customer ARR |
| `Age__c` | Age (days) | Number | Days since created |
| `Description` | Description | LongText | Full case description |
| `Support_Hold__c` | Support Hold | Checkbox | Is case on hold? |
| `ITAR_Restricted__c` | ITAR Restricted | Checkbox | ITAR compliance flag |
| `CreatedDate` | Created Date | DateTime | When case was created |
| `LastModifiedDate` | Last Modified | DateTime | When case was last updated |

---

## Examples

### Example 1: Fetch a single case by ID
```
Query salesforce case with ID 5000h000023K7jAAE to get all details
```

### Example 2: Find critical cases for a product
```
Find all cases where Severity is Critical or High, Product is Made2Manage, and Status is Open. Return case number, subject, severity, and customer name. Limit to 20 results.
```

### Example 3: Get cases by date
```
Fetch cases created in the last 7 days where Status is not Closed, order by newest first, return case number, subject, and created date.
```

### Example 4: Export to CSV
```
Query all open cases for Made2Manage v8.x with Critical severity. Export results as CSV with columns: CaseNumber, Subject, Customer, Priority, QS_Severity__c, Support_Product__c
```
