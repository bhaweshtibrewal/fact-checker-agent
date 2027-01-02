import io
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills/fact-checker-agent/scripts"))
import claim_ledger as cl

REPORT = """# Findings on garden soil
Clay holds water longer [1](https\\://www\\.example.org/soil\\_guide.html12).
Worms double yield, see https://example.net/worms.
Compost helps (https://example.com/compost/).

## Works cited
1. https://www.example.org/soil_guide.html
2. https://example.com/compost
3. https://example.edu/unused
"""


def test_clean_url_undoes_escapes_and_footnotes():
    assert cl.clean_url("https\\://www\\.example.org/soil\\_guide.html12") == "https://www.example.org/soil_guide.html"
    assert cl.clean_url("https://example.com/a).") == "https://example.com/a"
    assert cl.clean_url("https://en.example.org/wiki/Loam_(soil)") == "https://en.example.org/wiki/Loam_(soil)"


def test_extract_dedupes():
    urls = cl.extract(REPORT)
    assert "https://www.example.org/soil_guide.html" in urls
    assert len([u for u in urls if "compost" in u]) == 1


def test_crosscheck_finds_uncited():
    r = cl.crosscheck(REPORT)
    assert r["suspects"] == ["https://example.net/worms"]
    assert r["cited_unused"] == ["https://example.edu/unused"]


def write(rows):
    d = tempfile.mkdtemp()
    p = pathlib.Path(d) / "ledger.csv"
    lines = [",".join(cl.COLUMNS)] + [",".join(r) for r in rows]
    p.write_text("\n".join(lines) + "\n")
    return str(p)


def test_check_blocks_unverified_evidence():
    path = write([["c1", "clay holds water", "https://example.org/a", "Verified", "2026-01-01", "para 2", "yes", ""],
                  ["c2", "worms double yield", "https://example.net/w", "Unverified", "", "", "yes", ""]])
    out = io.StringIO()
    assert cl.main(["check", path], out) == 1
    assert "BLOCKING: c2" in out.getvalue()


def test_check_rules_on_fields():
    rows = [{"id": "a", "claim": "x", "source": "s", "status": "verified", "checked_on": "d", "evidence": "", "used_as_evidence": "", "note": ""},
            {"id": "b", "claim": "y", "source": "", "status": "Wrong", "checked_on": "d", "evidence": "", "used_as_evidence": "", "note": ""},
            {"id": "c", "claim": "z", "source": "s", "status": "maybe", "checked_on": "", "evidence": "", "used_as_evidence": "", "note": ""}]
    problems, blocking, tally = cl.check_rows(rows)
    text = " | ".join(problems)
    assert "a: Verified needs evidence" in text and "b: no source" in text and "b: Wrong needs a note" in text
    assert "c: status 'maybe'" in text and tally["Unverified"] == 1 and not blocking


def test_clean_ledger_passes():
    path = write([["c1", "clay holds water", "https://example.org/a", "Verified", "2026-01-01", "para 2", "yes", ""],
                  ["c3", "sand drains fast", "https://example.org/b", "Wrong", "2026-01-01", "", "no", "page says the opposite"]])
    assert cl.main(["check", path], io.StringIO()) == 0


def test_max_age_warns_on_old_price_claims_only():
    import datetime as dt
    rows = [
        {"id": "C1", "claim": "The starter plan costs $12 per month", "status": "Verified", "checked_on": "2026-01-02"},
        {"id": "C2", "claim": "The company was founded in 2019", "status": "Verified", "checked_on": "2025-01-02"},
        {"id": "C3", "claim": "The free tier limit is 500 runs", "status": "Verified", "checked_on": "2026-06-20"},
    ]
    warns = cl.stale_rows(rows, 90, today=dt.date(2026, 7, 1))
    assert len(warns) == 1 and warns[0].startswith("C1:"), warns


def test_ids_register_from_markdown_and_csv():
    with tempfile.TemporaryDirectory() as d:
        reg = pathlib.Path(d, "register.md")
        reg.write_text("# Sources\n\n| CL-1 | a survey |\n### CL-2 Second source\n- CL-3 third\nSee CL-9 inline only.\n")
        led = pathlib.Path(d, "ledger.csv")
        led.write_text("id,claim\nCL-4,x\n")
        defined = cl.register_ids([str(reg), str(led)])
        assert defined == {"CL-1", "CL-2", "CL-3", "CL-4"}


def test_ids_command_flags_missing_and_passes_clean():
    with tempfile.TemporaryDirectory() as d:
        reg = pathlib.Path(d, "ledger.csv"); reg.write_text("id,claim\nCL-1,x\nCL-2,y\n")
        good = pathlib.Path(d, "good.md"); good.write_text("Soil holds water (CL-1). Worms help (CL-2).\n")
        bad = pathlib.Path(d, "bad.md"); bad.write_text("Fine (CL-1).\nMade up (CL-77).\n")
        out = io.StringIO()
        assert cl.main(["ids", str(good), "--register", str(reg)], out=out) == 0
        out = io.StringIO()
        assert cl.main(["ids", str(bad), "--register", str(reg)], out=out) == 1
        assert "bad.md:2 cites CL-77" in out.getvalue()


def test_ids_custom_pattern():
    defined = {"[3]"}
    assert cl.check_ids("as shown [3] and [4]", defined, pattern=r"\[\d+\]") == [("[4]", [1])]


def test_ids_default_ignores_terms_like_utf8_and_empty_register_errors():
    with tempfile.TemporaryDirectory() as d:
        reg = pathlib.Path(d, "ledger.csv"); reg.write_text("id,claim\nCL-1,x\n")
        rep = pathlib.Path(d, "r.md"); rep.write_text("Files are UTF-8 and hashed with SHA-256 (CL-1). COVID-19 data.\n")
        assert cl.main(["ids", str(rep), "--register", str(reg)], out=io.StringIO()) == 0
        empty = pathlib.Path(d, "empty.csv"); empty.write_text("id,claim\n")
        assert cl.main(["ids", str(rep), "--register", str(empty)], out=io.StringIO()) == 2


def _in_empty_dir(body):
    import os
    import tempfile
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            assert not os.path.exists(".crew")
            body(tmp)
        finally:
            os.chdir(old)


def test_scripts_run_with_no_crew_folder():
    import os
    import subprocess
    import sys as _sys
    scripts = sorted((pathlib.Path(__file__).resolve().parents[1] / "skills").glob("*/scripts/*.py"))
    assert scripts
    def body(tmp):
        for s in scripts:
            r = subprocess.run([_sys.executable, "-I", str(s), "--help"], capture_output=True, text=True, cwd=tmp,
                               timeout=60)
            assert r.returncode == 0, (s.name, r.stderr)
        assert not os.path.exists(".crew")
    _in_empty_dir(body)


# v0.5.2 regression tests (each failed on v0.5.1)

def test_verified_and_wrong_need_a_real_date():
    rows = [{"id": "a", "claim": "x", "source": "s", "status": "Verified", "checked_on": "day 1", "evidence": "para 2", "used_as_evidence": "yes", "note": ""},
            {"id": "b", "claim": "y", "source": "s", "status": "Wrong", "checked_on": "last week", "evidence": "", "used_as_evidence": "no", "note": "says 5"},
            {"id": "c", "claim": "z", "source": "s", "status": "Verified", "checked_on": "2026-11-20", "evidence": "table 1", "used_as_evidence": "yes", "note": ""}]
    problems, _, _ = cl.check_rows(rows)
    text = " | ".join(problems)
    assert "a: checked_on 'day 1' is not a date" in text and "b: checked_on 'last week' is not a date" in text, text
    assert not any(p.startswith("c:") for p in problems), text


def test_ids_expands_a_written_range():
    with tempfile.TemporaryDirectory() as d:
        reg = pathlib.Path(d, "register.csv")
        reg.write_text("id,claim\nCL-1,a\nCL-2,b\nCL-4,c\nCL-5,d\nCL-9,e\n")
        for cite in ("CL-1 to CL-5", "CL-1\u2013CL-5", "CL-1 - CL-5", "CL-1..CL-5", "CL-1 through CL-5"):
            rep = pathlib.Path(d, "deck.md")
            rep.write_text(f"# Deck\nGrowth rests on {cite}.\nAnd CL-9.\n")
            out = io.StringIO()
            assert cl.main(["ids", str(rep), "--register", str(reg)], out=out) == 1, (cite, out.getvalue())
            assert "deck.md:2 cites CL-3" in out.getvalue(), (cite, out.getvalue())
        rep.write_text("# Deck\nSee CL-1 to CL-99999.\n")  # a typo never expands into a flood
        out = io.StringIO()
        cl.main(["ids", str(rep), "--register", str(reg)], out=out)
        assert out.getvalue().count("MISSING") == 1, out.getvalue()

