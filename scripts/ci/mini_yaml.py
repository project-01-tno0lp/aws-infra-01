"""ワークフローの検査に使う、YAML の一部だけを読む読み取り器。

CI の検査は標準ライブラリだけで動かす(依存のパッケージを増やさない。要件定義書 NFR-SEC-013)。
そのため、このリポジトリのワークフローで使う書き方だけに対応し、それ以外の書き方は
UnsupportedYaml で止める。止まった場合は、ワークフローの書き方をこの範囲に合わせる。

対応する書き方:
- ブロックのマッピング(`key: value`、`key:` の後に字下げした子)
- ブロックのシーケンス(`- value`、`- key: value` で始まるマッピング)
- ブロックスカラー(`|`、`|-`、`>`、`>-` 等)は文字列として読む
- フロー形式は、`[a, b]` の単純な並びと、`{}`・`[]` だけ
- コメント(行頭、または空白の後の `#`)

対応しない書き方: アンカー・エイリアス(`&`・`*`)、複数行のフロー形式、`?` のキー、複数の文書。
値の型の変換(真偽値・数値)はせず、すべて文字列として返す。
"""

from __future__ import annotations

import re
from dataclasses import dataclass


class UnsupportedYaml(ValueError):
    """この読み取り器が対応しない書き方を見つけたことを表す。"""


@dataclass
class _Line:
    number: int
    indent: int
    text: str


_KEY_RE = re.compile(r"""^(?P<key>"[^"]*"|'[^']*'|[^\s"'#:][^:#]*?)\s*:(?:\s+(?P<value>.*))?$""")
_BLOCK_SCALAR_RE = re.compile(r"^[|>][+-]?[0-9]?$")


def _strip_comment(text: str) -> str:
    in_single = in_double = False
    for index, char in enumerate(text):
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        elif char == "#" and not in_single and not in_double:
            if index == 0 or text[index - 1] in " \t":
                return text[:index].rstrip()
    return text.rstrip()


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    return text


def _scalar(raw: str, line_number: int) -> object:
    raw = raw.strip()
    if raw[:1] in ("&", "*"):
        raise UnsupportedYaml(f"line {line_number}: アンカー・エイリアスには対応しない")
    if raw == "{}":
        return {}
    if raw == "[]":
        return []
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if any(c in inner for c in "[]{}"):
            raise UnsupportedYaml(f"line {line_number}: 入れ子のフロー形式には対応しない")
        return [_unquote(part.strip()) for part in inner.split(",") if part.strip()]
    if raw.startswith("{") or raw.startswith("["):
        raise UnsupportedYaml(f"line {line_number}: 複数行のフロー形式には対応しない")
    return _unquote(raw)


class _Parser:
    def __init__(self, text: str) -> None:
        self.raw_lines = text.splitlines()
        self.lines: list[_Line] = []
        for number, raw in enumerate(self.raw_lines, start=1):
            if raw.strip() in ("---", "..."):
                if self.lines:
                    raise UnsupportedYaml(f"line {number}: 複数の文書には対応しない")
                continue
            if "\t" in raw[: len(raw) - len(raw.lstrip())]:
                raise UnsupportedYaml(f"line {number}: 字下げにタブは使えない")
            stripped = _strip_comment(raw)
            if not stripped.strip():
                continue
            indent = len(stripped) - len(stripped.lstrip(" "))
            self.lines.append(_Line(number, indent, stripped.strip()))
        self.pos = 0

    def parse(self) -> object:
        if not self.lines:
            return None
        node = self._block(self.lines[0].indent)
        if self.pos != len(self.lines):
            line = self.lines[self.pos]
            raise UnsupportedYaml(f"line {line.number}: 字下げが合わない")
        return node

    def _block(self, indent: int) -> object:
        line = self.lines[self.pos]
        if line.text == "-" or line.text.startswith("- "):
            return self._sequence(indent)
        return self._mapping(indent)

    def _block_scalar(self, parent_indent: int, start_number: int) -> str:
        # ブロックスカラーの中身は、コメントの規則を当てず、元の行から取り出す。
        collected: list[str] = []
        index = start_number  # 0 始まりの、次の元の行
        while index < len(self.raw_lines):
            raw = self.raw_lines[index]
            if raw.strip() and len(raw) - len(raw.lstrip(" ")) <= parent_indent:
                break
            collected.append(raw)
            index += 1
        while self.pos < len(self.lines) and self.lines[self.pos].number <= index:
            self.pos += 1
        non_blank = [c for c in collected if c.strip()]
        if not non_blank:
            return ""
        cut = min(len(c) - len(c.lstrip(" ")) for c in non_blank)
        return "\n".join(c[cut:] for c in collected).rstrip("\n") + "\n"

    def _value_after_key(self, value: str | None, key_indent: int, line: _Line) -> object:
        if value is None or value == "":
            if self.pos < len(self.lines) and self.lines[self.pos].indent > key_indent:
                return self._block(self.lines[self.pos].indent)
            if (
                self.pos < len(self.lines)
                and self.lines[self.pos].indent == key_indent
                and self.lines[self.pos].text.startswith("- ")
            ):
                return self._sequence(key_indent)
            return None
        if _BLOCK_SCALAR_RE.match(value):
            return self._block_scalar(key_indent, line.number)
        return _scalar(value, line.number)

    def _mapping(self, indent: int) -> dict:
        result: dict = {}
        while self.pos < len(self.lines):
            line = self.lines[self.pos]
            if line.indent < indent:
                break
            if line.indent > indent:
                raise UnsupportedYaml(f"line {line.number}: 字下げが合わない")
            if line.text.startswith("- ") or line.text == "-":
                break
            if line.text.startswith("?"):
                raise UnsupportedYaml(f"line {line.number}: `?` のキーには対応しない")
            match = _KEY_RE.match(line.text)
            if not match:
                raise UnsupportedYaml(f"line {line.number}: マッピングの行として読めない")
            key = _unquote(match.group("key").strip())
            if key in result:
                raise UnsupportedYaml(f"line {line.number}: キー {key!r} が重複している")
            self.pos += 1
            result[key] = self._value_after_key(match.group("value"), indent, line)
        return result

    def _sequence(self, indent: int) -> list:
        result: list = []
        while self.pos < len(self.lines):
            line = self.lines[self.pos]
            if line.indent < indent or not (line.text.startswith("- ") or line.text == "-"):
                if line.indent > indent:
                    raise UnsupportedYaml(f"line {line.number}: 字下げが合わない")
                break
            if line.indent > indent:
                raise UnsupportedYaml(f"line {line.number}: 字下げが合わない")
            content = line.text[1:].strip()
            item_indent = indent + 2
            self.pos += 1
            if content == "":
                if self.pos < len(self.lines) and self.lines[self.pos].indent > indent:
                    result.append(self._block(self.lines[self.pos].indent))
                else:
                    result.append(None)
                continue
            match = _KEY_RE.match(content)
            if match:
                # `- key: value` は、`- ` の後ろを字下げの位置とするマッピングの始まりとして読む。
                self.pos -= 1
                self.lines[self.pos] = _Line(line.number, item_indent, content)
                result.append(self._mapping(item_indent))
            else:
                result.append(_scalar(content, line.number))
        return result


def loads(text: str) -> object:
    """YAML の文字列を読み、dict・list・str・None の組み合わせを返す。"""
    return _Parser(text).parse()
