---
name: case-analyzer
description: Analyze a Salesforce support case for root cause. Use this skill whenever the user asks to investigate, analyze, or diagnose a case, determine why a customer is experiencing an issue, identify if cases are related, find the root cause, or produce a detailed case analysis report. Triggers on "analyze case", "case analysis", "root cause", "case investigation", "why is this customer", "is this related to previous cases", "debug this case". Enhanced with Enjo AI knowledge base integration for intelligent root cause discovery.
compatibility: Python 3.8+, requests, cryptography, urllib libraries
enjo_enabled: true
---

# Case Analyzer with Enjo AI Integration

Perform a multi-step root cause analysis of a Salesforce support case by examining case details, customer/agent conversations, historical cases for patterns, AND leveraging Enjo AI knowledge base for intelligent context-driven insights.

---

## Step 0: Extract the Case ID

From the user's request, identify the Salesforce Case ID (18-character format like `5000h000023K7jAAE`) or Case Number (e.g., `CaseNumber: 00012345`).

If the user provided a CaseNumber instead of a Case ID, run this first to resolve it:
```
cd "${CLAUDE_PLUGIN_ROOT}/skills/salesforce-query-tool/scripts"
python query_cases.py case_number <CASE_NUMBER> json
```
Extract the `Id` field from the result and use that going forward.

---

## Step 1: Fetch Full Case Context

Run the following command to fetch the case details, all CaseComments, and all EmailMessages:

```bash
cd "${CLAUDE_PLUGIN_ROOT}/skills/case-analyzer/scripts"
python fetch_case_context.py <CASE_ID>
```

**Read the JSON output and check these fields before proceeding:**

- **If `"case_not_found": true`** — Stop immediately. Report to the user: "Case ID `<id>` was not found in Salesforce."
- **If `"itar_restricted": true`** — Stop immediately. Report to the user: "Case `<id>` is ITAR-restricted. Case analysis cannot be performed on restricted cases."
- **If `"errors"` array is non-empty** — Note the errors in your final report, but continue if the case record itself was retrieved successfully.

**Extract and keep in mind for later steps:**
- `case.Customer__c` — the customer name (needed for Step 3)
- `case.Support_Product__c` — product name
- `case.Product_Version_Name__c` — product version
- `case.QS_Severity__c` — severity level
- `case.Status` — current case status
- `case.Subject` — case title
- `case.Description` — case description text
- `case.CaseNumber` — human-readable case number
- `case.Development_Requests__r.records[]` — any linked development requests
- `comments[]` — all CaseComment records (customer and agent comments)
- `emails[]` — all EmailMessage records (email threads)
- `attachments[]` — file metadata (title, extension, size). **If `attachment_count > 0`, proceed to Step 1b.**

---

## Step 1b: Download and Analyze Attachments (ENHANCED)

**Only run this step if `attachment_count > 0` in Step 1 output.**

### 1b-1: Standard Attachment Retrieval

Run the enhanced attachment fetcher (removes 5MB size limit, improved error handling):

```bash
cd "${CLAUDE_PLUGIN_ROOT}/skills/case-analyzer/scripts"
python fetch_attachments_enhanced.py <CASE_ID>
```

**Features:**
- No file size limits (supports files >500MB)
- Automatic MP4 and image handling
- Detailed error reporting with recovery suggestions
- Shows download progress for large files
- Saves all files to temp directory with paths in JSON output

**For each attachment returned, examine the content:**

- **type "text" or "zip_archive"** — Read the content and look for:
  - Error codes, exception messages, stack traces — what specific failure occurred?
  - Timestamps — do events in logs correlate with the reported issue time window?
  - Repeated entries — is the same operation firing multiple times?
  - Unusual patterns — rapid-fire triggers, duplicate row inserts, recursion, state loops?
  - Warning messages or diagnostic output — what conditions were unusual?

- **type "image"** — Examine for:
  - Error messages or dialog text visible in the screenshot
  - UI state or field values shown (enabled/disabled, filled/empty, highlighted)
  - Any log text or timestamps visible
  - Configuration or settings displayed
  - Form fields in active state (focus, validation errors)
  - Button states (clickable, disabled, loading)
  - Menu or toolbar selections

- **type "video"** — Proceed to Step 1b-2 for deep video analysis

- **type "skipped"** — Note the filename and reason (unsupported format) in the Data Completeness section.

**Files with `.123` extension** (or other renamed archives) are automatically decompressed — the script detects ZIP format regardless of extension.

---

### 1b-2: Deep Video Analysis

**Only run this step if any attachments are video files (type "video").**

> **Important — do not call `analyze_video_detailed.py`.** That script previously returned hardcoded canned text (the same M2M LABR "phases", UI element list, and root-cause indicators for *every* video) and is now a stub that fails loudly. The real video analyzer is `analyze_video_azure_cu.py`, which uses OpenCV change-detection keyframe extraction plus the Azure Content Understanding SDK to actually read the video.

#### Preflight (one-time per machine)

Before the first video run, verify Azure is configured:

```bash
cd "${CLAUDE_PLUGIN_ROOT}/skills/case-analyzer/scripts"
python check_azure_setup.py
```

This script reports which env vars / `azure_storage.config.json` keys are present and which are missing. Fix any `[X]` lines before continuing — running the analyzer with missing credentials returns an empty result with `status: error`, not a usable analysis.

Required for full analysis:
- **Content Understanding** — `CA_AZURE_ENDPOINT` + `CA_AZURE_KEY` (set globally in CasePilot).
- **Blob Storage** — `BLOB_ACCOUNT_NAME` + `BLOB_ACCOUNT_KEY` + `BLOB_CONTAINER_NAME` (set globally in CasePilot — Azure CU requires HTTPS URLs, so the video is uploaded to blob first then deleted after analysis).

#### Run the analyzer

For each video file, run:

```bash
cd "${CLAUDE_PLUGIN_ROOT}/skills/case-analyzer/scripts"
python analyze_video_azure_cu.py "<VIDEO_FILE_PATH>" <CASE_ID>
```

The pipeline does, in order:

1. **OpenCV change-detection keyframe extraction** (via `extract_change_frames.py`). Walks the local MP4 at a downsampled rate, keeps only frames where screen content actually changed (clicks, navigation, dialogs, freeze onset, recovery wipes). Typical 15-min UI recording yields 30–80 keyframes vs. ~900 at 1 fps.
2. **Upload to Blob Storage** with a short-lived SAS URL (Azure CU requires HTTP/HTTPS — local file paths are rejected by the API).
3. **Azure Content Understanding analysis** of the uploaded video for transcript, scene description, and per-keyframe OCR / object detection.
4. **Result file written** to `<VIDEO_NAME>_analysis.json` next to the video.

#### What the result contains

- `video_metadata` — duration, fps, frame count, dimensions.
- `keyframes[]` — one entry per kept frame: `timestamp_ms`, OCR text, UI elements identified, change ratio relative to previous frame, scene description.
- `transcript` — phrase-level transcript with timestamps (when audio is present).
- `markdown` — a flattened markdown summary of the run (handy for inlining into the report when needed).
- `errors[]` — non-empty when something failed; treat any non-empty `errors` as "video analysis did not contribute trustworthy evidence to this case" and say so in Step 5.

#### How to use the result in Step 5

The keyframes, timestamps, transcript phrases, and OCR text are **investigation material for you, not content for the report.** Use them to:

- **Order the sequence of user actions** — figure out what the user did, in what order, and what the system did in response.
- **Read on-screen text** — error dialog wording, field labels, button states, validation messages.
- **Distinguish what the customer typed/clicked from what the system did automatically** — clicks vs. auto-rendered dialogs vs. screen state changes.
- **Confirm or correct the customer's written description** — sometimes the customer's repro skips a step or mis-remembers the order; the video is ground truth.

When you write **Reproduction Steps** in Step 5, describe the **actions** in plain product language ("Click **OK** on the validation dialog", "Type a value in the **Item Number** field", "Tab out to trigger save"). Do **not** include timestamps, frame numbers, change-ratio percentages, frame paths, OCR confidence scores, or any other artifact of how the analysis was produced. The reader (engineer, QA, account manager) does not need to know how you investigated — they need a runnable repro and a clean root cause.

When you write **Root Cause Confidence**, the evidence column should describe *what* was observed ("the parallel grid clears immediately after the validation dialog is dismissed") rather than *when* ("at 00:00:50.4 the grid clears"). Specific timing only enters the report if it is itself the bug — e.g., "the dialog auto-dismisses after 30 seconds without user input" — in which case write it in human terms ("after roughly 30 seconds") not as a millisecond timestamp.

Do **not** paste the raw `keyframes[]` list, the transcript JSON, or the markdown output into the report. They live alongside the case in `<VIDEO_NAME>_analysis.json` and in the keyframes temp folder; reference them by purpose if the engineer needs to dig in, but do not embed them.

If `errors[]` is non-empty (missing creds, blob upload failure, CU API error), state explicitly in the report that video analysis was unavailable for this case — do not fabricate analysis to fill the gap.

---

## Step 1c: Enjo Knowledge Lookup

Use Enjo as a **research resource to confirm or refine your hypothesis** — not as a content source to surface in the final report. Run the appropriate query, read the results yourself, and let what you learn shape the **Root Cause** and **Reproduction Steps** sections in Step 5. Do not list KB article titles, percentages, or links in the output. If Enjo confirms a hypothesis or contradicts the customer's description, fold that finding into the root-cause reasoning as a plain statement of fact.

**Two options — choose based on what you know at this point.**

---

### Option A — V1: Search by Case ID

**Use when:** Early-stage analysis. You want broad KB context before forming a specific hypothesis.

```bash
cd "${CLAUDE_PLUGIN_ROOT}/skills/case-analyzer/scripts"
python analyze_with_enjo.py <CASE_ID>
```

**What V1 returns:**
- `enjo_insights[]` — Ranked KB articles linked to this case
- `recommendations_from_knowledge_base[]` — Top 5 actionable recommendations
- `knowledge_gaps[]` — Any errors (connection issues, auth failures)

---

### Option B — V2: Ask the Product Bot

**Use when:** You have identified specific symptoms or a hypothesis and want a targeted answer from the product's dedicated bot.

```bash
cd "${CLAUDE_PLUGIN_ROOT}/skills/case-analyzer/scripts"
python enjo_bot_client.py "<YOUR_SPECIFIC_QUESTION>" "<PRODUCT_NAME>"
```

**PRODUCT_NAME** must match a key in `enjo.config.json → enjo_v2.bots` (e.g. `Made2Manage`).

**Example:**
```bash
python enjo_bot_client.py "Why would the shipping report generate duplicate entries after a batch post?" "YourProduct"
```

**What V2 returns:**
- `answer` — Direct grounded answer from the product bot
- `success` / `error` — Whether the call succeeded

---

### Decision Logic

| Situation | Action |
|-----------|--------|
| First pass, no hypothesis yet | Run **Option A** (V1) |
| V1 returned nothing useful AND you have a specific symptom | Run **Option B** (V2) |
| You want both broad context and a targeted answer | Run **both** — they return different things |

**Decision point:** Based on Enjo results + conversation analysis, decide if root cause is CLEAR or if you need Step 3 (historical cases).

---

## Step 2: Analyze Conversations for Root Cause Clarity

**Do NOT run any scripts in this step.** This is pure analytical reasoning.

Reconstruct the full conversation timeline by merging `comments` and `emails` arrays in chronological order (by CreatedDate or MessageDate).

As you read through the timeline, ask yourself:

1. **Is the root cause explicitly stated anywhere?**
   - Did a customer describe a specific error code, behavior, or configuration?
   - Did an agent or development request identify the underlying cause?
   - Is there a clear statement like "The problem is...", "The bug is in...", "This is caused by..."?

2. **Is there a reproducible sequence of steps?**
   - Can you describe how to trigger the problem?
   - What conditions lead to the issue?

3. **Are diagnostic questions unresolved?**
   - Did an agent ask "Have you tried X?" but the customer never responded?
   - Are there missing logs, system outputs, or clarifications?

4. **Do attachments provide evidence?** (if Step 1b was executed)
   - Do log files show the failure point, error codes, or repeated operations?
   - Do log timestamps correlate with the reported issue time window?
   - Do screenshots reveal configuration issues, error dialogs, or unexpected UI state?

**Determine: Is the root cause CLEAR or UNCLEAR?**

- **CLEAR**: A specific technical cause is identified (error code, configuration gap, known bug, data issue, code defect, version mismatch). The conversation provides sufficient evidence.
- **UNCLEAR**: The case is still in investigation, responses are vague, no specific cause has been pinpointed, or only the customer's description exists without confirmation.

**Decision logic:**
- If CLEAR → Skip to Step 5 (produce report immediately with what you know)
- If UNCLEAR → Proceed to Step 3 (fetch customer history)

---

## Step 3: Fetch Customer Case History

**Only run this step if you determined in Step 2 that the root cause is UNCLEAR.**

Run the following command (use the `Customer__c` value from Step 1):

```bash
cd "${CLAUDE_PLUGIN_ROOT}/skills/case-analyzer/scripts"
python fetch_history.py "<CUSTOMER_NAME>" <CURRENT_CASE_ID>
```

**Important notes:**
- Wrap the customer name in double quotes, even if it contains spaces or special characters.
- The script automatically handles single-quote escaping.
- Example: `python fetch_history.py "TSH - Aptean Internal Customer" 5003i000006oJ2oAAE`

**Read the output and check:**
- If `"total_found": 0` — no prior cases exist for this customer. Note this and skip Step 4. Proceed to Step 5 and mark the root cause as UNCLEAR.
- If `"total_found": 1 to 15` — you have prior cases to analyze. Proceed to Step 4.

---

## Step 4: Compare Historical Cases for Patterns

**Do NOT run any scripts in this step.** This is pure reasoning.

You now have up to 15 prior cases for this customer (ordered by most recent first). For each prior case, examine:

**Case details:**
- `Subject` and `Description` — does the symptom match or closely resemble the current case?
- `Support_Product__c` and `Product_Version_Name__c` — are these the same product/version as the current case?
- `QS_Severity__c` — are prior cases also elevated severity? Single or recurring?
- `Status` — were prior cases resolved (Closed), escalated, or still in progress?
- `Development_Requests__r.records[]` — are there linked development requests? What are their titles and statuses?

**Look for these specific patterns:**

1. **Recurring symptom** — Same Subject, Description, or error message appearing in multiple cases (e.g., "Password reset fails", "Report X times out")
2. **Same product area** — Cases repeatedly occur on the same product, version, or feature (e.g., multiple cases on "Reporting Module v8.1")
3. **Linked dev request** — A prior case has a Development Request with a title that matches the current symptom (e.g., prior case had "Fix: Reports hang after update", current case shows reports hanging)
4. **Escalation pattern** — Customer has multiple high-severity cases in the same functional area
5. **Version regression** — Issue appears after a specific product version, suggesting a regression

**Form a root cause hypothesis:**

Based on patterns identified, form a hypothesis about the root cause. Rate your confidence:
- **HIGH**: Multiple prior cases with the exact same symptom + a linked dev request or known fix
- **MEDIUM**: Pattern identified (same product area, similar symptoms) but not definitively matched
- **LOW**: Limited or no pattern, but analysis suggests a plausible cause

---

## Step 5: Produce the Case Analysis Report

**CRITICAL FORMATTING RULES — NO EXCEPTIONS:**
- You MUST output ALL eight sections below, in this exact order, with these exact headings.
- Do NOT skip, rename, merge, or reorder any section — even if the case seems simple or the root cause is obvious.
- Do NOT add extra sections, summaries, or commentary outside the template.
- If evidence is missing for a section, use the placeholder text provided — do not omit the section.
- Only one deliverable: this report. Nothing before it, nothing after it.

**Forbidden in the report output:**
- Frame timestamps, millisecond offsets, frame numbers, change-ratio percentages, OCR confidence scores, or keyframe file paths
- Raw transcript blocks, raw OCR dumps, raw `keyframes[]` JSON
- Phrases exposing the investigation pipeline ("at frame 27", "the OCR detected", "the change-detection algorithm flagged") — describe what *the product is doing*, not what *your tools observed*
- KB article IDs, Enjo entry IDs, Dev Request IDs, or any internal tracking numbers
- Post-report meta-commentary about what each step contributed — the report IS the deliverable

---

# Case [CaseNumber] — [Subject]

**Customer:** [Customer__c] | **Product:** [Support_Product__c] [Product_Version_Name__c] | **Severity:** [QS_Severity__c] | **Date:** [YYYY-MM-DD]

---

## What's Happening

[2–3 sentences in plain English. What the customer is seeing, when it happens, and why it matters. A non-technical reader should understand this immediately.]

---

## Root Cause

**Confidence: [HIGH / MEDIUM / LOW]** — [One-line reason for the confidence level]

[2–4 sentences: what is broken, what condition triggers it, why it behaves this way. State findings directly. If cause is unknown: "Root cause not yet identified — [what additional information is needed]."]

**Workaround available:** [Yes — [brief description] / No]

---

## Impact

| Dimension | Detail |
|---|---|
| **Who's Affected** | [Roles, environments, or tenant footprint] |
| **What's Broken** | [Specific screens, modules, features, or APIs] |
| **Business Impact** | [Operational consequence in the customer's terms] |
| **Data at Risk** | [Persistent data loss or corruption? Or display-only?] |
| **Recurrence** | [Ongoing / Triggered by X / Intermittent] |

---

## How to Reproduce

[REQUIRED. If evidence is insufficient, write exactly: "Reproduction steps cannot be confirmed from available evidence — [what's missing]." Do not omit this section.]

1. [Step]
2. [Step]
3. [Step]

**Before fix:** [What the user sees today]
**After fix:** [What the user should see after fix]

---

## Fix

[Plain-language description of what needs to change, where, and why it resolves the bug.]

[Include a targeted code snippet only when source code is available on the case — attached files, stack traces naming a code path, or a linked dev request. Show **before** and **after**, with file path and function name. If source is unavailable: *"Code change to be drafted by engineering."* Never fabricate file paths, function names, or syntax.]

---

## Test Cases

[REQUIRED. If reproduction steps are unknown, write exactly: "Test cases cannot be written until reproduction steps are confirmed." Do not omit this section.]

| # | Test Case | Steps | Expected Result |
|---|---|---|---|
| 1 | [Name] | [Action] | [Outcome] |

---

## Next Steps

| # | Action | Owner | Detail |
|---|---|---|---|
| 1 | [Action] | [Role / team] | [What, by when, what success looks like] |
| 2 | ... | ... | ... |

---

## Who Needs to Know

| Role | Action Required |
|---|---|
| [Engineering Lead] | [What they need to do] |
| [Account Manager] | [What they need to do] |
| [QA Lead] | [What they need to do] |
