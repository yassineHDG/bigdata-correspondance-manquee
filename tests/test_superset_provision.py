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
