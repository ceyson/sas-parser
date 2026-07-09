"""Shared parsing helpers for extractors."""
from __future__ import annotations

import re


def split_top_level(text: str, sep: str = ",") -> list[str]:
    """Split on `sep` at parenthesis/quote depth zero."""
    out: list[str] = []
    buf: list[str] = []
    depth = 0
    in_str: str | None = None
    for ch in text:
        if in_str:
            buf.append(ch)
            if ch == in_str:
                in_str = None
            continue
        if ch in "'\"":
            in_str = ch
            buf.append(ch)
            continue
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == sep and depth == 0:
            out.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    if buf:
        out.append("".join(buf))
    return out


def split_objects(raw: str) -> list[tuple[str, str]]:
    """Split a space-separated object list like ``a(in=x) b(keep=id)``.

    Returns list of (object_name, options_raw). Options are the content inside
    the trailing parentheses (may be empty).
    """
    raw = raw.strip()
    results: list[tuple[str, str]] = []
    i = 0
    n = len(raw)
    while i < n:
        while i < n and raw[i].isspace():
            i += 1
        if i >= n:
            break
        # read a name token (may be quoted path)
        if raw[i] in "'\"":
            q = raw[i]
            j = raw.find(q, i + 1)
            if j == -1:
                j = n
            name = raw[i:j + 1]
            i = j + 1
        else:
            j = i
            while j < n and not raw[j].isspace() and raw[j] != "(":
                j += 1
            name = raw[i:j]
            i = j
        # optional (options)
        opts = ""
        if i < n and raw[i] == "(":
            depth = 0
            k = i
            while k < n:
                if raw[k] == "(":
                    depth += 1
                elif raw[k] == ")":
                    depth -= 1
                    if depth == 0:
                        k += 1
                        break
                k += 1
            opts = raw[i + 1: k - 1]
            i = k
        if name:
            results.append((name, opts.strip()))
    return results


_OPT_KEY = re.compile(r"([A-Za-z_]\w*)\s*=\s*")


def _depth_zero_keys(opts: str) -> list[tuple[int, int, str]]:
    """Locate `key=` occurrences that sit at parenthesis depth zero."""
    keys: list[tuple[int, int, str]] = []
    depth = 0
    i = 0
    n = len(opts)
    while i < n:
        ch = opts[i]
        if ch == "(":
            depth += 1
            i += 1
            continue
        if ch == ")":
            depth -= 1
            i += 1
            continue
        if depth == 0:
            m = _OPT_KEY.match(opts, i)
            if m:
                keys.append((m.start(), m.end(), m.group(1).lower()))
                i = m.end()
                continue
        i += 1
    return keys


def parse_dataset_options(opts: str) -> dict[str, str]:
    """Parse dataset options into a dict of lowercased option -> raw value.

    Handles: keep=, drop=, rename=(...), where=(...), in=, obs=, firstobs=.
    Values containing nested parentheses (rename/where) are captured whole.
    """
    result: dict[str, str] = {}
    if not opts:
        return result
    keys = _depth_zero_keys(opts)
    for idx, (kstart, kend, key) in enumerate(keys):
        val_end = keys[idx + 1][0] if idx + 1 < len(keys) else len(opts)
        val = opts[kend:val_end].strip()
        if val.startswith("("):
            depth = 0
            for p, ch in enumerate(val):
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        val = val[: p + 1]
                        break
        result[key] = val.strip().rstrip(",").strip()
    return result


def clean_parens(val: str) -> str:
    v = val.strip()
    if v.startswith("(") and v.endswith(")"):
        return v[1:-1].strip()
    return v
