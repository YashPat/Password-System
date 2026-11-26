# Password Generation & Recovery System

A Python system that generates passwords locked behind a time-lock. Creating a password is instant, but recovering it later takes about 12 hours of sequential computation on your machine, and that cannot be skipped by throwing more cores at it.

## Features

- **Time-Lock Security**: Recovery requires a long inherently sequential computation (repeated squaring modulo a large number), about 12 hours
- **Instant Creation**: Generating a password and its recovery keys takes only a short speed calibration (a few seconds)
- **Honest Timing**: Recovery takes about 12 hours on the machine that calibrated it, and at least 8 hours even with optimized native code, because the work already runs in GMP
- **Hexadecimal Passwords**: Generate 15-character hexadecimal passwords (0-9, a-f)
- **Progress Tracking**: Real-time percentage display during recovery
- **Deterministic**: The same recovery keys always produce the same password
- **Legacy Keys Still Work**: Keys from the older SHA-256 iteration scheme (`seed` + `iterations`) can still be recovered

## Installation

Install it as a command on your computer (needs [uv](https://docs.astral.sh/uv/)):
```bash
uv tool install .
```
Then run `password-system` from any folder (`password-system --plain` for the prompt-based menu).
After changing the code, run `uv tool install --reinstall .` to update the installed copy.
Remove it with `uv tool uninstall password-system`.

### For development

1. Create a virtual environment and install the dependencies (Textual and gmpy2):
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Usage

Run the app (opens the terminal UI):
```bash
.venv/bin/python main.py
```

Prefer the original prompt-based menu? Run it with `--plain`:
```bash
.venv/bin/python main.py --plain
```

Run the tests:
```bash
.venv/bin/python -m unittest -v
```

### Mode 1: Generate New Password

1. Select option `1` from the menu
2. The system will:
   - Calibrate the squaring speed of your hardware (a few seconds)
   - Build a time-lock puzzle sized for about 12 hours of recovery
   - Output the password and recovery keys immediately
3. **Save the recovery keys securely** - you'll need them to recover the password

### Mode 2: Recover Password

1. Select option `2` from the menu
2. Paste your recovery keys (JSON format)
3. The system will:
   - Start the time-lock computation (about 12 hours)
   - Show real-time percentage progress
   - Output the recovered password when complete

## How It Works

### Security Model
The password is derived from the result of a long chain of squarings modulo a large number. The person who creates the puzzle knows a shortcut and can lock the password instantly, but the recovery keys contain only what is needed to redo the chain step by step. Each squaring depends on the previous one, so the work cannot be parallelized.

### Recovery Time
Recovery is calibrated to take about 12 hours on the machine that generated the keys. Because the squarings already run in GMP, even heavily optimized native code should not get below about 8 hours. A faster or slower machine shifts these numbers accordingly.

### Password Format
Passwords are 15-character hexadecimal strings (0-9, a-f).

## Recovery Keys Format

Current (v2) keys are stored as JSON:
```json
{
  "version": 2,
  "algorithm": "rsw-sqmod-2048",
  "modulus": "hexadecimal_modulus",
  "base": "5",
  "squarings": 1234567890
}
```
The keys never contain the secret factors of the modulus. Paste the whole block when recovering.

Legacy (v1) keys still work:
```json
{
  "seed": "hexadecimal_seed_string",
  "iterations": 1234567890
}
```
They are recovered by iterated SHA-256 hashing, which takes as long as the iteration count implies.

## Notes

- **Computation Time**: Creation is instant, recovery takes about 12 hours (at least 8 even with optimized code)
- **Deterministic**: The same keys always give the same password
- **Memory Efficient**: Constant memory usage regardless of the number of squarings
- **Keep Keys Secure**: Recovery keys can regenerate your password - store them securely
