"""The content round-trip test (PT-064): every edit of the round-trip record run once on the model of a gdoc, both
directions, by tests/roundtrip/misses.py `run_all`, and held to the page tests/test-misses.md and the list beside it,
tests/roundtrip/missed.json. It fails on a loss (`losses`: a silent miss not listed under its Detail line, an edit not
run for a reason it is not listed under, `footer wrong`, an edit that could not be judged) and on a page or a list
that is not the generator's output. No Google call; md2gdoc runs on a config
folder of its own, as `misses.py` runs it, so the real config file's options change no verdict."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")) if p not in sys.path]

import misses as M  # noqa: E402


class Content(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": tmp.name + "/config"})
        env.start()
        cls.addClassCleanup(env.stop)
        cls.rows = M.run_all()
        cls.page = M.PAGE.read_text(encoding="utf-8")
        cls.listed = M.MISSED.read_text(encoding="utf-8")

    def test_no_content_lost(self):
        lost = M.losses(self.rows, json.loads(self.listed))
        self.assertEqual(lost, [], "\n".join(["loss: " + x for x in lost]))

    def test_the_page_is_the_generator_s_output(self):
        said = f"tests/test-misses.md or tests/roundtrip/missed.json {M.OUT_OF_DATE}"
        self.assertEqual(M.new_stops(self.rows), [], f"a new kind of stop: {said}")
        self.assertEqual(M.page(self.rows, self.page), self.page, said)
        self.assertEqual(M.missed_text(self.rows), self.listed, said)


if __name__ == "__main__":
    unittest.main()
