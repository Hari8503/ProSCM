#!/usr/bin/env python3
"""
Credential Validator
Checks that all required credentials are present before running skills.
"""

import sys
import os
import json
from pathlib import Path
from config_loader import load_salesforce_config, load_enjo_config


class CredentialValidator:
    """Validates presence and validity of all required credentials."""

    # Resolve paths relative to repo root
    REPO_ROOT = Path(__file__).parent.parent.parent.parent
    DEFAULT_SF_CONFIG = REPO_ROOT / "skills" / "salesforce-query-tool" / "salesforce.config.json"
    DEFAULT_ENJO_CONFIG = REPO_ROOT / "skills" / "case-analyzer" / "enjo.config.json"

    @staticmethod
    def validate_salesforce_config(config_path: str = None) -> tuple[bool, str]:
        """
        Validate Salesforce credentials from SFQ_* env vars or config file.

        Returns:
            (is_valid, error_message)
        """
        # Check env vars first
        required_env = ["SFQ_CLIENT_ID", "SFQ_CLIENT_SECRET", "SFQ_TOKEN_ENDPOINT", "SFQ_INSTANCE_URL"]
        if all(os.environ.get(k) for k in required_env):
            return True, ""

        # Fall back to file validation
        if config_path is None:
            config_path = str(CredentialValidator.DEFAULT_SF_CONFIG)

        try:
            config = load_salesforce_config(env="prod", config_path=config_path)
        except FileNotFoundError:
            return False, (
                f"\n[ERROR] Salesforce credentials not configured.\n"
                f"Option 1 - Environment variables:\n"
                f"  export SFQ_CLIENT_ID=...\n"
                f"  export SFQ_CLIENT_SECRET=...\n"
                f"  export SFQ_TOKEN_ENDPOINT=...\n"
                f"  export SFQ_INSTANCE_URL=...\n"
                f"Option 2 - Config file:\n"
                f"  cp salesforce.config.template.json {config_path}\n"
            )
        except (KeyError, json.JSONDecodeError, Exception) as e:
            return False, f"\n[ERROR] Salesforce config invalid: {e}\n"

        required_fields = ["client_id", "client_secret", "token_endpoint", "instance_url"]
        for field in required_fields:
            value = config.get(field, "")
            if not value or "YOUR_" in str(value):
                return False, (
                    f"\n[ERROR] Salesforce config has empty/placeholder value for: {field}\n"
                    f"Set SFQ_{field.upper()} env var or update {config_path}.\n"
                )

        return True, ""

    @staticmethod
    def validate_enjo_config(config_path: str = None) -> tuple[bool, str]:
        """
        Validate Enjo credentials from CA_ENJO_API_TOKEN env var or config file.

        Returns:
            (is_valid, error_message)
        """
        # Check env var first
        if os.environ.get("CA_ENJO_API_TOKEN"):
            return True, ""

        # Fall back to file validation
        if config_path is None:
            config_path = str(CredentialValidator.DEFAULT_ENJO_CONFIG)

        try:
            config = load_enjo_config(config_path=config_path)
        except FileNotFoundError:
            return False, (
                f"\n[ERROR] Enjo credentials not configured.\n"
                f"Option 1 - Environment variable:\n"
                f"  export CA_ENJO_API_TOKEN=...\n"
                f"Option 2 - Config file:\n"
                f"  cp enjo.config.template.json {config_path}\n"
                f"Get your token from: https://dashboard.enjo.ai/api-keys\n"
            )
        except Exception as e:
            return False, f"\n[ERROR] Enjo config invalid: {e}\n"

        api_token = config.get("api_token", "")
        if not api_token or api_token in ("YOUR_ENJO_API_TOKEN_HERE", ""):
            return False, (
                f"\n[ERROR] Enjo config has placeholder/empty API token.\n"
                f"Set CA_ENJO_API_TOKEN env var or update {config_path}.\n"
            )

        return True, ""

    @staticmethod
    def validate_all(skip_enjo: bool = False) -> bool:
        """
        Validate all required credentials.

        Args:
            skip_enjo: If True, don't validate Enjo config (optional component)

        Returns:
            True if all validations pass, False otherwise
        """
        errors = []

        # Salesforce is always required
        sf_valid, sf_error = CredentialValidator.validate_salesforce_config()
        if not sf_valid:
            errors.append(sf_error)

        # Enjo is optional (KB lookup feature)
        if not skip_enjo:
            enjo_valid, enjo_error = CredentialValidator.validate_enjo_config()
            if not enjo_valid:
                # Enjo validation failure is non-blocking (KB lookup optional)
                print(f"[WARN] Enjo AI integration not available (optional feature)")
                print(enjo_error)

        if errors:
            print("\n" + "=" * 70)
            print("CREDENTIAL VALIDATION FAILED")
            print("=" * 70)
            for error in errors:
                print(error)
            print("=" * 70)
            return False

        return True


def validate_before_run(script_name: str = "", skip_enjo: bool = False, skip_manifest: bool = False) -> None:
    """
    Validate credentials and manifest, exit with helpful error if missing.
    Call this at the start of main() in any skill script.

    Args:
        script_name: Name of script to include in error messages (e.g., "case-analyzer")
        skip_enjo: If True, don't validate Enjo config
        skip_manifest: If True, don't validate MANIFEST.json (not recommended)
    """
    # Validate manifest first (system configuration)
    if not skip_manifest:
        from manifest_validator import ManifestValidator
        valid, errors = ManifestValidator.validate_all()
        if not valid:
            print("\n" + "=" * 70)
            print("MANIFEST VALIDATION FAILED")
            print("=" * 70)
            print("\nThe system configuration does not match MANIFEST.json specification.")
            print("Please fix the following issues:\n")
            for error in errors:
                print(f"  [ERROR] {error}")
            print("\n" + "=" * 70)
            if script_name:
                print(f"Cannot start {script_name} - manifest validation failed")
            else:
                print("Cannot start - manifest validation failed")
            print("=" * 70)
            sys.exit(1)

    # Then validate credentials
    if not CredentialValidator.validate_all(skip_enjo=skip_enjo):
        print("\n" + "=" * 70)
        if script_name:
            print(f"Cannot start {script_name} - credentials missing")
        else:
            print("Cannot start - credentials missing")
        print("=" * 70)
        sys.exit(1)


if __name__ == "__main__":
    # Test credential validation
    print("Testing credential validation...\n")

    if CredentialValidator.validate_all(skip_enjo=False):
        print("\n[OK] All credentials are valid and ready to use!")
    else:
        sys.exit(1)
