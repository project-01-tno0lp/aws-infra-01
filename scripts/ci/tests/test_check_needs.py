import unittest

from check_needs import evaluate


class CheckNeedsTest(unittest.TestCase):
    def test_success_and_skipped_pass(self):
        ok, _ = evaluate({"a": {"result": "success"}, "b": {"result": "skipped"}})
        self.assertTrue(ok)

    def test_failure_or_cancelled_fail(self):
        for result in ("failure", "cancelled"):
            with self.subTest(result=result):
                ok, _ = evaluate({"a": {"result": "success"}, "b": {"result": result}})
                self.assertFalse(ok)

    def test_empty_needs_fail(self):
        ok, _ = evaluate({})
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
