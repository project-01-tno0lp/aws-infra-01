"""ワークフローの独自の検査(基本設計書 5.2.1・5.9.4・8.7 の P-3・P-8、要件定義書 NFR-SEC-013・014、NFR-OPS-005)。

actionlint・zizmor で見つけられない、このプロジェクトの規則を確かめる。規則の一覧は
docs/detailed-design/cicd.md の「独自のワークフローの検査」に置き、ここと一致させる。

使い方: python3 scripts/ci/check_workflows.py [--workflows DIR] [--allowlist FILE]
違反があれば、1件ごとに1行を出力して終了コード1で終わる。
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mini_yaml import UnsupportedYaml, loads  # noqa: E402

# 必須ステータスチェックを出すワークフロー。ワークフロー単位の paths を付けると、
# 対象外の PR でチェックが報告されずにマージが止まるため、付けない(5.2.1)。
# 値は、そのワークフローの集約のジョブの ID。
REQUIRED_WORKFLOWS = {"ci.yml": "required", "security-lint.yml": "security-required"}

# workflow_run のワークフローで id-token: write を例外として認めるジョブ(NFR-SEC-014(4))。
# phase-close が設定値の検査(config-check)を呼ぶジョブだけとする(8.3.2)。
WORKFLOW_RUN_ID_TOKEN_EXCEPTIONS = {("phase-close.yml", "config-check")}

SHA_PINNED_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$")
SET_COMMAND_RE = re.compile(r"(?:^|[\s;&|(])set\s+([^;&|\n]*)")
SHELL_XTRACE_RE = re.compile(r"(?:^|[\s;&|(/])(?:ba|z|da)?sh\s+(?:-[A-Za-z]*x|-o\s+xtrace)")
XTRACE_ENV_RE = re.compile(r"\b(?:SHELLOPTS|BASH_XTRACEFD)\b")
FORBIDDEN_ARTIFACT_RE = re.compile(r"(?:tfplan|\.tfstate|plan\.json|terraform\.tfstate)", re.IGNORECASE)
SECRET_EXPR_RE = re.compile(r"\$\{\{\s*secrets\.")


@dataclass(frozen=True)
class Finding:
    workflow: str
    rule: str
    message: str

    def __str__(self) -> str:
        return f"{self.workflow}: {self.rule}: {self.message}"


def load_allowlist(path: Path) -> set[tuple[str, str, str]]:
    data = loads(path.read_text(encoding="utf-8")) or {}
    entries = data.get("allow") or []
    allowed = set()
    for entry in entries:
        allowed.add((entry["workflow"], entry["job"], entry["permission"]))
    return allowed


def _triggers(workflow: dict) -> dict:
    on = workflow.get("on")
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return {name: None for name in on}
    if isinstance(on, dict):
        return on
    return {}


def _write_permissions(permissions: object) -> list[str]:
    """write を要求している権限の名前を返す。`write-all` は `*` として返す。"""
    if permissions is None:
        return []
    if isinstance(permissions, str):
        return ["*"] if permissions == "write-all" else []
    if isinstance(permissions, dict):
        return sorted(name for name, level in permissions.items() if level == "write")
    return ["*"]


def uses_xtrace(script: str) -> bool:
    """set のオプションの並びのどこかに x(xtrace)があるか、シェルを -x で起動しているかを返す。"""
    for match in SET_COMMAND_RE.finditer(script):
        tokens = match.group(1).split()
        for index, token in enumerate(tokens):
            if token.startswith("-") and not token.startswith("--") and "x" in token[1:]:
                return True
            if token == "-o" and index + 1 < len(tokens) and tokens[index + 1] == "xtrace":
                return True
    return bool(SHELL_XTRACE_RE.search(script) or XTRACE_ENV_RE.search(script))


def _secret_env_names(*env_maps: object) -> set[str]:
    names = set()
    for env in env_maps:
        if isinstance(env, dict):
            for name, value in env.items():
                if isinstance(value, str) and SECRET_EXPR_RE.search(value):
                    names.add(name)
    return names


def check_workflow(name: str, text: str, allowlist: set[tuple[str, str, str]]) -> list[Finding]:
    findings: list[Finding] = []

    def add(rule: str, message: str) -> None:
        findings.append(Finding(name, rule, message))

    try:
        workflow = loads(text)
    except UnsupportedYaml as error:
        add("WF000", f"読み取れない書き方がある({error})")
        return findings
    if not isinstance(workflow, dict):
        add("WF000", "ワークフローの最上位がマッピングでない")
        return findings

    triggers = _triggers(workflow)
    if "pull_request_target" in triggers:
        add("WF001", "pull_request_target は使わない(NFR-SEC-014(5))")
    if name in REQUIRED_WORKFLOWS:
        for trigger, config in triggers.items():
            if isinstance(config, dict) and ({"paths", "paths-ignore"} & set(config)):
                add("WF002", f"必須のワークフローの {trigger} にワークフロー単位の paths がある(5.2.1)")

    if "permissions" not in workflow:
        add("WF005", "ワークフローの最上位に permissions: がない(既定は contents: read。NFR-SEC-013(3))")
    elif workflow["permissions"] not in ({"contents": "read"}, {}):
        add("WF005", "ワークフローの最上位の permissions: は contents: read(または {})だけにする")

    is_workflow_run = "workflow_run" in triggers
    workflow_env = workflow.get("env")
    jobs = workflow.get("jobs") or {}
    if not isinstance(jobs, dict):
        add("WF000", "jobs: がマッピングでない")
        return findings

    for job_id, job in jobs.items():
        if not isinstance(job, dict):
            add("WF000", f"ジョブ {job_id} がマッピングでない")
            continue
        for permission in _write_permissions(job.get("permissions")):
            if permission == "*":
                add("WF006", f"ジョブ {job_id} が write-all を要求している")
            elif (name, job_id, permission) not in allowlist:
                add("WF006", f"ジョブ {job_id} の {permission}: write が許可の一覧にない(5.9.4)")
            if (
                is_workflow_run
                and permission == "id-token"
                and (name, job_id) not in WORKFLOW_RUN_ID_TOKEN_EXCEPTIONS
            ):
                add("WF007", f"workflow_run のジョブ {job_id} に id-token: write がある(NFR-SEC-014(4))")

        if "uses" not in job and "timeout-minutes" not in job:
            add("WF008", f"ジョブ {job_id} に timeout-minutes がない")
        if "uses" in job and not str(job["uses"]).startswith("./"):
            if not SHA_PINNED_RE.match(str(job["uses"])):
                add("WF009", f"ジョブ {job_id} の再利用のワークフローが SHA で固定されていない")

        images = []
        container = job.get("container")
        if container is not None:
            images.append(("container", container.get("image") if isinstance(container, dict) else container))
        for service_id, service in (job.get("services") or {}).items():
            images.append((f"services.{service_id}", service.get("image") if isinstance(service, dict) else service))
        for where, image in images:
            if image is not None and "@sha256:" not in str(image):
                add("WF009", f"ジョブ {job_id} の {where} のイメージがダイジェストで固定されていない(NFR-SEC-013(5))")

        job_env = job.get("env")
        for index, step in enumerate(job.get("steps") or [], start=1):
            if not isinstance(step, dict):
                add("WF000", f"ジョブ {job_id} のステップ {index} がマッピングでない")
                continue
            label = f"ジョブ {job_id} のステップ {step.get('name') or index}"
            uses = step.get("uses")
            if uses is not None:
                uses = str(uses)
                if uses.startswith("docker://"):
                    if "@sha256:" not in uses:
                        add("WF009", f"{label} の docker イメージがダイジェストで固定されていない")
                elif not uses.startswith("./") and not SHA_PINNED_RE.match(uses):
                    add("WF009", f"{label} のアクションが完全なコミット SHA で固定されていない(NFR-SEC-013(1))")
                if uses.split("@")[0] == "actions/upload-artifact":
                    path = str((step.get("with") or {}).get("path", ""))
                    if FORBIDDEN_ARTIFACT_RE.search(path):
                        add("WF010", f"{label} が plan・state を Artifact に上げている(8.7 の P-8)")
            shell = str(step.get("shell") or "")
            if re.search(r"(?:^|\s)-[A-Za-z]*x", shell):
                add("WF004", f"{label} の shell に -x がある(NFR-OPS-005)")
            run = step.get("run")
            if run is None:
                continue
            run = str(run)
            if "${{" in run:
                add("WF003", f"{label} の run: の中で ${{{{ }}}} を展開している。env: で渡す(8.7 の P-3)")
            if uses_xtrace(run):
                add("WF004", f"{label} の run: で xtrace(set -x 等)を使っている(NFR-OPS-005)")
            for secret_name in sorted(_secret_env_names(workflow_env, job_env, step.get("env"))):
                if re.search(rf"\b(?:echo|printf)\b[^\n]*\$\{{?{re.escape(secret_name)}\b", run):
                    add("WF011", f"{label} が Secret の値({secret_name})を出力している(NFR-OPS-005)")

    aggregator = REQUIRED_WORKFLOWS.get(name)
    if aggregator is not None:
        if aggregator not in jobs:
            add("WF012", f"集約のジョブ {aggregator} がない(5.2.1)")
        else:
            needs = jobs[aggregator].get("needs") or []
            needs = [needs] if isinstance(needs, str) else list(needs)
            others = sorted(job_id for job_id in jobs if job_id != aggregator)
            if sorted(needs) != others:
                add("WF012", f"集約のジョブ {aggregator} の needs が、ほかのすべてのジョブと一致しない(5.2.1)")
            if str(jobs[aggregator].get("if", "")).strip() != "always()":
                add("WF012", f"集約のジョブ {aggregator} に if: always() がない(5.2.1)")
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workflows", default=".github/workflows", type=Path)
    parser.add_argument("--allowlist", default=".github/permissions-allowlist.yaml", type=Path)
    args = parser.parse_args(argv)

    allowlist = load_allowlist(args.allowlist)
    findings: list[Finding] = []
    files = sorted(list(args.workflows.glob("*.yml")) + list(args.workflows.glob("*.yaml")))
    if not files:
        print(f"ワークフローが見つからない: {args.workflows}", file=sys.stderr)
        return 1
    for path in files:
        findings.extend(check_workflow(path.name, path.read_text(encoding="utf-8"), allowlist))
    for finding in findings:
        print(finding)
    print(f"checked {len(files)} workflow(s), {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
