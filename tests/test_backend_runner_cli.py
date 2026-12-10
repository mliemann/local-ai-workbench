import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from workbench.backends import Completion, Mock, OpenAICompatible, _right
from workbench.cli import main
from workbench.report import html_report, markdown
from workbench.runner import run, safe_endpoint
from workbench.tasks import generate


class FakeServer(BaseHTTPRequestHandler):
    """A tiny OpenAI-compatible server: answers every task correctly, streamed in three chunks."""

    protocol_version = "HTTP/1.1"   # sized replies on a kept-open connection: the client closes, as with real servers

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({"data": [{"id": "fake-1"}, {"id": "fake-2"}]}).encode()
        self._send(body, "application/json")

    def _send(self, body: bytes, kind: str):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = req["messages"][0]["content"]
        task = next(t for t in generate(7, 2) if t.prompt == prompt)
        answer = _right(task)
        events = [{"choices": [{"delta": {"reasoning_content": "thinking"}}]}]
        third = max(1, len(answer) // 3)
        for i in range(0, len(answer), third):
            events.append({"choices": [{"delta": {"content": answer[i:i + third]}}]})
        if req.get("stream_options", {}).get("include_usage"):
            events.append({"choices": [], "usage": {"completion_tokens": 9}})
        body = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
        self._send(body.encode(), "text/event-stream")


@pytest.fixture()
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeServer)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    srv.shutdown()


def test_openai_client_streams_and_times(server):
    b = OpenAICompatible(server)
    assert b.models() == ["fake-1", "fake-2"]
    task = generate(7, 2)[0]
    c = b.complete("fake-1", task)
    assert c.error is None
    assert c.ttft_s is not None and c.total_s >= c.ttft_s
    assert c.completion_tokens == 9 and c.tokens_from_usage
    assert "thinking" not in c.text


def test_unreachable_server_is_an_error_not_a_crash():
    c = OpenAICompatible("http://127.0.0.1:9/v1", timeout=2).complete("x", generate(7, 1)[0])
    assert c.error and c.text == ""


def test_full_run_against_fake_server(server, tmp_path):
    rc = main(["run", "--endpoint", server, "--models", "fake-1", "fake-2", "--per-kind", "2",
               "--out", str(tmp_path), "--quiet"])
    assert rc == 0
    data = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert data["summary"]["fake-1"]["quality"] == 1.0
    assert data["meta"]["endpoint"].startswith("http://127.0.0.1:")
    assert (tmp_path / "report.html").read_text(encoding="utf-8").startswith("<!doctype html>")


def test_mock_run_ranks_models_and_writes_reports(tmp_path):
    rc = main(["run", "--mock", "--per-kind", "10", "--out", str(tmp_path), "--quiet"])
    assert rc == 0
    s = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))["summary"]
    assert s["mock-large-slow"]["quality"] > s["mock-small-fast"]["quality"]
    assert s["mock-small-fast"]["decode_tokens_per_s"] > s["mock-large-slow"]["decode_tokens_per_s"]


def test_mock_run_is_reproducible(tmp_path):
    for d in ("a", "b"):
        main(["run", "--mock", "--per-kind", "5", "--out", str(tmp_path / d), "--quiet"])
    assert main(["compare", str(tmp_path / "a" / "results.json"), str(tmp_path / "b" / "results.json")]) == 0


def test_compare_flags_a_different_suite(tmp_path):
    main(["run", "--mock", "--seed", "1", "--per-kind", "3", "--out", str(tmp_path / "a"), "--quiet"])
    main(["run", "--mock", "--seed", "2", "--per-kind", "3", "--out", str(tmp_path / "b"), "--quiet"])
    assert main(["compare", str(tmp_path / "a" / "results.json"), str(tmp_path / "b" / "results.json")]) == 1


def test_guard_skips_models_when_it_fails(tmp_path):
    fail = f'"{sys.executable}" -c "import sys; sys.exit(1)"'
    r = run(Mock(), ["mock-mid"], generate(7, 1), seed=7, guard=fail)
    assert r.records == [] and "guard refused" in r.skipped["mock-mid"]
    ok = f'"{sys.executable}" -c "pass"'
    assert run(Mock(), ["mock-mid"], generate(7, 1), seed=7, guard=ok).records


def test_loader_failure_skips_only_that_model():
    class Loader:
        def __init__(self):
            self.unloaded = []

        def load(self, m):
            if m == "mock-mid":
                raise RuntimeError("no such model")

        def unload(self, m):
            self.unloaded.append(m)

    ld = Loader()
    r = run(Mock(), ["mock-mid", "mock-small-fast"], generate(7, 1), seed=7, loader=ld)
    assert "load failed" in r.skipped["mock-mid"]
    assert {x.model for x in r.records} == {"mock-small-fast"}
    assert ld.unloaded == ["mock-small-fast"]


def test_remote_endpoints_are_not_recorded():
    assert safe_endpoint("http://localhost:1234/v1") == "http://localhost:1234/v1"
    assert safe_endpoint("http://10.1.2.3:1234/v1") == "http://<remote>"   # privacy-scan: allow


def test_tokens_per_s():
    assert Completion("x", 1.0, 2.0, 11, True).tokens_per_s == 10.0
    assert Completion("x", None, 2.0, 11, True).tokens_per_s is None
    assert Completion("x", 1.0, 2.0, 1, True).tokens_per_s is None


def test_reports_escape_model_names():
    r = run(Mock(), ["mock-mid"], generate(7, 1), seed=7)
    data = r.to_dict()
    data["summary"]["<img src=x onerror=alert(1)>"] = data["summary"]["mock-mid"]
    assert "<img src=x" not in html_report(data)
    assert "mock-mid" in markdown(data)


def test_suite_command_prints_fingerprint(capsys):
    assert main(["suite", "--seed", "7", "--per-kind", "1", "--show", "arith-000"]) == 0
    out = capsys.readouterr().out
    assert "fingerprint" in out and "arith-000" in out


def test_remote_endpoint_refused_unless_allowed():
    from workbench.backends import RemoteEndpointRefused
    with pytest.raises(RemoteEndpointRefused):
        OpenAICompatible("http://192.0.2.10:1234/v1")
    assert OpenAICompatible("http://192.0.2.10:1234/v1", allow_remote=True)


def test_gate_fails_a_weak_model(tmp_path):
    args = ["run", "--mock", "--per-kind", "5", "--out", str(tmp_path), "--quiet"]
    assert main([*args, "--models", "mock-large-slow", "--gate", "0.8"]) == 0
    assert main([*args, "--models", "mock-small-fast", "--gate", "0.95"]) == 1
    data = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert data["summary"]["mock-small-fast"]["passes_gate"] is False


def test_records_keep_named_checks_and_failures_are_counted():
    r = run(Mock(), ["mock-small-fast"], generate(7, 10), seed=7)
    assert all(rec.checks for rec in r.records)
    assert r.summary()["mock-small-fast"]["failed_checks"]


def test_replies_are_redacted():
    from workbench.runner import redact
    assert redact("mail x" + "@" + "y.org or call +1 415 555 0100") == "mail [email] or call [phone]"


def test_suite_json_listing(capsys):
    assert main(["suite", "--per-kind", "1", "--json"]) == 0
    listing = json.loads(capsys.readouterr().out)
    extract = next(t for t in listing["tasks"] if t["kind"] == "extract")
    assert extract["checks"] == ["valid_json", "item", "quantity", "unit_price", "delivery_day"]


def test_model_default_temperature_is_not_sent(server):
    from workbench.cli import _temperature
    assert _temperature("model") is None and _temperature("0.3") == 0.3
    c = OpenAICompatible(server).complete("fake-1", generate(7, 2)[0], temperature=None)
    assert c.error is None


def test_reports_carry_the_site_look_and_work_offline(tmp_path):
    main(["run", "--mock", "--per-kind", "2", "--out", str(tmp_path / "r1"), "--quiet", "--gate", "0.5"])
    page = (tmp_path / "r1" / "report.html").read_text(encoding="utf-8")
    assert "#F6F1E7" in page and "#0E1726" in page          # ivory and deco night
    assert "font/woff2;base64," in page                     # heading font inlined: one portable file
    assert 'class="toggle"' in page and "prefers-color-scheme: dark" in page
    assert "https://marlonliemann.com" in page
    assert "<script src" not in page and "<link" not in page  # nothing fetched from anywhere


def test_reports_explain_themselves_in_plain_language(tmp_path):
    main(["run", "--mock", "--per-kind", "2", "--out", str(tmp_path / "r"), "--quiet", "--gate", "0.5"])
    page = (tmp_path / "r" / "report.html").read_text(encoding="utf-8")
    md = (tmp_path / "r" / "report.md").read_text(encoding="utf-8")
    for heading in ("What you're looking at", "Why it matters", "What it solves", "What the numbers mean"):
        assert heading in page and heading in md
    assert "Shows the method, not real company or customer figures." in page
    assert "<dl class=\"terms\">" in page and "at least 0.50" in page   # the run's own gate, not a fixed number
    for ch in ("\u2014", "\u2013", "\u2192"):                          # no em-dashes, en-dashes or arrows
        assert ch not in page and ch not in md


def test_view_writes_an_index_of_runs(tmp_path):
    for name in ("a", "b"):
        main(["run", "--mock", "--per-kind", "1", "--out", str(tmp_path / name), "--quiet"])
    assert main(["view", str(tmp_path), "--no-open"]) == 0
    index = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "a/report.html" in index and "b/report.html" in index


def test_report_rebuilds_from_results_json(tmp_path):
    main(["run", "--mock", "--per-kind", "2", "--out", str(tmp_path / "r"), "--quiet"])
    before = json.loads((tmp_path / "r" / "results.json").read_text(encoding="utf-8"))
    (tmp_path / "r" / "report.html").unlink()
    assert main(["report", str(tmp_path / "r"), "--gate", "0.9"]) == 0
    after = json.loads((tmp_path / "r" / "results.json").read_text(encoding="utf-8"))
    assert after["records"] == before["records"] and after["gate"] == 0.9
    assert (tmp_path / "r" / "report.html").exists()


def test_decode_speed_ignores_two_token_noise():
    from workbench.runner import Record
    recs = [Record("m", f"t{i}", "arith", 0, 1.0, 0.1, 0.1001, 2, None, "1") for i in range(5)]
    recs.append(Record("m", "t9", "sort", 0, 1.0, 0.1, 1.1, 101, 100.0, "x"))
    from workbench.runner import Run
    tps = Run({}, recs).summary()["m"]["decode_tokens_per_s"]
    assert 100 < tps < 110        # a per-reply median here would say 10,000


def test_rescore_grades_saved_replies_again(tmp_path):
    main(["run", "--mock", "--per-kind", "3", "--out", str(tmp_path / "r"), "--quiet"])
    f = tmp_path / "r" / "results.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    for rec in data["records"]:
        rec["score"] = 0.0
    f.write_text(json.dumps(data), encoding="utf-8")
    assert main(["report", str(tmp_path / "r"), "--rescore"]) == 0
    again = json.loads(f.read_text(encoding="utf-8"))
    assert any(rec["score"] > 0 for rec in again["records"])
