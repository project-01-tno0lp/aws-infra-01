import unittest
from pathlib import Path

from mini_yaml import UnsupportedYaml, loads

REPO_ROOT = Path(__file__).resolve().parents[3]


class MiniYamlTest(unittest.TestCase):
    def test_mapping_sequence_and_flow(self):
        data = loads(
            """
on:
  pull_request:
    types: [opened, synchronize]
  push:
    branches: [main]
permissions: {}
jobs:
  a:
    steps:
      - name: x # comment
        uses: org/repo@abc
        with:
          key: "value # not a comment"
      - run: echo hi
"""
        )
        self.assertEqual(data["on"]["pull_request"]["types"], ["opened", "synchronize"])
        self.assertEqual(data["permissions"], {})
        steps = data["jobs"]["a"]["steps"]
        self.assertEqual(steps[0]["name"], "x")
        self.assertEqual(steps[0]["with"]["key"], "value # not a comment")
        self.assertEqual(steps[1]["run"], "echo hi")

    def test_block_scalar_keeps_hash_and_indentation(self):
        data = loads(
            """
steps:
  - run: |
      # shell comment
      if true; then
        echo "a: b"
      fi
    name: after
"""
        )
        step = data["steps"][0]
        self.assertEqual(step["run"], '# shell comment\nif true; then\n  echo "a: b"\nfi\n')
        self.assertEqual(step["name"], "after")

    def test_sequence_at_same_indent_as_key(self):
        data = loads("allow:\n- a: 1\n  b: 2\n- a: 3\n")
        self.assertEqual(data, {"allow": [{"a": "1", "b": "2"}, {"a": "3"}]})

    def test_rejects_unsupported(self):
        for text in ("a: &x 1\nb: *x\n", "a: {b: 1}\n", "a: 1\na: 2\n", "a:\n\t b: 1\n"):
            with self.subTest(text=text):
                with self.assertRaises(UnsupportedYaml):
                    loads(text)

    def test_repository_workflows_are_readable(self):
        for path in sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml")):
            with self.subTest(path=path.name):
                data = loads(path.read_text(encoding="utf-8"))
                self.assertIn("jobs", data)
                self.assertIn("on", data)


if __name__ == "__main__":
    unittest.main()
