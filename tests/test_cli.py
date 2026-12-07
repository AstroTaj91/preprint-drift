import json
from pathlib import Path

import jsonschema
import pytest

from conftest import AX, EX, FakeWeb, abs_page, fx

SCHEMA = json.loads((Path(__file__).parent.parent / "schema" / "report.schema.json").read_text())


def test_drift_exit_code_1_and_markdown_on_stdout(run_cli, web3):
    code, out, err = run_cli(["2601.00001", "--watch", "Li_2", "--quiet"], web3)
    assert code == 1
    assert out.startswith("# preprint-drift: arXiv:2601.00001")
    assert "Headline drift: YES" in out
    assert err == ""                      # --quiet


def test_json_stdout_is_valid_and_has_watch_counts(run_cli, web3):
    code, out, _ = run_cli(["https://arxiv.org/abs/2601.00001v2", "--watch", "Li_2,closed form", "--watch",
                            "amplitude", "--json", "-", "--quiet"], web3)
    assert code == 1
    rep = json.loads(out)
    jsonschema.Draft202012Validator(SCHEMA).validate(rep)
    assert rep["headline_drift"] is True and rep["arxiv_id"] == "2601.00001"
    assert set(rep["watch_terms"]) == {"Li_2", "closed form", "amplitude"}
    n = rep["watch_terms"]["Li_2"]
    assert n[0] > 0 and n[1:] == [0, 0]


def test_json_and_md_files_and_no_stdout(run_cli, web3, tmp_path):
    j, m = tmp_path / "r.json", tmp_path / "r.md"
    code, out, err = run_cli(["2601.00001", "--json", str(j), "--md", str(m)], web3)
    assert code == 1 and out == ""
    assert json.loads(j.read_text())["headline_drift"] is True
    assert "Headline drift: YES" in m.read_text()
    assert "fetching" in err              # progress goes to stderr unless --quiet


def test_from_to_range_changes_result(run_cli, web3):
    code, out, _ = run_cli(["2601.00001", "--from", "2", "--to", "3", "--json", "-", "--quiet"], web3)
    rep = json.loads(out)
    assert code == 0 and rep["headline_drift"] is False          # v2 -> v3 is only a title change
    assert [v["version"] for v in rep["versions"]] == [2, 3]
    assert not any(c.endswith("v1") for c in web3.calls)         # v1 was never fetched


def test_bad_range_is_error(run_cli, web3):
    code, _, err = run_cli(["2601.00001", "--from", "7"], web3)
    assert code == 2 and "no versions in the range" in err


def test_one_version_exits_3_but_still_reports(run_cli, web_single):
    code, out, _ = run_cli(["2601.00002", "--json", "-", "--quiet"], web_single)
    rep = json.loads(out)
    assert code == 3 and rep["pairs"] == [] and len(rep["versions"]) == 1
    jsonschema.Draft202012Validator(SCHEMA).validate(rep)


def test_offline_with_empty_cache_exits_2_with_clear_message(run_cli, web3, tmp_path):
    code, out, err = run_cli(["2601.00001", "--offline", "--cache-dir", str(tmp_path / "empty")], web3)
    assert code == 2 and out == ""
    assert "offline" in err and "cache" in err and "without --offline" in err
    assert web3.calls == []


def test_offline_reuses_cache_after_a_normal_run(run_cli, web3, tmp_path):
    cache = tmp_path / "shared"
    first, out1, _ = run_cli(["2601.00001", "--json", "-", "--quiet"], web3, cache=cache)
    n = len(web3.calls)
    second, out2, _ = run_cli(["2601.00001", "--json", "-", "--quiet", "--offline"], web3, cache=cache)
    assert first == second == 1 and len(web3.calls) == n
    a, b = json.loads(out1), json.loads(out2)
    for r in (a, b):
        r.pop("generated_at"), r.pop("notes")
    assert a == b


def test_offline_with_no_cache_flag_is_an_error(run_cli, web3):
    code, _, err = run_cli(["2601.00001", "--offline", "--no-cache"], web3)
    assert code == 2 and "--offline" in err


def test_bad_id_exits_2(run_cli, web3):
    code, _, err = run_cli(["not-an-id"], web3)
    assert code == 2 and "not a recognisable arXiv id" in err and web3.calls == []


def test_unknown_paper_exits_2(run_cli):
    code, _, err = run_cli(["2601.99999"], FakeWeb({}))
    assert code == 2 and "error:" in err


def test_no_drift_exit_0(run_cli):
    hist = [(1, "Mon, 2 Nov 2026 12:00:00 UTC", "1 KB"), (2, "Mon, 9 Nov 2026 12:00:00 UTC", "1 KB")]
    page = lambda n: (200, abs_page("2601.00006", n, "Same Title", "We study graviton pairs. We find nothing odd.", hist))
    web = FakeWeb({f"{EX}/abs/2601.00006": page(2), f"{EX}/abs/2601.00006v1": page(1),
                   f"{EX}/abs/2601.00006v2": page(2), f"{AX}/html/2601.00006v1": (200, fx("html_v2.html")),
                   f"{AX}/html/2601.00006v2": (200, fx("html_v2.html"))})
    from preprint_drift.cli import main
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(["2601.00006", "--no-cache", "--quiet"], http_get=web, sleep=lambda s: None)
    assert code == 0 and "No headline drift" in buf.getvalue()


def test_help_and_version(capsys):
    from preprint_drift.cli import main
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and "0.3.0" in capsys.readouterr().out   # v0.3: version bumped (was "0.2.0")
