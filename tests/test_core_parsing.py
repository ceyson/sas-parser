"""Unit tests for low-level parsing primitives."""
from __future__ import annotations

from inventory.preprocessing import preprocess
from inventory.statements import split_statements
from inventory.normalize import (normalize_object_name, semantic_signature,
                                  split_libref_member)
from inventory.utils import redact, resolve_macro_vars
from inventory.extractors._common import (parse_dataset_options, split_objects,
                                          split_top_level)


def test_block_comment_blanked_but_lines_preserved():
    raw = "data a; /* a\nmulti line\ncomment */ set b; run;"
    physical, code, is_comment, is_blank = preprocess(raw)
    assert len(physical) == len(code) == 3
    # semicolon inside comment must not appear in code
    assert "comment" not in "".join(code)
    assert "set b" in "".join(code)


def test_star_comment_blanked():
    raw = "* this is a comment;\ndata a; set b; run;"
    physical, code, is_comment, is_blank = preprocess(raw)
    assert is_comment[0] is True
    assert "comment" not in code[0]


def test_semicolon_in_string_not_split():
    raw = "data a; x = 'a;b;c'; run;"
    _, code, _, _ = preprocess(raw)
    stmts = split_statements(code)
    texts = [s.text for s in stmts]
    assert any("'a;b;c'" in t for t in texts)
    # data / assignment / run => 3 statements
    assert len(stmts) == 3


def test_statement_line_numbers():
    raw = "data a;\n  set b;\nrun;"
    _, code, _, _ = preprocess(raw)
    stmts = split_statements(code)
    assert stmts[0].line_start == 1
    assert stmts[1].line_start == 2


def test_normalize_object_name():
    assert normalize_object_name("WORK.Claims_Raw") == "work.claims_raw"
    assert normalize_object_name("src.claims as c") == "src.claims"
    assert normalize_object_name("work.a(keep=x y)") == "work.a"
    assert normalize_object_name('"/net/file.csv"') == "/net/file.csv"


def test_split_libref_member():
    assert split_libref_member("work.claims") == ("work", "claims")
    assert split_libref_member("/net/f.csv") == (None, None)
    assert split_libref_member("claims") == (None, "claims")


def test_macro_resolution_status():
    mv = {"year": "2024"}
    assert resolve_macro_vars("claims_&year.", mv) == ("claims_2024", "fully_resolved")
    _, status = resolve_macro_vars("&undefined.", mv)
    assert status == "unresolved"
    _, status2 = resolve_macro_vars("&year._&undefined.", mv)
    assert status2 == "partially_resolved"
    assert resolve_macro_vars("no refs", mv)[1] == "not_attempted"


def test_redact_credentials():
    assert "secret" not in redact('user=svc password="secret"')
    assert "<REDACTED>" in redact("pwd=abc123")


def test_split_objects_with_options():
    objs = split_objects("a(in=x) b(keep=id name)")
    assert objs[0][0] == "a"
    assert "in=x" in objs[0][1]
    assert objs[1][0] == "b"


def test_parse_dataset_options():
    opts = parse_dataset_options("keep=a b where=(paid > 0) in=z rename=(o=n)")
    assert opts["keep"].strip() == "a b"
    assert "paid > 0" in opts["where"]
    assert opts["in"] == "z"
    assert "o=n" in opts["rename"]


def test_split_top_level_respects_parens():
    parts = split_top_level("a, fn(x, y), b")
    assert parts == ["a", " fn(x, y)", " b"]


def test_semantic_signature_generalizes_constants():
    s1 = semantic_signature("paid_amt > 10000")
    s2 = semantic_signature("paid_amt > 5000")
    assert s1 == s2
