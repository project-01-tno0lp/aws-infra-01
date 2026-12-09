"""指示書の一致の検査(NFR-OPS-008、NFR-SEC-008。基本設計書 7.4)。

- AGENTS.md の「共通安全ルール」の節が、正本 docs/agent-safety-rules.md の目印の間と一致する
- CLAUDE.md が正本を @ で読み込み、履歴コメントの規約を持ち、AGENTS.md を読み込まない
- .claude/settings.json に拒否の一覧と許可の一覧があり、必須の拒否(devcontainer の PAT を
  表示する操作を含む)と必須の確認(.devcontainer/ の編集)を含み、確認を省くモードを無効にし、
  AWS CLI の許可が claude-readonly のプロファイルに限られる
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

BEGIN = "<!-- common-safety-rules:begin -->"
END = "<!-- common-safety-rules:end -->"
IMPORT_LINE = "@docs/agent-safety-rules.md"

# 基本設計書 7.4.3 の拒否の表を具体化した規則(docs/detailed-design/cicd.md 8.2)。
# settings.json から1つでも外すと失敗する。外すときは、この一覧と cicd.md を同じ PR で変える。
REQUIRED_DENY = (
    "Bash(terraform apply *)",
    "Bash(terraform * apply)",
    "Bash(terraform * apply *)",
    "Bash(terraform destroy *)",
    "Bash(terraform * destroy)",
    "Bash(terraform * destroy *)",
    "Bash(terraform import *)",
    "Bash(terraform * import)",
    "Bash(terraform * import *)",
    "Bash(terraform state *)",
    "Bash(terraform * state *)",
    "Bash(terraform taint *)",
    "Bash(terraform * taint *)",
    "Bash(terraform untaint *)",
    "Bash(terraform * untaint *)",
    "Bash(terraform force-unlock *)",
    "Bash(terraform * force-unlock *)",
    "Bash(terraform refresh *)",
    "Bash(terraform * refresh)",
    "Bash(terraform * refresh *)",
    "Bash(terraform workspace *)",
    "Bash(terraform * workspace *)",
    "Bash(terraform * -migrate-state*)",
    "Bash(terraform * -force-copy*)",
    "Bash(git push --force*)",
    "Bash(git push -f)",
    "Bash(git push -f *)",
    "Bash(git push * --force*)",
    "Bash(git push * -f)",
    "Bash(git push * -f *)",
    "Bash(git push * +*)",
    "Bash(git push --mirror*)",
    "Bash(git push * --mirror*)",
    "Bash(git push --all*)",
    "Bash(git push * --all*)",
    "Bash(git push * main)",
    "Bash(git push * main *)",
    "Bash(git push *:main)",
    "Bash(git push *:main *)",
    "Bash(git push * refs/heads/main)",
    "Bash(git push * refs/heads/main *)",
    "Bash(git push *:refs/heads/main)",
    "Bash(git push *:refs/heads/main *)",
    "Bash(git * push --force*)",
    "Bash(git * push * --force*)",
    "Bash(git * push -f *)",
    "Bash(git * push * -f *)",
    "Bash(git * push --mirror*)",
    "Bash(git * push --all*)",
    "Bash(git * push * main)",
    "Bash(git * push * main *)",
    "Bash(git * push *:main)",
    "Bash(git * push *:main *)",
    "Bash(gh pr merge *)",
    "Bash(gh pr review *)",
    "Bash(gh api *merge*)",
    "Bash(gh api *reviews*)",
    "Bash(gh api *pending_deployments*)",
    "Bash(gh api graphql*)",
    "Bash(aws * --profile*)",
    "Bash(aws --profile=*)",
    "Bash(aws configure *)",
    "Bash(export AWS_*)",
    "Bash(env *AWS_*)",
    "Read(**/.env)",
    "Read(**/.env.*)",
    "Read(**/*.tfstate)",
    "Read(**/*.tfstate.*)",
    "Read(**/backend.hcl)",
    "Read(**/*.local.tfvars)",
    "Read(**/*.tfplan)",
    "Read(~/.aws/config)",
    "Read(~/.aws/credentials)",
    "Read(~/.aws/sso/cache/**)",
    "Read(~/.aws/cli/cache/**)",
    "Read(~/.config/gh/hosts.yml)",
    "Edit(/test-results/runs/**)",
    "Edit(/test-results/*.results.md)",
    "Edit(/test-results/*.eval.md)",
)
# devcontainer の PAT を表示する操作(docs/detailed-design/devcontainer.md 4章、cicd.md 8.2)。
CREDENTIAL_DENY = (
    "Read(~/.config/gh/**)",
    "Bash(gh auth token)",
    "Bash(gh auth token *)",
    "Bash(gh auth status *--show-token*)",
    "Bash(gh auth status *-t)",
    "Bash(gh auth status *-t *)",
    "Bash(*gh auth git-credential*)",
    "Bash(git credential *)",
    "Bash(*hosts.yml*)",
    "Bash(*.config/gh/*)",
)
# 拒否ではなく確認に回すもの。.devcontainer/ は版の更新の PR を作れるよう、拒否にしない(cicd.md 8.2)。
REQUIRED_ASK = ("Edit(/.devcontainer/**)",)
# 基本設計書 5.4.2(deny-data-read)と 5.4.1(Claude 確認用 Role だけの拒否)が IAM で拒否する、
# データの中身を読む操作に当たる AWS CLI の操作。許可の get-* より拒否が優先される。
# 操作名を語として比べる(get-object を get-object* にすると get-object-tagging 等も止まるため)。
DATA_READ_OPERATIONS = (
    ("secretsmanager", "get-secret-value"),
    ("secretsmanager", "batch-get-secret-value"),
    ("s3api", "get-object"),
    ("s3api", "select-object-content"),
    ("s3", "cp"),
    ("s3", "sync"),
    ("s3", "presign"),
    ("kms", "decrypt"),
    ("logs", "get-log-events"),
    ("logs", "filter-log-events"),
    ("logs", "start-query"),
    ("logs", "get-query-results"),
    ("logs", "get-log-record"),
    ("logs", "start-live-tail"),
    ("logs", "tail"),
    ("stepfunctions", "get-execution-history"),
    ("stepfunctions", "describe-execution"),
    ("dynamodb", "get-item"),
    ("dynamodb", "batch-get-item"),
    ("dynamodb", "query"),
    ("dynamodb", "scan"),
    ("dynamodb", "execute-statement"),
    ("dynamodb", "batch-execute-statement"),
    ("dynamodbstreams", "get-records"),
    ("cloudtrail", "lookup-events"),
    ("ec2", "get-managed-prefix-list-entries"),
    ("ec2", "get-console-output"),
    ("ec2", "get-console-screenshot"),
    ("ec2", "get-password-data"),
    ("rds", "download-db-log-file-portion"),
    ("sns", "list-subscriptions"),
    ("sns", "list-subscriptions-by-topic"),
    ("sns", "get-subscription-attributes"),
    ("route53domains", "get-domain-detail"),
    ("cognito-idp", "list-users"),
    ("cognito-idp", "admin-get-user"),
    ("account", "get-alternate-contact"),
    ("account", "get-contact-information"),
    ("lambda", "get-function"),
    ("lambda", "get-layer-version"),
    ("lambda", "get-layer-version-by-arn"),
    ("ecs", "execute-command"),
)
DATA_READ_DENY = tuple(
    rule
    for service, operation in DATA_READ_OPERATIONS
    for prefix in ("aws", "aws *")
    for rule in (f"Bash({prefix} {service} {operation})", f"Bash({prefix} {service} {operation} *)")
) + ("Bash(aws *ssm get-parameter*--with-decryption*)",)
# 基本設計書 7.4.3 の許可の表。AWS CLI 以外の許可は、この一覧のものだけを認める。
REQUIRED_ALLOW = (
    "Bash(terraform fmt *)",
    "Bash(terraform validate *)",
    "Bash(terraform test *)",
    "Bash(git status *)",
    "Bash(git diff *)",
    "Bash(git log *)",
    "Bash(gh pr view *)",
    "Bash(gh pr checks *)",
    "Bash(gh run view *)",
)
EXTRA_ALLOW = ("Bash(gh run list *)",)
# 操作名を * の前に固定する。途中に * を置くと、引数に describe- 等を含む書き込みの操作にも当たるため。
AWS_ALLOW_RE = re.compile(r"^Bash\(aws --profile claude-readonly [a-z0-9-]+ (describe|list|get)-\*\)$")
FORBIDDEN_MODES = {"bypassPermissions", "dontAsk"}


def extract_section(text: str, label: str) -> tuple[str | None, list[str]]:
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        return None, [f"{label}: 目印 {BEGIN} と {END} がそれぞれ1つずつ必要"]
    start = text.index(BEGIN)
    end = text.index(END)
    if end < start:
        return None, [f"{label}: 終わりの目印が始まりの目印より前にある"]
    return text[start : end + len(END)], []


def check_agents(canonical: str, agents: str) -> list[str]:
    source, errors = extract_section(canonical, "docs/agent-safety-rules.md")
    copy, more = extract_section(agents, "AGENTS.md")
    errors += more
    if source is not None and copy is not None and source != copy:
        errors.append("AGENTS.md: 「共通安全ルール」の節が docs/agent-safety-rules.md と一致しない")
    return errors


def _outside_code(text: str) -> list[str]:
    # Claude Code は HTML コメントを取り除いてから読むため、コメントの中の読み込みは数えない。
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    lines = []
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            lines.append(re.sub(r"`[^`]*`", "", line))
    return lines


AGENTS_IMPORT_RE = re.compile(r"(^|[^A-Za-z0-9_])@\S*AGENTS(\.override)?\.md")
COMMENT_RULE = "履歴コメントを書かない"


def check_claude(text: str, canonical: str = "") -> list[str]:
    errors = []
    lines = _outside_code(text)
    if IMPORT_LINE not in (line.strip() for line in lines):
        errors.append(f"CLAUDE.md: {IMPORT_LINE} の読み込みの行がない")
    if any(AGENTS_IMPORT_RE.search(line) for line in lines):
        errors.append("CLAUDE.md: AGENTS.md を読み込んでいる")
    if any(AGENTS_IMPORT_RE.search(line) for line in _outside_code(canonical)):
        errors.append("docs/agent-safety-rules.md: AGENTS.md を読み込んでいる(CLAUDE.md から間接に読み込まれる)")
    if not any(COMMENT_RULE in line for line in lines):
        errors.append(f"CLAUDE.md: 「{COMMENT_RULE}」のコメント規約がない")
    return errors


def check_settings(text: str) -> list[str]:
    try:
        settings = json.loads(text)
    except json.JSONDecodeError as exc:
        return [f".claude/settings.json: JSON として読めない({exc.msg})"]
    permissions = settings.get("permissions")
    if not isinstance(permissions, dict):
        return [".claude/settings.json: permissions がない"]
    errors = []
    deny = permissions.get("deny")
    allow = permissions.get("allow")
    for name, value in (("deny", deny), ("allow", allow)):
        if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
            errors.append(f".claude/settings.json: permissions.{name} が空でない文字列の一覧ではない")
    if errors:
        return errors
    for rule in REQUIRED_DENY + DATA_READ_DENY + CREDENTIAL_DENY:
        if rule not in deny:
            errors.append(f".claude/settings.json: 必須の拒否 {rule} がない")
    ask = permissions.get("ask", [])
    if not isinstance(ask, list) or not all(isinstance(v, str) for v in ask):
        return errors + [".claude/settings.json: permissions.ask が文字列の一覧ではない"]
    for rule in REQUIRED_ASK:
        if rule not in ask:
            errors.append(f".claude/settings.json: 必須の確認 {rule} がない")
        if rule in deny or rule in allow:
            errors.append(f".claude/settings.json: {rule} が確認ではなく拒否か許可にある")
    for rule in REQUIRED_ALLOW:
        if rule not in allow:
            errors.append(f".claude/settings.json: 必須の許可 {rule} がない")
    operations = set()
    for rule in allow:
        match = AWS_ALLOW_RE.match(rule)
        if match:
            operations.add(match.group(1))
        elif rule not in REQUIRED_ALLOW + EXTRA_ALLOW:
            errors.append(f".claude/settings.json: 決まっていない許可 {rule} がある(cicd.md 8.2)")
    for operation in ("describe", "list", "get"):
        if operation not in operations:
            errors.append(f".claude/settings.json: AWS CLI の読み取り({operation}-)の許可がない")
    if permissions.get("defaultMode") in FORBIDDEN_MODES:
        errors.append(".claude/settings.json: 禁止した defaultMode(bypassPermissions・dontAsk)を設定している")
    # ask の規則のない操作(保護されたパスへの書き込みを含む)の確認を省かせないため、
    # 確認を省くモード自体を使えなくする(cicd.md 8.3)。
    if permissions.get("disableBypassPermissionsMode") != "disable":
        errors.append(".claude/settings.json: disableBypassPermissionsMode が disable に設定されていない")
    return errors


def run(root: Path) -> list[str]:
    def read(rel: str) -> str | None:
        path = root / rel
        return path.read_text(encoding="utf-8") if path.is_file() else None

    files = {rel: read(rel) for rel in ("docs/agent-safety-rules.md", "AGENTS.md", "CLAUDE.md", ".claude/settings.json")}
    missing = [rel for rel, text in files.items() if text is None]
    if missing:
        return [f"{rel}: ファイルがない" for rel in missing]
    return (
        check_agents(files["docs/agent-safety-rules.md"], files["AGENTS.md"])
        + check_claude(files["CLAUDE.md"], files["docs/agent-safety-rules.md"])
        + check_settings(files[".claude/settings.json"])
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    errors = run(args.root)
    for error in errors:
        print(f"::error::{error}")
    print(f"{len(errors)} 件の不一致")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
