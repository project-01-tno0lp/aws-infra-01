import json
import tempfile
import unittest
from pathlib import Path

from check_instructions import BEGIN, CREDENTIAL_DENY, DATA_READ_DENY, END, REQUIRED_ALLOW, REQUIRED_ASK, REQUIRED_DENY, check_agents, check_claude, check_settings, run

REPO_ROOT = Path(__file__).resolve().parents[3]
SECTION = f"{BEGIN}\n## 共通安全ルール\n- 規則\n{END}"
CLAUDE = "# CLAUDE\n\n@docs/agent-safety-rules.md\n\n- コードに履歴コメントを書かない\n"
AWS = [f"Bash(aws --profile claude-readonly ec2 {op}-*)" for op in ("describe", "list", "get")]


def settings(**overrides):
    data = {
        "permissions": {
            "deny": list(REQUIRED_DENY + DATA_READ_DENY + CREDENTIAL_DENY),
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
                deny = [rule for rule in REQUIRED_DENY + DATA_READ_DENY + CREDENTIAL_DENY if rule != removed]
                self.assertTrue(check_settings(settings(deny=deny)))

    def test_missing_credential_deny(self):
        for removed in ("Bash(gh auth token)", "Bash(gh auth token *)", "Bash(*hosts.yml*)"):
            with self.subTest(removed=removed):
                deny = [rule for rule in REQUIRED_DENY + DATA_READ_DENY + CREDENTIAL_DENY if rule != removed]
                self.assertTrue(check_settings(settings(deny=deny)))

    def test_devcontainer_ask(self):
        self.assertTrue(check_settings(settings(ask=[])))
        deny = list(REQUIRED_DENY + DATA_READ_DENY + CREDENTIAL_DENY + REQUIRED_ASK)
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


class RepositoryTest(unittest.TestCase):
    def test_repository_files_pass(self):
        self.assertEqual(run(REPO_ROOT), [])

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(run(Path(tmp)))


if __name__ == "__main__":
    unittest.main()
