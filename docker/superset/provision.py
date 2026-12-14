"""Create the Vols database, dataset, charts and dashboard in a running Superset (idempotent)."""
import json
import os
import urllib.parse
import urllib.request

BASE = os.environ.get("SUPERSET_URL", "http://127.0.0.1:8088")
DB_URI = os.environ.get("SERVING_DB_URI_FOR_SUPERSET", "postgresql://vols:vols@serving-db:5432/vols")
RATE = {"expressionType": "SQL", "sqlExpression": "SUM(missed_pairs)::float / NULLIF(SUM(labelled_pairs), 0)",
        "label": "taux_ratees"}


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
    datasource = {"datasource_id": dataset, "datasource_type": "table"}
    charts = {
        "Taux de correspondances ratées par jour et par aéroport": ("echarts_timeseries_bar", {
            "x_axis": "day", "metrics": [RATE], "groupby": ["hub"], "time_grain_sqla": "P1D"}),
        "Taux de correspondances ratées (total)": ("big_number_total", {"metric": RATE}),
    }
    for name, (viz, params) in charts.items():
        ensure(token, "chart", "slice_name", name, {
            "slice_name": name, "viz_type": viz, "dashboards": [dashboard], **datasource,
            "params": json.dumps({**datasource, "viz_type": viz, **params})})
    print(f"{BASE}/superset/dashboard/{dashboard}/")


if __name__ == "__main__":
    main()
