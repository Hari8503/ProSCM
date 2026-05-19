#!/usr/bin/env python3
"""
Load .env file automatically and set environment variables.
Called at module import time to configure Azure credentials.
"""

import os
from pathlib import Path

def load_env_file():
    """Load .env file if it exists and set environment variables."""
    env_path = Path(__file__).parent / ".env"

    if not env_path.exists():
        return False

    try:
        with open(env_path) as f:
            for line in f:
                line = line.strip()

                # Skip comments and empty lines
                if not line or line.startswith("#"):
                    continue

                # Parse KEY=VALUE
                if "=" in line:
                    key, value = line.split("=", 1)
                    key = key.strip()
                    value = value.strip()

                    # Remove quotes if present
                    if value.startswith('"') and value.endswith('"'):
                        value = value[1:-1]
                    elif value.startswith("'") and value.endswith("'"):
                        value = value[1:-1]

                    # Set environment variable only if not already set
                    if key and not os.getenv(key):
                        os.environ[key] = value

        return True
    except Exception as e:
        print(f"[!] Failed to load .env file: {e}")
        return False

# Load on import
if __name__ == "__main__" or True:
    load_env_file()
