#!/usr/bin/env python3
"""
Enjo AI Bot Client — V2 Per-Product Conversational API.

Sends a free-text question to a product-specific Enjo bot and returns a
direct grounded answer. Unlike V1 (knowledge.query by case ID), V2 is
best used when you already have specific symptoms or a hypothesis to test.

Each product maps to a different bot ID configured in enjo.config.json → enjo_v2.bots.

Usage:
    python enjo_bot_client.py "<question>" "<product>"

Examples:
    python enjo_bot_client.py "Why would the Quality Checks report print samples out of order?" "Made2Manage"
    python enjo_bot_client.py "What causes LABR screen freeze on parallel labor entry?" "Made2Manage"
"""

import json
import sys
import urllib.request
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "salesforce-query-tool" / "scripts"))
from config_loader import load_enjo_v2_config

ENJO_BOT_BASE_URL = "https://api.enjo.ai/v1/bots"
REQUEST_TIMEOUT = 60


def ask_bot(question: str, product: str) -> dict:
    """
    Send a question to the product-specific Enjo bot.

    Args:
        question: Free-text question derived from case analysis
        product:  Product name matching a key in enjo_v2.bots config
                  (e.g. "Made2Manage")

    Returns:
        {
            "success":    bool,
            "answer":     str,   # Direct answer from the bot
            "product":    str,
            "bot_id":     str,
            "error":      str | None
        }
    """
    config, err = _load_config()
    if err:
        return _error(product, "", err)

    bots = config.get("bots", {})
    bot_id = bots.get(product)
    if not bot_id:
        available = list(bots.keys()) or ["none configured"]
        return _error(
            product, "",
            f"No bot configured for product '{product}'. "
            f"Available: {available}. "
            f"Add it to enjo.config.json → enjo_v2.bots."
        )

    url     = f"{ENJO_BOT_BASE_URL}/{bot_id}/message"
    token   = config["api_token"]
    payload = json.dumps({"message": {"text": question}, "conversationId": ""}).encode("utf-8")

    try:
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type":  "application/json",
                "Accept":        "application/json",
            },
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            body   = json.loads(resp.read().decode("utf-8"))
            answer = _extract_answer(body)
            return {
                "success":      True,
                "answer":       answer,
                "product":      product,
                "bot_id":       bot_id,
                "error":        None,
                "raw_response": body,
            }

    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8") if e.fp else ""
        try:
            detail = json.loads(raw)
        except Exception:
            detail = raw
        return _error(product, bot_id, f"HTTP {e.code}: {detail}")

    except urllib.error.URLError as e:
        return _error(product, bot_id, f"Connection failed: {e.reason}")

    except Exception as e:
        return _error(product, bot_id, f"Request failed: {e}")


def _extract_answer(body: dict) -> str:
    """Pull the answer text out of the bot response."""
    if not isinstance(body, dict):
        return str(body)

    # Try common Enjo response shapes
    for key in ("message", "text", "answer", "content", "response", "reply"):
        val = body.get(key)
        if isinstance(val, str) and val.strip():
            return val
        if isinstance(val, dict):
            for inner in ("text", "content"):
                if isinstance(val.get(inner), str) and val[inner].strip():
                    return val[inner]

    # Fall back to full JSON if shape is unknown
    return json.dumps(body, indent=2, default=str)


def _error(product: str, bot_id: str, message: str) -> dict:
    return {
        "success": False,
        "answer":  "",
        "product": product,
        "bot_id":  bot_id,
        "error":   message,
    }


def _load_config():
    """Load V2 config, returning (config_dict, error_string)."""
    config_path = Path(__file__).parent.parent / "enjo.config.json"
    try:
        cfg = load_enjo_v2_config(
            config_path=str(config_path) if config_path.exists() else None
        )
        if not cfg.get("api_token") or cfg["api_token"].startswith("YOUR_"):
            return None, (
                "No valid Enjo V2 api_token. "
                "Set CA_ENJO_V2_API_TOKEN or configure enjo.config.json → enjo_v2."
            )
        if not cfg.get("enabled", True):
            return None, "Enjo V2 is disabled in config."
        return cfg, None
    except (FileNotFoundError, KeyError) as e:
        return None, str(e)
    except Exception as e:
        return None, f"Config load failed: {e}"


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python enjo_bot_client.py \"<question>\" \"<product>\"")
        print()
        print("  question  Free-text question about the case symptoms or hypothesis")
        print("  product   Product name from enjo_v2.bots config (e.g. Made2Manage)")
        print()
        print("Examples:")
        print("  python enjo_bot_client.py \"Why would Quality Checks report print samples out of order?\" \"Made2Manage\"")
        print("  python enjo_bot_client.py \"What causes LABR screen freeze on parallel labor entry?\" \"Made2Manage\"")
        sys.exit(1)

    result = ask_bot(question=sys.argv[1], product=sys.argv[2])
    print(json.dumps(result, indent=2, default=str))
    sys.exit(0 if result["success"] else 1)
