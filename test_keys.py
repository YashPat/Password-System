import json
import unittest

from test_timelock import N
from timelock import ALGORITHM, Puzzle
from utils import format_v2_keys, key_version, keys_to_puzzle, parse_keys, validate_keys

SEED = "00112233445566778899aabbccddeeff" * 2
LEGACY = '{\n  "seed": "' + SEED + '",\n  "iterations": 2000000\n}'


def v2(**overrides):
    keys = {"version": 2, "algorithm": ALGORITHM, "modulus": format(N, "x"),
            "base": "5", "squarings": 1000}
    keys.update(overrides)
    return keys


class KeysTest(unittest.TestCase):
    def test_legacy_without_version(self):
        keys = parse_keys(LEGACY)
        self.assertTrue(validate_keys(keys))
        self.assertEqual(key_version(keys), 1)

    def test_legacy_explicit_v1_and_extra_fields(self):
        keys = parse_keys(json.dumps(
            {"version": 1, "seed": SEED, "iterations": 5, "note": "x"}))
        self.assertTrue(validate_keys(keys))
        self.assertEqual(key_version(keys), 1)

    def test_v2_round_trip(self):
        puzzle = Puzzle(modulus=N, base=5, squarings=1000)
        text = format_v2_keys(puzzle)
        self.assertEqual(list(json.loads(text)),
                         ["version", "algorithm", "modulus", "base", "squarings"])
        keys = parse_keys(text)
        self.assertTrue(validate_keys(keys))
        self.assertEqual(key_version(keys), 2)
        self.assertEqual(keys_to_puzzle(keys), puzzle)

    def test_v2_rejects(self):
        bad = [v2(modulus="xyz"), v2(base="1"), v2(base=format(N, "x")),
               v2(squarings=0), v2(squarings=True), v2(squarings="5"),
               v2(algorithm="other"), v2(version=3), v2(modulus=5), v2(base=""),
               v2(modulus=None), v2(modulus="-5"), v2(base="0x5"), v2(base="+5"), {"version": 2}, {"version": "2"}]
        for keys in bad:
            with self.subTest(keys=keys):
                self.assertFalse(validate_keys(keys))

    def test_v1_rejects_non_hex_seed(self):
        self.assertFalse(validate_keys({"seed": "xyz", "iterations": 5}))
        self.assertFalse(validate_keys({"seed": SEED[:-1], "iterations": 5}))
        self.assertFalse(validate_keys({"seed": SEED, "iterations": 0}))
        self.assertFalse(validate_keys({"seed": SEED, "iterations": True}))

    def test_non_keys(self):
        for text in ["42", "null", "[1, 2]", "{}"]:
            with self.subTest(text=text):
                self.assertIsNone(parse_keys(text))


if __name__ == "__main__":
    unittest.main()
