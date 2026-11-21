"""
Utility functions for validation, key formatting, and helper operations.
"""
import json
import re
from typing import Dict, Optional

from timelock import ALGORITHM, Puzzle


def validate_password_length(password: str, max_length: int = 15) -> bool:
    """Validate that password doesn't exceed maximum length."""
    return len(password) <= max_length


def validate_alphanumeric(password: str) -> bool:
    """Validate that password contains only alphanumeric characters."""
    return bool(re.match(r'^[a-zA-Z0-9]+$', password))


def format_keys(seed: str, iterations: int) -> str:
    """
    Format recovery keys as a JSON string.
    
    Args:
        seed: The seed value used for password generation
        iterations: Number of iterations for recovery computation
    
    Returns:
        JSON-formatted string with keys
    """
    keys = {
        "seed": seed,
        "iterations": iterations
    }
    return json.dumps(keys, indent=2)


def format_v2_keys(puzzle: Puzzle) -> str:
    """Format a time-lock puzzle as v2 recovery keys (never p, q or phi)."""
    keys = {
        "version": 2,
        "algorithm": ALGORITHM,
        "modulus": format(puzzle.modulus, "x"),
        "base": format(puzzle.base, "x"),
        "squarings": puzzle.squarings,
    }
    return json.dumps(keys, indent=2)


def parse_keys(keys_string: str) -> Optional[Dict]:
    """
    Parse recovery keys from a JSON string.

    Returns the JSON object if it has seed+iterations (v1) or a version
    field, otherwise None.
    """
    try:
        keys = json.loads(keys_string)
    except json.JSONDecodeError:
        return None
    if not isinstance(keys, dict):
        return None
    if "version" in keys or ("seed" in keys and "iterations" in keys):
        return keys
    return None


def key_version(keys: Dict) -> int:
    """Return the key format version (legacy keys without one are v1)."""
    return keys.get("version", 1)


def _is_hex(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]+", value) is not None


def _is_positive_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def validate_keys(keys: Dict) -> bool:
    """Validate recovery keys of any supported version; never raises."""
    if not isinstance(keys, dict):
        return False
    version = key_version(keys)
    if isinstance(version, bool) or not isinstance(version, int):
        return False
    if version == 1:
        seed = keys.get("seed")
        return (_is_hex(seed) and len(seed) % 2 == 0
                and _is_positive_int(keys.get("iterations")))
    if version == 2:
        modulus, base = keys.get("modulus"), keys.get("base")
        if keys.get("algorithm") != ALGORITHM:
            return False
        if not (_is_hex(modulus) and _is_hex(base)):
            return False
        return (1 < int(base, 16) < int(modulus, 16)
                and _is_positive_int(keys.get("squarings")))
    return False


def keys_to_puzzle(keys: Dict) -> Puzzle:
    """Build a Puzzle from validated v2 keys."""
    return Puzzle(modulus=int(keys["modulus"], 16),
                  base=int(keys["base"], 16),
                  squarings=keys["squarings"])
