import hashlib
import json

import pytest

from postern.bundle import build_files, write_bundle
from postern.errors import BundleError
from postern.verify import verify_bundle

from conftest import build


def make(tmp_path, data, name="bundle"):
    out = tmp_path / name
    write_bundle(out, build_files(build(data), data))
    return out


def statuses(result):
    return {c.name: c.status for c in result.checks}


def test_build_is_deterministic(example):
    assert build_files(build(example), example) == build_files(build(example), example)


def test_written_bundle_verifies(tmp_path, example):
    out = make(tmp_path, example)
    result = verify_bundle(out)
    assert result.ok, result.to_dict()
    assert set(statuses(result).values()) == {"pass"}
    assert not list(tmp_path.glob(".*postern-tmp*"))


def test_sha256sums_matches_standard_tool_format(tmp_path, minimal):
    out = make(tmp_path, minimal)
    for line in (out / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, path = line.split("  ", 1)
        assert hashlib.sha256((out / path).read_bytes()).hexdigest() == digest
    assert b"\r\n" not in (out / "meaning" / "schema.sql").read_bytes()


@pytest.mark.parametrize(
    "tamper, check, message",
    [
        (lambda b: (b / "meaning" / "schema.sql").write_bytes(b"DROP TABLE x;\n"), "file hashes", "changed meaning/schema.sql"),
        (lambda b: (b / "meaning" / "schema.json").unlink(), "file hashes", "missing meaning/schema.json"),
        (lambda b: (b / "extra.txt").write_text("hello"), "file hashes", "unlisted file extra.txt"),
        (lambda b: (b / "SHA256SUMS").unlink(), "SHA256SUMS", "SHA256SUMS is missing"),
    ],
)
def test_tampering_is_detected(tmp_path, minimal, tamper, check, message):
    out = make(tmp_path, minimal)
    tamper(out)
    result = verify_bundle(out)
    assert not result.ok
    failed = next(c for c in result.checks if c.name == check)
    assert failed.status == "fail" and message in failed.detail


def test_consistent_tampering_is_caught_by_the_rebuild(tmp_path, minimal):
    """Someone edits a policy and updates both hash lists. Only the rebuild notices."""
    out = make(tmp_path, minimal)
    policy = out / "permissions" / "policies.cedar"
    policy.write_bytes(policy.read_bytes().replace(b"forbid", b"permit"))
    manifest = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        data = (out / entry["path"]).read_bytes()
        entry["sha256"], entry["bytes"] = hashlib.sha256(data).hexdigest(), len(data)
    (out / "MANIFEST.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
    sums = "".join(f"{hashlib.sha256((out / p).read_bytes()).hexdigest()}  {p}\n" for p in sorted([e["path"] for e in manifest["files"]] + ["MANIFEST.json"]))
    (out / "SHA256SUMS").write_bytes(sums.encode())
    result = verify_bundle(out)
    s = statuses(result)
    assert s["file hashes"] == "pass" and s["SHA256SUMS"] == "pass"
    assert s["rebuild"] == "fail" and not result.ok


def test_source_changes_are_detected(tmp_path, minimal):
    out = make(tmp_path, minimal)
    source = out / "source" / "estate.json"
    source.write_bytes(source.read_bytes().replace(b"Tiny estate", b"Other estate"))
    assert statuses(verify_bundle(out))["source manifest"] == "fail"


def test_verify_handles_non_bundles(tmp_path):
    assert verify_bundle(tmp_path / "nope").checks[0].status == "fail"
    (tmp_path / "MANIFEST.json").write_text("[1, 2]")
    result = verify_bundle(tmp_path)
    assert not result.ok and "not a Postern bundle manifest" in result.checks[0].detail


def test_refuses_to_overwrite_without_force(tmp_path, minimal):
    out = make(tmp_path, minimal)
    with pytest.raises(BundleError, match="--force"):
        write_bundle(out, build_files(build(minimal), minimal))
    minimal["estate"]["name"] = "Renamed estate"
    write_bundle(out, build_files(build(minimal), minimal), force=True)
    assert "Renamed estate" in (out / "README.md").read_text(encoding="utf-8")
    assert verify_bundle(out).ok


def test_never_deletes_a_folder_that_is_not_a_bundle(tmp_path, minimal):
    precious = tmp_path / "precious"
    precious.mkdir()
    (precious / "notes.txt").write_text("keep me")
    with pytest.raises(BundleError, match="not a Postern bundle"):
        write_bundle(precious, build_files(build(minimal), minimal), force=True)
    assert (precious / "notes.txt").read_text() == "keep me"


def test_writes_into_an_existing_empty_folder(tmp_path, minimal):
    empty = tmp_path / "empty"
    empty.mkdir()
    write_bundle(empty, build_files(build(minimal), minimal))
    assert verify_bundle(empty).ok


def test_refuses_a_file_as_destination(tmp_path, minimal):
    target = tmp_path / "file.txt"
    target.write_text("x")
    with pytest.raises(BundleError, match="not a folder"):
        write_bundle(target, build_files(build(minimal), minimal))


def test_bundle_from_another_version_cannot_pass(tmp_path, minimal):
    """Without a rebuild the hashes only prove the files agree with each other, so it must fail."""
    out = make(tmp_path, minimal)
    manifest = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    manifest["version"] = "0.0.1"
    (out / "MANIFEST.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
    result = verify_bundle(out)
    assert not result.ok
    assert statuses(result)["rebuild"] == "fail"
    # The hash lists no longer agree with the edited MANIFEST.json, which must also be reported.
    assert statuses(result)["SHA256SUMS"] == "fail"


def test_names_with_semicolons_verify(tmp_path, minimal):
    minimal["estate"]["name"] = "Tiny; estate"
    minimal["object_types"][0]["name"] = "Customer; retail"
    out = make(tmp_path, minimal)
    assert verify_bundle(out).ok, verify_bundle(out).to_dict()


def test_tampered_bundle_with_a_different_version_fails(tmp_path, minimal):
    out = make(tmp_path, minimal)
    policy = out / "permissions" / "policies.cedar"
    policy.write_bytes(policy.read_bytes() + b"permit (principal, action, resource);\n")
    manifest = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    manifest["version"] = "0.1.1"
    for entry in manifest["files"]:
        data = (out / entry["path"]).read_bytes()
        entry["sha256"], entry["bytes"] = hashlib.sha256(data).hexdigest(), len(data)
    (out / "MANIFEST.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
    sums = "".join(f"{hashlib.sha256((out / p).read_bytes()).hexdigest()}  {p}\n" for p in sorted([e["path"] for e in manifest["files"]] + ["MANIFEST.json"]))
    (out / "SHA256SUMS").write_bytes(sums.encode())
    result = verify_bundle(out)
    assert not result.ok and statuses(result)["rebuild"] == "fail"


@pytest.mark.parametrize("files", [[1], [{"path": "../outside.txt", "sha256": "0" * 64, "bytes": 1}], [{"path": "/etc/passwd", "sha256": "0" * 64, "bytes": 1}], [{"sha256": "x"}]])
def test_malformed_manifest_entries_fail_cleanly(tmp_path, files):
    (tmp_path / "MANIFEST.json").write_text(json.dumps({"tool": "postern", "version": "0.1.0", "files": files}))
    result = verify_bundle(tmp_path)
    assert not result.ok and result.checks[0].name == "manifest" and result.checks[0].status == "fail"


def test_force_refuses_a_bundle_folder_holding_other_files(tmp_path, minimal):
    out = make(tmp_path, minimal)
    (out / ".git").mkdir()
    (out / ".git" / "HEAD").write_text("ref: refs/heads/main")
    with pytest.raises(BundleError, match="not part of the bundle"):
        write_bundle(out, build_files(build(minimal), minimal), force=True)
    assert (out / ".git" / "HEAD").exists()
