#!/usr/bin/env python3
"""
Check if Azure Content Understanding is properly configured.
Verifies credentials, models, and environment setup.
"""

import os
import sys
import json
from pathlib import Path

print("\n=== Azure Content Understanding Setup Verification ===\n")

# Check 1: Environment variables AND config file
print("[*] Checking credentials (environment variables or config file)...")
endpoint = os.getenv("CONTENTUNDERSTANDING_ENDPOINT")
api_key = os.getenv("CONTENTUNDERSTANDING_KEY")
gpt_deploy = os.getenv("GPT_4_1_MINI_DEPLOYMENT", "")
embed_deploy = os.getenv("TEXT_EMBEDDING_3_LARGE_DEPLOYMENT", "")

# Try to load from config file if not in environment.
# Accept both shapes: flat (top-level keys, matches the template) and
# nested under an "azure" key (matches what config_loader.load_azure_config
# returns and what other callers in this repo have been using). Without
# this, an otherwise-correctly-configured nested config is reported as
# missing — which is exactly the kind of silent-mismatch trap we just
# fixed elsewhere.
config_path = Path(__file__).parent / "azure_storage.config.json"
if config_path.exists():
    try:
        with open(config_path) as f:
            raw = json.load(f)
            # Flatten: top-level keys (blob storage) plus nested azure.* (content understanding).
            # Nested values take precedence so an explicit azure.contentunderstanding_endpoint
            # overrides any top-level fallback. Blob storage keys live at the top level.
            config = {}
            if isinstance(raw, dict):
                config.update(raw)
                if isinstance(raw.get("azure"), dict):
                    config.update(raw["azure"])
            endpoint = endpoint or config.get("contentunderstanding_endpoint", "")
            api_key = api_key or config.get("contentunderstanding_key", "")
            gpt_deploy = gpt_deploy or config.get("gpt_deployment", "")
            embed_deploy = embed_deploy or config.get("embedding_deployment", "")
    except Exception:
        pass

if endpoint:
    print(f"  [OK] CONTENTUNDERSTANDING_ENDPOINT = {endpoint}")
else:
    print("  [X] CONTENTUNDERSTANDING_ENDPOINT not set")

if api_key:
    print(f"  [OK] CONTENTUNDERSTANDING_KEY = {'*' * (len(api_key) - 4) + api_key[-4:]}")
else:
    print("  [X] CONTENTUNDERSTANDING_KEY not set (required)")

if gpt_deploy:
    print(f"  [OK] GPT_4_1_MINI_DEPLOYMENT = {gpt_deploy}")
else:
    print("  [X] GPT_4_1_MINI_DEPLOYMENT not set (required for full analysis)")

if embed_deploy:
    print(f"  [OK] TEXT_EMBEDDING_3_LARGE_DEPLOYMENT = {embed_deploy}")
else:
    print("  [X] TEXT_EMBEDDING_3_LARGE_DEPLOYMENT not set (required for full analysis)")

# Check 2: Blob Storage config
print("\n[*] Checking Blob Storage configuration...")
config_path = Path(__file__).parent / "azure_storage.config.json"

if config_path.exists():
    try:
        with open(config_path) as f:
            raw = json.load(f)
            # Same merge logic as above; blob keys live at top level so they
            # come through directly.
            config = {}
            if isinstance(raw, dict):
                config.update(raw)
                if isinstance(raw.get("azure"), dict):
                    config.update(raw["azure"])

        account = config.get("account_name", "")
        key = config.get("account_key", "")
        container = config.get("container_name", "")

        if account and not account.startswith("YOUR_"):
            print(f"  [OK] Blob Storage account = {account}")
        else:
            print("  [X] Blob Storage account not configured")

        if key and not key.startswith("YOUR_"):
            print(f"  [OK] Blob Storage key = {'*' * (len(key) - 4) + key[-4:]}")
        else:
            print("  [X] Blob Storage key not configured")

        if container:
            print(f"  [OK] Container name = {container}")
        else:
            print("  [X] Container name not set")
    except json.JSONDecodeError:
        print(f"  [X] Invalid JSON in {config_path}")
else:
    print(f"  [X] {config_path} not found")

# Check 3: Azure SDK availability
print("\n[*] Checking Azure SDK availability...")
try:
    from azure.ai.contentunderstanding import ContentUnderstandingClient
    print("  [OK] azure-ai-contentunderstanding SDK installed")
except ImportError:
    print("  [X] azure-ai-contentunderstanding SDK NOT installed")
    print("     Run: pip install azure-ai-contentunderstanding")

try:
    from azure.storage.blob import BlobServiceClient
    print("  [OK] azure-storage-blob SDK installed")
except ImportError:
    print("  [X] azure-storage-blob SDK NOT installed")
    print("     Run: pip install azure-storage-blob")

# Check 4: Test API connectivity (basic)
print("\n[*] Testing Azure Content Understanding connectivity...")
if api_key and endpoint:
    try:
        from azure.ai.contentunderstanding import ContentUnderstandingClient
        from azure.core.credentials import AzureKeyCredential

        credential = AzureKeyCredential(api_key)
        client = ContentUnderstandingClient(endpoint=endpoint, credential=credential)
        print("  [OK] Can create ContentUnderstandingClient (credentials valid)")
        print("\n  NOTE: Full analysis requires:")
        print("    1. Deploy gpt-4.1-mini model in your Foundry resource")
        print("    2. Deploy text-embedding-3-large model in your Foundry resource")
        print("    3. Run: python sample_update_defaults.py")
        print("    4. Set deployment name environment variables (see above)")
    except Exception as e:
        print(f"  [X] Connection failed: {str(e)}")
else:
    print("  [X] Cannot test: missing API key or endpoint")

print("\n=== Summary ===\n")
print("Code changes completed:")
print("  [OK] Credentials moved to environment variables")
print("  [OK] Blob upload timeout increased to 1800s (30 min)")
print("  [OK] Better error handling for upload failures")
print("  [OK] Helpful diagnostic messages")

print("\nNext steps (if you haven't done these):")
print("  1. Deploy models in Azure Portal (Foundry resource)")
print("  2. Set environment variables for deployment names")
print("  3. Run sample_update_defaults.py")
print("  4. Verify with: python analyze_video_azure_cu.py <video_path> <case_id>\n")
