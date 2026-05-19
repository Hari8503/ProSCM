#!/usr/bin/env python3
"""
Validate Claude Code plugin architecture against the official plugin spec.

Invoked by hooks/hooks.json on SessionStart and PostToolUse (Write/Edit/MultiEdit).
Reads hook event JSON from stdin; for PostToolUse, skips non-plugin-related files.
"""
import json
import os
import re
import sys

RELEVANT_FILES = {"plugin.json", "marketplace.json", "SKILL.md", "hooks.json", ".mcp.json", ".lsp.json"}
MISPLACED_DIRS = {"skills", "commands", "agents", "hooks", "monitors", "bin", "themes", "output-styles"}


def find_plugin_root():
    """Walk up from cwd looking for a .claude-plugin/plugin.json."""
    path = os.path.abspath(os.getcwd())
    for _ in range(10):
        if os.path.isfile(os.path.join(path, ".claude-plugin", "plugin.json")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
    return None


def check_plugin_json(root, errors, warnings):
    path = os.path.join(root, ".claude-plugin", "plugin.json")
    try:
        m = json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        errors.append("Missing .claude-plugin/plugin.json")
        return
    except json.JSONDecodeError as e:
        errors.append(f"plugin.json: invalid JSON — {e}")
        return

    if "name" not in m:
        errors.append("plugin.json: missing required 'name' field")
    if "version" not in m:
        warnings.append("plugin.json: no 'version' — updates will track git SHA instead of semver")


def check_marketplace_json(root, errors, warnings):
    # Must NOT exist at root level
    if os.path.exists(os.path.join(root, "marketplace.json")):
        errors.append(
            "marketplace.json found at plugin root — must live at .claude-plugin/marketplace.json per spec"
        )

    path = os.path.join(root, ".claude-plugin", "marketplace.json")
    if not os.path.exists(path):
        return

    try:
        m = json.load(open(path, encoding="utf-8"))
    except json.JSONDecodeError as e:
        errors.append(f"marketplace.json: invalid JSON — {e}")
        return

    if "name" not in m:
        errors.append("marketplace.json: missing required 'name' field")

    owner = m.get("owner", {})
    if not owner.get("name"):
        errors.append("marketplace.json: missing required owner.name")
    if "url" in owner:
        warnings.append("marketplace.json: owner.url is non-standard — spec only allows 'name' and 'email'")

    if "plugins" not in m:
        errors.append("marketplace.json: missing required 'plugins' array")
        return

    for entry in m.get("plugins", []):
        plugin_name = entry.get("name", "<unnamed>")
        if "source" not in entry:
            errors.append(f"marketplace.json: plugin '{plugin_name}' missing required 'source' field")
        if "version" in entry:
            warnings.append(
                f"marketplace.json: plugin '{plugin_name}' has 'version' — plugin.json takes precedence; "
                "remove from marketplace entry to avoid sync issues"
            )


def check_claude_plugin_dir(root, errors):
    cp_dir = os.path.join(root, ".claude-plugin")
    if not os.path.isdir(cp_dir):
        return
    for entry in os.listdir(cp_dir):
        if entry in MISPLACED_DIRS:
            errors.append(
                f".claude-plugin/{entry}/ is misplaced — all component dirs must be at the plugin root, "
                "not inside .claude-plugin/"
            )


def check_skills(root, errors, warnings):
    skills_dir = os.path.join(root, "skills")
    if not os.path.isdir(skills_dir):
        return

    for name in sorted(os.listdir(skills_dir)):
        skill_dir = os.path.join(skills_dir, name)
        if not os.path.isdir(skill_dir):
            continue

        skill_md = os.path.join(skill_dir, "SKILL.md")
        if not os.path.exists(skill_md):
            errors.append(f"skills/{name}/: missing SKILL.md")
            continue

        try:
            content = open(skill_md, encoding="utf-8").read()
        except OSError as e:
            warnings.append(f"skills/{name}/SKILL.md: could not read — {e}")
            continue

        if "~/.claude/plugins/" in content:
            errors.append(
                f"skills/{name}/SKILL.md: hardcoded ~/.claude/plugins/ path detected — "
                "use ${{CLAUDE_PLUGIN_ROOT}} instead"
            )

        if not re.search(r"^description\s*:", content, re.MULTILINE):
            warnings.append(
                f"skills/{name}/SKILL.md: no 'description' in frontmatter — "
                "Claude won't know when to auto-invoke this skill"
            )


def main():
    # Parse hook input from stdin
    try:
        hook_input = json.load(sys.stdin)
    except Exception:
        hook_input = {}

    # For PostToolUse, skip if the modified file isn't plugin-relevant
    tool_input = hook_input.get("tool_input", {})
    file_path = tool_input.get("file_path", "")
    if file_path and os.path.basename(file_path) not in RELEVANT_FILES:
        sys.exit(0)

    root = find_plugin_root()
    if not root:
        sys.exit(0)  # Not inside a plugin directory

    errors = []
    warnings = []

    check_plugin_json(root, errors, warnings)
    check_marketplace_json(root, errors, warnings)
    check_claude_plugin_dir(root, errors)
    check_skills(root, errors, warnings)

    if errors or warnings:
        print(f"\n[plugin-validator] {root}")
        for msg in errors:
            print(f"  ERROR: {msg}")
        for msg in warnings:
            print(f"  WARN:  {msg}")
        if errors:
            sys.exit(2)
    else:
        print("[plugin-validator] Plugin architecture OK")


if __name__ == "__main__":
    main()
