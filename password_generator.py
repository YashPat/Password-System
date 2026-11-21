"""
Password generator module.
Creates a v2 time-lock puzzle: the password is available instantly to the
generator (via the secret factorization) but takes sequential squarings to
recover from the keys.
"""
from typing import Tuple

import config
import timelock
from utils import format_v2_keys


def create_password_with_keys(verbose: bool = True) -> Tuple[str, str]:
    """
    Create a new password and its v2 recovery keys.

    Calibration takes a couple of seconds; generation itself is instant.

    Args:
        verbose: Whether calibration prints its results (default: True)

    Returns:
        Tuple of (password, keys_json)
    """
    squarings = config.calibrate_squarings(verbose=verbose)
    puzzle, password = timelock.create_puzzle(squarings)
    return password, format_v2_keys(puzzle)
