"""必須のワークフローの、ジョブの一覧(基本設計書 5.2.1、FR-OPS-003、NFR-SEC-013)。

- SKIPPABLE_JOBS(スキップしてよいジョブ):集約のジョブ(check_needs.py)は、ここにあるジョブの
  skipped だけを成功として扱う。check_workflows.py の WF013 は、ここにないジョブがジョブ単位の if: を
  持つことと、ここにあるのに存在しないジョブを失敗にする。
- REQUIRED_JOBS(必ずあるべきジョブ):集約のジョブ以外のすべてのジョブ。check_workflows.py の WF015 は、
  ここにあるジョブがワークフローにないことを、check_needs.py は NEEDS_JSON にないことを失敗にする。

基本設計書 5.2.1・5.11.3 は「スキップしたジョブは必須ステータスチェックを満たす」としているが、
それより厳しく、一覧にあるジョブのスキップだけを認める(運用者の決定。2026-12-10)。

一覧をワークフローの側に置かないのは、書き換えを防ぐためではなく、`scripts/ci/` の変更として
レビューの対象にするためである(docs/detailed-design/cicd.md 2章の限界)。
if: でスキップするジョブや、新しい検査のジョブを加えるときは、同じ PR でここにも載せる。
"""

from __future__ import annotations

# 必須ステータスチェックを出すワークフロー。ワークフロー単位の paths を付けると、
# 対象外の PR でチェックが報告されずにマージが止まるため、付けない(5.2.1)。
# 値は、そのワークフローの集約のジョブの ID。check_workflows.py と check_needs.py の両方が読むため、
# どちらからも参照される、ほかを読まないこのファイルに置く(循環の参照を避けるため)。
REQUIRED_WORKFLOWS = {"ci.yml": "required", "security-lint.yml": "security-required"}

# (ワークフローのファイル名, ジョブの ID)
SKIPPABLE_JOBS: frozenset[tuple[str, str]] = frozenset(
    {
        # PR の説明の欄を見るため、push ではスキップする(CON-019)。
        ("ci.yml", "doc-review-notice"),
    }
)

# (ワークフローのファイル名, ジョブの ID)。集約のジョブは載せない。
REQUIRED_JOBS: frozenset[tuple[str, str]] = frozenset(
    {
        ("ci.yml", "repo-hygiene"),
        ("ci.yml", "ci-scripts-test"),
        ("ci.yml", "instructions-sync"),
        ("ci.yml", "id-format"),
        ("ci.yml", "adr-format"),
        ("ci.yml", "terraform-check"),
        ("ci.yml", "operator-values"),
        ("ci.yml", "doc-review-notice"),
        ("ci.yml", "devcontainer-build"),
        ("security-lint.yml", "gitleaks"),
        ("security-lint.yml", "actionlint"),
        ("security-lint.yml", "zizmor"),
        ("security-lint.yml", "workflow-policy"),
    }
)


def skippable_jobs(workflow: str) -> set[str]:
    """ワークフローのファイル名に対し、スキップしてよいジョブの ID の集合を返す。"""
    return {job for name, job in SKIPPABLE_JOBS if name == workflow}


def required_jobs(workflow: str) -> set[str]:
    """ワークフローのファイル名に対し、必ずあるべきジョブの ID の集合を返す。"""
    return {job for name, job in REQUIRED_JOBS if name == workflow}
