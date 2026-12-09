import contextlib
import gzip
import io
import os
import sys
import tarfile
import unittest
from unittest import mock

from check_image_secrets import OVERLAP, evaluate, main, scan_stream


def fake_token(prefix: str = "gh" + "s_") -> str:
    # 本物のトークンではない。ソースに形をそのまま書くと gitleaks に検出されるため、実行時に組み立てる。
    return prefix + "A1b2C3d4" * 5


def make_tar(members: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return out.getvalue()


def run(
    data: bytes, token: str = "", as_tar: bool = False, chunk_size: int = 1 << 20, value_only: bool = False
) -> bool:
    ok, _ = evaluate(io.BytesIO(data), token, as_tar, chunk_size, value_only)
    return ok


def run_main(args: list[str], data: bytes, token: str | None) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_TOKEN"}
    if token is not None:
        env["GITHUB_TOKEN"] = token
    stdin = io.TextIOWrapper(io.BytesIO(data))
    out = io.StringIO()
    with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(sys, "stdin", stdin), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = main(["check_image_secrets.py", *args])
    return code, out.getvalue()


class TextInputTest(unittest.TestCase):
    def test_clean_input_passes(self):
        data = b'RUN --mount=type=secret,id=github_token GITHUB_TOKEN="$token" tflint --init\n'
        self.assertTrue(run(data))
        self.assertTrue(run(data, token="unrelated-value-xyz"))

    def test_token_form_fails(self):
        for prefix in ("gh" + "s_", "gh" + "p_", "github" + "_pat_"):
            with self.subTest(prefix=prefix):
                self.assertFalse(run(b"ENV X=" + fake_token(prefix).encode() + b"\n"))

    def test_literal_token_value_fails(self):
        value = "not-a-token-shape-0123456789"
        self.assertFalse(run(b"|1 T=" + value.encode() + b" /bin/sh -c true\n", token=value))

    def test_empty_input_fails(self):
        self.assertFalse(run(b""))
        self.assertFalse(run(b"", as_tar=True))

    def test_match_across_chunk_boundary_counted_once(self):
        value = "boundary-value-0123456789"
        chunk = 5000
        # 塊の境目の前後・持ち越しの境目(chunk - OVERLAP)の前後に置き、どこでもちょうど1回数えることを確かめる。
        for pos in (0, chunk - OVERLAP - 5, chunk - OVERLAP, chunk - 10, chunk - 1, chunk, 3 * chunk - 7):
            for text, token, index in ((value, value, 1), (fake_token(), "", 0)):
                with self.subTest(pos=pos, index=index):
                    data = b"." * pos + text.encode() + b"." * (2 * chunk)
                    counts = scan_stream(io.BytesIO(data), token, chunk)
                    self.assertEqual(counts[index], 1)
                    self.assertFalse(run(data, token=token, chunk_size=chunk))

    def test_output_does_not_contain_value(self):
        value = "secret-value-0123456789"
        _, lines = evaluate(io.BytesIO(value.encode() + b"\n" + fake_token().encode()), value, False)
        joined = "\n".join(lines)
        self.assertNotIn(value, joined)
        self.assertNotIn(fake_token(), joined)


class TarInputTest(unittest.TestCase):
    def test_clean_tar_passes(self):
        self.assertTrue(run(make_tar({"blobs/a": b"hello", "manifest.json": b"{}"}), as_tar=True))

    def test_token_in_plain_layer_fails(self):
        layer = make_tar({"home/node/x": fake_token().encode()})
        self.assertFalse(run(make_tar({"blobs/a": layer}), as_tar=True))

    def test_token_in_gzip_layer_fails(self):
        value = "gzip-value-0123456789"
        layer = gzip.compress(make_tar({"home/node/x": value.encode()}))
        self.assertFalse(run(make_tar({"blobs/a": layer}), token=value, as_tar=True))

    def test_zstd_layer_fails(self):
        self.assertFalse(run(make_tar({"blobs/a": b"\x28\xb5\x2f\xfd" + b"0" * 16}), as_tar=True))

    def test_non_tar_input_fails(self):
        self.assertFalse(run(b"not a tar" * 100, as_tar=True))

    def test_broken_gzip_layer_fails(self):
        good = gzip.compress(bytes(range(256)) * 40)
        broken = good[:10] + b"\xff" * 40 + good[50:]
        self.assertFalse(run(make_tar({"blobs/a": broken}), as_tar=True))

    def test_value_only_ignores_token_form(self):
        value = "value-only-0123456789"
        layer = make_tar({"usr/bin/tool": fake_token().encode()})
        self.assertTrue(run(make_tar({"blobs/a": layer}), token=value, as_tar=True, value_only=True))
        layer = make_tar({"usr/bin/tool": value.encode()})
        self.assertFalse(run(make_tar({"blobs/a": layer}), token=value, as_tar=True, value_only=True))


class MainTest(unittest.TestCase):
    VALUE = "main-value-0123456789"

    def test_usage_errors_return_2(self):
        for args in ([], ["a", "b"], ["a", "--unknown"], ["a", "--value-only"]):
            with self.subTest(args=args):
                code, _ = run_main(args, b"clean", self.VALUE)
                self.assertEqual(code, 2)

    def test_pass_returns_0(self):
        code, out = run_main(["history", "--require-token"], b"clean", self.VALUE)
        self.assertEqual(code, 0)
        self.assertNotIn(self.VALUE, out)

    def test_fail_returns_1(self):
        code, out = run_main(["inspect", "--require-token"], b"x " + self.VALUE.encode(), self.VALUE)
        self.assertEqual(code, 1)
        self.assertNotIn(self.VALUE, out)
        code, _ = run_main(["history"], fake_token().encode(), None)
        self.assertEqual(code, 1)

    def test_require_token_with_empty_token_returns_2(self):
        for token in (None, ""):
            with self.subTest(token=token):
                code, _ = run_main(["history", "--require-token"], b"clean", token)
                self.assertEqual(code, 2)

    def test_value_only_passes_token_form_only_input(self):
        data = make_tar({"blobs/a": make_tar({"usr/bin/tool": fake_token().encode()})})
        code, _ = run_main(["save", "--tar", "--require-token", "--value-only"], data, self.VALUE)
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
