import ast
import json
from pathlib import Path

from postern.cli import example_text, main


def run(capsys, *args):
    code = main(list(args))
    out, err = capsys.readouterr()
    return code, out, err


def test_full_workflow(tmp_path, capsys):
    estate = tmp_path / "estate.json"
    assert run(capsys, "example", "--out", str(estate))[0] == 0
    code, out, _ = run(capsys, "check", str(estate))
    assert code == 0 and "valid: Example Regional Health Network (fictional example)" in out
    code, out, _ = run(capsys, "score", str(estate))
    assert code == 0 and "Exit readiness" in out and "A heuristic score, not a certification" in out
    code, out, _ = run(capsys, "score", str(estate), "--json")
    assert code == 0 and json.loads(out)["estate"]["fictional"] is True
    bundle = tmp_path / "bundle"
    code, out, _ = run(capsys, "export", str(estate), "--out", str(bundle))
    assert code == 0 and "wrote 19 files" in out
    code, out, _ = run(capsys, "verify", str(bundle))
    assert code == 0 and "bundle verified" in out
    (bundle / "lineage" / "openlineage.jsonl").write_text("not json\n")
    code, out, _ = run(capsys, "verify", str(bundle), "--json")
    assert code == 1 and json.loads(out)["ok"] is False


def test_example_prints_valid_json(capsys):
    code, out, _ = run(capsys, "example")
    assert code == 0 and json.loads(out) == json.loads(example_text())


def test_errors_exit_2_without_a_traceback(tmp_path, capsys):
    code, _, err = run(capsys, "score", str(tmp_path / "missing.json"))
    assert code == 2 and err.startswith("error: ") and "Traceback" not in err
    bad = tmp_path / "bad.json"
    bad.write_text('{"manifest_version": "0.1"}', encoding="utf-8")
    code, _, err = run(capsys, "check", str(bad))
    assert code == 2 and "$.estate: expected an object, got null" in err


def test_export_refuses_to_overwrite(tmp_path, capsys):
    estate = tmp_path / "estate.json"
    run(capsys, "example", "--out", str(estate))
    bundle = tmp_path / "b"
    run(capsys, "export", str(estate), "--out", str(bundle))
    code, _, err = run(capsys, "export", str(estate), "--out", str(bundle))
    assert code == 2 and "--force" in err
    assert run(capsys, "export", str(estate), "--out", str(bundle), "--force")[0] == 0


def test_reconcile_exit_codes(tmp_path, capsys):
    a = tmp_path / "a.csv"
    b = tmp_path / "b.csv"
    a.write_text("id,v\n1,x\n", encoding="utf-8")
    b.write_text("id,v\n1,x\n", encoding="utf-8")
    code, out, _ = run(capsys, "reconcile", str(a), str(b), "--key", "id")
    assert code == 0 and "tables match" in out
    b.write_text("id,v\n1,y\n", encoding="utf-8")
    code, out, _ = run(capsys, "reconcile", str(a), str(b), "--key", "id", "--json")
    assert code == 1 and json.loads(out)["mismatched_cells"] == {"v": 1}


def test_package_makes_no_network_calls():
    """Postern claims no telemetry. Enforce it: no network module is imported anywhere."""
    banned = {"socket", "urllib", "http", "requests", "httpx", "ftplib", "smtplib", "ssl", "asyncio"}
    src = Path(__file__).parents[1] / "src" / "postern"
    for path in src.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            for name in names:
                assert name.split(".")[0] not in banned, f"{path.name} imports {name}"


def test_site_data_matches_the_current_tool():
    """The website shows real output. Fail if site/assets/sample-data.js is stale."""
    import importlib.util

    root = Path(__file__).parents[1]
    spec = importlib.util.spec_from_file_location("build_site_data", root / "scripts" / "build_site_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = (root / "site" / "assets" / "sample-data.js").read_text(encoding="utf-8")
    shipped = json.loads(text.split("= ", 1)[1].rstrip().rstrip(";"))
    fresh = module.build(shipped["repo"])
    assert shipped == fresh, "run: python scripts/build_site_data.py"
