"""docs/limits.md is what tests/roundtrip/limits.py gives today: each item of the page in the class the model of a gdoc
puts it in, offline. A change to md2gdoc that moves an item fails here until the page is written again with
`python3 tests/roundtrip/limits.py --write`."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")) if p not in sys.path]

import limits  # noqa: E402


class PageIsCurrent(unittest.TestCase):
    def test_page_is_the_run(self):
        want = limits.page(limits.results())
        self.assertEqual(limits.PAGE.read_text(encoding="utf-8"), want,
                         "docs/limits.md is not what the run gives: `python3 tests/roundtrip/limits.py --write`")

    def test_lines_fit(self):
        long = [x for x in limits.PAGE.read_text(encoding="utf-8").split("\n") if len(x) > limits.WIDTH]
        self.assertEqual(long, [])


if __name__ == "__main__":
    unittest.main()
