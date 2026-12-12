import pytest

from postern.errors import ReconcileError
from postern.reconcile import column_checksum, reconcile


def write(path, text, encoding="utf-8"):
    path.write_bytes(text.encode(encoding))
    return path


@pytest.fixture
def source(tmp_path):
    return write(tmp_path / "source.csv", "id,name,city\n1,Ada,Leeds\n2,Bea,Pune\n3,Cy,Köln\n")


def test_identical_tables_match_in_any_row_order(tmp_path, source):
    target = write(tmp_path / "t.csv", "id,name,city\r\n3,Cy,Köln\r\n1,Ada,Leeds\r\n2,Bea,Pune\r\n")
    r = reconcile(source, target, "id")
    assert r.ok and r.source_rows == r.target_rows == 3
    assert all(v["source"] == v["target"] for v in r.column_checksums.values())


def test_missing_extra_and_changed_rows(tmp_path, source):
    target = write(tmp_path / "t.csv", "id,name,city\n1,Ada,York\n2,Bea,Pune\n4,Dee,Oslo\n")
    r = reconcile(source, target, "id")
    assert not r.ok
    assert r.missing_in_target == ["3"] and r.unexpected_in_target == ["4"]
    assert r.mismatched_cells == {"name": 0, "city": 1}
    assert r.mismatch_examples == [{"key": "1", "column": "city", "source": "Leeds", "target": "York"}]


def test_column_differences(tmp_path, source):
    target = write(tmp_path / "t.csv", "id,city,name,notes\n1,Leeds,Ada,\n2,Pune,Bea,\n3,Köln,Cy,\n")
    r = reconcile(source, target, "id")
    assert r.columns_only_in_target == ["notes"] and not r.ok
    assert r.mismatched_cells == {"name": 0, "city": 0}


def test_byte_order_mark_and_header_only_files(tmp_path):
    a = write(tmp_path / "a.csv", "﻿id,v\n")
    b = write(tmp_path / "b.csv", "id,v\n")
    r = reconcile(a, b, "id")
    assert r.ok and r.source_rows == 0


@pytest.mark.parametrize(
    "text, message",
    [
        ("", "file is empty"),
        ("name,city\nAda,Leeds\n", "key column 'id' not found"),
        ("id,id\n1,1\n", "duplicate column names"),
        ("id,name\n1,Ada\n1,Bea\n", "duplicate key '1'"),
        ("id,name\n1,Ada,extra\n", "expected 2 values, found 3"),
    ],
)
def test_bad_inputs_fail_loudly(tmp_path, source, text, message):
    bad = write(tmp_path / "bad.csv", text)
    with pytest.raises(ReconcileError, match=message):
        reconcile(source, bad, "id")


def test_missing_and_non_utf8_files(tmp_path, source):
    with pytest.raises(ReconcileError, match="file not found"):
        reconcile(source, tmp_path / "nope.csv", "id")
    latin = write(tmp_path / "latin.csv", "id,city\n1,K\xf6ln\n", encoding="latin-1")
    with pytest.raises(ReconcileError, match="not UTF-8"):
        reconcile(source, latin, "id")


def test_checksum_is_order_independent_and_unambiguous():
    assert column_checksum(["a", "b"]) == column_checksum(["b", "a"])
    assert column_checksum(["ab", "c"]) != column_checksum(["a", "bc"])
    assert column_checksum([]) == column_checksum([])
