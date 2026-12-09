import unittest
from pathlib import Path

import mini_yaml
from sync_labels import load_labels, plan

REPO_ROOT = Path(__file__).resolve().parents[3]
GITHUB = REPO_ROOT / ".github"
LABELS = """labels:
  - name: a
    color: "ffffff"
    description: x
"""


def read_yaml(path):
    return mini_yaml.loads(path.read_text(encoding="utf-8"))


class LabelsTest(unittest.TestCase):
    def test_repository_labels(self):
        labels, errors = load_labels((GITHUB / "labels.yml").read_text(encoding="utf-8"))
        self.assertEqual(errors, [])
        names = {label["name"] for label in labels}
        self.assertLessEqual({"needs-infra", "docs-sync", "ai-proposal", "drift", "dependencies"}, names)

    def test_invalid_labels(self):
        for text in (
            LABELS.replace("ffffff", "FFF"),
            LABELS + LABELS.split("\n", 1)[1],
            LABELS.replace("description: x", "description: " + "x" * 101),
            LABELS.replace("    description: x\n", ""),
            "labels: []\n",
        ):
            with self.subTest(text=text):
                self.assertTrue(load_labels(text)[1])

    def test_plan(self):
        wanted = [{"name": "a", "color": "ffffff", "description": "x"}, {"name": "b", "color": "000000", "description": "y"}]
        existing = [{"name": "a", "color": "FFFFFF", "description": "old"}, {"name": "bug", "color": "d73a4a", "description": None}]
        create, update, extra = plan(wanted, existing)
        self.assertEqual([l["name"] for l in create], ["b"])
        self.assertEqual([l["name"] for l in update], ["a"])
        self.assertEqual(extra, ["bug"])


class IssueTemplateTest(unittest.TestCase):
    def test_labels_exist(self):
        labels, _ = load_labels((GITHUB / "labels.yml").read_text(encoding="utf-8"))
        names = {label["name"] for label in labels}
        for path in sorted((GITHUB / "ISSUE_TEMPLATE").glob("*.yml")):
            with self.subTest(path=path.name):
                self.assertLessEqual(set(read_yaml(path)["labels"]), names)

    def test_needs_infra_has_seven_required_items(self):
        form = read_yaml(GITHUB / "ISSUE_TEMPLATE" / "needs-infra.yml")
        fields = [item for item in form["body"] if item["type"] != "markdown"]
        self.assertEqual(
            [item["attributes"]["label"] for item in fields],
            ["必要なもの", "理由", "希望", "使う経路", "セキュリティと費用への影響", "見送られた場合の代わりの案", "回答を待つ間の作業"],
        )
        self.assertTrue(all(item["validations"]["required"] in (True, "true") for item in fields))

    def test_all_fields_required(self):
        for path in sorted((GITHUB / "ISSUE_TEMPLATE").glob("*.yml")):
            form = read_yaml(path)
            for item in form["body"]:
                if item["type"] != "markdown":
                    with self.subTest(path=path.name, id=item.get("id")):
                        self.assertIn(item["validations"]["required"], (True, "true"))


class DependabotTest(unittest.TestCase):
    def test_labels_exist(self):
        labels, _ = load_labels((GITHUB / "labels.yml").read_text(encoding="utf-8"))
        names = {label["name"] for label in labels}
        for update in read_yaml(GITHUB / "dependabot.yml")["updates"]:
            self.assertLessEqual(set(update.get("labels", [])), names)

    def test_weekly_grouped_with_cooldown(self):
        config = read_yaml(GITHUB / "dependabot.yml")
        for update in config["updates"]:
            with self.subTest(ecosystem=update["package-ecosystem"]):
                self.assertEqual(update["schedule"]["interval"], "weekly")
                self.assertGreaterEqual(int(update["cooldown"]["default-days"]), 7)
                self.assertTrue(update["groups"])

    def test_major_versions_left_to_operator(self):
        config = read_yaml(GITHUB / "dependabot.yml")
        ecosystems = {update["package-ecosystem"]: update for update in config["updates"]}
        for ecosystem in ("docker", "pip"):
            with self.subTest(ecosystem=ecosystem):
                self.assertIn(
                    {"dependency-name": "*", "update-types": ["version-update:semver-major"]},
                    ecosystems[ecosystem].get("ignore", []),
                )


if __name__ == "__main__":
    unittest.main()
