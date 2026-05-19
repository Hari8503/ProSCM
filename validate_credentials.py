#!/usr/bin/env python3
"""
Credential Validation Script (User-Friendly)
===============================================
Checks if required credentials are configured before running skills.
Uses CredentialValidator from salesforce-query-tool/scripts for consistent validation.

Usage:
  python validate_credentials.py              # Check all credentials
  python validate_credentials.py salesforce   # Check only Salesforce
  python validate_credentials.py enjo         # Check only Enjo
"""

import sys
from pathlib import Path

# Add salesforce-query-tool scripts to path
sys.path.insert(0, str(Path(__file__).parent / "salesforce-query-tool" / "scripts"))

from credential_validator import CredentialValidator

def main():
    """Run validation checks."""
    print("\n" + "="*70)
    print("Credential Validation Check")
    print("="*70 + "\n")

    # Determine what to check
    check_all = len(sys.argv) == 1
    checks = sys.argv[1:] if len(sys.argv) > 1 else []

    results = {}

    # Salesforce check
    if check_all or 'salesforce' in checks:
        success, message = CredentialValidator.validate_salesforce_config()
        results['salesforce'] = success
        if success:
            print("[OK] Salesforce credentials configured")
        else:
            print(f"[ERROR] Salesforce validation failed:{message}")

    # Enjo check
    if check_all or 'enjo' in checks:
        success, message = CredentialValidator.validate_enjo_config()
        results['enjo'] = success
        if success:
            print("[OK] Enjo AI credentials configured")
        else:
            print(f"[WARN] Enjo validation failed (optional):{message}")

    print("\n" + "="*70)

    # Summary
    all_passed = all(results.values())

    if all_passed:
        print("[OK] All credentials configured — You're ready to use the skills!")
        print("="*70 + "\n")
        return 0
    else:
        print("[ERROR] Some credentials are missing or invalid.")
        print("\nNext steps:")
        print("  1. Read START_HERE.md for quick setup")
        print("  2. Read CREDENTIAL_SETUP.md for detailed instructions")
        print("  3. Copy template files and fill in your actual credentials")
        print("  4. Run this script again to verify")
        print("="*70 + "\n")
        return 1

if __name__ == "__main__":
    sys.exit(main())
