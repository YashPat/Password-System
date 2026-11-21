# Honest time-lock (v2 recovery keys) — design

## Intent

The Password-System is a self-imposed time-lock: the password is shown once, and
afterwards the only way back is the recovery key plus a long computation. The
person it must hold off is the user themself — someone who can write C.

Today's "15 hours" is measured with a Python SHA-256 loop. A ~60-line C version
of the same chain (`.claude/handoffs/assets/fast_sha256_chain.c`) runs it in
~1.5 h, so the advertised delay is ~10× too optimistic.

## Goals

- **Floor of 8 hours**: with a v2 recovery key, getting the password must take
  at least 8 h on this Mac even with hand-written native code.
- Old keys (no `version` field) recover exactly as today.
- Advertised time stays honest: calibration measures the same code the
  recovery runs, and that code is already near the best achievable.

## Non-goals

- Resisting custom hardware (ASICs) or other people's faster machines beyond a
  modest margin.
- Hiding anything from the user at creation time: whoever creates the password
  can see it anyway.

## Anti-goals (failure even if it "works")

- Any change to the v1 (legacy SHA-256 chain) math.
- Any value in the recovery key, or written anywhere, that allows a shortcut
  (in particular the modulus factors `p`, `q` or φ(N)).
- A recovery path the user can speed up past the 8 h floor without
  extraordinary effort.

## Approaches considered

| Approach | Trade-off | Outcome |
|---|---|---|
| **Repeated squaring mod N** (Rivest–Shamir–Wagner time-lock) via GMP/`gmpy2` | One new dependency; key carries a 2048-bit modulus. The recovery work already runs in GMP's hand-tuned assembly, so a C rewrite calls the same routine — little to gain. Creation is instant using the secret factorization, then discarded. | **Chosen** |
| Chained scrypt (`hashlib.scrypt`, stdlib) | No dependency, but honesty depends on OpenSSL's scrypt being near-optimal (unverified, plausibly ~2× slack). Creation still costs the full time. | Rejected |
| Ship native SHA-256 chain as a C extension and calibrate on it | Needs a C build step, tied to ARMv8 intrinsics, still tunable. | Rejected |
| Keep Python SHA-256, multiply iterations by a safety factor | Creation runs the same chain, so creation would take ~150 h. | Rejected |

## Design

### v2 math

Creation (fast, uses the secret):
1. `p`, `q`: random 1024-bit primes from `secrets` entropy (`gmpy2.next_prime`).
   `N = p·q`, `φ = (p−1)(q−1)`.
2. `x`: random in `[2, N−2]` with `gcd(x, N) = 1`.
3. `T`: number of squarings from calibration (below).
4. `y = x^(2^T mod φ) mod N`, computed fast. Then delete `p`, `q`, `φ`.
5. Password = first 15 hex chars of `sha256(y as 256-byte big-endian)`.

Recovery (slow, no secret): `y = x`, then square mod N `T` times, done in
chunks as `y = gmpy2.powmod(y, 2**chunk, N)` so each Python call runs
millions of squarings inside GMP. Then the same password derivation.

### Key format

```json
{"version": 2, "algorithm": "rsw-sqmod-2048", "modulus": "<hex>", "base": "<hex>", "squarings": 123}
```

A key with no `version` field is v1, `{"seed", "iterations"}`, recovered by the
existing `hash_chain` code path, unchanged. Unknown versions are rejected with
a clear error.

### Calibration

- `measure_speed` for v2 times the exact recovery chunk function (with warm-up,
  as today) on a 2048-bit modulus.
- Target is **12 h** at measured GMP speed (was 15 h), so a 1.5× better
  implementation or a faster Mac still leaves ≥ 8 h.

### Verification gate (must pass before the scheme ships)

Benchmark a plain C loop using GMP directly (`mpz_powm` with exponent `2^k`,
and a `mpz_mul` + `mpz_mod` loop) against the `gmpy2` chunk function on this
Mac. The best C variant must be **< 1.5× faster** than `gmpy2`; otherwise the
12 h target no longer guarantees the 8 h floor, and we revisit.

### Tests (written first)

- v1 regression: seed
  `00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff`,
  2,000,000 iterations → `f81eb4b403264be` (through key parsing, not just the
  raw function).
- v2: fast creation path and slow recovery path give the same password, with
  small `T` (and a small modulus for speed).
- v2 key round-trip through `format_keys`/`parse_keys`/`validate_keys`; legacy
  key without `version` parses as v1; unknown version rejected.
- The key never contains `p`, `q` or φ.
- Calibration calls the same chunk function recovery uses.

### Touch points

`hashing.py` (v2 squaring chunk), `password_generator.py` (v2 creation,
instant), `password_recovery.py` (dispatch on version, per-algorithm progress
chunk size), `utils.py` (versioned keys), `config.py` (v2 calibration),
`background.py` (pass the whole key through), `main.py`/`tui.py` (creation is
now instant; recovery wording "~12 h, ≥ 8 h", progress), `pyproject.toml` (add
`gmpy2`), tests.

## Left to the builder

- Exact chunk size for progress (aim ~1 s per chunk).
- Error messages and UI copy, keeping the existing tone.
- Whether calibration prints both "measured" and "floor" times.

## Housekeeping

`README.md` has a pre-existing uncommitted change and `pyproject.toml` is
untracked; neither gets swept into commits without the user's say-so.

## Verification gate result (2026-11-21, this Mac, GMP 6.3.0, gmpy2 2.3.2, Python 3.15)

| Implementation (2048-bit modulus, 2,000,000 squarings) | Squarings/s |
|---|---|
| `gmpy2.powmod(y, 1 << k, N)` (what the app runs) | ~2.14M |
| C, `mpz_powm(y, y, 2^k, N)` (`bench/gmp_squaring.c`) | ~2.09M |
| C, `mpz_mul` + `mpz_mod` loop | ~1.35M |
| Python built-in `pow(y, 1 << k, N)` | ~0.15M |

Hand-written C is not faster than `gmpy2` (ratio ≈ 1.0×, gate threshold 1.5×): **pass**.
At ~2.1M squarings/s, 12 h ≈ 9.2 × 10¹⁰ squarings. Python's built-in `pow` is 14× slower,
so `gmpy2` is required, not optional.
