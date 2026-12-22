import json

import pytest

import agent_cli
from backend.graph import run_query
from scripts import seed_falkordb


def run_console(monkeypatch, capsys, *lines):
    answers = iter([*lines, "exit"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    assert agent_cli.main() == 0
    return capsys.readouterr().out


def status(road_id):
    return run_query("MATCH (r:RoadSegment {id: $id}) RETURN r.status", {"id": road_id})[0][0]


def test_console_answers_questions(monkeypatch, capsys):
    assert "Verified access" in run_console(monkeypatch, capsys, "Trace hospital access for Syabrubesi")


@pytest.mark.parametrize(("choice", "expected"), [("y", "blocked"), ("n", "unknown"), ("", "unknown")])
def test_console_records_a_report_only_when_confirmed(monkeypatch, capsys, choice, expected):
    run_console(monkeypatch, capsys, "mark the Syabrubesi Goljung road as blocked", choice)
    assert status("road_syabru_goljung") == expected


def test_seed_script_loads_a_chosen_file(monkeypatch, tmp_path):
    path = tmp_path / "network.json"
    path.write_text(json.dumps({"locations": [{"id": "a", "name": "Alpha", "lat": 28, "lon": 85}]}))
    monkeypatch.setattr("sys.argv", ["seed_falkordb", "--file", str(path)])
    seed_falkordb.main()
    assert run_query("MATCH (l:Location) RETURN l.name") == [["Alpha"]]
