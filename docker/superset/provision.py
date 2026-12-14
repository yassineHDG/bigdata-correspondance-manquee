"""Create the Vols database, dataset, charts and dashboard in a running Superset (idempotent)."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("SUPERSET_URL", "http://127.0.0.1:8088")
DB_URI = os.environ.get("SERVING_DB_URI_FOR_SUPERSET", "postgresql://vols:vols@serving-db:5432/vols")
RATE = {"expressionType": "SQL", "sqlExpression": "SUM(missed_pairs)::float / NULLIF(SUM(labelled_pairs), 0)",
        "label": "taux_ratees"}
# Predicted risk from the October 2024 validation scores only: its own dataset and chart, never mixed with RATE.
HIGH_SHARE = {"expressionType": "SQL", "sqlExpression": "SUM(high_pairs)::float / NULLIF(SUM(scored_pairs), 0)",
              "label": "part_predite_elevee"}
LEVELS_CHART = "Part prédite en risque élevé par hub — octobre 2024 uniquement (validation), test non scoré"
LEVELS_NOTE = (
    "### Risque prédit (scores du modèle), distinct du taux observé de la Gold\n"
    "**Octobre 2024 uniquement (validation), test non scoré.** Source : table `daily_hub_levels`, "
    "agrégée à partir des seuls scores de validation (ni Gold, ni label).\n\n"
    "Bornes figées : **élevé** si score ≥ 0,143 ; **moyen** de 0,07 inclus à 0,143 exclu ; **faible** < 0,07. "
    "Part prédite = paires élevées / paires scorées du hub.")


def call(method, path, token=None, body=None):
    request = urllib.request.Request(
        BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def find(token, resource, column, value):
    query = urllib.parse.quote(json.dumps({"filters": [{"col": column, "opr": "eq", "value": value}]}))
    rows = call("GET", f"/api/v1/{resource}/?q={query}", token)["result"]
    return rows[0]["id"] if rows else None


def ensure(token, resource, column, value, body):
    return find(token, resource, column, value) or call("POST", f"/api/v1/{resource}/", token, body)["id"]


def main():
    token = call("POST", "/api/v1/security/login", body={
        "username": "admin", "password": os.environ.get("SUPERSET_ADMIN_PASSWORD", "admin"),
        "provider": "db", "refresh": False})["access_token"]
    database = ensure(token, "database", "database_name", "Vols serving",
                      {"database_name": "Vols serving", "sqlalchemy_uri": DB_URI})
    dataset = ensure(token, "dataset", "table_name", "daily_hub_risk",
                     {"database": database, "schema": "public", "table_name": "daily_hub_risk"})
    dashboard = ensure(token, "dashboard", "dashboard_title", "Vols - dashboard métier",
                       {"dashboard_title": "Vols - dashboard métier", "published": True})
    charts = {
        "Taux de correspondances ratées par jour et par aéroport": ("echarts_timeseries_bar", {
            "x_axis": "day", "metrics": [RATE], "groupby": ["hub"], "time_grain_sqla": "P1D"}),
        "Taux de correspondances ratées (total)": ("big_number_total", {"metric": RATE}),
    }
    ids = {name: chart(token, dashboard, dataset, name, viz, params) for name, (viz, params) in charts.items()}
    rows = [[(ids[name], 6) for name in charts]]
    try:
        levels = ensure(token, "dataset", "table_name", "daily_hub_levels",
                        {"database": database, "schema": "public", "table_name": "daily_hub_levels"})
    except urllib.error.HTTPError as error:  # table not exported: keep the observed-rate panels only
        print(f"daily_hub_levels skipped (run export_serving --scores first): HTTP {error.code}")
    else:
        levels_chart = chart(token, dashboard, levels, LEVELS_CHART, "echarts_timeseries_bar", {
            "x_axis": "hub", "metrics": [HIGH_SHARE], "groupby": [], "orientation": "horizontal",
            "x_axis_sort": HIGH_SHARE["label"], "x_axis_sort_asc": False, "row_limit": 1000,
            "y_axis_format": ".1%", "show_value": True,
            "adhoc_filters": [{"expressionType": "SIMPLE", "clause": "WHERE", "subject": "split",
                               "operator": "==", "comparator": "valid"}]})
        rows += [[("MARKDOWN", 12)], [(levels_chart, 12)]]
    call("PUT", f"/api/v1/dashboard/{dashboard}", token, {"position_json": json.dumps(layout(rows))})
    print(f"{BASE}/superset/dashboard/{dashboard}/")


def chart(token, dashboard, dataset, name, viz, params):
    datasource = {"datasource_id": dataset, "datasource_type": "table"}
    return ensure(token, "chart", "slice_name", name, {
        "slice_name": name, "viz_type": viz, "dashboards": [dashboard], **datasource,
        "params": json.dumps({**datasource, "viz_type": viz, **params})})


def layout(rows):
    """Dashboard grid: one row per list, (chart id or "MARKDOWN", width out of 12) per cell."""
    position = {"DASHBOARD_VERSION_KEY": "v2", "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
                "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": [], "parents": ["ROOT_ID"]}}
    for number, cells in enumerate(rows):
        row = f"ROW-{number}"
        position["GRID_ID"]["children"].append(row)
        position[row] = {"type": "ROW", "id": row, "children": [], "parents": ["ROOT_ID", "GRID_ID"],
                         "meta": {"background": "BACKGROUND_TRANSPARENT"}}
        for cell, width in cells:
            key = "MARKDOWN-levels" if cell == "MARKDOWN" else f"CHART-{cell}"
            meta = ({"code": LEVELS_NOTE, "width": width, "height": 26} if cell == "MARKDOWN"
                    else {"chartId": cell, "width": width, "height": 60})
            position[row]["children"].append(key)
            position[key] = {"type": "MARKDOWN" if cell == "MARKDOWN" else "CHART", "id": key, "children": [],
                             "parents": ["ROOT_ID", "GRID_ID", row], "meta": meta}
    return position


if __name__ == "__main__":
    main()
