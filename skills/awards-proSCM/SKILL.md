---
name: awards-proSCM
description: Analyze bugs and trace root causes in the Aptean Awards ProSCM codebase. Use this skill whenever a bug, error, or unexpected behavior is reported in any Awards module — sales orders, purchasing, invoicing, rebate, customer returns, stock allocation, warehouse, order picking, delivery, GL/accounts interface, CRM, web ordering, third-party ordering (AAH/Alliance/Mawdsley), or infrastructure. Reads the actual VB.NET source code from the 4 Awards repositories to pinpoint the exact class, method, and code path responsible. Also use when the case-analyzer has identified a symptom and you need a code-level root cause. Triggers on "awards bug", "proSCM", "awards code", "find the bug in awards", "trace the code", "which class handles", "awards root cause", any Awards module name, any error code from the system.
compatibility: VB.NET 4.x, .NET Framework 4.x — reads local source code, no external APIs required
---

# Awards ProSCM — Bug Root Cause Skill

This skill reads the **actual VB.NET source code** from the 4 Awards repositories to trace a bug to its exact class, method, and line. No Python scripts are needed — it uses file search tools directly on the local codebase.

**Repository root:** `/workspace/`

```
/workspace/
├── AwardsFramework/     ← Infrastructure: connections, logging, base classes, auth
├── AwardsDataObjects/   ← Data models: DTOs, entities, value objects
├── AwardsDataAccess/    ← Database layer: SQL DAL classes, typed DataSets
└── AwardsBusiness/      ← Business logic: all workflows, calculations, rules
```

---

## Step 1: Parse the Bug Symptom

Read the user's bug description (or the **What's Happening** / **Root Cause** sections if this follows a `case-analyzer` run).

Extract:
- **The reported behavior** — what is the user seeing?
- **The expected behavior** — what should happen instead?
- **Any error messages, codes, or module names** mentioned
- **The product area** — which screen, function, or process is involved?

---

## Step 2: Route to the Right Module

Use the table below to map the symptom to the correct folder(s) to search. Multiple rows can apply — check all that fit.

| Symptom keywords | Primary search path |
|---|---|
| sales order, order entry, order line, order status | `/workspace/AwardsBusiness/SalesOrderBusiness/` |
| price, discount, margin, pricing | `/workspace/AwardsBusiness/SalesLinePricingBusiness/` |
| invoice, invoicing, invoice post | `/workspace/AwardsBusiness/InvoicingBusiness/`, `/workspace/AwardsBusiness/SalesOrderBusiness/Invoicing/` |
| rebate, rebate calculation, threshold, tier | `/workspace/AwardsBusiness/SalesOrderBusiness/Invoicing/RebateCalculation.vb`, `RebateThreshSort*.vb` |
| backorder, back order, unfulfilled | `/workspace/AwardsBusiness/SalesOrderBusiness/Backordering/` |
| customer return, returns, credit note, credit reason | `/workspace/AwardsBusiness/CustomerReturnsBusiness/` |
| sales credit, credit authorise, levy | `/workspace/AwardsBusiness/CustomerReturnsBusiness/`, `/workspace/AwardsDataObjects/AwardsCusReturnData/` |
| purchase order, PO, requisition | `/workspace/AwardsBusiness/PurchasingBusiness/PurchasingBusiness/` |
| GRN, goods received, receipt | `/workspace/AwardsBusiness/PurchasingBusiness/Grn/` |
| ASN, advanced shipping notice | `/workspace/AwardsBusiness/PurchasingBusiness/ASNs/` |
| supplier, supplier LTA, long term agreement | `/workspace/AwardsBusiness/PurchasingBusiness/Maintenance/`, `/workspace/AwardsBusiness/PurchasingBusiness/LTA/` |
| landed cost | `/workspace/AwardsBusiness/PurchasingBusiness/PurchasingBusiness/CalculateLandedCosts.vb` |
| auto order, reorder, ROQ, reorder quantity | `/workspace/AwardsBusiness/PurchasingBusiness/Purchasing/ROQCalculationBusinessObject.vb` |
| buying promotion, buy promo | `/workspace/AwardsBusiness/PurchasingBusiness/PurchasingBusiness/BuyingPromotionBusinessObject.vb` |
| stock, inventory, stock level, stock qty | `/workspace/AwardsBusiness/StockControlBusines/`, `/workspace/AwardsDataAccess/DALStkControl/` |
| allocation, allocate stock, stock allocation | `/workspace/AwardsBusiness/StockAllocation/` |
| batch, lot number, FEFO, FIFO | `/workspace/AwardsBusiness/BusinessLogic/Batches/` |
| pick, picking, pick note, pick confirm | `/workspace/AwardsBusiness/OrderPickingBusiness/` |
| putaway, goods in, warehouse, movement | `/workspace/AwardsBusiness/WarehouseBusiness/` |
| delivery, manifest, carrier, despatch | `/workspace/AwardsBusiness/DeliveryManagementBusiness/` |
| nominal, accounts interface, GL, posting, VAT, currency | `/workspace/AwardsBusiness/AccountsInterfaceBusiness/` |
| chart of accounts, account structure, account level | `/workspace/AwardsBusiness/AccountsInterfaceBusiness/`, `/workspace/AwardsDataObjects/AwardsData/Accounts/` |
| CRM, contact, campaign | `/workspace/AwardsBusiness/BusinessLogic/CRM/` |
| web order, online order, portal | `/workspace/AwardsBusiness/WebOrderingBusiness/`, `/workspace/AwardsBusiness/EoePortalBusiness/` |
| EOE, end of order | `/workspace/AwardsBusiness/SalesOrderBusiness/EOESalesBusiness/` |
| AAH, Alliance, Mawdsley, third party order | `/workspace/AwardsBusiness/AAHThirdPartyOrdering/`, `/workspace/AwardsBusiness/AllianceThirdPartyOrdering/`, `/workspace/AwardsBusiness/MawdsleyThirdPartyOrdering/` |
| forecast, sales forecast | `/workspace/AwardsBusiness/SalesForecasting/` |
| data service, export, data mirror | `/workspace/AwardsBusiness/DataServiceBusiness/`, `/workspace/AwardsBusiness/DataMirroringBusiness/` |
| document, attachment, document storage | `/workspace/AwardsBusiness/DocumentMgmtBusiness/`, `/workspace/AwardsBusiness/BusinessLogic/GeneralBusiness/DocumentAttachment/` |
| UPI, barcode, scan | `/workspace/AwardsBusiness/UPIScanningBusiness/` |
| FMD, falsified medicines | `/workspace/AwardsDataObjects/FMDVerifyLibrary/` |
| invoice reconciliation, invoice match | `/workspace/AwardsBusiness/InvoiceReconciliation/` |
| number range, auto number | `/workspace/AwardsBusiness/BusinessLogic/GeneralBusiness/AwardsNumbers.vb` |
| SQL error, database error, query fails, no data | `/workspace/AwardsDataAccess/DAL*/` (match module name to symptom) |
| connection, login, authenticate, decrypt | `/workspace/AwardsFramework/Framework/Authorisation/` |
| logging, log file, log error | `/workspace/AwardsFramework/AwardsLogging/` |
| cache, stale data, cached value | `/workspace/AwardsBusiness/AwardsCaching/AwardsReactiveCacheManager.vb` |
| permission, function access, not allowed, day start | `/workspace/AwardsFramework/Framework/Authorisation/FunctionAccess.vb` |
| email, SMTP, notification | `/workspace/AwardsFramework/Framework/InteropServices/` |
| custom field | `/workspace/AwardsDataObjects/AwardsData/CustomField/`, `/workspace/AwardsDataAccess/DALAwardsCommon/CustomFieldSQLGenerator.vb` |

---

## Step 3: Search the Source Code

Use Grep and Glob to find the relevant files. Start broad, then narrow.

### 3a. Search by error message or code
If the bug report contains an exact error message or code, grep for it across all repos first:
```
Grep the error text across: /workspace/
```

### 3b. Search by class or method name
If a class or method was mentioned (e.g., `RebateCalculation`, `ConfirmPick`):
```
Grep the class/method name across /workspace/
```

### 3c. Search by module path (from Step 2 routing table)
Glob for all `.vb` files in the identified path, then read the most relevant ones:
```
Glob: /workspace/<RepoName>/<ModulePath>/**/*.vb
```

### 3d. Read the key files
Read the files most likely to contain the bug. Focus on:
- The class that **orchestrates** the failing workflow (usually in `/workspace/AwardsBusiness/`)
- The class that **validates** the input (look for `Validate*` methods)
- The class that **persists** the data (in `/workspace/AwardsDataAccess/`)
- Any **result/error code** objects returned by the operation

---

## Step 4: Trace the Code Path

As you read the code, trace the full execution path for the failing operation:

1. **Entry point** — which method is called first? (e.g., `Save()`, `Process()`, `Calculate()`)
2. **Validation** — what checks run before the main logic? Does any check fail silently?
3. **Business rules** — which conditions or calculations run? Where could the wrong branch be taken?
4. **Data access** — which DAL method is called? What SQL query runs? What does it return?
5. **Result** — what does the method return on success vs failure? Is the error surfaced or swallowed?

Look specifically for:
- **Silent failures** — `Catch ex As Exception` blocks that return `False` or empty without logging
- **Wrong branch conditions** — `If` conditions that look correct but have an off-by-one or null check issue
- **Missing null checks** — properties read without `IsNothing()` guard on optional/nullable values
- **Cached stale data** — values read from `AwardsReactiveCacheManager` that may be out of date
- **Status/stage guards** — operations blocked because a record is in the wrong status (e.g., `PICK_ALREADY_CONFIRMED`)

---

## Step 5: Produce the Root Cause Report

Output this report. Do not skip any section.

---

# Code Root Cause — [Bug Summary]

## What the Bug Is
[1-2 sentences: what behavior the code produces vs what it should produce]

## Faulty Code Location

| Layer | File | Class | Method |
|---|---|---|---|
| Business | `/workspace/AwardsBusiness/<path>/ClassName.vb` | `ClassName` | `MethodName()` |
| DAL (if relevant) | `/workspace/AwardsDataAccess/<path>/SQLxxxDAL.vb` | `SQLxxxDAL` | `UpdateData()` |

## Code Path

```
[EntryMethod()]
  → [ValidationMethod()] — passes/fails here?
  → [BusinessRule()] — wrong branch taken here?
  → [DALMethod()] — query returns unexpected result here?
  → [ResultObject] — error surfaced or swallowed here?
```

## Root Cause

[2-4 sentences explaining precisely what is wrong: the specific line, condition, or logic error.
Quote the actual code from the file if it clearly shows the bug.
State what it does vs what it should do.]

## Evidence from Code

```vb
' File: /workspace/AwardsBusiness/.../<ClassName>.vb  (approx line N)
[paste the relevant code excerpt showing the bug]
```

## Fix

[Plain-language description of the change needed.
If the fix is clear from the code, show before/after:]

**Before:**
```vb
[buggy code]
```

**After:**
```vb
[corrected code]
```

If source is unclear: *"Change required in [ClassName].[MethodName] — engineering to confirm exact fix."*

## Related Layers to Verify

[List any other files/classes that may need updating as part of the same fix — e.g., if a DAL query changes, list the dataset Designer.vb that may also need regenerating]

---

## Handling Common Scenarios

### Bug is in the data, not the code
If the trace shows the code logic is correct but the data in the DB is bad (wrong value, missing row, constraint violation), note this explicitly:
> "Code logic is correct. The issue is data: [describe the bad data state and which table/field]."

### Bug only happens for certain customers or products
Look for:
- `CompanyCode` or `DepotCode` filters applied inconsistently
- Customer-specific configuration in `/workspace/AwardsDataAccess/SystemTablesDAL/` or `/workspace/AwardsBusiness/AwardsSystemMaintBusiness/`
- Cache miss for a specific entity key in `AwardsReactiveCacheManager`

### Cannot find the root cause in the code
If you've searched the identified module and cannot find the defect:
1. Grep for the error message across all of `/workspace/`
2. Check whether the failure happens in a **base class** in `/workspace/AwardsFramework/` rather than the business class
3. Check whether there is a **Progress vs MSSQL** branch in `/workspace/AwardsDataAccess/` and the wrong path is being taken
4. State: *"Root cause not located in [modules searched] — additional investigation needed in [next area to check]."*
