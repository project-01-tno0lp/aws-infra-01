"""指示書の一致の検査(NFR-OPS-008、NFR-SEC-008。基本設計書 7.4)。

- AGENTS.md の「共通安全ルール」の節が、正本 docs/agent-safety-rules.md の目印の間と一致する
- CLAUDE.md が正本を @ で読み込み、履歴コメントの規約を持ち、AGENTS.md を読み込まない
- .claude/settings.json に拒否の一覧と許可の一覧があり、必須の拒否(devcontainer の PAT を
  表示する操作、plan・state の中身を出す terraform の読み出し、TF_CLI_ARGS での選択肢の受け渡し、
  TF_LOG でのログの設定を含む)と必須の確認(.devcontainer/・指示書・Claude Code と Codex の設定の編集、
  terraform test -verbose)を含み、確認を省くモードを無効にし、
  AWS CLI の許可が claude-readonly のプロファイルに限られる
- .claude/agents/ に開発チームの定義(docs/development-team.md)がそろい、点検役の道具が読み取りだけに限られる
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
# plan と state の中身を会話に取り込まないための terraform の読み出しの拒否(共通安全ルール S2、cicd.md 8.2)。
# 手元の確認は terraform validate とモックの terraform test で行う。
TERRAFORM_READ_OPERATIONS = ("plan", "output", "show", "console")
TERRAFORM_READ_DENY = tuple(
    rule
    for operation in TERRAFORM_READ_OPERATIONS
    for rule in (
        f"Bash(terraform {operation})",
        f"Bash(terraform {operation} *)",
        f"Bash(terraform * {operation})",
        f"Bash(terraform * {operation} *)",
    )
)
# 環境変数で terraform の選択肢(-verbose 等)をコマンドの文字列に出さずに渡すことの拒否(cicd.md 8.2)。
# 確認の Bash(terraform test *-verbose*) はコマンドの文字列だけを比べるため、変数で渡すと素通りする。
# export・env の形と、文字列を含むコマンドを止める。先頭の代入の形が当たるかは未確認(cicd.md 8.3)。
TF_CLI_ARGS_DENY = (
    "Bash(TF_CLI_ARGS*)",
    "Bash(export *TF_CLI_ARGS*)",
    "Bash(env *TF_CLI_ARGS*)",
    "Bash(*TF_CLI_ARGS*)",
)
# TF_LOG・TF_LOG_<名前> を trace・debug にすると、-verbose なしでもプロバイダーとの要求・応答や
# plan・state の値がログに出るため、TF_CLI_ARGS と同じ形で止める(cicd.md 8.2)。
# 止まる範囲も TF_CLI_ARGS と同じで、先頭の代入の形が当たるかは未確認(cicd.md 8.3)。
TF_LOG_DENY = (
    "Bash(TF_LOG*)",
    "Bash(export *TF_LOG*)",
    "Bash(env *TF_LOG*)",
    "Bash(*TF_LOG*)",
)
TF_ENV_DENY = TF_CLI_ARGS_DENY + TF_LOG_DENY
# settings.json の env に置くと、コマンドの文字列に出ずにすべてのコマンドに渡る変数の名前の始まり。
# ほかの TF_ の変数は plan・state を表示しないため対象にしない(TF_ 全体は運用者が devcontainer.md 4.1 で確かめる)。
TF_ENV_PREFIXES = ("TF_CLI_ARGS", "TF_LOG")
# 拒否ではなく確認に回すもの(cicd.md 8.2)。.devcontainer/ は版の更新の PR を、指示書と設定は
# 運用者の指示による変更の PR を作れるよう、拒否にしない。
# `/<パス>` はプロジェクトの根から、`~/<パス>` はホームから比べる。`**/` で始まる形は、Claude Code を
# 起動したディレクトリの下のどの階層にも当たる。下のディレクトリで起動したときにも根のファイルを
# 守るため、根から比べる形と `**/` の形を両方置く。AGENTS.override.md も Codex が指示として
# 読むため、AGENTS.md と同じく守る。`.codex/` は Codex の設定と指示書を置く場所のため、根・すべての階層・
# ホームを守る。`**/.claude/**` は、コミットしない .claude/settings.local.json と下の階層の .claude/ も含む。
# terraform test -verbose は plan と state を表示する。Claude 確認用 Role の設定を devcontainer に
# 置く前に、拒否にするかを運用者が見直す。
REQUIRED_ASK = (
    "Edit(/.devcontainer/**)",
    "Edit(/AGENTS.md)",
    "Edit(**/AGENTS.md)",
    "Edit(/AGENTS.override.md)",
    "Edit(**/AGENTS.override.md)",
    "Edit(/.codex/**)",
    "Edit(**/.codex/**)",
    "Edit(~/.codex/**)",
    "Edit(/docs/agent-safety-rules.md)",
    "Edit(/.claude/**)",
    "Edit(**/.claude/**)",
    "Edit(/CLAUDE.md)",
    "Edit(**/CLAUDE.md)",
    "Edit(/CLAUDE.local.md)",
    "Edit(**/CLAUDE.local.md)",
    "Edit(/.mcp.json)",
    "Edit(~/.claude/settings.json)",
    "Bash(terraform test *-verbose*)",
    "Bash(terraform * test *-verbose*)",
)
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
    for rule in REQUIRED_DENY + TERRAFORM_READ_DENY + DATA_READ_DENY + CREDENTIAL_DENY + TF_ENV_DENY:
        if rule not in deny:
            errors.append(f".claude/settings.json: 必須の拒否 {rule} がない")
    ask = permissions.get("ask", [])
    # ask の型の誤りで後続の検査(許可・モード)を飛ばさないよう、記録して続ける。
    if not isinstance(ask, list) or not all(isinstance(v, str) for v in ask):
        errors.append(".claude/settings.json: permissions.ask が文字列の一覧ではない")
        ask = []
    for rule in TF_ENV_DENY:
        if rule in ask or rule in allow:
            errors.append(f".claude/settings.json: {rule} が拒否ではなく確認か許可にある")
    # settings.json の env は Claude Code が起動するすべてのコマンドに渡り、コマンドの文字列に出ないため、
    # Bash の規則では止められない。
    env = settings.get("env", {})
    if not isinstance(env, dict):
        errors.append(".claude/settings.json: env が名前と値の対応ではない")
        env = {}
    for name in env:
        if name.startswith(TF_ENV_PREFIXES):
            errors.append(f".claude/settings.json: env に {name} がある(terraform の選択肢やログの設定を文字列に出さずに渡す)")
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


# 開発チームの定義(docs/development-team.md)。点検役は読み取りの道具だけを持つ。
READ_ONLY_TOOLS = {"Read", "Grep", "Glob"}
REVIEWERS = ("doc-reviewer", "iac-reviewer", "security-reviewer", "cost-reviewer", "ci-reviewer")
IMPLEMENTERS = ("tf-implementer", "ci-implementer")
# 実装担当の道具。外へ送る道具(WebFetch・MCP 等)を持たせない。
IMPLEMENTER_TOOLS = {"Read", "Grep", "Glob", "Edit", "Write", "Bash"}
# 権限や道具に効く項目(permissionMode・hooks・mcpServers 等)を足させないため、最上位の項目をこれに限る。
ALLOWED_FIELDS = {"name", "description", "tools", "model"}
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def parse_front_matter(text: str) -> tuple[dict[str, str], list[str]] | None:
    """最上位の `キー: 値` の1行だけを認める。字下げした行・重なる項目・ほかの書き方は問題として返す。"""
    match = FRONT_MATTER.match(text)
    if not match:
        return None
    fields: dict[str, str] = {}
    problems = []
    for line in match.group(1).splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        if line[0].isspace() or not sep or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", key):
            problems.append("先頭の設定に、1行の「項目: 値」でない行がある")
            continue
        if key in fields:
            problems.append(f"先頭の設定の {key} が重なっている")
        if key not in ALLOWED_FIELDS:
            problems.append(f"先頭の設定に、認めていない項目 {key} がある")
        fields[key] = value.strip()
    return fields, problems


def check_subagents(files: dict[str, str]) -> list[str]:
    """files は .claude/agents/ のファイル名 → 中身。"""
    errors = []
    for name in REVIEWERS + IMPLEMENTERS:
        if f"{name}.md" not in files:
            errors.append(f".claude/agents/{name}.md: ファイルがない(docs/development-team.md)")
    for file_name, text in sorted(files.items()):
        where = f".claude/agents/{file_name}"
        if "/" in file_name:
            errors.append(f"{where}: .claude/agents/ の下のディレクトリに定義を置かない")
            continue
        parsed = parse_front_matter(text)
        if parsed is None:
            errors.append(f"{where}: 先頭の --- で囲んだ設定がない")
            continue
        fields, problems = parsed
        errors.extend(f"{where}: {problem}" for problem in problems)
        name = fields.get("name", "")
        if name != file_name.removesuffix(".md"):
            errors.append(f"{where}: name がファイル名と一致しない")
        if name not in REVIEWERS + IMPLEMENTERS:
            errors.append(f"{where}: docs/development-team.md の一覧にないエージェント")
        # tools を書かないと、すべての道具を受け継ぐため、必ず書かせる。
        if not fields.get("tools"):
            errors.append(f"{where}: tools がない(書かないと、すべての道具を持つ)")
            continue
        # `Agent(worker)` のような括弧付きの書き方も、道具の名前で比べる。
        tools = {tool.split("(")[0].strip() for tool in fields["tools"].split(",") if tool.strip()}
        # 一覧にない名前は、点検役と同じ基準(読み取りだけ)で確かめる。
        if name not in IMPLEMENTERS and not tools <= READ_ONLY_TOOLS:
            errors.append(f"{where}: 点検役に読み取り以外の道具がある({', '.join(sorted(tools - READ_ONLY_TOOLS))})")
        if name in IMPLEMENTERS and not tools <= IMPLEMENTER_TOOLS:
            errors.append(f"{where}: 実装担当に認めていない道具がある({', '.join(sorted(tools - IMPLEMENTER_TOOLS))})")
        if "Agent" in tools or "Task" in tools:
            errors.append(f"{where}: サブエージェントを呼ぶ道具がある(割り振りは main だけが行う)")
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
        + check_subagents(
            {
                path.relative_to(root / ".claude/agents").as_posix(): path.read_text(encoding="utf-8")
                for path in (root / ".claude/agents").rglob("*.md")
            }
        )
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
