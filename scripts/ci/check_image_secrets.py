"""devcontainer のイメージにトークンが残っていないことの検査(docs/detailed-design/cicd.md 1.3)。

標準入力(`docker history --no-trunc`・`docker image inspect`・`docker save` の出力)を bytes で読み、
(a)GitHub のトークンの形の文字列と、(b)環境変数 GITHUB_TOKEN が空でなければその値そのもの、
の箇所を数える(--value-only では (b) だけ)。1件以上、または入力が空なら失敗にする。値は出力せず、件数だけを出す。

使い方:check_image_secrets.py <ラベル> [--tar] [--require-token] [--value-only]
  --tar:入力を tar(`docker save`)として読み、メンバーごとに調べる。gzip で圧縮された層は展開して調べる
        (containerd のイメージストアでは、`docker save` の層が圧縮されていることがあるため)。
  --require-token:GITHUB_TOKEN が空なら、終了コード2で失敗にする(値そのものとの照合が抜けないようにするため)。
  --value-only:値そのものとだけ照らし、トークンの形では調べない。層の中身では、実行ファイル等の定数の文字列が
        形に誤って当たり得る。誤検知を許可の一覧で通さない方針のため、形の照合を外す。--require-token と一緒に使う。
終了コード:0 は通過、1 は検出・入力が空・読めない、2 は使い方の誤り・トークンが空。
"""

from __future__ import annotations

import gzip
import os
import re
import sys
import tarfile
import zlib
from typing import BinaryIO

TOKEN_FORM = re.compile(rb"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}")
# 塊の境目をまたぐ一致を落とさないため、次の塊に持ち越す長さ。トークンの形の最短の一致(31バイト)より十分長くする。
OVERLAP = 4096
CHUNK = 1 << 20
GZIP_MAGIC = b"\x1f\x8b"
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


class UnreadableLayer(Exception):
    pass


class _Prefixed:
    """先頭の数バイトを読んで種類を判定した後、その数バイトを戻して読ませる。"""

    def __init__(self, head: bytes, rest: BinaryIO):
        self._head = head
        self._rest = rest

    def read(self, size: int = -1) -> bytes:
        if self._head:
            if size is None or size < 0:
                data = self._head + self._rest.read()
                self._head = b""
                return data
            data = self._head[:size]
            self._head = self._head[size:]
            if len(data) < size:
                data += self._rest.read(size - len(data))
            return data
        return self._rest.read(size)


def _count(buf: bytes, limit: int, patterns: list[re.Pattern[bytes]], counts: list[int]) -> None:
    for i, pattern in enumerate(patterns):
        for match in pattern.finditer(buf):
            if match.start() >= limit:
                break
            counts[i] += 1


def scan_stream(
    stream: BinaryIO, token: str, chunk_size: int = CHUNK, check_form: bool = True
) -> tuple[int, int, int]:
    """(トークンの形の箇所数、値そのものの箇所数、読んだバイト数)を返す。"""
    # 形の照合を省くときも、数える位置をそろえるため、当たらない形(空の集合)を置く。
    # このとき形の箇所数は常に0になり、判定は値そのものの箇所数だけで決まる。
    patterns = [TOKEN_FORM if check_form else re.compile(rb"(?!)")]
    overlap = OVERLAP
    if token:
        value = token.encode()
        patterns.append(re.compile(re.escape(value)))
        overlap = max(OVERLAP, len(value))
    counts = [0] * len(patterns)
    carry = b""
    total = 0
    while True:
        chunk = stream.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        buf = carry + chunk
        cut = max(0, len(buf) - overlap)
        _count(buf, cut, patterns, counts)
        carry = buf[cut:]
    _count(carry, len(carry) + 1, patterns, counts)
    value_count = counts[1] if token else 0
    return counts[0], value_count, total


def _open_member(raw: BinaryIO) -> BinaryIO:
    head = raw.read(4)
    if head.startswith(GZIP_MAGIC):
        return gzip.GzipFile(fileobj=_Prefixed(head, raw))  # type: ignore[arg-type]
    if head == ZSTD_MAGIC:
        raise UnreadableLayer("zstd で圧縮された層は、標準ライブラリで展開できない")
    return _Prefixed(head, raw)  # type: ignore[return-value]


def scan_tar(
    stream: BinaryIO, token: str, chunk_size: int = CHUNK, check_form: bool = True
) -> tuple[int, int, int]:
    form_total = value_total = byte_total = 0
    members = 0
    with tarfile.open(fileobj=stream, mode="r|") as archive:
        for member in archive:
            if not member.isfile():
                continue
            members += 1
            raw = archive.extractfile(member)
            if raw is None:
                continue
            form, value, size = scan_stream(_open_member(raw), token, chunk_size, check_form)
            form_total += form
            value_total += value
            byte_total += size
    if members == 0:
        return form_total, value_total, 0
    return form_total, value_total, byte_total


def evaluate(
    stream: BinaryIO, token: str, as_tar: bool, chunk_size: int = CHUNK, value_only: bool = False
) -> tuple[bool, list[str]]:
    lines = []
    check_form = not value_only
    try:
        if as_tar:
            form, value, total = scan_tar(stream, token, chunk_size, check_form)
        else:
            form, value, total = scan_stream(stream, token, chunk_size, check_form)
    except (UnreadableLayer, tarfile.TarError, OSError, EOFError, zlib.error) as exc:
        return False, [f"入力を読めなかった({type(exc).__name__}: {exc})"]
    if total == 0:
        return False, ["入力が空だった"]
    lines.append(f"読んだバイト数:{total}")
    if check_form:
        lines.append(f"GitHub のトークンの形:{form} 箇所")
    else:
        lines.append("トークンの形では調べない(--value-only)")
    if token:
        lines.append(f"GITHUB_TOKEN の値そのもの:{value} 箇所")
    else:
        lines.append("GITHUB_TOKEN が空のため、値そのものとは照らさない")
    return form == 0 and value == 0, lines


OPTIONS = {"--tar", "--require-token", "--value-only"}
USAGE = "使い方:check_image_secrets.py <ラベル> [--tar] [--require-token] [--value-only]"


def main(argv: list[str]) -> int:
    options = {a for a in argv[1:] if a.startswith("-")}
    args = [a for a in argv[1:] if not a.startswith("-")]
    if len(args) != 1 or not options <= OPTIONS:
        print(USAGE, file=sys.stderr)
        return 2
    if "--value-only" in options and "--require-token" not in options:
        print("--value-only は --require-token と一緒に使う(値がないと何も照らさないため)", file=sys.stderr)
        return 2
    label = args[0]
    token = os.environ.get("GITHUB_TOKEN", "")
    if "--require-token" in options and not token:
        print(f"{label}: GITHUB_TOKEN が空である(--require-token)", file=sys.stderr)
        return 2
    ok, lines = evaluate(
        sys.stdin.buffer, token, "--tar" in options, value_only="--value-only" in options
    )
    for line in lines:
        print(f"{label}: {line}")
    print(f"{label}: result: " + ("pass" if ok else "fail"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
