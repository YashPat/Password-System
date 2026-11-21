# Honest Time-Lock (v2 keys) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** New passwords use a repeated-squaring time-lock (v2 keys) whose recovery takes ≥ 8 h even with hand-written C, while legacy keys (no `version`) recover exactly as today.

**Architecture:** A new `timelock.py` holds the v2 math: instant creation via the secret factorization of a 2048-bit modulus, slow recovery as chunked `gmpy2.powmod(y, 1 << k, N)`. `utils.py` gains versioned keys; `password_recovery.compute_from_keys` dispatches v1 → the untouched SHA-256 chain, v2 → `timelock`. Calibration times the same chunk function recovery runs, targeting 12 h.

**Tech Stack:** Python 3.15, `gmpy2==2.3.2` (GMP 6.3.0), Textual 8.2.8, `unittest`.

**Spec:** `docs/superpowers/specs/2026-11-21-honest-timelock-design.md`

## Global Constraints

- v1 math (`hashing.hash_chain`, `_perform_iterative_hashing`, `hash_to_password`) must not change. Existing `test_passwords.KNOWN_KEYS` must keep passing unmodified.
- A key with no `version` field (or `"version": 1`) is v1: `{"seed": <hex>, "iterations": <int>}`.
- v2 key JSON, exactly these fields: `{"version": 2, "algorithm": "rsw-sqmod-2048", "modulus": "<hex>", "base": "<hex>", "squarings": <int>}`. Never `p`, `q` or φ.
- Modulus: 2048 bits (`MODULUS_BITS = 2048`), product of two random 1024-bit primes from `secrets` entropy.
- Password = first 15 hex chars of `sha256(y.to_bytes(byte_len(modulus), "big"))`.
- `TARGET_COMPUTATION_TIME = 12 * 60 * 60`; floor shown to users: 8 h.
- New dependency `gmpy2==2.3.2` goes in `requirements.txt` (tracked). `pyproject.toml` is untracked: add `gmpy2==2.3.2` to its `dependencies` but do not commit it. Never commit the pre-existing `README.md` change from `main` (work happens in a worktree).
- Run tests with `.venv/bin/python -m unittest -v` from the repo root.

## Review Focus

1. Legacy key pasted with extra fields or an explicit `"version": 1` → recovers as v1. (Task 2 test.)
2. Malformed v2 key — non-hex modulus/base, `base` ≤ 1 or ≥ modulus, `squarings` ≤ 0, `squarings` a bool or string, unknown `version` like 3 → rejected by `validate_keys`, no crash. (Task 2 test.)
3. Quitting the TUI during a v2 recovery → the callback's `ComputationCancelled` propagates out of `solve_puzzle` between chunks. (Task 1 test.)
4. v2 recovery in callback mode prints nothing to stdout (the child process speaks JSON lines on stdout; a stray print breaks it). (Task 3 test.)
5. Calibration returns a plain `int` (not `mpz`/float), so `json.dumps` of the key works. (Task 4 test.)

---

### Task 1: `timelock` module (v2 math)

**Files:**
- Create: `timelock.py`, `test_timelock.py`
- Modify: `requirements.txt` (add `gmpy2==2.3.2`); `pyproject.toml` (same, uncommitted)
- Commit alongside: `docs/superpowers/specs/2026-11-21-honest-timelock-design.md`, `docs/superpowers/plans/2026-11-21-honest-timelock.md`, `bench/gmp_squaring.c`

**Interfaces:**
- Produces:
  - `MODULUS_BITS: int = 2048`, `ALGORITHM: str = "rsw-sqmod-2048"`, `SQUARING_CHUNK: int = 2_000_000` (~1 s per chunk)
  - `@dataclass(frozen=True) class Puzzle: modulus: int; base: int; squarings: int` (plain Python ints)
  - `square_chain(value, count: int, modulus) -> gmpy2.mpz` — `count` modular squarings via one `gmpy2.powmod(value, gmpy2.mpz(1) << count, modulus)`; `count == 0` returns `value` unchanged.
  - `result_to_password(result: int, modulus: int) -> str`
  - `create_puzzle(squarings: int, modulus_bits: int = MODULUS_BITS) -> tuple[Puzzle, str]` — instant, returns the puzzle and its password.
  - `solve_puzzle(puzzle: Puzzle, on_progress: Optional[Callable[[int, int, float], None]] = None) -> str` — slow path, calls `on_progress(done, total, elapsed)` after each chunk of `SQUARING_CHUNK`; exceptions from the callback propagate.

- [ ] **Step 1: Install the dependency** — add `gmpy2==2.3.2` to `requirements.txt` and `pyproject.toml`; run `.venv/bin/pip install -r requirements.txt`. Expected: `.venv/bin/python -c "import gmpy2; print(gmpy2.version())"` prints `2.3.2`.

- [ ] **Step 2: Write the failing tests** in `test_timelock.py`:

```python
# Independent vector computed with Python's built-in pow (not gmpy2)
P = 0x80000000000000000000000000003053
Q = 0x8000000000000000000000000001869F
N = P * Q  # 0x4000000000000000000000000000db7900000000000000000000000049bc758d
VECTOR = (Puzzle(modulus=N, base=5, squarings=1000), "2edbcd9fc7a47cc")

def test_known_vector(self):           # solve_puzzle(VECTOR[0]) == "2edbcd9fc7a47cc"
def test_square_chain_matches_builtin(self):  # int(square_chain(5, 1000, N)) == pow(5, 2**1000, N); count 0 -> 5
def test_create_then_solve_agree(self):  # small modulus_bits=256, squarings in (1, 1000, 2_500_003 with SQUARING_CHUNK patched to 1_000_000): create_puzzle(...)[1] == solve_puzzle(puzzle)
def test_create_default_modulus(self):   # create_puzzle(10): modulus.bit_length() == 2048, 1 < base < modulus, gcd(base, modulus) == 1, all fields type int
def test_password_format(self):          # matches r"^[0-9a-f]{15}$"
def test_progress_chunks(self):          # SQUARING_CHUNK patched to 400, squarings=1000: done values [400, 800, 1000], totals all 1000, elapsed non-decreasing
def test_cancel_propagates(self):        # callback raising password_recovery.ComputationCancelled -> raised from solve_puzzle
def test_puzzles_differ(self):           # two create_puzzle(10, 256) calls give different modulus and base
```

- [ ] **Step 3: Run** `.venv/bin/python -m unittest test_timelock -v`. Expected: FAIL (`ModuleNotFoundError: timelock`).

- [ ] **Step 4: Implement `timelock.py`.** Primes: `gmpy2.next_prime(gmpy2.mpz(secrets.randbits(bits // 2)) | (1 << (bits // 2 - 1)) | 1)`, retry until `p != q` and `N.bit_length() == bits`. Base: `secrets.randbelow(N - 3) + 2`, retry until `gcd == 1`. Fast path: `y = gmpy2.powmod(base, gmpy2.powmod(2, squarings, phi), N)`; then `del p, q, phi`. `result_to_password` uses `(modulus.bit_length() + 7) // 8` bytes. `timelock.py` must not import `password_recovery` (that module will import this one).

- [ ] **Step 5: Run** `.venv/bin/python -m unittest -v`. Expected: all tests PASS (new and existing).

- [ ] **Step 6: Commit**

```bash
git add timelock.py test_timelock.py requirements.txt bench/gmp_squaring.c docs/superpowers/specs/2026-11-21-honest-timelock-design.md docs/superpowers/plans/2026-11-21-honest-timelock.md
git commit -m "Add repeated-squaring time-lock (v2) with gmpy2"
```

### Task 2: Versioned recovery keys

**Files:**
- Modify: `utils.py`
- Test: `test_keys.py` (create)

**Interfaces:**
- Consumes: `timelock.Puzzle`, `timelock.ALGORITHM`
- Produces:
  - `format_keys(seed: str, iterations: int) -> str` — unchanged (v1)
  - `format_v2_keys(puzzle: Puzzle) -> str` — JSON, `indent=2`, field order as in Global Constraints, modulus/base as lowercase hex without `0x`
  - `parse_keys(keys_string: str) -> Optional[Dict]` — returns any JSON object that has either `seed`+`iterations` or a `version` field; else `None`
  - `key_version(keys: Dict) -> int` — `keys.get("version", 1)`
  - `validate_keys(keys: Dict) -> bool` — v1: `seed` non-empty even-length hex str, `iterations` int (not bool) > 0; v2: `algorithm == ALGORITHM`, modulus/base non-empty hex str, `1 < base < modulus`, `squarings` int (not bool) > 0; any other version → False
  - `keys_to_puzzle(keys: Dict) -> Puzzle` — for validated v2 keys

- [ ] **Step 1: Write the failing tests** in `test_keys.py`:

```python
LEGACY = '{\n  "seed": "' + "00112233445566778899aabbccddeeff" * 2 + '",\n  "iterations": 2000000\n}'
def test_legacy_without_version(self):     # parse -> validate True, key_version == 1
def test_legacy_explicit_v1_and_extra_fields(self):  # {"version": 1, "seed": ..., "iterations": 5, "note": "x"} valid, version 1
def test_v2_round_trip(self):              # format_v2_keys(p) -> parse -> validate True, key_version 2, keys_to_puzzle == p; json has exactly the 5 fields
def test_v2_rejects(self):                 # each invalid: non-hex modulus, base "1", base == modulus, squarings 0, squarings True, squarings "5", wrong algorithm, version 3 -> validate False (no exception)
def test_v1_rejects_non_hex_seed(self):    # seed "xyz" -> False; iterations True -> False
def test_non_keys(self):                   # parse_keys of "42", "null", "[1, 2]", "{}" -> None
```

- [ ] **Step 2: Run** `.venv/bin/python -m unittest test_keys -v`. Expected: FAIL (`ImportError`).
- [ ] **Step 3: Implement** the Interfaces above in `utils.py`.
- [ ] **Step 4: Run** `.venv/bin/python -m unittest -v`. Expected: all PASS.
- [ ] **Step 5: Commit** `git add utils.py test_keys.py && git commit -m "Add versioned recovery keys (v1 legacy, v2 time-lock)"`

### Task 3: Recovery dispatch + background process

**Files:**
- Modify: `password_recovery.py`, `background.py`
- Test: `test_passwords.py` (add a class), `test_tui.py` only if `compute_password` signature use breaks it

**Interfaces:**
- Consumes: `utils.key_version`, `utils.keys_to_puzzle`, `timelock.solve_puzzle`
- Produces:
  - `password_recovery.compute_from_keys(keys: Dict, on_progress: Optional[ProgressCallback] = None) -> str` — v1: `hash_to_password(_perform_iterative_hashing(bytes.fromhex(seed), iterations, on_progress=on_progress))` (exact existing path); v2: `timelock.solve_puzzle`, printing the same `_PROGRESS_LABEL` line via `_print_progress` when `on_progress is None`, nothing when given. Raises on bad keys (no printing).
  - `recover_password(seed, iterations, on_progress=None)` — unchanged.
  - `background.compute_password(keys: Dict, on_progress: ProgressCallback, should_stop: Callable[[], bool]) -> str` — sends the whole keys dict to the child over stdin; child calls `compute_from_keys(keys, on_progress=report)`.

- [ ] **Step 1: Write the failing tests** (new `KeysDispatchTest` in `test_passwords.py`):

```python
def test_legacy_vector_via_keys(self):  # compute_from_keys(parse_keys(LEGACY_JSON_no_version), on_progress=lambda *a: None) == "f81eb4b403264be"
                                        # seed "00112233445566778899aabbccddeeff"*2, iterations 2_000_000
def test_v2_via_keys(self):             # keys of timelock VECTOR (format_v2_keys -> parse) -> "2edbcd9fc7a47cc"
def test_v2_callback_mode_prints_nothing(self):  # redirect_stdout; output == ""
def test_background_v1_and_v2(self):    # background.compute_password(keys, lambda *a: None, lambda: False) gives the same two passwords
```

- [ ] **Step 2: Run** `.venv/bin/python -m unittest test_passwords -v`. Expected: new tests FAIL.
- [ ] **Step 3: Implement** the Interfaces above. Update `background.py`'s module docstring (keys, not just seed, go over stdin).
- [ ] **Step 4: Run** `.venv/bin/python -m unittest -v`. Expected: all PASS (fix `tui.py`'s single `compute_password` call to pass `{"seed": seed, "iterations": iterations}` if needed so TUI tests still pass; Task 5 reworks it).
- [ ] **Step 5: Commit** `git commit -am "Recover from versioned keys in CLI and background process"`

### Task 4: Calibration and instant v2 generation

**Files:**
- Modify: `config.py`, `password_generator.py`
- Test: `test_passwords.py` (replace `test_quiet_calibration`), `test_timelock.py` (generation test)

**Interfaces:**
- Consumes: `timelock.square_chain`, `timelock.create_puzzle`, `utils.format_v2_keys`
- Produces:
  - `config.TARGET_COMPUTATION_TIME = 12 * 60 * 60`, `config.FLOOR_HOURS = 8`
  - `config.measure_squaring_speed(min_seconds: float = CALIBRATION_SECONDS) -> float` — warm-up then timed loop over `timelock.square_chain` on a freshly generated 2048-bit modulus, chunk 200_000 squarings
  - `config.calibrate_squarings(target_time: float = TARGET_COMPUTATION_TIME, verbose: bool = True) -> int` — returns `int(speed * target_time)`; verbose prints speed and "~12 h (≥ 8 h even with optimized native code)"
  - `config.estimate_v2_time(squarings: int) -> float`
  - `config.calibrate_iterations` removed (generation no longer uses v1); `measure_speed`/`estimate_time` stay for v1 recovery estimates
  - `password_generator.create_password_with_keys(verbose: bool = True) -> tuple[str, str]` — `(password, keys_json)`, instant after calibration. `generate_random_seed` removed.

- [ ] **Step 1: Write the failing tests:**

```python
def test_quiet_calibration(self):       # calibrate_squarings(1.0, verbose=False): no stdout, type(result) is int, > 0
def test_calibration_uses_square_chain(self):  # mock.patch("timelock.square_chain", wraps=timelock.square_chain) -> called during measure_squaring_speed(0.1)
def test_generate_instant_v2(self):     # with mock.patch("config.calibrate_squarings", return_value=1000): pw, keys_json = create_password_with_keys(verbose=False);
                                        # parsed key is valid v2 with squarings 1000, no "p"/"q"/"phi" fields, compute_from_keys(parsed) == pw
```

- [ ] **Step 2: Run** `.venv/bin/python -m unittest -v`. Expected: new tests FAIL.
- [ ] **Step 3: Implement** the Interfaces above (keep the existing warm-up/ramp-up comments' intent for the new measurement).
- [ ] **Step 4: Run** `.venv/bin/python -m unittest -v`. Expected: all PASS except TUI/CLI callers of removed names — fix only the imports needed to keep the suite green (Task 5 reworks the flows).
- [ ] **Step 5: Commit** `git commit -am "Calibrate v2 squarings to 12 h and generate v2 keys instantly"`

### Task 5: TUI, CLI and README

**Files:**
- Modify: `tui.py`, `main.py`, `README.md` (worktree copy, which lacks the uncommitted change on `main`)
- Test: `test_tui.py`

**Interfaces:**
- Consumes: `create_password_with_keys`, `compute_from_keys`, `validate_keys`, `key_version`, `config.estimate_time`, `config.estimate_v2_time`, `background.compute_password(keys, ...)`
- Produces: user-facing behaviour only.

Copy decisions:
- Menu hints: generate `"instant"`, recover `"~12 h"`.
- Recover input error: `"Those don't look like recovery keys. Paste the whole JSON block you saved."`
- Generate in TUI: `ComputingScreen("generate")` shows `"calibrating speed…"`, runs `create_password_with_keys(verbose=False)` in the worker thread (no child process), then `ResultScreen(password, keys_json)`.
- Recover in TUI: `ComputingScreen("recover", keys=keys_dict)` → `compute_password(keys, ...)`; replace the `seed`/`iterations` constructor params with `keys: Optional[Dict]`; drop `_is_hex` (now in `validate_keys`).
- CLI generation: no "15 hours" wait; print "Recovering it later takes about 12 hours (at least 8 even with optimized code)." CLI recovery: estimate via `estimate_time` (v1) or `estimate_v2_time` (v2), show "Iterations"/"Squarings" accordingly, recover via `compute_from_keys(keys)`; invalid keys message no longer names fields.
- README: describe v2 (instant creation, ~12 h recovery, ≥ 8 h floor, legacy keys still work), `gmpy2` dependency.

- [ ] **Step 1: Update/write failing tests** in `test_tui.py`:

```python
# GenerateFlowTest: patch "config.calibrate_squarings" return_value=1000; keys-json contains '"version": 2' and '"squarings": 1000'
# RecoverFlowTest.test_recover_v2_key: paste format_v2_keys(VECTOR puzzle) -> ResultScreen password "2edbcd9fc7a47cc"
# RecoverFlowTest.test_recover_known_key: unchanged (legacy, "f8442cf378e8c06")
# MenuTest.test_menu_hints: hint labels read "instant" and "~12 h"
# RecoverFlowTest.test_unknown_version_shows_error: '{"version": 3}' stays on RecoverInputScreen with non-empty #error
```

- [ ] **Step 2: Run** `.venv/bin/python -m unittest test_tui -v`. Expected: new tests FAIL.
- [ ] **Step 3: Implement** the copy decisions in `tui.py` and `main.py`; update `README.md`.
- [ ] **Step 4: Run** `.venv/bin/python -m unittest -v`; then `grep -rn "15 hours\|~15\|15 h" *.py README.md`. Expected: all PASS; grep finds nothing user-facing.
- [ ] **Step 5: Manual check:** `printf '2\n<v2 vector JSON>\n\n' | .venv/bin/python main.py --plain` prints password `2edbcd9fc7a47cc`; same with the legacy 2,000,000-iteration key prints `f81eb4b403264be`.
- [ ] **Step 6: Commit** `git commit -am "Switch TUI and CLI to v2 keys; update wording to ~12 h"`
