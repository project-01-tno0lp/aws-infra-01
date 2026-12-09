import json
import tempfile
import unittest
from pathlib import Path

from check_instructions import BEGIN, CREDENTIAL_DENY, DATA_READ_DENY, END, REQUIRED_ALLOW, REQUIRED_ASK, REQUIRED_DENY, TERRAFORM_READ_DENY, TF_CLI_ARGS_DENY, TF_ENV_DENY, TF_LOG_DENY, IMPLEMENTERS, REVIEWERS, check_agents, check_claude, check_settings, check_subagents, run

REPO_ROOT = Path(__file__).resolve().parents[3]
SECTION = f"{BEGIN}\n## 共通安全ルール\n- 規則\n{END}"
CLAUDE = "# CLAUDE\n\n@docs/agent-safety-rules.md\n\n- コードに履歴コメントを書かない\n"
DENY = REQUIRED_DENY + TERRAFORM_READ_DENY + DATA_READ_DENY + CREDENTIAL_DENY + TF_ENV_DENY
AWS = [f"Bash(aws --profile claude-readonly ec2 {op}-*)" for op in ("describe", "list", "get")]


def settings(**overrides):
    data = {
        "permissions": {
            "deny": list(DENY),
            "ask": list(REQUIRED_ASK),
            "allow": AWS + list(REQUIRED_ALLOW),
            "disableBypassPermissionsMode": "disable",
        }
    }
    data["permissions"].update(overrides)
    return json.dumps(data)


class AgentsTest(unittest.TestCase):
    def test_same_section(self):
        self.assertEqual(check_agents(f"前文\n{SECTION}\n後", f"# AGENTS\n{SECTION}\n## 固有"), [])

    def test_changed_section(self):
        self.assertTrue(check_agents(SECTION, SECTION.replace("規則", "緩めた規則")))

    def test_missing_or_duplicated_markers(self):
        self.assertTrue(check_agents(SECTION, "# AGENTS"))
        self.assertTrue(check_agents(SECTION, SECTION + SECTION))
        self.assertTrue(check_agents(f"{END}\n{BEGIN}", f"{END}\n{BEGIN}"))


class ClaudeTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(check_claude(CLAUDE), [])

    def test_missing_import(self):
        self.assertTrue(check_claude(CLAUDE.replace("@docs/agent-safety-rules.md", "")))
        self.assertTrue(check_claude(CLAUDE.replace("@docs/agent-safety-rules.md", "`@docs/agent-safety-rules.md`")))

    def test_imports_agents(self):
        self.assertTrue(check_claude(CLAUDE + "\n@AGENTS.md\n"))
        self.assertTrue(check_claude(CLAUDE + "\n参照: @./AGENTS.md\n"))
        self.assertEqual(check_claude(CLAUDE + "\n`AGENTS.md` は読み込まない\n"), [])

    def test_missing_comment_rule(self):
        self.assertTrue(check_claude(CLAUDE.replace("履歴コメント", "コメント")))
        self.assertTrue(check_claude(CLAUDE.replace("履歴コメントを書かない", "履歴コメントを書いてよい")))

    def test_html_comment_and_indirect_import(self):
        hidden = CLAUDE.replace("@docs/agent-safety-rules.md", "<!--\n@docs/agent-safety-rules.md\n-->")
        self.assertTrue(check_claude(hidden))
        self.assertTrue(check_claude(CLAUDE + "\n参照：@AGENTS.md\n"))
        self.assertTrue(check_claude(CLAUDE, canonical="正本\n@AGENTS.md\n"))


class SettingsTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(check_settings(settings()), [])

    def test_missing_lists(self):
        self.assertTrue(check_settings(settings(allow=[])))
        self.assertTrue(check_settings(settings(allow=list(REQUIRED_ALLOW))))
        self.assertTrue(check_settings(settings(allow=AWS[:2] + list(REQUIRED_ALLOW))))
        self.assertTrue(check_settings(settings(allow=AWS)))
        self.assertTrue(check_settings(json.dumps({"permissions": {"allow": ["Bash(git status *)"]}})))
        self.assertTrue(check_settings("{"))

    def test_missing_required_deny(self):
        for removed in (
            "Bash(terraform apply *)",
            "Bash(git push -f *)",
            "Edit(/test-results/runs/**)",
            "Bash(aws * secretsmanager get-secret-value *)",
            "Bash(aws * s3api get-object *)",
            "Bash(aws *ssm get-parameter*--with-decryption*)",
        ):
            with self.subTest(removed=removed):
                deny = [rule for rule in DENY if rule != removed]
                self.assertTrue(check_settings(settings(deny=deny)))

    def test_missing_credential_deny(self):
        for removed in ("Bash(gh auth token)", "Bash(gh auth token *)", "Bash(*hosts.yml*)"):
            with self.subTest(removed=removed):
                deny = [rule for rule in DENY if rule != removed]
                self.assertTrue(check_settings(settings(deny=deny)))

    def test_terraform_read_deny_literals(self):
        for rule in (
            "Bash(terraform plan)",
            "Bash(terraform * show *)",
            "Bash(terraform output *)",
            "Bash(terraform console)",
            "Bash(terraform console *)",
            "Bash(terraform * console)",
            "Bash(terraform * console *)",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, TERRAFORM_READ_DENY)

    def test_terraform_read_deny_with_global_options(self):
        for rule in (
            "Bash(terraform * plan *)",
            "Bash(terraform * output *)",
            "Bash(terraform * show *)",
            "Bash(terraform * console *)",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, TERRAFORM_READ_DENY)

    def test_required_ask_literals(self):
        expected = {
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
        }
        self.assertEqual(set(REQUIRED_ASK), expected)
        self.assertEqual(len(REQUIRED_ASK), 19)

    def test_required_ask_order_matches_repository_settings(self):
        data = json.loads((REPO_ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(tuple(data["permissions"]["ask"]), REQUIRED_ASK)

    def test_tf_cli_args_deny_literals(self):
        self.assertEqual(
            TF_CLI_ARGS_DENY,
            (
                "Bash(TF_CLI_ARGS*)",
                "Bash(export *TF_CLI_ARGS*)",
                "Bash(env *TF_CLI_ARGS*)",
                "Bash(*TF_CLI_ARGS*)",
            ),
        )

    def test_tf_log_deny_literals(self):
        self.assertEqual(
            TF_LOG_DENY,
            (
                "Bash(TF_LOG*)",
                "Bash(export *TF_LOG*)",
                "Bash(env *TF_LOG*)",
                "Bash(*TF_LOG*)",
            ),
        )
        self.assertEqual(TF_ENV_DENY, TF_CLI_ARGS_DENY + TF_LOG_DENY)

    def test_tf_env_deny_order_matches_repository_settings(self):
        data = json.loads((REPO_ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
        deny = data["permissions"]["deny"]
        start = deny.index(TF_ENV_DENY[0])
        self.assertEqual(tuple(deny[start : start + len(TF_ENV_DENY)]), TF_ENV_DENY)

    def test_missing_tf_cli_args_deny(self):
        for removed in TF_CLI_ARGS_DENY:
            with self.subTest(removed=removed):
                deny = [rule for rule in DENY if rule != removed]
                errors = check_settings(settings(deny=deny))
                self.assertTrue(any(f"必須の拒否 {removed}" in e for e in errors), errors)

    def test_missing_tf_log_deny(self):
        for removed in TF_LOG_DENY:
            with self.subTest(removed=removed):
                deny = [rule for rule in DENY if rule != removed]
                errors = check_settings(settings(deny=deny))
                self.assertTrue(any(f"必須の拒否 {removed}" in e for e in errors), errors)

    def test_tf_env_deny_not_in_ask_or_allow(self):
        for rule in TF_ENV_DENY:
            with self.subTest(rule=rule):
                errors = check_settings(settings(ask=list(REQUIRED_ASK) + [rule]))
                self.assertTrue(any(f"{rule} が拒否ではなく" in e for e in errors), errors)
                errors = check_settings(settings(allow=AWS + list(REQUIRED_ALLOW) + [rule]))
                self.assertTrue(any(f"{rule} が拒否ではなく" in e for e in errors), errors)

    def test_invalid_ask_does_not_skip_later_checks(self):
        errors = check_settings(
            settings(
                ask="Edit(/.devcontainer/**)",
                allow=AWS[:2] + list(REQUIRED_ALLOW[1:]) + ["Bash(python3 *)"],
                defaultMode="bypassPermissions",
                disableBypassPermissionsMode="enable",
            )
        )
        for fragment in (
            "permissions.ask が文字列の一覧ではない",
            f"必須の許可 {REQUIRED_ALLOW[0]}",
            "決まっていない許可 Bash(python3 *)",
            "(get-)の許可がない",
            "禁止した defaultMode",
            "disableBypassPermissionsMode",
        ):
            with self.subTest(fragment=fragment):
                self.assertTrue(any(fragment in e for e in errors), errors)

    def test_missing_terraform_read_deny(self):
        self.assertEqual(len(TERRAFORM_READ_DENY), 16)
        for removed in TERRAFORM_READ_DENY:
            with self.subTest(removed=removed):
                deny = [rule for rule in DENY if rule != removed]
                errors = check_settings(settings(deny=deny))
                self.assertTrue(any(removed in e for e in errors))

    def test_tf_cli_args_in_env(self):
        for name in ("TF_CLI_ARGS", "TF_CLI_ARGS_test"):
            with self.subTest(name=name):
                data = json.loads(settings())
                data["env"] = {"OTHER": "1", name: "-verbose"}
                errors = check_settings(json.dumps(data))
                self.assertTrue(any(f"env に {name} がある" in e for e in errors), errors)
        data = json.loads(settings())
        data["env"] = {"OTHER": "1"}
        self.assertEqual(check_settings(json.dumps(data)), [])
        data["env"] = ["TF_CLI_ARGS=-verbose"]
        self.assertTrue(check_settings(json.dumps(data)))

    def test_tf_log_in_env(self):
        for name in ("TF_LOG", "TF_LOG_PROVIDER", "TF_LOG_CORE", "TF_LOG_PATH"):
            with self.subTest(name=name):
                data = json.loads(settings())
                data["env"] = {"OTHER": "1", name: "trace"}
                errors = check_settings(json.dumps(data))
                self.assertTrue(any(f"env に {name} がある" in e for e in errors), errors)
        data = json.loads(settings())
        data["env"] = {"TF_IN_AUTOMATION": "1"}
        self.assertEqual(check_settings(json.dumps(data)), [])

    def test_missing_codex_ask(self):
        for removed in ("Edit(/.codex/**)", "Edit(**/.codex/**)", "Edit(~/.codex/**)"):
            with self.subTest(removed=removed):
                errors = check_settings(settings(ask=[r for r in REQUIRED_ASK if r != removed]))
                self.assertTrue(any(f"必須の確認 {removed}" in e for e in errors), errors)

    def test_missing_agents_ask(self):
        for removed in ("Edit(**/AGENTS.md)", "Edit(/AGENTS.override.md)", "Edit(**/AGENTS.override.md)"):
            with self.subTest(removed=removed):
                errors = check_settings(settings(ask=[r for r in REQUIRED_ASK if r != removed]))
                self.assertTrue(any(f"必須の確認 {removed}" in e for e in errors), errors)

    def test_required_ask_not_in_deny_or_allow(self):
        for rule in REQUIRED_ASK:
            with self.subTest(rule=rule):
                errors = check_settings(settings(ask=[r for r in REQUIRED_ASK if r != rule]))
                self.assertTrue(any(f"必須の確認 {rule}" in e for e in errors))
                errors = check_settings(settings(deny=list(DENY) + [rule]))
                self.assertTrue(any(f"{rule} が確認ではなく" in e for e in errors))
                errors = check_settings(settings(allow=AWS + list(REQUIRED_ALLOW) + [rule]))
                self.assertTrue(any(f"{rule} が確認ではなく" in e for e in errors))

    def test_devcontainer_ask(self):
        self.assertTrue(check_settings(settings(ask=[])))
        deny = list(DENY + REQUIRED_ASK)
        self.assertTrue(check_settings(settings(deny=deny)))
        self.assertTrue(check_settings(settings(allow=AWS + list(REQUIRED_ALLOW) + list(REQUIRED_ASK))))
        self.assertTrue(check_settings(settings(ask="Edit(/.devcontainer/**)")))

    def test_aws_allow_shape(self):
        for rule in (
            "Bash(aws *)",
            "Bash(aws --profile other * describe-*)",
            "Bash(aws --profile claude-readonly *)",
            "Bash(aws --profile claude-readonly s3 *)",
            "Bash(aws --profile claude-readonly * describe-*)",
            "Bash(aws --profile claude-readonly s3 rm * describe-*)",
        ):
            with self.subTest(rule=rule):
                self.assertTrue(check_settings(settings(allow=AWS + list(REQUIRED_ALLOW) + [rule])))

    def test_tool_wide_allow_and_modes(self):
        for rule in ("Bash", "Bash(bash *)", "Bash(python3 *)", "Bash(git *)", "Edit(*)", "WebFetch"):
            with self.subTest(rule=rule):
                self.assertTrue(check_settings(settings(allow=AWS + list(REQUIRED_ALLOW) + [rule])))
        self.assertTrue(check_settings(settings(defaultMode="bypassPermissions")))

    def test_bypass_mode_must_be_disabled(self):
        for value in (None, "", "enable", True):
            with self.subTest(value=value):
                errors = check_settings(settings(disableBypassPermissionsMode=value))
                self.assertTrue(any("disableBypassPermissionsMode" in e for e in errors))
        data = json.loads(settings())
        del data["permissions"]["disableBypassPermissionsMode"]
        self.assertTrue(any("disableBypassPermissionsMode" in e for e in check_settings(json.dumps(data))))


def agent(name, tools="Read, Grep, Glob"):
    lines = ["---", f"name: {name}", "description: 説明"]
    if tools is not None:
        lines.append(f"tools: {tools}")
    return "\n".join(lines + ["---", "", "本文"]) + "\n"


def team(**overrides):
    files = {f"{name}.md": agent(name) for name in REVIEWERS}
    files.update({f"{name}.md": agent(name, "Read, Grep, Glob, Edit, Write, Bash") for name in IMPLEMENTERS})
    files.update(overrides)
    return files


class SubagentsTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(check_subagents(team()), [])

    def test_reviewer_with_write_tools(self):
        errors = check_subagents(team(**{"cost-reviewer.md": agent("cost-reviewer", "Read, Grep, Glob, Bash")}))
        self.assertEqual(errors, [".claude/agents/cost-reviewer.md: 点検役に読み取り以外の道具がある(Bash)"])

    def test_missing_tools_means_all(self):
        errors = check_subagents(team(**{"ci-reviewer.md": agent("ci-reviewer", None)}))
        self.assertEqual(len(errors), 1)
        self.assertIn("tools がない", errors[0])

    def test_missing_file_and_unknown_agent(self):
        files = team()
        del files["iac-reviewer.md"]
        files["extra.md"] = agent("extra")
        errors = check_subagents(files)
        self.assertIn(".claude/agents/iac-reviewer.md: ファイルがない(docs/development-team.md)", errors)
        self.assertIn(".claude/agents/extra.md: docs/development-team.md の一覧にないエージェント", errors)

    def test_name_mismatch_and_no_front_matter(self):
        errors = check_subagents(team(**{"doc-reviewer.md": agent("other"), "ci-reviewer.md": "本文だけ\n"}))
        self.assertIn(".claude/agents/doc-reviewer.md: name がファイル名と一致しない", errors)
        self.assertIn(".claude/agents/ci-reviewer.md: 先頭の --- で囲んだ設定がない", errors)

    def test_agent_tool_not_allowed(self):
        errors = check_subagents(team(**{"doc-reviewer.md": agent("doc-reviewer", "Read, Agent")}))
        self.assertIn(".claude/agents/doc-reviewer.md: サブエージェントを呼ぶ道具がある(割り振りは main だけが行う)", errors)


class SubagentFrontMatterTest(unittest.TestCase):
    def test_implementer_external_tool(self):
        errors = check_subagents(team(**{"ci-implementer.md": agent("ci-implementer", "Read, Edit, Bash, WebFetch")}))
        self.assertEqual(errors, [".claude/agents/ci-implementer.md: 実装担当に認めていない道具がある(WebFetch)"])

    def test_extra_field(self):
        text = agent("cost-reviewer").replace("tools:", "permissionMode: acceptEdits\ntools:")
        errors = check_subagents(team(**{"cost-reviewer.md": text}))
        self.assertEqual(errors, [".claude/agents/cost-reviewer.md: 先頭の設定に、認めていない項目 permissionMode がある"])

    def test_indented_and_duplicate_tools(self):
        text = "---\nname: ci-reviewer\ntools: Read, Bash\ndescription: |\n  tools: Read\ntools: Read\n---\n本文\n"
        errors = check_subagents(team(**{"ci-reviewer.md": text}))
        self.assertIn(".claude/agents/ci-reviewer.md: 先頭の設定に、1行の「項目: 値」でない行がある", errors)
        self.assertIn(".claude/agents/ci-reviewer.md: 先頭の設定の tools が重なっている", errors)

    def test_subdirectory(self):
        errors = check_subagents(team(**{"sub/doc-reviewer.md": agent("doc-reviewer")}))
        self.assertIn(".claude/agents/sub/doc-reviewer.md: .claude/agents/ の下のディレクトリに定義を置かない", errors)


class SubagentEdgeTest(unittest.TestCase):
    def test_empty_tools_and_missing_name(self):
        errors = check_subagents(team(**{"iac-reviewer.md": agent("iac-reviewer", "")}))
        self.assertIn("tools がない", errors[0])
        text = "---\ndescription: 説明\ntools: Read\n---\n"
        self.assertIn(".claude/agents/ci-reviewer.md: name がファイル名と一致しない", check_subagents(team(**{"ci-reviewer.md": text})))

    def test_implementer_with_agent_in_parentheses(self):
        errors = check_subagents(team(**{"tf-implementer.md": agent("tf-implementer", "Read, Agent(worker)")}))
        self.assertIn(".claude/agents/tf-implementer.md: サブエージェントを呼ぶ道具がある(割り振りは main だけが行う)", errors)

    def test_unknown_agent_is_checked_as_read_only(self):
        errors = check_subagents(team(**{"extra.md": agent("extra", "Read, Bash")}))
        self.assertIn(".claude/agents/extra.md: 点検役に読み取り以外の道具がある(Bash)", errors)

    def test_run_reads_subdirectories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("docs/agent-safety-rules.md", "AGENTS.md", "CLAUDE.md", ".claude/settings.json"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text((REPO_ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
            for name, text in team(**{"sub/x.md": agent("x")}).items():
                path = root / ".claude/agents" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            self.assertIn(".claude/agents/sub/x.md: .claude/agents/ の下のディレクトリに定義を置かない", run(root))


class RepositoryTest(unittest.TestCase):
    def test_repository_files_pass(self):
        self.assertEqual(run(REPO_ROOT), [])

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(run(Path(tmp)))


if __name__ == "__main__":
    unittest.main()
