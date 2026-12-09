import tempfile
import unittest
from pathlib import Path

from check_adr import check_adr, check_readme, run

REPO_ROOT = Path(__file__).resolve().parents[3]
NAME = "ADR-0001-public-repository.md"


def adr(number="0001", state="採用", headings=None):
    headings = headings or ["状態", "背景", "選択肢", "決定", "理由", "影響", "関係する要件ID"]
    body = [f"# ADR-{number}: 題名", ""]
    for heading in headings:
        body += [f"## {heading}", state if heading == "状態" else "本文", ""]
    return "\n".join(body)


class AdrTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(check_adr(adr(), NAME), [])
        self.assertEqual(check_adr(adr(state="置き換え(ADR-0002 による)"), NAME), [])
        self.assertEqual(check_adr(adr().replace("## 状態", "## 状態 "), NAME), [])

    def test_file_name(self):
        for name in ("ADR-1-public.md", "ADR-0001_public.md", "ADR-0001-Public.md", "adr-0001-public.md"):
            with self.subTest(name=name):
                self.assertTrue(check_adr(adr(), name))

    def test_title(self):
        self.assertTrue(check_adr(adr(number="0002"), NAME))
        self.assertTrue(check_adr("題名なし\n" + adr(), NAME))

    def test_missing_or_misordered_headings(self):
        self.assertTrue(check_adr(adr(headings=["状態", "背景", "決定", "理由", "影響", "関係する要件ID"]), NAME))
        self.assertTrue(check_adr(adr(headings=["背景", "状態", "選択肢", "決定", "理由", "影響", "関係する要件ID"]), NAME))

    def test_state(self):
        for state in ("決定済み", "", "採用予定", "提案中"):
            with self.subTest(state=state):
                self.assertTrue(check_adr(adr(state=state), NAME))


class ReadmeTest(unittest.TestCase):
    def test_listed_and_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            adr_dir = Path(tmp)
            (adr_dir / NAME).write_text(adr(), encoding="utf-8")
            self.assertEqual(check_readme(f"| [ADR-0001]({NAME}) |", [NAME], adr_dir), [])
            self.assertTrue(check_readme("| ADR-0001 |", [NAME], adr_dir))
            self.assertTrue(check_readme(f"| [x]({NAME}) | [y](ADR-0002-missing.md) |", [NAME], adr_dir))
            self.assertTrue(check_readme(f"本文のリンク [ADR-0001]({NAME})", [NAME], adr_dir))


class RunTest(unittest.TestCase):
    def test_duplicate_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            adr_dir = Path(tmp) / "docs" / "adr"
            adr_dir.mkdir(parents=True)
            names = [NAME, "ADR-0001-other.md"]
            for name in names:
                (adr_dir / name).write_text(adr(), encoding="utf-8")
            (adr_dir / "README.md").write_text("\n".join(f"| [ADR-0001]({n}) |" for n in names), encoding="utf-8")
            self.assertTrue(any("重なる" in e for e in run(Path(tmp))))

    def test_wrong_file_name_is_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            adr_dir = Path(tmp) / "docs" / "adr"
            adr_dir.mkdir(parents=True)
            (adr_dir / "README.md").write_text("", encoding="utf-8")
            (adr_dir / "template.md").write_text("", encoding="utf-8")
            for name in ("adr-0048-x.md", "0048-x.md"):
                (adr_dir / name).write_text(adr(), encoding="utf-8")
                with self.subTest(name=name):
                    self.assertTrue(any(name in e for e in run(Path(tmp))))
                (adr_dir / name).unlink()
            self.assertEqual(run(Path(tmp)), [])

    def test_missing_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(run(Path(tmp)))

    def test_repository_passes(self):
        self.assertEqual(run(REPO_ROOT), [])


if __name__ == "__main__":
    unittest.main()
