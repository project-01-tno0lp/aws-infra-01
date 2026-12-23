import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from check_operator_values import numbers_in_order, parse_appendix, read_tfvars, run

REPO_ROOT = Path(__file__).resolve().parents[3]

REQUIREMENTS = """# 要件定義書

## 付録A. 運用者が決めた数値の索引

| 項目 | 値 | 記載した要件 |
|---|---|---|
| 月額予算(全体) | 35 USD(アラート:実績50%・80%・100%、予測100%)。最終確認の月は55 USD | NFR-COST-001 |
| 入力の上限(コア機能2) | Terraformのコード 80KB、前提の説明 2,000字 | NFR-COST-005 |

## 付録B. 次の付録

| 項目 | 値 |
|---|---|
| 付録Bの項目 | 1 |
"""

LIST = """values:
  - key: budget_monthly_total_usd
    value: 35
    requirement: NFR-COST-001
    appendix:
      item: 月額予算(全体)
      text: 35 USD
    used_in:
      - path: org/terraform.tfvars
        variable: budget_monthly_total_usd
  - key: budget_monthly_total_actual_thresholds
    value: [50, 80, 100]
    requirement: NFR-COST-001
    appendix:
      item: 月額予算(全体)
      text: 実績50%・80%・100%
    used_in:
      - path: org/terraform.tfvars
        variable: budget_monthly_total_actual_thresholds
  - key: premise_max_chars
    value: 2000
    requirement: NFR-COST-005
    appendix:
      item: 入力の上限(コア機能2)
      text: 前提の説明 2,000字
    used_in:
      - path: config/limits.yaml
        key: limits.premise_max_chars
"""

TFVARS = """budget_monthly_total_usd = 35 # 付録A
budget_monthly_total_actual_thresholds = [50, 80, 100]
"""

LIMITS = """limits:
  premise_max_chars: 2000
"""


class OperatorValuesTest(unittest.TestCase):
    def make_root(self, list_text=LIST, tfvars=TFVARS, limits=LIMITS, requirements=REQUIREMENTS):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        files = {
            "docs/requirements/REQ-008_制約事項_開発規約.md": requirements,
            "config/operator-values.yaml": list_text,
            "org/terraform.tfvars": tfvars,
            "config/limits.yaml": limits,
        }
        for path, text in files.items():
            if text is None:
                continue
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(text, encoding="utf-8")
        return root

    def test_valid(self):
        self.assertEqual(run(self.make_root()), [])

    def test_appendix_parse(self):
        rows = parse_appendix(REQUIREMENTS)
        self.assertIn("月額予算(全体)", rows)
        self.assertNotIn("付録Bの項目", rows)
        self.assertNotIn("項目", rows)

    def test_appendix_mismatch(self):
        errors = run(self.make_root(list_text=LIST.replace("text: 35 USD", "text: 36 USD").replace("value: 35", "value: 36")))
        self.assertEqual(errors[:1], ["budget_monthly_total_usd: 付録Aの値と一致しない"])

    def test_value_differs_from_text(self):
        errors = run(self.make_root(list_text=LIST.replace("value: 35", "value: 3")))
        self.assertIn("budget_monthly_total_usd: value が appendix.text の数と一致しない", errors)

    def test_list_order(self):
        errors = run(self.make_root(list_text=LIST.replace("value: [50, 80, 100]", "value: [80, 50, 100]")))
        self.assertIn("budget_monthly_total_actual_thresholds: value が appendix.text の数と一致しない", errors)

    def test_requirement_not_in_row(self):
        errors = run(self.make_root(list_text=LIST.replace("requirement: NFR-COST-005", "requirement: NFR-COST-001")))
        self.assertEqual(errors, ["premise_max_chars: requirement が付録Aの「記載した要件」にない"])

    def test_unknown_item(self):
        errors = run(self.make_root(list_text=LIST.replace("item: 入力の上限(コア機能2)", "item: ない項目")))
        self.assertIn("premise_max_chars: 付録Aに項目がない", errors)

    def test_tfvars_mismatch(self):
        errors = run(self.make_root(tfvars=TFVARS.replace("= 35", "= 36")))
        self.assertEqual(errors, ["budget_monthly_total_usd: 使う場所の値と一致しない(org/terraform.tfvars)"])

    def test_tfvars_list_mismatch(self):
        errors = run(self.make_root(tfvars=TFVARS.replace("[50, 80, 100]", "[50, 80]")))
        self.assertEqual(len(errors), 1)

    def test_yaml_mismatch_and_missing(self):
        self.assertEqual(len(run(self.make_root(limits=LIMITS.replace("2000", "1000")))), 1)
        errors = run(self.make_root(limits="limits:\n  other: 1\n"))
        self.assertEqual(errors, ["premise_max_chars: 使う場所に変数・キーがない(config/limits.yaml)"])

    def test_missing_file(self):
        errors = run(self.make_root(limits=None))
        self.assertEqual(errors, ["premise_max_chars: 使う場所のファイルがない(config/limits.yaml)"])

    def test_path_outside(self):
        errors = run(self.make_root(list_text=LIST.replace("path: config/limits.yaml", "path: ../limits.yaml")))
        self.assertIn("premise_max_chars: used_in の path がリポジトリの中の相対パスでない", errors)

    def test_duplicate_and_bad_fields(self):
        text = LIST + LIST.split("values:\n", 1)[1]
        self.assertIn("budget_monthly_total_usd: key が重なっている", run(self.make_root(list_text=text)))
        bad = LIST.replace("requirement: NFR-COST-005", "requirement: cost")
        self.assertIn("premise_max_chars: requirement が要件IDの形でない", run(self.make_root(list_text=bad)))
        self.assertTrue(run(self.make_root(list_text="values: {}\n")))

    def test_errors_do_not_contain_values(self):
        errors = run(self.make_root(tfvars=TFVARS.replace("= 35", "= 12345")))
        self.assertTrue(errors)
        self.assertFalse(any("12345" in error or "35" in error.split(":", 1)[1] for error in errors))

    def test_numbers_in_order(self):
        self.assertTrue(numbers_in_order([Decimal(5)], "5 USD"))
        self.assertFalse(numbers_in_order([Decimal(5)], "55 USD"))
        self.assertFalse(numbers_in_order([Decimal(1)], "1.5 USD"))
        self.assertTrue(numbers_in_order([Decimal("1.5")], "1日1.5 USD"))
        self.assertTrue(numbers_in_order([Decimal(2000)], "2,000字"))

    def test_read_tfvars(self):
        self.assertEqual(read_tfvars('a = 1\nb = [1, 2]\n', "b"), ["1", "2"])
        self.assertIsNone(read_tfvars("ab = 1\n", "a"))

    def test_repository_list(self):
        self.assertEqual(run(REPO_ROOT), [])


if __name__ == "__main__":
    unittest.main()
