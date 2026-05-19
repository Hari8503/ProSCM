# Enjo V2 — Per-Product Bot API Integration

**Date:** 2026-04-29  
**Status:** Approved  
**Scope:** `skills/case-analyzer`

---

## Problem

The existing Enjo integration (V1) queries `/agentassist.knowledge.query` by Salesforce case ID and returns a ranked list of KB articles. It works well as a broad early-stage search but cannot answer specific targeted questions, and every product uses the same endpoint regardless of context.

Enjo also exposes a conversational bot API (`/v1/bots/{bot_id}/message`) where **each product has its own dedicated bot ID**. This V2 API accepts a free-text question and returns a direct grounded answer — better suited for targeted investigation once the analyst has identified specific symptoms.

---

## Goal

Add V2 as a **decision-based complement** to V1 inside the `case-analyzer` skill:

- V1 remains the default first pass (broad KB search by case ID)
- V2 is available when the analyst has a specific hypothesis or targeted question
- Adding a new product requires one line in the config — no code changes

---

## API Comparison

| | V1 — Knowledge Query | V2 — Bot Message |
|---|---|---|
| Endpoint | `GET /v1/agentassist.knowledge.query` | `POST /v1/bots/{bot_id}/message` |
| Input | Salesforce Case ID | Free-text question |
| Output | Ranked KB articles | Direct AI answer |
| Auth token | V1 token | V2 token (separate) |
| Per-product | No (single endpoint) | Yes (each product has a bot_id) |
| conversationId | N/A | `""` (stateless per call) |

---

## Config Structure

Single file: `skills/case-analyzer/enjo.config.json`

```json
{
  "enjo": {
    "api_token": "<V1_TOKEN>",
    "api_endpoint": "https://api.enjo.ai/v1/agentassist.knowledge.query",
    "enabled": true
  },
  "enjo_v2": {
    "api_token": "<V2_TOKEN>",
    "enabled": true,
    "bots": {
      "Made2Manage": "699d950fe9266d0d8f8637b6"
    }
  }
}
```

- `enjo` section: unchanged, V1 only
- `enjo_v2.bots`: product name → bot ID map; add new products here
- Env var overrides: `CA_ENJO_V2_API_TOKEN` (token), `CA_ENJO_V2_BOTS` (JSON string of bots map)

---

## Components

### 1. `config_loader.py` — `load_enjo_v2_config()`

New function alongside existing `load_enjo_config()`. No changes to V1.

```
load_enjo_v2_config(config_path=None) → dict
  Returns: { api_token, enabled, bots: { ProductName: bot_id } }
  Priority: CA_ENJO_V2_API_TOKEN env var → enjo.config.json → enjo_v2 section
```

### 2. `scripts/enjo_bot_client.py` (new)

Handles V2 API calls.

```
ask_bot(question, product, conversation_id="") → dict
  Returns: { success, answer, product, bot_id, error }

CLI: python enjo_bot_client.py "<question>" "<product>"
```

**Request shape** (matching verified working payload):
```json
POST https://api.enjo.ai/v1/bots/{bot_id}/message
Authorization: Bearer <V2_TOKEN>
Content-Type: application/json

{"message": {"text": "<question>"}, "conversationId": ""}
```

- If `product` not in `bots` map → clear error listing configured products
- `conversationId` defaults to `""` (stateless, new conversation per call)
- 60s timeout (matching verified working payload)

### 3. `skills/case-analyzer/manifest.json`

New `enjo_v2` auth block added alongside existing `enjo` block:

```json
{
  "name": "enjo_v2",
  "type": "bearer_token",
  "label": "Enjo AI Bot API (V2)",
  "config_file": "enjo.config.json",
  "config_env_key": "enjo_v2",
  "required": [
    { "key": "api_token", "env_var": "CA_ENJO_V2_API_TOKEN" }
  ],
  "optional": [
    { "key": "bots", "env_var": "CA_ENJO_V2_BOTS" },
    { "key": "enabled", "env_var": "CA_ENJO_V2_ENABLED" }
  ]
}
```

`config_schema_version` bumps from 1 → 2. Changelog entry added.

---

## SKILL.md — Step 1c Update

Step 1c becomes a decision gate:

```
## Step 1c: Enjo Knowledge Lookup

**Option A — V1: Search by Case ID**
Use when: early-stage analysis, want broad KB context before forming a hypothesis.

    cd "${CLAUDE_PLUGIN_ROOT}/skills/case-analyzer/scripts"
    python analyze_with_enjo.py <CASE_ID>

**Option B — V2: Ask the Product Bot**
Use when: you have identified specific symptoms and want a targeted answer.

    cd "${CLAUDE_PLUGIN_ROOT}/skills/case-analyzer/scripts"
    python enjo_bot_client.py "<SPECIFIC_QUESTION>" "<PRODUCT_NAME>"

Decision logic:
- Default: run V1 on first pass
- If V1 returns nothing useful AND you have a specific symptom → run V2
- Both can be run — they return different things (articles vs. direct answer)
```

---

## Files Changed

| File | Change |
|---|---|
| `skills/case-analyzer/enjo.config.json` | Add `enjo_v2` section |
| `skills/case-analyzer/enjo.config.template.json` | Add `enjo_v2` template section |
| `skills/case-analyzer/manifest.json` | Add `enjo_v2` auth block; bump schema to v2 |
| `skills/salesforce-query-tool/scripts/config_loader.py` | Add `load_enjo_v2_config()` |
| `skills/case-analyzer/scripts/enjo_bot_client.py` | New file — V2 bot client |
| `skills/case-analyzer/SKILL.md` | Update Step 1c with decision gate |
| `MANIFEST.json` | Update Enjo section to document V1 and V2 |

---

## Out of Scope

- Conversation persistence / multi-turn follow-up (can be added later if needed)
- Changes to V1 (`analyze_with_enjo.py`, `enjo_client.py`)
- Automatic product detection (product is passed explicitly by the analyst)
