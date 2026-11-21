import math
import re
import unittest
from unittest import mock

import timelock
from password_recovery import ComputationCancelled
from timelock import Puzzle, create_puzzle, result_to_password, solve_puzzle, square_chain

# Independent vector computed with Python's built-in pow (not gmpy2)
P = 0x80000000000000000000000000003053
Q = 0x8000000000000000000000000001869F
N = P * Q
VECTOR = (Puzzle(modulus=N, base=5, squarings=1000), "2edbcd9fc7a47cc")


class TimelockTests(unittest.TestCase):
    def test_known_vector(self):
        self.assertEqual(solve_puzzle(VECTOR[0]), VECTOR[1])

    def test_square_chain_matches_builtin(self):
        self.assertEqual(int(square_chain(5, 1000, N)), pow(5, 2**1000, N))
        self.assertEqual(int(square_chain(5, 0, N)), 5)

    def test_create_then_solve_agree(self):
        for squarings in (1, 1000, 2_500_003):
            with self.subTest(squarings=squarings):
                with mock.patch.object(timelock, "SQUARING_CHUNK", 1_000_000):
                    puzzle, password = create_puzzle(squarings, modulus_bits=256)
                    self.assertEqual(password, solve_puzzle(puzzle))

    def test_create_default_modulus(self):
        puzzle, _ = create_puzzle(10)
        self.assertEqual(puzzle.modulus.bit_length(), 2048)
        self.assertTrue(1 < puzzle.base < puzzle.modulus)
        self.assertEqual(math.gcd(puzzle.base, puzzle.modulus), 1)
        for field in (puzzle.modulus, puzzle.base, puzzle.squarings):
            self.assertIs(type(field), int)

    def test_password_format(self):
        _, password = create_puzzle(10, 256)
        self.assertRegex(password, r"^[0-9a-f]{15}$")
        self.assertRegex(result_to_password(12345, N), r"^[0-9a-f]{15}$")

    def test_progress_chunks(self):
        calls = []
        with mock.patch.object(timelock, "SQUARING_CHUNK", 400):
            solve_puzzle(VECTOR[0], lambda d, t, e: calls.append((d, t, e)))
        self.assertEqual([c[0] for c in calls], [400, 800, 1000])
        self.assertTrue(all(c[1] == 1000 for c in calls))
        elapsed = [c[2] for c in calls]
        self.assertEqual(elapsed, sorted(elapsed))

    def test_cancel_propagates(self):
        def cancel(done, total, elapsed):
            raise ComputationCancelled()

        with mock.patch.object(timelock, "SQUARING_CHUNK", 400):
            with self.assertRaises(ComputationCancelled):
                solve_puzzle(VECTOR[0], cancel)

    def test_puzzles_differ(self):
        a, _ = create_puzzle(10, 256)
        b, _ = create_puzzle(10, 256)
        self.assertNotEqual(a.modulus, b.modulus)
        self.assertNotEqual(a.base, b.base)


class GenerationTests(unittest.TestCase):
    def test_create_puzzle_rejects_bad_parameters(self):
        for bits, squarings in [(33, 10), (8, 10), (0, 10), (-2, 10), (64, -1)]:
            with self.subTest(bits=bits, squarings=squarings):
                with self.assertRaises(ValueError):
                    create_puzzle(squarings, modulus_bits=bits)

    def test_generate_instant_v2(self):
        from password_generator import create_password_with_keys
        from password_recovery import compute_from_keys
        from utils import parse_keys

        with mock.patch("config.calibrate_squarings", return_value=1000):
            pw, keys_json = create_password_with_keys(verbose=False)
        keys = parse_keys(keys_json)
        self.assertEqual(keys["version"], 2)
        self.assertEqual(keys["squarings"], 1000)
        for secret in ("p", "q", "phi"):
            self.assertNotIn(secret, keys)
        self.assertEqual(compute_from_keys(keys), pw)


if __name__ == "__main__":
    unittest.main()
