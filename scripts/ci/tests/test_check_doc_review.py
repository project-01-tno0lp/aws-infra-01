import unittest
from pathlib import Path

from check_doc_review import evaluate, missing_fields

REPO_ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = (REPO_ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
FILLED = TEMPLATE.replace("- 記録の置き場所:", "- 記録の置き場所:PR の説明").replace(
    "- 指摘の件数:", "- 指摘の件数:3件"
).replace("- 対応の要約:", "- 対応の要約:すべて対応")


class DocReviewTest(unittest.TestCase):
    def test_empty_template_warns_when_docs_change(self):
        self.assertEqual(len(evaluate(TEMPLATE, ["docs/detailed-design/cicd.md"])), 1)

    def test_no_warning_without_docs_change(self):
        self.assertEqual(evaluate(TEMPLATE, ["scripts/ci/check_ids.py"]), [])

    def test_filled_template(self):
        self.assertEqual(evaluate(FILLED, ["docs/x.md"]), [])
        self.assertEqual(missing_fields(FILLED.replace("\n", "\r\n")), [])

    def test_partly_filled_and_missing_heading(self):
        partly = FILLED.replace("- 指摘の件数:3件", "- 指摘の件数:")
        self.assertEqual(missing_fields(partly), ["指摘の件数"])
        self.assertEqual(len(missing_fields("本文だけ")), 3)

    def test_value_on_indented_lines(self):
        nested = FILLED.replace("- 対応の要約:すべて対応", "- 対応の要約:\n  - 12件を直した\n  - 2件は質問した")
        self.assertEqual(missing_fields(nested), [])
        not_nested = FILLED.replace("- 対応の要約:すべて対応", "- 対応の要約:\n- 別の行")
        self.assertEqual(missing_fields(not_nested), ["対応の要約"])

    def test_value_only_in_comment_is_empty(self):
        commented = TEMPLATE.replace("- 対応の要約:", "- 対応の要約:<!-- あとで書く -->")
        self.assertIn("対応の要約", missing_fields(commented))


if __name__ == "__main__":
    unittest.main()
