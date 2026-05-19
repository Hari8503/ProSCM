#!/usr/bin/env python3
"""
Manifest Validator
Validates that the actual system matches the MANIFEST.json specification.
Ensures all skills, scripts, and configuration are in place and match declared capabilities.
"""

import json
import sys
from pathlib import Path


class ManifestValidator:
    """Validates system against MANIFEST.json specification."""

    MANIFEST_PATH = Path(__file__).parent.parent.parent.parent / "MANIFEST.json"

    @staticmethod
    def load_manifest() -> dict:
        """Load and parse MANIFEST.json."""
        if not ManifestValidator.MANIFEST_PATH.exists():
            return None, f"MANIFEST.json not found at {ManifestValidator.MANIFEST_PATH}"

        try:
            with open(ManifestValidator.MANIFEST_PATH) as f:
                return json.load(f), None
        except json.JSONDecodeError as e:
            return None, f"MANIFEST.json is invalid JSON: {e}"
        except Exception as e:
            return None, f"Error reading MANIFEST.json: {e}"

    @staticmethod
    def validate_manifest_schema(manifest: dict) -> tuple[bool, str]:
        """Validate MANIFEST.json has required top-level fields."""
        required_fields = ["manifest_version", "skills", "backends", "configuration"]
        missing = [f for f in required_fields if f not in manifest]

        if missing:
            return False, f"MANIFEST.json missing required fields: {', '.join(missing)}"

        return True, ""

    @staticmethod
    def validate_scripts_exist(manifest: dict) -> tuple[bool, list]:
        """Verify all scripts listed in MANIFEST.json actually exist."""
        errors = []
        # MANIFEST_PATH is at: repo/MANIFEST.json
        # So parent is: repo
        repo_root = ManifestValidator.MANIFEST_PATH.parent

        for skill in manifest.get("skills", []):
            skill_id = skill.get("id", "unknown")

            # Check workflow steps
            for step in skill.get("workflow", {}).get("stepSequence", []):
                script_name = step.get("script")
                if not script_name:
                    continue

                # Find script in case-analyzer or salesforce-query-tool
                script_paths = [
                    repo_root / "skills" / "case-analyzer" / "scripts" / script_name,
                    repo_root / "skills" / "salesforce-query-tool" / "scripts" / script_name,
                ]

                if not any(p.exists() for p in script_paths):
                    errors.append(
                        f"[{skill_id}] Workflow step script not found: {script_name}"
                    )

            # Check capability scripts
            for capability in skill.get("capabilities", []):
                script_name = capability.get("script")
                if not script_name:
                    continue

                script_paths = [
                    repo_root / "skills" / "case-analyzer" / "scripts" / script_name,
                    repo_root / "skills" / "salesforce-query-tool" / "scripts" / script_name,
                ]

                if not any(p.exists() for p in script_paths):
                    errors.append(
                        f"[{skill_id}] Capability script not found: {script_name}"
                    )

        return len(errors) == 0, errors

    @staticmethod
    def validate_config_files(manifest: dict) -> tuple[bool, list]:
        """Verify all configuration files have templates."""
        errors = []
        repo_root = ManifestValidator.MANIFEST_PATH.parent

        for config in manifest.get("configuration", {}).get("requiredFiles", []):
            template_name = config.get("template")
            if not template_name:
                continue

            # Template should be in same location as the config
            location = config.get("location")
            if not location:
                continue

            # Resolve location relative to repo root
            # Location might be like "salesforce-query-tool/" or ".claude/skills/salesforce-query-tool/"
            clean_location = location.replace(".claude/skills/", "").rstrip("/")
            if not clean_location.startswith("skills/"):
                clean_location = "skills/" + clean_location
            template_path = repo_root / clean_location / template_name

            if not template_path.exists():
                errors.append(
                    f"Config template not found: {template_name} (expected at {template_path})"
                )

        return len(errors) == 0, errors

    @staticmethod
    def validate_skills_defined(manifest: dict) -> tuple[bool, list]:
        """Verify all skills have required fields."""
        errors = []
        required_skill_fields = ["id", "name", "version", "description"]

        for skill in manifest.get("skills", []):
            skill_id = skill.get("id", "unknown")
            missing = [f for f in required_skill_fields if f not in skill]

            if missing:
                errors.append(
                    f"[{skill_id}] Missing required fields: {', '.join(missing)}"
                )

        return len(errors) == 0, errors

    @staticmethod
    def validate_capabilities_defined(manifest: dict) -> tuple[bool, list]:
        """Verify all capabilities have required fields."""
        errors = []
        required_cap_fields = ["id", "name", "description"]

        for skill in manifest.get("skills", []):
            skill_id = skill.get("id", "unknown")

            for cap in skill.get("capabilities", []):
                cap_id = cap.get("id", "unknown")
                missing = [f for f in required_cap_fields if f not in cap]

                if missing:
                    errors.append(
                        f"[{skill_id}] Capability [{cap_id}] missing: {', '.join(missing)}"
                    )

        return len(errors) == 0, errors

    @staticmethod
    def validate_all() -> tuple[bool, list]:
        """Run all manifest validations."""
        all_errors = []

        # Load manifest
        manifest, error = ManifestValidator.load_manifest()
        if error:
            return False, [error]

        # Schema validation
        valid, error = ManifestValidator.validate_manifest_schema(manifest)
        if not valid:
            return False, [error]

        # Scripts exist
        valid, errors = ManifestValidator.validate_scripts_exist(manifest)
        all_errors.extend(errors)

        # Config files exist
        valid, errors = ManifestValidator.validate_config_files(manifest)
        all_errors.extend(errors)

        # Skills defined properly
        valid, errors = ManifestValidator.validate_skills_defined(manifest)
        all_errors.extend(errors)

        # Capabilities defined properly
        valid, errors = ManifestValidator.validate_capabilities_defined(manifest)
        all_errors.extend(errors)

        return len(all_errors) == 0, all_errors


def validate_manifest_before_run(script_name: str = "") -> None:
    """
    Validate manifest and exit with helpful error if system is misconfigured.
    Call this early in skill startup to catch configuration issues.

    Args:
        script_name: Name of script to include in error messages (e.g., "case-analyzer")
    """
    valid, errors = ManifestValidator.validate_all()

    if not valid:
        print("\n" + "=" * 70)
        print("MANIFEST VALIDATION FAILED")
        print("=" * 70)
        print(
            "\nThe system configuration does not match MANIFEST.json specification."
        )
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


if __name__ == "__main__":
    # Test manifest validation
    print("Validating manifest...\n")

    valid, errors = ManifestValidator.validate_all()

    if valid:
        print("[OK] MANIFEST.json is valid and system matches specification!")
        sys.exit(0)
    else:
        print("[ERROR] MANIFEST validation failed:\n")
        for error in errors:
            print(f"  - {error}")
        sys.exit(1)
