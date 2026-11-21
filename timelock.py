"""
Repeated-squaring time-lock (Rivest-Shamir-Wagner) backed by gmpy2.

The creator knows the factors of the modulus N = p*q, so it can compute
base^(2^T) mod N instantly via phi(N). Anyone else must do T sequential
modular squarings. The password is derived from the final value.
"""
import hashlib
import math
import secrets
import time
from dataclasses import dataclass
from typing import Callable, Optional

import gmpy2

MODULUS_BITS = 2048
ALGORITHM = "rsw-sqmod-2048"
SQUARING_CHUNK = 2_000_000  # ~1 s of squarings per progress step


@dataclass(frozen=True)
class Puzzle:
    """A time-lock puzzle: the public values needed to recover the password."""
    modulus: int
    base: int
    squarings: int


def square_chain(value, count: int, modulus):
    """
    Square `value` modulo `modulus` `count` times in a row.

    Args:
        value: Starting value
        count: Number of modular squarings
        modulus: The modulus

    Returns:
        value^(2^count) mod modulus (a gmpy2.mpz when count > 0; `value` unchanged if count is 0)
    """
    if count == 0:
        return value
    return gmpy2.powmod(value, gmpy2.mpz(1) << count, modulus)


def result_to_password(result: int, modulus: int) -> str:
    """
    Turn the final squared value into a 15-character hex password.

    Args:
        result: Value after all squarings
        modulus: The puzzle modulus (fixes the byte length)

    Returns:
        First 15 hex characters of the SHA-256 of the result
    """
    byte_len = (int(modulus).bit_length() + 7) // 8
    data = int(result).to_bytes(byte_len, "big")
    return hashlib.sha256(data).hexdigest()[:15]


def _random_prime(bits: int):
    seed = gmpy2.mpz(secrets.randbits(bits)) | (gmpy2.mpz(1) << (bits - 1)) | 1
    return gmpy2.next_prime(seed)


def create_puzzle(squarings: int, modulus_bits: int = MODULUS_BITS) -> tuple[Puzzle, str]:
    """
    Create a puzzle and its password instantly, using the secret factors.

    Args:
        squarings: Number of sequential squarings a solver must perform
        modulus_bits: Size of the modulus in bits

    Returns:
        (puzzle, password); the factors are discarded and never returned
    """
    if modulus_bits % 2 or modulus_bits < 16 or squarings < 0:
        raise ValueError("modulus_bits must be even and >= 16; squarings must be >= 0")
    half = modulus_bits // 2
    while True:
        p = _random_prime(half)
        q = _random_prime(half)
        n = p * q
        if p != q and n.bit_length() == modulus_bits:
            break
    while True:
        base = secrets.randbelow(int(n) - 3) + 2
        if math.gcd(base, int(n)) == 1:
            break
    phi = (p - 1) * (q - 1)
    y = gmpy2.powmod(base, gmpy2.powmod(2, squarings, phi), n)
    password = result_to_password(int(y), int(n))
    puzzle = Puzzle(modulus=int(n), base=base, squarings=squarings)
    del p, q, phi
    return puzzle, password


def solve_puzzle(
    puzzle: Puzzle,
    on_progress: Optional[Callable[[int, int, float], None]] = None,
) -> str:
    """
    Recover the password by performing every squaring sequentially.

    Args:
        puzzle: The puzzle to solve
        on_progress: Called as on_progress(done, total, elapsed_seconds) after
            each chunk; exceptions it raises propagate to the caller

    Returns:
        The password
    """
    modulus = gmpy2.mpz(puzzle.modulus)
    value = gmpy2.mpz(puzzle.base)
    total = puzzle.squarings
    done = 0
    start = time.monotonic()
    while done < total:
        step = min(SQUARING_CHUNK, total - done)
        value = square_chain(value, step, modulus)
        done += step
        if on_progress is not None:
            on_progress(done, total, time.monotonic() - start)
    return result_to_password(int(value), puzzle.modulus)
