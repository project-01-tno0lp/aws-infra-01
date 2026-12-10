import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from check_lock_hashes import PLATFORMS, check_lock, main, parse_lock, run

HEADER = """# This file is maintained automatically by "terraform init".
# Manual edits may be lost in future updates.
"""
AWS = "registry.terraform.io/hashicorp/aws"
RANDOM = "registry.terraform.io/hashicorp/random"
# ログに出てはいけないハッシュの値の目印
H1_MARK = "AAAA//"


def provider(name=AWS, h1=4, zh=3, one_line=False):
    # base64 の値は `/` と `+` を含み得るため、`//` を含む値で読み違えないことも確かめる。
    hashes = [f"h1:{H1_MARK}{index}+bbb=" for index in range(h1)] + [f"zh:{index:064x}" for index in range(zh)]
    if one_line:
        body = "  hashes = [" + ", ".join(f'"{value}"' for value in hashes) + "]\n"
    else:
        body = "  hashes = [\n" + "".join(f'    "{value}",\n' for value in hashes) + "  ]\n"
    return (
        f'provider "{name}" {{\n'
        '  version     = "6.20.0"\n'
        '  constraints = "~> 6.20"\n'
        f"{body}"
        "}\n"
    )


def write_root(repo, root, lock=None):
    directory = repo / root
    directory.mkdir()
    (directory / "versions.tf").write_text("", encoding="utf-8")
    if lock is not None:
        (directory / ".terraform.lock.hcl").write_text(lock, encoding="utf-8")


def quiet(function, *args):
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(io.StringIO()):
        result = function(*args)
    return result, output.getvalue()


class ParseTest(unittest.TestCase):
    """ロックファイルの読み取り(AC-NFR-SEC-013-03)。"""

    def test_terraform_format(self):
        text = HEADER + "\n" + provider() + "\n" + provider(RANDOM, h1=5)
        providers, errors = parse_lock(text)
        self.assertEqual(errors, [])
        self.assertEqual(len(providers[AWS]), 7)
        self.assertEqual(len(providers[RANDOM]), 8)

    def test_realistic_lock_with_comments_and_attributes_around_hashes(self):
        # (a) 実際の出力に近い形:先頭の `#` のコメント、hashes の前後の属性、ブロックの中のコメントと空行
        text = (
            HEADER
            + "\n"
            + f'provider "{AWS}" {{\n'
            + '  version     = "6.20.0"\n'
            + "  # 版の制約はルートモジュールの required_providers から\n"
            + "\n"
            + "  hashes = [\n"
            + "".join(f'    "h1:{H1_MARK}{index}+bbb=",\n' for index in range(4))
            + '    "zh:00ff",\n'
            + "  ]\n"
            + '  constraints = "~> 6.20"\n'
            + "}\n"
        )
        providers, errors = parse_lock(text)
        self.assertEqual(errors, [])
        self.assertEqual(len(providers[AWS]), 5)
        self.assertEqual(check_lock(text, "org/.terraform.lock.hcl"), [])

    def test_one_line_hashes(self):
        providers, errors = parse_lock(provider(one_line=True))
        self.assertEqual(errors, [])
        self.assertEqual(len(providers[AWS]), 7)

    def test_unreadable(self):
        cases = {
            "外の行": "terraform {\n}\n",
            "閉じない hashes": 'provider "a" {\n  hashes = [\n    "h1:x",\n',
            "閉じない provider": 'provider "a" {\n  version = "1"\n',
            "重なる provider": provider("a") + provider("a"),
            "ブロックの中の知らない属性": provider().replace('  version     = "6.20.0"\n', '  source = "x"\n'),
            "ブロックの中の入れ子": provider().replace("}\n", "  extra {\n  }\n}\n"),
            "引用符のない版": provider().replace('"6.20.0"', "6.20.0"),
            "hashes の中の引用符のない値": provider().replace('    "zh:', '    zh:"', 1),
        }
        for label, text in cases.items():
            with self.subTest(label=label):
                self.assertTrue(parse_lock(text)[1])
                self.assertTrue(check_lock(text, "x"))


class CheckTest(unittest.TestCase):
    """各プロバイダーの h1: のハッシュの数(AC-NFR-SEC-013-03)。"""

    def test_enough_h1(self):
        self.assertEqual(len(PLATFORMS), 4)
        self.assertEqual(check_lock(HEADER + provider(h1=4), "org/.terraform.lock.hcl"), [])
        self.assertEqual(check_lock(provider(h1=6), "x"), [])

    def test_single_platform_init(self):
        # 1つのプラットフォームで init しただけのロック:h1 が1つ、zh がすべてのプラットフォームの分
        errors = check_lock(provider(h1=1, zh=14), "org/.terraform.lock.hcl")
        self.assertEqual(len(errors), 1)
        self.assertIn("h1: のハッシュが 1 個", errors[0])
        self.assertNotIn(H1_MARK, errors[0])

    def test_zh_not_counted(self):
        self.assertTrue(check_lock(provider(h1=3, zh=20), "x"))

    def test_duplicate_h1_counted_once(self):
        text = provider(h1=3).replace(f'"h1:{H1_MARK}0+bbb=",', f'"h1:{H1_MARK}0+bbb=",\n    "h1:{H1_MARK}0+bbb=",')
        self.assertEqual(len(parse_lock(text)[0][AWS]), 7)
        self.assertTrue(check_lock(text, "x"))

    def test_second_provider_short(self):
        # (b) 1つ目は足りていて、2つ目だけ足りない
        errors = check_lock(HEADER + provider(AWS, h1=4) + "\n" + provider(RANDOM, h1=2), "org/.terraform.lock.hcl")
        self.assertEqual(errors, [f"org/.terraform.lock.hcl: {RANDOM} の h1: のハッシュが 2 個(必要な数は 4)"])

    def test_no_hashes_or_no_provider(self):
        self.assertTrue(check_lock('provider "a" {\n  version = "1"\n}\n', "x"))
        self.assertTrue(check_lock(HEADER, "x"))


class RunTest(unittest.TestCase):
    """ルートモジュールごとの検査と出力(AC-NFR-SEC-013-03)。"""

    def test_skip_roots_without_tf(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "org").mkdir()
            (errors, checked), output = quiet(run, repo)
            self.assertEqual((errors, checked), ([], 0))
            self.assertIn("skip: org", output)

    def test_missing_lock_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            write_root(repo, "org")
            (errors, checked), _ = quiet(run, repo)
            self.assertEqual(errors, ["org/.terraform.lock.hcl がない"])
            self.assertEqual(checked, 0)

    def test_mixed_roots(self):
        # (c) org は .tf がなく飛ばし、bootstrap は足りない。environments は足りている
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "org").mkdir()
            write_root(repo, "bootstrap", HEADER + provider(h1=2))
            write_root(repo, "environments", HEADER + provider(h1=4))
            (errors, checked), output = quiet(run, repo)
            self.assertIn("skip: org", output)
            self.assertEqual(checked, 2)
            self.assertEqual(errors, [f"bootstrap/.terraform.lock.hcl: {AWS} の h1: のハッシュが 2 個(必要な数は 4)"])

    def test_main_exit_code_and_no_hash_values_in_output(self):
        # (d) 成功でも失敗でも、出力にハッシュの値を出さない
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            write_root(repo, "org", HEADER + provider(h1=4))
            code, output = quiet(main, ["--repo", tmp, "org"])
            self.assertEqual(code, 0)
            self.assertNotIn(H1_MARK, output)
            self.assertNotIn("zh:", output)
            (repo / "org" / ".terraform.lock.hcl").write_text(HEADER + provider(h1=1) + provider(RANDOM, h1=0), encoding="utf-8")
            code, output = quiet(main, ["--repo", tmp, "org"])
            self.assertEqual(code, 1)
            self.assertIn("::error::", output)
            self.assertNotIn(H1_MARK, output)
            self.assertNotIn("zh:", output)

    def test_unknown_root_rejected(self):
        with self.assertRaises(SystemExit):
            quiet(main, ["modules"])


if __name__ == "__main__":
    unittest.main()
