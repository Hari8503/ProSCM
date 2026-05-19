# Contributing to Claude Skills

Thank you for your interest in contributing! This guide explains how to report issues, propose features, and submit code.

---

## 🐛 Reporting Issues

### Before You Start
- Check existing [issues](../../issues) to avoid duplicates
- Ensure your environment matches [requirements](README.md#prerequisites)
- Gather relevant logs and error messages

### Creating an Issue

Use descriptive titles:
```
❌ "bug" or "doesn't work"
✅ "Case analysis fails with 'Token expired' error on Enjo KB query"
```

Include in your issue:
1. **Severity:** Critical / High / Medium / Low
2. **Reproducibility:** Always / Sometimes / Rarely / Cannot reproduce
3. **Steps to reproduce:**
   ```
   1. Request analysis of case 5000h000023K7jAAE
   2. Wait for Enjo KB query (Step 1c)
   3. Error occurs...
   ```
4. **Expected behavior:** What should happen
5. **Actual behavior:** What happened
6. **Environment:**
   - Python version: `python --version`
   - OS: Windows 11 / macOS / Linux
   - Claude version: (e.g., claude-3.5-sonnet)
7. **Error logs:** Full error message + stack trace
8. **Screenshots:** If applicable (especially for UI issues)

---

## 💡 Proposing Features

### Before You Start
- Check if a similar feature already [exists](../../issues)
- Ensure it aligns with project scope (Salesforce analysis + AL dev)
- Consider impact on existing workflows

### Creating a Feature Request

**Title:** Use clear action verbs
```
❌ "make it faster"
✅ "Parallelize Enjo KB queries to reduce analysis time"
```

**Description:**
1. **Problem:** What pain point does this solve?
   - Example: "Current analysis takes 12-15s due to serial Enjo queries"

2. **Proposed solution:** How should it work?
   - Example: "Execute 3 Enjo queries in parallel using asyncio"

3. **Benefits:**
   - Faster root cause analysis
   - Better user experience
   - Reduced API costs (fewer retries)

4. **Alternatives considered:**
   - Why you chose this approach over others

5. **Implementation effort:** Estimate (hours/days)

---

## 🔧 Development Setup

### Clone & Install

```bash
# Clone the repository
git clone https://github.com/aptean/claude-skills.git
cd claude-skills

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt  # For testing/development
```

### Verify Setup

```bash
# Run tests
python -m pytest tests/

# Check style
flake8 skills/*/scripts/*.py

# Type checking
mypy skills/*/scripts/*.py
```

---

## 📝 Code Style Guide

### Python (PEP 8)

```python
# ✅ Good
def fetch_case_context(case_id: str) -> dict:
    """Fetch case details from Salesforce.
    
    Args:
        case_id: Salesforce case ID (18-char format)
        
    Returns:
        Dictionary containing case metadata, comments, emails
        
    Raises:
        ValueError: If case_id is invalid
    """
    if not case_id or len(case_id) != 18:
        raise ValueError(f"Invalid case ID: {case_id}")
    
    # Implementation
    ...
```

```python
# ❌ Bad
def fetch_case(id):  # No type hints
    # Fetch case  (poor docstring)
    return case_data  # No error handling
```

### Naming Conventions

```python
# Classes: PascalCase
class SalesforceClient:
    pass

# Functions & variables: snake_case
def fetch_case_context():
    customer_name = "..."

# Constants: UPPER_CASE
DEFAULT_TIMEOUT = 30
ENJO_API_ENDPOINT = "https://api.enjo.ai/v1/..."

# Private: leading underscore
def _decrypt_token(encrypted_token: str) -> str:
    pass
```

### Imports

```python
# ✅ Organize imports
import json
import os
from pathlib import Path

import requests
from cryptography.fernet import Fernet

from .shared import bootstrap_salesforce_path
```

### Comments

```python
# ✅ When WHY is non-obvious
# Retry with exponential backoff (Salesforce has rate limits: 25 calls/sec)
for attempt in range(max_retries):
    ...

# ❌ Obvious comments add noise
x = x + 1  # Increment x
```

---

## ✅ Testing

### Writing Tests

```python
# tests/test_enjo_client.py
import pytest
from enjo_client import EnjoClient

def test_token_decryption():
    """Verify encrypted token decrypts correctly."""
    client = EnjoClient()
    token = client._load_encrypted_token()
    assert token is not None
    assert len(token) > 0

def test_enjo_query_timeout():
    """Verify Enjo queries timeout after 10 seconds."""
    client = EnjoClient()
    with pytest.raises(TimeoutError):
        client.query_enjo("test", timeout=0.001)
```

### Run Tests

```bash
# All tests
python -m pytest tests/

# Specific test
python -m pytest tests/test_enjo_client.py::test_token_decryption

# With coverage
python -m pytest --cov=skills tests/
```

---

## 🚀 Submitting a Pull Request

### 1. Create a Feature Branch

```bash
git checkout -b feature/parallelize-enjo-queries
# or
git checkout -b fix/token-expiration-bug
```

**Branch naming:**
- `feature/description` — New feature
- `fix/description` — Bug fix
- `docs/description` — Documentation
- `refactor/description` — Code improvement

### 2. Make Changes

- **One concern per commit** — Don't mix features and fixes
- **Clear commit messages:**
  ```
  ✅ "Parallelize Enjo KB queries for 30% faster analysis"
  ❌ "fixes stuff"
  ```
- **Test your changes:** `pytest tests/`
- **Update docs** if behavior changes

### 3. Before Submitting

```bash
# Format code
black skills/*/scripts/*.py

# Style check
flake8 skills/*/scripts/*.py

# Type check
mypy skills/*/scripts/*.py

# Run tests
pytest tests/

# Update CHANGELOG.md
# Edit docs if needed
```

### 4. Push & Create PR

```bash
git push origin feature/parallelize-enjo-queries
```

Go to GitHub and open a pull request with:

**Title:** Clear description of change
```
✅ "Parallelize Enjo KB queries to reduce analysis time"
```

**Description:**
```markdown
## Summary
Executes 3 Enjo KB queries in parallel using asyncio instead of serially.

## Motivation
Current analysis takes 12-15s due to serial Enjo queries. Parallel execution 
reduces this to 5-8s (40% improvement).

## Changes
- Modified `analyze_with_enjo.py` to use `asyncio.gather()`
- Added async wrapper for `enjo_client.query_enjo()`
- Updated timeout logic for concurrent requests

## Testing
- Added tests for concurrent query handling
- Verified no race conditions
- Tested with 100+ cases (no regressions)

## Breaking Changes
None

## Related Issues
Closes #42
```

### 5. Code Review

- **Respond to feedback promptly** — Reviewers will suggest improvements
- **Make requested changes** in a new commit (don't force-push)
- **Ask clarifying questions** if feedback is unclear
- **Be respectful** — Code review is about the code, not the person

---

## 🔐 Security Guidelines

### Credentials & Secrets

❌ **NEVER commit:**
- `.salesforce.key` or `.salesforce.enc`
- `enjo.config.json` (with real tokens)
- API keys, passwords, tokens
- `.env` files with secrets

✅ **DO:**
- Store in `.gitignore`
- Use `.template` files as examples
- Document required environment variables
- Use local `config/` directory (excluded from git)

### Dependencies

- Update `requirements.txt` when adding packages
- Pin versions for security: `requests==2.28.1` not `requests>=2.0`
- Check for vulnerabilities: `pip audit`

---

## 📚 Documentation

### When to Update Docs

- **New feature?** Update relevant SKILL.md
- **API change?** Update SKILL.md + examples
- **Bug fix?** Update CHANGELOG.md
- **Optimization?** Update ARCHITECTURE.md

### Docs Format

```markdown
# Heading (Task/Feature)

Brief description (1-2 sentences).

## Steps / How It Works

1. Step one
2. Step two

## Example

\`\`\`python
code_example()
\`\`\`

## See Also

- [Related doc](../path/to/doc.md)
- [External resource](https://example.com)
```

---

## 🎯 Commit Message Guidelines

### Format

```
<type>: <subject>

<body>

<footer>
```

### Types

- `feat:` — New feature
- `fix:` — Bug fix
- `docs:` — Documentation
- `style:` — Code style (no logic change)
- `refactor:` — Code improvement
- `perf:` — Performance optimization
- `test:` — Test additions/changes
- `chore:` — Maintenance, dependencies

### Examples

```
✅ Good:
feat: parallelize Enjo KB queries for 30% faster analysis

fix: handle token expiration in enjo_client.py
- Added retry logic with exponential backoff
- Tests verify timeout handling
- Closes #42

✅ Also good:
docs: add async query example to ENJO_INTEGRATION.md

❌ Bad:
Fixed stuff
updated code
misc changes
```

---

## 🚫 What Won't Be Merged

- ❌ Code without tests
- ❌ Commits with obvious style violations
- ❌ Changes that break existing functionality
- ❌ Credentials or secrets in commits
- ❌ Large unrelated changes (split into multiple PRs)
- ❌ Incomplete documentation for new features

---

## 💬 Questions?

- **GitHub Issues** — For bugs, features, questions
- **Discussions** — For broader conversations
- **Email** — S.Vengatesh@aptean.com

---

## 📋 Contributor License Agreement

By submitting a PR, you agree that your contributions are licensed under the [MIT License](LICENSE).

---

## 🙌 Recognition

Contributors will be recognized in:
- [CHANGELOG.md](CHANGELOG.md)
- [README.md § Credits](README.md#-credits)
- GitHub contributors page

---

**Thank you for contributing to Claude Skills! 🚀**
