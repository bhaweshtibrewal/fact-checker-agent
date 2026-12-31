"""Hard inputs that once gave a false "all good". Each test failed on the version before v0.4.1."""
import contextlib
import datetime as dt
import io
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills/fact-checker-agent/scripts"))
import claim_ledger as cl

HEAD = ",".join(cl.COLUMNS) + "\n"


def run(files, *args):
    """Run the tool in a folder with these files (text or bytes). Returns (exit code, output)."""
    with tempfile.TemporaryDirectory() as d:
        for name, body in files.items():
            pathlib.Path(d, name).write_bytes(body if isinstance(body, bytes) else body.encode("utf-8"))
        out = io.StringIO()
        code = cl.main([str(pathlib.Path(d, a)) if a in files or a.startswith("no-such") else a for a in args], out)
        return code, out.getvalue()


def weak(used):
    return HEAD + f"c1,Half of buyers churn,https://example.org/a,Unverified,,,{used},\n"


def test_any_answer_but_a_clear_no_counts_as_used():
    for used in ("x", "X", "Yes (table 2)", "TRUE", "YES", "used", "maybe"):
        code, text = run({"l.csv": weak(used)}, "check", "l.csv")
        assert code == 1 and "BLOCKING: c1" in text, (used, text)
    for used in ("", "no", "No", "NO (background)", "false", "0", "n/a", "-"):
        code, text = run({"l.csv": weak(used)}, "check", "l.csv")
        assert code == 0 and "BLOCKING" not in text, (used, text)


def test_an_unknown_answer_is_named():
    assert "'maybe' is not yes or no" in run({"l.csv": weak("maybe")}, "check", "l.csv")[1]


def test_heading_that_only_starts_with_sources_is_not_the_list():
    report = ("# R\n\n## Sources of traffic\nSee https://b.com/y and https://a.com/x.\n\n## Sources\n1. https://a.com/x\n")
    code, text = run({"r.md": report}, "crosscheck", "r.md")
    assert code == 1 and "SUSPECT (used, not cited): https://b.com/y" in text and "a.com/x" not in text, text


def test_a_link_after_the_source_list_is_not_cited():
    report = "Body https://a.com/x.\n\n## References\n1. https://a.com/x\n\n## Appendix\nAlso https://c.com/z.\n"
    code, text = run({"r.md": report}, "crosscheck", "r.md")
    assert code == 1 and "https://c.com/z" in text, text


def test_usual_list_headings_still_count():
    for head in ("## Works cited", "# Sources:", "### 7. References", "## **Bibliography**", "## Sources and notes",
                 "## Sources (12)", "## Works Cited ##"):
        code, text = run({"r.md": f"Body https://a.com/x.\n\n{head}\n1. https://a.com/x\n"}, "crosscheck", "r.md")
        assert code == 0, (head, text)


def test_excel_ledger_with_a_mark_reports_the_duplicate():
    row = "c1,Water is wet,https://example.org/a,Verified,2026-01-02,line 3,yes,\n"
    for enc in ("utf-8-sig", "utf-16"):
        code, text = run({"l.csv": (HEAD + row + row).encode(enc)}, "check", "l.csv")
        assert code == 1 and "c1: duplicate id" in text, (enc, text)


def test_header_case_spaces_and_semicolons():
    body = "ID;Claim;Source;Status;Checked on;Evidence;Used as evidence;Note\nc1;Half churn;https://e.org;Unverified;;;Yes;\n"
    code, text = run({"l.csv": body}, "check", "l.csv")
    assert code == 1 and "BLOCKING: c1" in text, text


def test_missing_column_stops_the_run():
    code, text = run({"l.csv": "id,claim,source,status,used\nc1,x,s,Unverified,yes\n"}, "check", "l.csv")
    assert code == 2 and "used_as_evidence" in text, text


def test_nothing_checked_is_exit_2():
    for files, args in (({"l.csv": HEAD}, ("check", "l.csv")), ({"l.csv": ""}, ("check", "l.csv")),
                        ({"l.csv": HEAD + ",,,,,,,\n"}, ("check", "l.csv")), ({}, ("check", "no-such.csv")),
                        ({"r.md": "No links here.\n"}, ("crosscheck", "r.md")), ({"r.md": ""}, ("urls", "r.md")),
                        ({"r.md": "No ids.\n", "g.csv": "id\nCL-1\n"}, ("ids", "r.md", "--register", "g.csv")),
                        ({"r.md": "Only S-9 here.\n", "g.csv": "id\nCL-1\n"}, ("ids", "r.md", "--register", "g.csv"))):
        code, text = run(files, *args)
        assert code == 2 and "nothing was checked" in text, (args, code, text)


def test_date_in_the_future_is_a_problem():
    day = dt.date.today() + dt.timedelta(days=40)
    code, text = run({"l.csv": HEAD + f"c1,Water is wet,https://e.org,Verified,{day},line 3,yes,\n"}, "check", "l.csv")
    assert code == 1 and "in the future" in text, text


def test_blank_excel_lines_are_not_claims():
    row = "c1,Water is wet,https://example.org/a,Verified,2026-01-02,line 3,yes,\n"
    code, text = run({"l.csv": HEAD + row + ",,,,,,,\n"}, "check", "l.csv")
    assert code == 0 and "problem" not in text, text


def test_ids_the_register_does_not_know_are_named():
    code, text = run({"r.md": "See CL-1 and S-9.\n", "g.csv": "﻿ID,claim\nCL-1,x\n"}, "ids", "r.md", "--register", "g.csv")
    assert code == 0 and "NOT CHECKED" in text and "S-9" in text, text


@contextlib.contextmanager
def server(answers):
    """A web server on this machine. answers: path -> (status, headers, body). Gives its address and the paths it was asked for."""
    import http.server
    import threading
    asked = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            status, headers, body = answers.get(self.path, (404, {}, ""))
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        def log_message(self, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{srv.server_port}", asked
    finally:
        srv.shutdown()
        srv.server_close()


def test_addresses_inside_the_network_are_not_called():
    with server({"/admin?delete=1": (200, {}, "gone")}) as (inside, asked):
        far = inside.replace("127.0.0.1", "localhost")
        code, out = run({"r.md": f"See {inside}/admin?delete=1 and {far}/admin?delete=1 and http://169.254.169.254/latest"}, "urls", "r.md", "--check-urls")
        assert asked == [] and code == 1 and out.count("skipped: private address") == 3, out


def test_a_redirect_into_the_network_is_not_followed_and_a_dead_link_is_exit_1():
    real = cl.is_private
    with server({"/admin": (200, {}, "x")}) as (inside, asked):
        with server({"/": (302, {"Location": inside + "/admin"}, ""), "/ok": (200, {}, "x")}) as (at, _):
            cl.is_private = lambda url: url.startswith(inside)  # as if the second server were on the internet
            try:
                code, out = run({"r.md": f"See {at}/ now"}, "urls", "r.md", "--check-urls")
                assert asked == [] and code == 1 and "leads to a private address" in out, out
                assert run({"r.md": f"See {at}/ok now"}, "urls", "r.md", "--check-urls") == (0, f"{at}/ok\t200\n")
                assert run({"r.md": f"See {at}/ok and {at}/dead now"}, "urls", "r.md", "--check-urls")[0] == 1
                assert run({"r.md": f"See {at}/dead now"}, "urls", "r.md")[0] == 0
            finally:
                cl.is_private = real


def test_a_link_cannot_steer_the_screen():
    assert run({"r.md": "See https://a.example/\x1b[2J\u200bx now"}, "urls", "r.md") == (0, "https://a.example/[2Jx\n")
