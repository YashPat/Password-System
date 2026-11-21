"""
Configuration module for password generation and recovery system.
Handles computation parameters, calibration, and time estimation.
"""
import time

import timelock
from hashing import hash_chain

# Target computation time in seconds (12 hours)
TARGET_COMPUTATION_TIME = 12 * 60 * 60

# Even an optimized native implementation needs at least this long
FLOOR_HOURS = 8

# How long to measure hashing speed for. A very short measurement catches the
# CPU before it has ramped up and makes the computation look slower than it is.
CALIBRATION_SECONDS = 2.0

# Untimed hashing before measuring, so the CPU is already at full speed
WARMUP_ITERATIONS = 2_000_000

# Hashes per timed chunk while measuring
_MEASURE_CHUNK = 1_000_000

# Untimed squarings before measuring, and squarings per timed chunk
_SQUARING_WARMUP = 200_000
_SQUARING_CHUNK = 200_000


def measure_speed(min_seconds: float = CALIBRATION_SECONDS) -> float:
    """
    Measure hashing speed with the same loop the real computation uses.

    Args:
        min_seconds: Minimum time to spend measuring

    Returns:
        Iterations per second
    """
    test_hash = hash_chain(b"calibration_test", WARMUP_ITERATIONS)

    done = 0
    start_time = time.perf_counter()
    while True:
        test_hash = hash_chain(test_hash, _MEASURE_CHUNK)
        done += _MEASURE_CHUNK
        elapsed_time = time.perf_counter() - start_time
        if elapsed_time >= min_seconds:
            return done / elapsed_time


def measure_squaring_speed(min_seconds: float = CALIBRATION_SECONDS) -> float:
    """
    Measure modular squarings per second with the function recovery runs.

    Args:
        min_seconds: Minimum time to spend measuring

    Returns:
        Squarings per second
    """
    modulus = timelock.create_puzzle(1)[0].modulus
    # Untimed warm-up so the CPU has ramped up before measuring
    value = timelock.square_chain(3, _SQUARING_WARMUP, modulus)

    done = 0
    start_time = time.perf_counter()
    while True:
        value = timelock.square_chain(value, _SQUARING_CHUNK, modulus)
        done += _SQUARING_CHUNK
        elapsed_time = time.perf_counter() - start_time
        if elapsed_time >= min_seconds:
            return done / elapsed_time


def calibrate_squarings(
    target_time: float = TARGET_COMPUTATION_TIME, verbose: bool = True
) -> int:
    """
    Calibrate the number of squarings that takes about target_time here.

    Args:
        target_time: Target time in seconds (default: 12 hours)
        verbose: Whether to print progress and results (default: True)

    Returns:
        Number of squarings, as a plain int
    """
    if verbose:
        print(f"Calibrating computation speed (about {CALIBRATION_SECONDS:.0f} seconds)...")

    speed = measure_squaring_speed()
    squarings = int(speed * target_time)

    if verbose:
        print("Calibration complete:")
        print(f"  Speed: {speed:,.0f} squarings/second")
        print(f"  Squarings: {squarings:,}")
        print(f"  ~{target_time/3600:.0f} h (\u2265 {FLOOR_HOURS} h even with optimized native code)")

    return squarings


def estimate_v2_time(squarings: int) -> float:
    """Estimate the time in seconds to compute the given number of squarings."""
    return squarings / measure_squaring_speed()


def estimate_time(iterations: int) -> float:
    """
    Estimate computation time based on iteration count.

    Args:
        iterations: Number of iterations

    Returns:
        Estimated time in seconds
    """
    return iterations / measure_speed()


def format_duration(seconds: float) -> str:
    """
    Format a duration as a short human-readable string, e.g. "8h 12m".

    Args:
        seconds: Duration in seconds

    Returns:
        Formatted duration
    """
    total_minutes = int(seconds // 60)
    hours, minutes = divmod(total_minutes, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    if minutes:
        return f"{minutes}m"
    return f"{int(seconds)}s"
