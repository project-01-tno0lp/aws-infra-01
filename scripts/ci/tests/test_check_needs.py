import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest import mock

from check_needs import evaluate, main
from skippable_jobs import REQUIRED_JOBS, SKIPPABLE_JOBS, required_jobs, skippable_jobs


class CheckNeedsTest(unittest.TestCase):
    def test_success_passes(self):
        ok, _ = evaluate({"a": {"result": "success"}, "b": {"result": "success"}})
        self.assertTrue(ok)

    def test_listed_skipped_passes(self):
        ok, _ = evaluate({"a": {"result": "success"}, "b": {"result": "skipped"}}, {"b"})
        self.assertTrue(ok)

    def test_unlisted_skipped_fails(self):
        ok, lines = evaluate({"a": {"result": "success"}, "b": {"result": "skipped"}}, {"a"})
        self.assertFalse(ok)
        self.assertIn("一覧にない", "\n".join(lines))
        ok, _ = evaluate({"b": {"result": "skipped"}})
        self.assertFalse(ok)

    def test_failure_or_cancelled_fail(self):
        for result in ("failure", "cancelled", "unknown"):
            with self.subTest(result=result):
                # 一覧にあるジョブでも、skipped 以外の失敗は通さない。
                ok, _ = evaluate({"a": {"result": "success"}, "b": {"result": result}}, {"b"})
                self.assertFalse(ok)

    def test_empty_needs_fail(self):
        ok, _ = evaluate({}, {"a"})
        self.assertFalse(ok)

    def test_missing_required_job_fails(self):
        ok, lines = evaluate({"a": {"result": "success"}}, set(), {"a", "b"})
        self.assertFalse(ok)
        self.assertIn("b: なし", "\n".join(lines))
        ok, _ = evaluate({"a": {"result": "success"}, "b": {"result": "success"}}, set(), {"a", "b"})
        self.assertTrue(ok)


class SkippableJobsTest(unittest.TestCase):
    def test_lookup_by_workflow(self):
        self.assertEqual(skippable_jobs("ci.yml"), {"doc-review-notice"})
        self.assertEqual(skippable_jobs("security-lint.yml"), set())
        self.assertEqual(skippable_jobs("unknown.yml"), set())

    def test_list_is_pairs(self):
        for entry in SKIPPABLE_JOBS | REQUIRED_JOBS:
            with self.subTest(entry=entry):
                self.assertEqual(len(entry), 2)

    def test_required_lookup_by_workflow(self):
        self.assertEqual(required_jobs("security-lint.yml"), {"gitleaks", "actionlint", "zizmor", "workflow-policy"})
        self.assertIn("doc-review-notice", required_jobs("ci.yml"))
        self.assertNotIn("required", required_jobs("ci.yml"))
        self.assertEqual(required_jobs("unknown.yml"), set())


def all_success(workflow):
    return {job: {"result": "success"} for job in required_jobs(workflow)}


class MainTest(unittest.TestCase):
    def run_main(self, workflow, needs):
        with mock.patch.dict(os.environ, {"NEEDS_JSON": json.dumps(needs)}), redirect_stdout(io.StringIO()):
            return main(["--workflow", workflow])

    def test_all_success_passes(self):
        for workflow in ("ci.yml", "security-lint.yml"):
            with self.subTest(workflow=workflow):
                self.assertEqual(self.run_main(workflow, all_success(workflow)), 0)

    def test_doc_review_notice_skip_in_ci(self):
        needs = all_success("ci.yml")
        needs["doc-review-notice"] = {"result": "skipped"}
        self.assertEqual(self.run_main("ci.yml", needs), 0)

    def test_skip_allowed_only_in_its_workflow(self):
        needs = all_success("security-lint.yml")
        needs["doc-review-notice"] = {"result": "skipped"}
        self.assertEqual(self.run_main("security-lint.yml", needs), 1)

    def test_gitleaks_skip_fails(self):
        needs = all_success("security-lint.yml")
        needs["gitleaks"] = {"result": "skipped"}
        self.assertEqual(self.run_main("security-lint.yml", needs), 1)

    def test_gitleaks_missing_from_needs_fails(self):
        needs = all_success("security-lint.yml")
        del needs["gitleaks"]
        self.assertEqual(self.run_main("security-lint.yml", needs), 1)

    def test_unknown_workflow_fails(self):
        for workflow in ("ci.yaml", "security_lint.yml", "other.yml"):
            with self.subTest(workflow=workflow):
                with mock.patch("sys.stderr", io.StringIO()) as err:
                    self.assertEqual(self.run_main(workflow, all_success("ci.yml")), 1)
                self.assertIn("必須のワークフローでない", err.getvalue())

    def test_workflow_argument_required(self):
        with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit):
                main([])


if __name__ == "__main__":
    unittest.main()
