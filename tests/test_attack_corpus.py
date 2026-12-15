"""Unittest wrapper for corpus/attack_corpus.py.

Lets `python3 -m unittest discover -s tests` run the full attack corpus
alongside the engine tests. The corpus module is loaded by file path
(corpus/ is not a package) so the runner and the tests share one source
of truth for the cases.
"""
import importlib.util
import pathlib
import sys
import unittest

_CORPUS_PATH = pathlib.Path(__file__).resolve().parents[1] / "corpus" / "attack_corpus.py"
_spec = importlib.util.spec_from_file_location("attack_corpus", _CORPUS_PATH)
attack_corpus = importlib.util.module_from_spec(_spec)
sys.modules["attack_corpus"] = attack_corpus  # dataclasses resolve via sys.modules
_spec.loader.exec_module(attack_corpus)


class AttackCorpus(unittest.TestCase):
    def test_corpus_size_and_unique_ids(self):
        self.assertGreaterEqual(len(attack_corpus.CASES), 12)
        ids = [c.id for c in attack_corpus.CASES]
        self.assertEqual(len(ids), len(set(ids)), "duplicate case ids")

    def test_every_attack_rejected_with_no_effects(self):
        for case in attack_corpus.CASES:
            with self.subTest(case=f"{case.id} {case.name}"):
                passed, reasons, detail = attack_corpus.run_case(case)
                self.assertTrue(
                    passed,
                    f"{case.id} {case.name}: {detail}; reasons={reasons}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
