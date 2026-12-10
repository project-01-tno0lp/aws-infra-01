import unittest
from pathlib import Path

from check_workflows import check_job_lists, check_workflow, load_allowlist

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


def rules(text, name="other.yml", allowlist=frozenset(), skippable=None, required_jobs=None):
    kwargs = {}
    if skippable is not None:
        kwargs["skippable"] = skippable
    if required_jobs is not None:
        kwargs["required_jobs"] = required_jobs
    return [f.rule for f in check_workflow(name, text, set(allowlist), **kwargs)]


AGGREGATOR = (
    "  required:\n    if: always()\n    needs: [build, notice]\n    runs-on: ubuntu-24.04\n"
    "    timeout-minutes: 5\n    steps:\n      - run: echo ok\n"
)
NOTICE = (
    "  notice:\n    if: github.event_name == 'pull_request'\n    runs-on: ubuntu-24.04\n"
    "    timeout-minutes: 5\n    steps:\n      - run: echo ok\n"
)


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

    def test_skippable_job_with_if_passes(self):
        findings = rules(BASE + NOTICE + AGGREGATOR, name="ci.yml", skippable={("ci.yml", "notice")})
        self.assertNotIn("WF013", findings)

    def test_unlisted_job_with_if_fails(self):
        self.assertIn("WF013", rules(BASE + NOTICE + AGGREGATOR, name="ci.yml", skippable=set()))
        # 一覧はワークフロー名との組で見る(別のワークフローの同じ名前のジョブでは通らない)。
        other = {("security-lint.yml", "notice")}
        self.assertIn("WF013", rules(BASE + NOTICE + AGGREGATOR, name="ci.yml", skippable=other))
        if_false = BASE.replace("    runs-on: ubuntu-24.04\n", "    if: false\n    runs-on: ubuntu-24.04\n", 1)
        self.assertIn("WF013", rules(if_false + NOTICE + AGGREGATOR, name="ci.yml", skippable={("ci.yml", "notice")}))

    def test_aggregator_if_is_not_wf013(self):
        aggregator = AGGREGATOR.replace("needs: [build, notice]", "needs: [build]")
        self.assertNotIn("WF013", rules(BASE + aggregator, name="ci.yml", skippable=set()))

    def test_if_on_non_required_workflow_is_not_wf013(self):
        self.assertNotIn("WF013", rules(BASE + NOTICE, name="other.yml", skippable=set()))

    def test_stale_skippable_job_fails(self):
        aggregator = AGGREGATOR.replace("needs: [build, notice]", "needs: [build]")
        self.assertIn("WF013", rules(BASE + aggregator, name="ci.yml", skippable={("ci.yml", "notice")}))
        self.assertIn("WF013", rules(BASE + aggregator, name="ci.yml", skippable={("ci.yml", "required")}))

    def test_skippable_list_workflows(self):
        both = {"ci.yml", "security-lint.yml"}
        self.assertEqual(check_job_lists(both, {("ci.yml", "notice")}, set()), [])
        missing = check_job_lists({"security-lint.yml"}, {("ci.yml", "notice")}, set())
        self.assertEqual([f.rule for f in missing], ["WF013"])
        not_required = check_job_lists({"ci.yml", "other.yml"}, {("other.yml", "notice")}, set())
        self.assertEqual([f.rule for f in not_required], ["WF013"])

    def test_required_list_workflows(self):
        both = {"ci.yml", "security-lint.yml"}
        self.assertEqual(check_job_lists(both, set(), {("ci.yml", "build")}), [])
        missing = check_job_lists({"security-lint.yml"}, set(), {("ci.yml", "build")})
        self.assertEqual([f.rule for f in missing], ["WF015"])
        not_required = check_job_lists({"ci.yml", "other.yml"}, set(), {("other.yml", "build")})
        self.assertEqual([f.rule for f in not_required], ["WF015"])

    def test_repository_job_lists_pass(self):
        names = {path.name for path in (REPO_ROOT / ".github" / "workflows").glob("*.yml")}
        self.assertEqual([str(f) for f in check_job_lists(names)], [])

    def test_step_if_fails(self):
        step_if = BASE.replace("      - run: echo ok\n", "      - run: echo ok\n        if: false\n")
        aggregator = AGGREGATOR.replace("needs: [build, notice]", "needs: [build]")
        self.assertIn("WF014", rules(step_if + aggregator, name="ci.yml", skippable=set(), required_jobs=set()))
        # 集約のジョブのステップも対象にする。
        agg_step_if = aggregator.replace("      - run: echo ok\n", "      - if: false\n        run: echo ok\n")
        self.assertIn("WF014", rules(BASE + agg_step_if, name="ci.yml", skippable=set(), required_jobs=set()))
        # 必須でないワークフローは対象外。
        self.assertNotIn("WF014", rules(step_if, name="other.yml"))

    def test_continue_on_error_fails(self):
        aggregator = AGGREGATOR.replace("needs: [build, notice]", "needs: [build]")
        for value in ("true", "false"):
            with self.subTest(value=value):
                job_level = BASE.replace(
                    "    timeout-minutes: 5\n", f"    timeout-minutes: 5\n    continue-on-error: {value}\n", 1
                )
                self.assertIn(
                    "WF014", rules(job_level + aggregator, name="ci.yml", skippable=set(), required_jobs=set())
                )
                step_level = BASE.replace("      - run: echo ok\n", f"      - run: echo ok\n        continue-on-error: {value}\n")
                self.assertIn(
                    "WF014", rules(step_level + aggregator, name="ci.yml", skippable=set(), required_jobs=set())
                )
        self.assertNotIn("WF014", rules(BASE + aggregator, name="ci.yml", skippable=set(), required_jobs=set()))

    def test_required_job_missing_fails(self):
        aggregator = AGGREGATOR.replace("needs: [build, notice]", "needs: [build]")
        present = rules(BASE + aggregator, name="ci.yml", skippable=set(), required_jobs={("ci.yml", "build")})
        self.assertNotIn("WF015", present)
        missing = {("ci.yml", "build"), ("ci.yml", "gitleaks")}
        self.assertIn("WF015", rules(BASE + aggregator, name="ci.yml", skippable=set(), required_jobs=missing))
        listed_aggregator = {("ci.yml", "build"), ("ci.yml", "required")}
        self.assertIn("WF015", rules(BASE + aggregator, name="ci.yml", skippable=set(), required_jobs=listed_aggregator))
        # 別のワークフローの一覧の行は対象外。
        other = {("ci.yml", "build"), ("security-lint.yml", "gitleaks")}
        self.assertNotIn("WF015", rules(BASE + aggregator, name="ci.yml", skippable=set(), required_jobs=other))

    def test_unlisted_job_fails_wf015(self):
        aggregator = AGGREGATOR.replace("needs: [build, notice]", "needs: [build]")
        # 一覧に載せ忘れたジョブ(集約のジョブは除く)。
        self.assertIn("WF015", rules(BASE + aggregator, name="ci.yml", skippable=set(), required_jobs=set()))
        # 別のワークフローの同じ名前の行では通らない。
        other = {("security-lint.yml", "build")}
        self.assertIn("WF015", rules(BASE + aggregator, name="ci.yml", skippable=set(), required_jobs=other))
        # 集約のジョブは載せなくてよい。
        findings = check_workflow("ci.yml", BASE + aggregator, set(), skippable=set(), required_jobs={("ci.yml", "build")})
        self.assertEqual([f.rule for f in findings if f.rule == "WF015"], [])
        # 必須でないワークフローは対象外。
        self.assertNotIn("WF015", rules(BASE, name="other.yml", required_jobs=set()))

    def test_repository_workflows_pass(self):
        allowlist = load_allowlist(REPO_ROOT / ".github" / "permissions-allowlist.yaml")
        for path in sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml")):
            with self.subTest(path=path.name):
                findings = check_workflow(path.name, path.read_text(encoding="utf-8"), allowlist)
                self.assertEqual([str(f) for f in findings], [])


if __name__ == "__main__":
    unittest.main()
