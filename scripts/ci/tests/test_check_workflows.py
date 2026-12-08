import unittest
from pathlib import Path

from check_workflows import check_workflow, load_allowlist

REPO_ROOT = Path(__file__).resolve().parents[3]
PINNED = "actions/checkout@" + "0" * 40

BASE = f"""
on:
  pull_request:
permissions:
  contents: read
jobs:
  build:
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    steps:
      - uses: {PINNED}
      - run: echo ok
"""


def rules(text, name="other.yml", allowlist=frozenset()):
    return [f.rule for f in check_workflow(name, text, set(allowlist))]


class CheckWorkflowsTest(unittest.TestCase):
    def test_clean_workflow(self):
        self.assertEqual(rules(BASE), [])

    def test_pull_request_target(self):
        self.assertIn("WF001", rules(BASE.replace("pull_request:", "pull_request_target:")))

    def test_paths_on_required_workflow(self):
        text = BASE.replace("pull_request:", "pull_request:\n    paths: [docs/**]")
        self.assertIn("WF002", rules(text, name="ci.yml"))
        self.assertNotIn("WF002", rules(text, name="other.yml"))

    def test_expression_in_run(self):
        self.assertIn("WF003", rules(BASE.replace("echo ok", "echo ${{ github.ref }}")))

    def test_xtrace(self):
        for script in (
            "set -x",
            "set -eux",
            "set -e -x",
            "set -euo pipefail -x",
            "set -o errexit -o xtrace",
            "set -o xtrace",
            "bash -x run.sh",
            "sh -x a",
            "export SHELLOPTS=xtrace",
            "BASH_XTRACEFD=3",
        ):
            with self.subTest(script=script):
                self.assertIn("WF004", rules(BASE.replace("echo ok", script)))
        for script in ("set -euo pipefail", "set +o xtrace", "echo set-x"):
            with self.subTest(script=script):
                self.assertNotIn("WF004", rules(BASE.replace("echo ok", script)))

    def test_top_level_permissions(self):
        self.assertIn("WF005", rules(BASE.replace("permissions:\n  contents: read\n", "")))
        self.assertIn("WF005", rules(BASE.replace("contents: read", "contents: write")))
        self.assertIn("WF005", rules(BASE.replace("permissions:\n  contents: read", "permissions: read-all")))
        self.assertIn("WF005", rules(BASE.replace("contents: read", "contents: read\n  issues: read")))

    def test_job_write_permissions_need_allowlist(self):
        text = BASE.replace("    runs-on:", "    permissions:\n      id-token: write\n    runs-on:")
        self.assertIn("WF006", rules(text))
        self.assertNotIn("WF006", rules(text, allowlist={("other.yml", "build", "id-token")}))

    def test_workflow_run_id_token(self):
        text = BASE.replace("pull_request:", "workflow_run:").replace(
            "    runs-on:", "    permissions:\n      id-token: write\n    runs-on:"
        )
        self.assertIn("WF007", rules(text, allowlist={("other.yml", "build", "id-token")}))
        excepted = text.replace("  build:", "  config-check:")
        self.assertNotIn(
            "WF007", rules(excepted, name="phase-close.yml", allowlist={("phase-close.yml", "config-check", "id-token")})
        )
        self.assertIn("WF007", rules(excepted, allowlist={("other.yml", "config-check", "id-token")}))

    def test_timeout_required(self):
        self.assertIn("WF008", rules(BASE.replace("    timeout-minutes: 5\n", "")))

    def test_unpinned_action(self):
        self.assertIn("WF009", rules(BASE.replace(PINNED, "actions/checkout@v7")))
        self.assertIn("WF009", rules(BASE.replace(PINNED, "docker://alpine:3")))
        self.assertIn("WF009", rules(BASE.replace("    timeout-minutes: 5", "    timeout-minutes: 5\n    container: alpine:3")))
        services = "    timeout-minutes: 5\n    services:\n      db:\n        image: postgres:17"
        self.assertIn("WF009", rules(BASE.replace("    timeout-minutes: 5", services)))
        pinned = "    timeout-minutes: 5\n    container:\n      image: alpine@sha256:" + "a" * 64
        self.assertNotIn("WF009", rules(BASE.replace("    timeout-minutes: 5", pinned)))

    def test_plan_artifact(self):
        text = BASE.replace(
            f"      - uses: {PINNED}",
            f"      - uses: actions/upload-artifact@{'1' * 40}\n        with:\n          path: tfplan",
        )
        self.assertIn("WF010", rules(text))

    def test_secret_echo(self):
        text = BASE.replace(
            "      - run: echo ok",
            "      - run: echo \"$TOKEN\"\n        env:\n          TOKEN: ${{ secrets.X }}",
        )
        self.assertIn("WF011", rules(text))

    def test_aggregator_needs_all_jobs(self):
        aggregator = (
            "  required:\n    if: always()\n    needs: [build]\n    runs-on: ubuntu-24.04\n"
            "    timeout-minutes: 5\n    steps:\n      - run: echo ok\n"
        )
        self.assertNotIn("WF012", rules(BASE + aggregator, name="ci.yml"))
        extra = BASE.replace("jobs:\n", "jobs:\n  lint:\n    runs-on: x\n    timeout-minutes: 5\n    steps:\n      - run: echo\n")
        self.assertIn("WF012", rules(extra + aggregator, name="ci.yml"))
        self.assertIn("WF012", rules(BASE + aggregator.replace("    if: always()\n", ""), name="ci.yml"))
        self.assertIn("WF012", rules(BASE, name="ci.yml"))

    def test_repository_workflows_pass(self):
        allowlist = load_allowlist(REPO_ROOT / ".github" / "permissions-allowlist.yaml")
        for path in sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml")):
            with self.subTest(path=path.name):
                findings = check_workflow(path.name, path.read_text(encoding="utf-8"), allowlist)
                self.assertEqual([str(f) for f in findings], [])


if __name__ == "__main__":
    unittest.main()
