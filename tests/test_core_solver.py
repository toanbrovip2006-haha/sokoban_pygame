import glob
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sokopy.core import Game, Level, verify_solution  # noqa: E402
from sokopy.generator import generate_level  # noqa: E402
from sokopy.solver import solve  # noqa: E402

LEVELS = sorted(glob.glob(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "levels", "*.txt")))


class CoreTests(unittest.TestCase):
    def test_parse_roundtrip(self):
        lv = Level.from_lines(["  ####", "  #. #", "###$ #", "#  @##", "######"])
        self.assertEqual(lv.validate(), [])
        self.assertEqual(Level.from_lines(lv.to_lines()).to_lines(), lv.to_lines())

    def test_push_undo_redo(self):
        lv = Level.from_lines(["#####", "#@$.#", "#####"])
        g = Game(lv)
        self.assertTrue(g.try_move("r").push)
        self.assertTrue(g.solved)
        g.undo()
        self.assertFalse(g.solved)
        self.assertEqual(g.player, lv.player)
        g.redo()
        self.assertTrue(g.solved)

    def test_blocked_push(self):
        lv = Level.from_lines(["######", "#@$$.#", "######"])
        g = Game(lv)
        self.assertIsNone(g.try_move("r"))

    def test_invalid_open_room(self):
        lv = Level.from_lines(["#@$.", "####"])
        self.assertTrue(lv.validate())


class SolverTests(unittest.TestCase):
    def test_all_levels(self):
        self.assertTrue(LEVELS)
        for f in LEVELS:
            lv = Level.from_file(f)
            r = solve(lv, max_time=30)
            self.assertTrue(r.ok, (f, r.status))
            self.assertTrue(verify_solution(lv, r.solution), f)

    def test_unsolvable(self):
        lv = Level.from_lines(["#####", "#.  #", "#$@ #", "#####"])  # hộp nằm sát tường dưới, đích ở hàng trên
        self.assertEqual(solve(lv).status, "nosol")

    def test_generator_levels_are_solvable(self):
        n = 0
        for seed in range(1, 60):
            lv = generate_level(seed, 8, 7, 2, 30)
            if lv:
                r = solve(lv, max_time=10)
                self.assertTrue(r.ok)
                self.assertTrue(verify_solution(lv, r.solution))
                n += 1
        self.assertGreater(n, 3)


if __name__ == "__main__":
    unittest.main()
