#!/usr/bin/env python3
"""
Salesforce Credential Encryption Manager
Encrypts, stores, and retrieves Salesforce credentials securely.
"""

import json
import os
from pathlib import Path
from cryptography.fernet import Fernet
import hashlib
import base64

class CredentialManager:
    """Manages encrypted Salesforce credentials."""

    CRED_FILE = ".salesforce.enc"
    KEY_FILE = ".salesforce.key"

    @staticmethod
    def _get_or_create_key() -> bytes:
        """Get encryption key from file or create a new one."""
        key_path = Path(CredentialManager.KEY_FILE)

        if key_path.exists():
            with open(key_path, 'rb') as f:
                return f.read()

        # Create new key
        key = Fernet.generate_key()
        key_path.write_bytes(key)
        # Restrict file permissions (Unix only)
        try:
            os.chmod(key_path, 0o600)
        except:
            pass
        return key

    @staticmethod
    def encrypt_credentials(credentials: dict) -> None:
        """
        Encrypt and save credentials.

        Args:
            credentials: Dict with keys 'client_id', 'client_secret', 'token_endpoint', etc.
        """
        key = CredentialManager._get_or_create_key()
        cipher = Fernet(key)

        cred_json = json.dumps(credentials)
        encrypted = cipher.encrypt(cred_json.encode())

        with open(CredentialManager.CRED_FILE, 'wb') as f:
            f.write(encrypted)

        # Restrict file permissions
        try:
            os.chmod(CredentialManager.CRED_FILE, 0o600)
        except:
            pass

        print("[OK] Credentials encrypted and saved to " + CredentialManager.CRED_FILE)
        print("[KEY] Encryption key saved to " + CredentialManager.KEY_FILE)
        print("[!] KEEP BOTH FILES SECURE. Don't commit them to git.")

    @staticmethod
    def decrypt_credentials() -> dict:
        """
        Decrypt and load credentials.

        Returns:
            Dict with credentials
        """
        cred_path = Path(CredentialManager.CRED_FILE)
        if not cred_path.exists():
            raise FileNotFoundError(
                f"Encrypted credentials not found at {CredentialManager.CRED_FILE}\n"
                f"Run: python credential_manager.py encrypt <config_file>"
            )

        key = CredentialManager._get_or_create_key()
        cipher = Fernet(key)

        encrypted = cred_path.read_bytes()
        try:
            decrypted = cipher.decrypt(encrypted).decode()
            return json.loads(decrypted)
        except Exception as e:
            raise RuntimeError(f"Failed to decrypt credentials: {e}")

    @staticmethod
    def setup_from_config(config_file: str) -> None:
        """Convert plaintext config to encrypted storage."""
        config_path = Path(config_file)
        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found: {config_file}")

        with open(config_path) as f:
            config = json.load(f)

        if "prod" in config:
            creds = config["prod"]
        else:
            creds = config

        CredentialManager.encrypt_credentials(creds)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage:")
        print("  python credential_manager.py encrypt <config_file>")
        print("  python credential_manager.py test")
        print("\nExample:")
        print("  python credential_manager.py encrypt salesforce.config.json")
        sys.exit(1)

    command = sys.argv[1]

    if command == "encrypt" and len(sys.argv) > 2:
        config_file = sys.argv[2]
        CredentialManager.setup_from_config(config_file)
        print("\n[OK] Converted " + config_file + " to encrypted storage")
        print("[!] You can now delete the plaintext config file:")
        print("   rm " + config_file)

    elif command == "test":
        try:
            creds = CredentialManager.decrypt_credentials()
            print("[OK] Credentials decrypted successfully")
            print("   Client ID: " + creds['client_id'][:10] + "...")
            print("   Instance: " + creds['instance_url'])
        except Exception as e:
            print("[ERROR] " + str(e))

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)
