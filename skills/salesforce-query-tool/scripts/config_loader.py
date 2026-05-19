#!/usr/bin/env python3
"""
Config loader for agentic-support-toolkit skills.
Checks environment variables first, falls back to config files.
Drives validation from each skill's manifest.json.

Environment variable reference:
  Salesforce Query Tool (SFQ_*):
    SFQ_CLIENT_ID, SFQ_CLIENT_SECRET, SFQ_TOKEN_ENDPOINT,
    SFQ_INSTANCE_URL, SFQ_API_VERSION

  Case Analyzer - Enjo (CA_ENJO_*):
    CA_ENJO_API_TOKEN, CA_ENJO_API_ENDPOINT, CA_ENJO_ENABLED

  Case Analyzer - Azure (CA_AZURE_*):
    CA_AZURE_ENDPOINT, CA_AZURE_KEY

  Case Analyzer - Blob Storage (BLOB_*):
    BLOB_ACCOUNT_NAME, BLOB_ACCOUNT_KEY, BLOB_CONTAINER_NAME, BLOB_ENDPOINT
"""

import json
import os
from pathlib import Path


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _find_config_file(filename: str, search_from: Path) -> Path | None:
    """Walk up directory tree from search_from looking for filename."""
    for directory in [search_from, *search_from.parents]:
        candidate = directory / filename
        if candidate.exists():
            return candidate
    return None


def _resolve_value(cred: dict, config_dict: dict) -> str | None:
    """Return the first non-empty value: env var → config file → default."""
    value = os.environ.get(cred["env_var"])
    if value:
        return value
    value = config_dict.get(cred["key"])
    if value and str(value) not in ("YOUR_" + cred["key"].upper(), ""):
        return str(value)
    return cred.get("default")


# ---------------------------------------------------------------------------
# Manifest-driven credential checking
# ---------------------------------------------------------------------------

def load_manifest(skill_dir: str | Path) -> dict:
    """Load and return a skill's manifest.json."""
    path = Path(skill_dir) / "manifest.json"
    if not path.exists():
        raise FileNotFoundError(f"No manifest.json found in {skill_dir}")
    with open(path) as f:
        return json.load(f)


def check_credentials(skill_dir: str | Path) -> dict:
    """
    Validate all credentials declared in a skill's manifest.json.

    Checks env vars first, then config files. Also detects config schema
    version changes by comparing manifest config_schema_version against the
    last recorded value in .config_schema_version.

    Returns:
        {
          "skill": str,
          "version": str,
          "config_schema_version": int,
          "schema_changed": bool,       # True when version bumped since last check
          "ready": bool,                # True only when all required creds present
          "auth": [
            {
              "name": str,
              "ready": bool,
              "missing": [              # Required creds not found anywhere
                {"key": str, "env_var": str, "label": str, "description": str}
              ],
              "present": [str],         # Keys that resolved successfully
              "source": "env" | "file" | "mixed"
            }
          ]
        }
    """
    skill_dir = Path(skill_dir)
    manifest = load_manifest(skill_dir)

    result = {
        "skill":                manifest["skill"],
        "version":              manifest["version"],
        "config_schema_version": manifest["config_schema_version"],
        "schema_changed":       _detect_schema_change(skill_dir, manifest["config_schema_version"]),
        "ready":                True,
        "auth":                 [],
    }

    for auth_block in manifest.get("auth", []):
        config_file = auth_block.get("config_file")
        config_env_key = auth_block.get("config_env_key")  # e.g. "prod" for salesforce
        file_config: dict = {}

        # Try to load the config file for this auth block
        if config_file:
            found = _find_config_file(config_file, skill_dir)
            if found:
                with open(found) as f:
                    raw = json.load(f)
                # Unwrap env key (e.g. {"prod": {...}}) or named section (e.g. {"enjo": {...}})
                if config_env_key and config_env_key in raw:
                    file_config = raw[config_env_key]
                elif auth_block["name"] in raw:
                    file_config = raw[auth_block["name"]]
                else:
                    file_config = raw

        missing = []
        present = []
        env_count = 0
        file_count = 0

        for cred in auth_block.get("required", []):
            env_val = os.environ.get(cred["env_var"])
            file_val = file_config.get(cred["key"])

            if env_val:
                present.append(cred["key"])
                env_count += 1
            elif file_val and str(file_val) not in (f"YOUR_{cred['key'].upper()}", ""):
                present.append(cred["key"])
                file_count += 1
            else:
                missing.append({
                    "key":         cred["key"],
                    "env_var":     cred["env_var"],
                    "label":       cred.get("label", cred["key"]),
                    "description": cred.get("description", ""),
                    "secret":      cred.get("secret", False),
                })

        if env_count > 0 and file_count == 0:
            source = "env"
        elif file_count > 0 and env_count == 0:
            source = "file"
        elif env_count > 0 and file_count > 0:
            source = "mixed"
        else:
            source = "none"

        auth_ready = len(missing) == 0
        if not auth_ready:
            result["ready"] = False

        result["auth"].append({
            "name":    auth_block["name"],
            "label":   auth_block.get("label", auth_block["name"]),
            "type":    auth_block.get("type"),
            "ready":   auth_ready,
            "missing": missing,
            "present": present,
            "source":  source,
        })

    return result


def print_credential_report(skill_dir: str | Path) -> bool:
    """
    Print a human-readable credential status report for a skill.
    Returns True if all required credentials are present.
    """
    report = check_credentials(skill_dir)

    print(f"\n{'='*60}")
    print(f"Credential check: {report['skill']} v{report['version']} (schema v{report['config_schema_version']})")
    print(f"{'='*60}")

    if report["schema_changed"]:
        print(f"\n[!] Config schema version changed — reconfiguration may be needed.")
        print(f"    Review the changelog in manifest.json and update your credentials.\n")

    for auth in report["auth"]:
        status = "[OK]" if auth["ready"] else "[MISSING]"
        print(f"\n  {status} {auth['label']} ({auth['type']})")
        if auth["present"]:
            print(f"    Present ({auth['source']}): {', '.join(auth['present'])}")
        for m in auth["missing"]:
            print(f"    - {m['label']}: set {m['env_var']} or add '{m['key']}' to config file")
            if m["description"]:
                print(f"      {m['description']}")

    print(f"\n{'='*60}")
    if report["ready"]:
        print("All credentials present. Ready to run.")
    else:
        print("Missing credentials above. Cannot proceed.")
    print(f"{'='*60}\n")

    return report["ready"]


def _detect_schema_change(skill_dir: Path, current_version: int) -> bool:
    """
    Compare current manifest config_schema_version against the last recorded
    value in .config_schema_version. Updates the file when versions match.
    Returns True if the version has changed (reconfiguration needed).
    """
    marker = skill_dir / ".config_schema_version"
    if marker.exists():
        try:
            recorded = int(marker.read_text().strip())
            if recorded != current_version:
                return True
        except (ValueError, OSError):
            pass
    # Write/update the marker
    try:
        marker.write_text(str(current_version))
    except OSError:
        pass
    return False


# ---------------------------------------------------------------------------
# Direct config loaders (used by salesforce_client, enjo_client, etc.)
# ---------------------------------------------------------------------------

def load_salesforce_config(env: str = "prod", config_path: str = None) -> dict:
    """
    Load Salesforce credentials from SFQ_* env vars or salesforce.config.json.

    Returns a flat dict with keys: client_id, client_secret, token_endpoint,
    instance_url, api_version.
    """
    client_id      = os.environ.get("SFQ_CLIENT_ID")
    client_secret  = os.environ.get("SFQ_CLIENT_SECRET")
    token_endpoint = os.environ.get("SFQ_TOKEN_ENDPOINT")
    instance_url   = os.environ.get("SFQ_INSTANCE_URL")
    api_version    = os.environ.get("SFQ_API_VERSION")

    if all([client_id, client_secret, token_endpoint, instance_url]):
        return {
            "auth_type":      "client_credentials",
            "client_id":      client_id,
            "client_secret":  client_secret,
            "token_endpoint": token_endpoint,
            "instance_url":   instance_url,
            "api_version":    api_version or "v60.0",
        }

    if config_path:
        path = Path(config_path)
    else:
        path = _find_config_file("salesforce.config.json", Path(__file__).parent)

    if not path or not path.exists():
        raise FileNotFoundError(
            "Salesforce credentials not found.\n"
            "Set SFQ_CLIENT_ID, SFQ_CLIENT_SECRET, SFQ_TOKEN_ENDPOINT, SFQ_INSTANCE_URL\n"
            "or create salesforce.config.json from the template."
        )

    with open(path) as f:
        config = json.load(f)

    if env not in config:
        raise KeyError(f"Environment '{env}' not found in salesforce.config.json")

    return config[env]


def load_enjo_config(config_path: str = None) -> dict:
    """
    Load Enjo AI credentials from CA_ENJO_* env vars or enjo.config.json.

    Returns a dict with keys: api_token, api_endpoint, enabled.
    """
    api_token    = os.environ.get("CA_ENJO_API_TOKEN")
    api_endpoint = os.environ.get("CA_ENJO_API_ENDPOINT")
    enabled      = os.environ.get("CA_ENJO_ENABLED")

    if api_token:
        return {
            "api_token":    api_token,
            "api_endpoint": api_endpoint or "https://api.enjo.ai/v1/agentassist.knowledge.query",
            "enabled":      enabled.lower() not in ("false", "0", "no") if enabled else True,
        }

    if config_path:
        path = Path(config_path)
    else:
        path = _find_config_file("enjo.config.json", Path(__file__).parent)

    if not path or not path.exists():
        raise FileNotFoundError(
            "Enjo credentials not found.\n"
            "Set CA_ENJO_API_TOKEN\n"
            "or create enjo.config.json from the template."
        )

    with open(path) as f:
        config = json.load(f)

    return config.get("enjo", config)


def load_enjo_v2_config(config_path: str = None) -> dict:
    """
    Load Enjo V2 bot credentials from CA_ENJO_V2_* env vars or enjo.config.json.

    Returns a dict with keys: api_token, enabled, bots (dict of product -> bot_id).
    """
    api_token = os.environ.get("CA_ENJO_V2_API_TOKEN")
    bots_json  = os.environ.get("CA_ENJO_V2_BOTS")
    enabled    = os.environ.get("CA_ENJO_V2_ENABLED")

    if api_token:
        bots = {}
        if bots_json:
            try:
                bots = json.loads(bots_json)
            except json.JSONDecodeError:
                pass
        return {
            "api_token": api_token,
            "enabled":   enabled.lower() not in ("false", "0", "no") if enabled else True,
            "bots":      bots,
        }

    if config_path:
        path = Path(config_path)
    else:
        path = _find_config_file("enjo.config.json", Path(__file__).parent)

    if not path or not path.exists():
        raise FileNotFoundError(
            "Enjo V2 credentials not found.\n"
            "Set CA_ENJO_V2_API_TOKEN\n"
            "or add an 'enjo_v2' section to enjo.config.json."
        )

    with open(path) as f:
        config = json.load(f)

    section = config.get("enjo_v2", {})
    if not section:
        raise KeyError(
            "No 'enjo_v2' section found in enjo.config.json.\n"
            "Copy from enjo.config.template.json and fill in your V2 token and bot IDs."
        )

    return section


def load_blob_config(config_path: str = None) -> dict:
    """
    Load Azure Blob Storage credentials from BLOB_* env vars or azure_storage.config.json.

    Returns a dict with keys: account_name, account_key, container_name, and optionally endpoint.
    """
    account_name = os.environ.get("BLOB_ACCOUNT_NAME")
    account_key  = os.environ.get("BLOB_ACCOUNT_KEY")
    container    = os.environ.get("BLOB_CONTAINER_NAME")
    endpoint     = os.environ.get("BLOB_ENDPOINT")

    if account_name and account_key and container:
        cfg = {
            "account_name":   account_name,
            "account_key":    account_key,
            "container_name": container,
        }
        if endpoint:
            cfg["endpoint"] = endpoint
        return cfg

    if config_path:
        path = Path(config_path)
    else:
        path = _find_config_file("azure_storage.config.json", Path(__file__).parent)

    if not path or not path.exists():
        raise FileNotFoundError(
            "Blob Storage credentials not found.\n"
            "Set BLOB_ACCOUNT_NAME, BLOB_ACCOUNT_KEY, BLOB_CONTAINER_NAME\n"
            "or create azure_storage.config.json from the template."
        )

    with open(path) as f:
        config = json.load(f)

    return config.get("blob_storage", config)


def load_azure_config(config_path: str = None) -> dict:
    """
    Load Azure Content Understanding credentials from CA_AZURE_* env vars
    or azure_storage.config.json.

    Returns a dict with keys: contentunderstanding_endpoint, contentunderstanding_key.
    """
    endpoint = os.environ.get("CA_AZURE_ENDPOINT")
    key      = os.environ.get("CA_AZURE_KEY")

    if endpoint and key:
        return {
            "contentunderstanding_endpoint": endpoint,
            "contentunderstanding_key":      key,
        }

    if config_path:
        path = Path(config_path)
    else:
        path = _find_config_file("azure_storage.config.json", Path(__file__).parent)

    if not path or not path.exists():
        raise FileNotFoundError(
            "Azure credentials not found.\n"
            "Set CA_AZURE_ENDPOINT and CA_AZURE_KEY\n"
            "or create azure_storage.config.json from the template."
        )

    with open(path) as f:
        config = json.load(f)

    return config.get("azure", config)


# ---------------------------------------------------------------------------
# CLI usage
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    skill_dir = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent.parent.parent.parent / "skills" / "salesforce-query-tool"
    ok = print_credential_report(skill_dir)
    sys.exit(0 if ok else 1)
