import importlib.util
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "docker/superset/provision.py"
spec = importlib.util.spec_from_file_location("provision", PATH)
provision = importlib.util.module_from_spec(spec)
spec.loader.exec_module(provision)


def test_layout_links_every_cell_to_its_row():
    position = provision.layout([[(1, 6), (2, 6)], [("MARKDOWN", 12)], [(3, 12)]])
    assert position["GRID_ID"]["children"] == ["ROW-0", "ROW-1", "ROW-2"]
    assert position["ROW-0"]["children"] == ["CHART-1", "CHART-2"]
    assert position["CHART-3"]["meta"]["chartId"] == 3
    assert position["CHART-3"]["parents"] == ["ROOT_ID", "GRID_ID", "ROW-2"]
    assert position["MARKDOWN-levels"]["meta"]["code"] == provision.LEVELS_NOTE


def test_levels_panel_states_its_scope_and_frozen_bounds():
    assert "octobre 2024 uniquement (validation), test non scoré" in provision.LEVELS_CHART
    for bound in ("≥ 0,143", "0,07 inclus à 0,143 exclu", "< 0,07"):
        assert bound in provision.LEVELS_NOTE
    assert "missed" not in provision.HIGH_SHARE["sqlExpression"]


def test_validation_panel_quotes_the_frozen_export():
    note = provision.validation_note()
    for text in ("30,03 %", "48,20 %", "0,143", "2030ee9f", "Jamais le test"):
        assert text in note


def test_cost_panel_is_an_explicit_post_hoc_hypothesis():
    assert provision.COST["sqlExpression"] == "SUM(fp) * 1 + SUM(fn) * 6"
    assert "post-hoc" in provision.COST_CHART
    assert "ne justifie pas le seuil" in provision.COST_NOTE
    assert "euros n'est défini" in provision.COST_NOTE


def test_delay_panel_shows_no_figure():
    assert "non mesurable aujourd'hui" in provision.DELAY_NOTE
    assert "emitted_at" in provision.DELAY_NOTE
    assert not any(character.isdigit() for character in provision.DELAY_NOTE)


def test_alternatives_panel_names_the_real_source_and_unverified_availability():
    assert "#44" in provision.ALTERNATIVES_NOTE
    assert "Disponibilité non vérifiée" in provision.ALTERNATIVES_NOTE


def test_every_note_is_laid_out_by_name():
    names = ("validation", "cost", "delay", "alternatives")
    position = provision.layout([[(f"MARKDOWN:{name}", 12)] for name in names])
    for name in names:
        assert position[f"MARKDOWN-{name}"]["meta"]["code"] == provision.NOTES[name]()


def test_main_builds_the_four_new_panels_and_skips_missing_tables(monkeypatch, capsys):
    import io
    import json
    import urllib.error

    created, layouts = [], []

    def call(method, path, token=None, body=None):
        if path.endswith("/login"):
            return {"access_token": "t"}
        if method == "GET":
            return {"result": []}
        if method == "PUT":
            layouts.append(json.loads(body["position_json"]))
            return {}
        if path.startswith("/api/v1/dataset/") and body["table_name"] in missing:
            raise urllib.error.HTTPError(path, 422, "no table", {}, io.BytesIO())
        created.append((path, body.get("slice_name") or body.get("table_name")))
        return {"id": len(created)}

    monkeypatch.setattr(provision, "call", call)
    missing = {"daily_hub_levels", "model_cost_validation"}
    provision.main()
    assert "model_cost_validation skipped" in capsys.readouterr().out
    keys = layouts[-1]["GRID_ID"]["children"]
    assert [layouts[-1][key]["children"][0] for key in keys][-3:] == [
        "MARKDOWN-validation", "MARKDOWN-delay", "MARKDOWN-alternatives"]
    assert not any(name == provision.COST_CHART for _, name in created)

    created.clear(), layouts.clear()
    missing.clear()
    provision.main()
    assert provision.COST_CHART in [name for _, name in created]
    assert "MARKDOWN-cost" in layouts[-1]


def test_notes_are_tall_enough_for_a_narrow_pane():
    for name, note in provision.NOTES.items():
        height = provision.note_height(note())
        lines = sum(-(-len(p) // 60) for p in note().split("\n") if p.strip())
        assert height * provision.GRID_UNIT_PX >= lines * provision.NOTE_LINE_PX, name
    position = provision.layout([[("MARKDOWN:cost", 12)]])
    assert position["MARKDOWN-cost"]["meta"]["height"] == provision.note_height(provision.COST_NOTE)
    assert provision.note_height(provision.COST_NOTE) > provision.note_height(provision.DELAY_NOTE) > 10


def test_superset_formats_numbers_the_french_way(monkeypatch):
    monkeypatch.setenv("SUPERSET_SECRET_KEY", "test")
    path = PATH.with_name("superset_config.py")
    config = importlib.util.module_from_spec(importlib.util.spec_from_file_location("superset_config", path))
    config.__spec__.loader.exec_module(config)
    assert config.D3_FORMAT["decimal"] == ","
    assert config.D3_FORMAT["thousands"] in (" ", " ", " ")
    assert provision.COST["label"] == "cout_relatif"


class FakeSuperset:
    """In-memory Superset: enough of the REST API to provision twice and look at what was created."""

    def __init__(self):
        self.objects = {"database": [], "dataset": [], "dashboard": [], "chart": []}

    def __call__(self, method, path, token=None, body=None):
        import json
        import urllib.parse

        if path.endswith("/login"):
            return {"access_token": "t"}
        resource = path.split("/")[3]
        if method == "GET" and "/?q=" in path:
            json.loads(urllib.parse.unquote(path.split("?q=")[1]))  # the query must be valid JSON
            return {"result": [dict(o) for o in self.objects[resource]]}
        if method == "POST":
            name = body.get("slice_name") or body.get("table_name") or body.get("database_name") or body.get("dashboard_title")
            row = {"id": sum(len(v) for v in self.objects.values()) + 1, "slice_name": body.get("slice_name"),
                   "table_name": body.get("table_name"), "database_name": body.get("database_name"),
                   "dashboard_title": body.get("dashboard_title"), "name": name}
            self.objects[resource].append(row)
            return {"id": row["id"]}
        if method == "DELETE":
            self.objects[resource] = [o for o in self.objects[resource] if o["id"] != int(path.rsplit("/", 1)[1])]
        return {}


def test_provisioning_twice_creates_each_chart_once(monkeypatch):
    fake = FakeSuperset()
    monkeypatch.setattr(provision, "call", fake)
    provision.main()
    first = sorted(c["slice_name"] for c in fake.objects["chart"])
    provision.main()
    assert sorted(c["slice_name"] for c in fake.objects["chart"]) == first
    assert provision.COST_CHART in first
    assert len(first) == len(set(first))


def test_provisioning_removes_the_duplicates_of_earlier_runs(monkeypatch):
    fake = FakeSuperset()
    monkeypatch.setattr(provision, "call", fake)
    provision.main()
    cost = next(c for c in fake.objects["chart"] if c["slice_name"] == provision.COST_CHART)
    for number in (101, 102):
        fake.objects["chart"].append({**cost, "id": number})
    provision.main()
    kept = [c["id"] for c in fake.objects["chart"] if c["slice_name"] == provision.COST_CHART]
    assert kept == [cost["id"]]
