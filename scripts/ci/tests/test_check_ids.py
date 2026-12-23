import unittest
from pathlib import Path

from check_ids import check_markers, check_text, run

REPO_ROOT = Path(__file__).resolve().parents[3]


def mark(kind, value):
    return "@pytest.mark." + kind + '("' + value + '")'


class TextTest(unittest.TestCase):
    def test_valid_ids(self):
        text = (
            "FR-APP-001、NFR-SEC-013、CON-008、TC-FR-APP-005-01、EV-NFR-AIQ-001-02、AC-NFR-SEC-013-03、"
            "AC-FR-OPS-003、ADR-0041、OPEN-014、RISK-002、KF-004、BD-KF-017、OD-12、F-01、U-02、V-10、V-0036、"
            "R1〜R9、G-1、P-12、AB-03、NFR-SEC-001〜003"
        )
        self.assertEqual(check_text(text, "x"), [])

    def test_names_and_placeholders(self):
        self.assertEqual(check_text("FR-INFRA、NFR-AVL、FR-ID、ADR-xxxx、TC-<要件ID>-<2桁>", "x"), [])

    def test_invalid_ids(self):
        for token in ("FR-APP-01", "NFR-SEC-0013", "CON-08", "TC-FR-APP-005-1", "ADR-041", "OPEN-14", "F-1", "AB-3", "BD-KF-17",
                      "V-0", "V-1a", "V-001", "V-00001", "V-0036a"):
            with self.subTest(token=token):
                self.assertTrue(check_text(f"参照:{token}。", "x"))

    def test_numbered_ac_in_test_items(self):
        self.assertEqual(check_text("AC-FR-OPS-003", "x"), [])
        self.assertTrue(check_text("AC-FR-OPS-003", "x", numbered_ac=True))
        self.assertEqual(check_text("AC-FR-OPS-003-01、TC-FR-OPS-003-01", "x", numbered_ac=True), [])

    def test_file_names(self):
        self.assertEqual(check_text("[ADR-0001](ADR-0001-public-repository.md)", "x"), [])
        self.assertTrue(check_text("ADR-0001-public-repository の決定", "x"))

    def test_routes(self):
        self.assertEqual(check_text("R1〜R10、R9 の経路", "x"), [])
        self.assertTrue(check_text("R1a の経路", "x"))

    def test_required_verification(self):
        self.assertEqual(check_text("V-1、V-9、V-10、V-21、V-7・V-8、V-1〜V-3、V-01、V-0036", "x"), [])

    def test_review_findings(self):
        self.assertEqual(check_text("R4-04、R6-01、R7-CL-04、R9-CX-01、R10-CX-02、R7-CL-01〜03", "x"), [])
        for token in ("R7-CL-4", "R7-CL-004", "R7-CL", "R7-CL-", "R7-XX-04", "R7-cl-04", "R7-4", "R7-004", "R0-01", "R100-01",
                      "R7-CL-04a", "R7-CL-04-1", "R7CL-04", "R7-CLX-04"):
            with self.subTest(token=token):
                self.assertTrue(check_text(f"参照:{token}。", "x"))

    def test_not_ids(self):
        self.assertEqual(check_text("ubuntu-24.04、ap-northeast-1、sha256-01、x/F-1、v1.2", "x"), [])


class MarkerTest(unittest.TestCase):
    def test_valid(self):
        text = "\n".join(
            (mark("requirement", "FR-APP-005"), mark("acceptance", "AC-FR-APP-005-01"), mark("testcase", "TC-FR-APP-005-01"))
        )
        self.assertEqual(check_markers(text, "x"), [])

    def test_invalid(self):
        for kind, value in (("requirement", "FR-APP-5"), ("acceptance", "AC-FR-APP-005"), ("testcase", "TC-01")):
            with self.subTest(kind=kind):
                self.assertTrue(check_markers(mark(kind, value), "x"))
        self.assertTrue(check_markers("@pytest.mark.requirement()", "x"))


class RepositoryTest(unittest.TestCase):
    def test_repository_passes(self):
        self.assertEqual(run(REPO_ROOT), [])


if __name__ == "__main__":
    unittest.main()
