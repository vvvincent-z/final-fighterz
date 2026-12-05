"""Opt-in offline checks against the actual pinned download dependency."""
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(os.environ.get('EXAM_REVIEW_TEST_BACKEND'), 'pinned upstream contract checks are opt-in')
class UpstreamContractTests(unittest.TestCase):
    def test_actual_upstream_contract_in_an_isolated_process(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, '-X', 'utf8', '-B', str(root / 'scripts' / 'check_upstream_contract.py'),
             '--backend-dir', os.environ['EXAM_REVIEW_TEST_BACKEND']],
            capture_output=True, text=True, encoding='utf-8', timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
