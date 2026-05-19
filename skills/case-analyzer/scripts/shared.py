#!/usr/bin/env python3
"""
Shared utilities for case-analyzer skill.
Bootstraps sys.path to import from the salesforce-query-tool skill.
"""

import sys
import os
from pathlib import Path

# Resolve the salesforce-query-tool scripts directory relative to this file
_SKILL_ROOT = Path(__file__).parent.parent.parent.parent  # plugin root (1.x.x/)
_SF_SCRIPTS = _SKILL_ROOT / "skills" / "salesforce-query-tool" / "scripts"
_SF_SKILL_ROOT = _SKILL_ROOT / "skills" / "salesforce-query-tool"

if str(_SF_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SF_SCRIPTS))

# Export for other scripts to use
SF_SKILL_ROOT = _SF_SKILL_ROOT
SF_SCRIPTS = _SF_SCRIPTS


def setup_credentials_path():
    """Change to the salesforce-query-tool directory so CredentialManager can find .salesforce.enc"""
    os.chdir(str(SF_SKILL_ROOT))


def validate_credentials(skip_enjo=False, skip_manifest=False):
    """
    Validate all required credentials and manifest before running case-analyzer.
    Call this at the start of main() in any case-analyzer script.

    Args:
        skip_enjo: If True, don't validate Enjo config (optional for basic case analysis)
        skip_manifest: If True, don't validate MANIFEST.json (not recommended)

    Raises:
        SystemExit: If credentials or manifest are invalid
    """
    from credential_validator import validate_before_run
    validate_before_run(script_name="case-analyzer", skip_enjo=skip_enjo, skip_manifest=skip_manifest)
