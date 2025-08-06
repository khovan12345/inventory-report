"""
Flask application exposing REST endpoints for inventory data and reports.

The application serves three main endpoints:

* ``/api/inventory`` – returns the raw inventory records from Google Sheets as JSON.
* ``/api/summary`` – returns aggregate statistics computed from the inventory.
* ``/api/report`` – returns a complete HTML report with embedded charts.

To run the app locally for development, install dependencies (see
``requirements.txt``) and start Flask:

```bash
FLASK_APP=main.py flask run --host 0.0.0.0 --port 8000
```

Cross‑origin resource sharing (CORS) headers are set to allow the React
frontend (typically served from http://localhost:5173 during development) to
access these APIs.  Adjust or remove the CORS headers as appropriate for
production.
"""

from __future__ import annotations

from flask import Flask, Response, jsonify, make_response

from report_generator import (
    create_summary_data,
    generate_html_report,
    get_inventory_dataframe,
)


app = Flask(__name__)


def _add_cors_headers(resp: Response) -> Response:
    """Add permissive CORS headers for local development.

    This helper sets the ``Access-Control-Allow-Origin`` header to ``*``,
    allowing any origin to access the API.  In a production environment,
    restrict this to your frontend's domain.
    """
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET,OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return resp


@app.route("/api/inventory", methods=["GET", "OPTIONS"])
def api_inventory() -> Response:
    """Return raw inventory data as JSON."""
    if flask_request_method_is_options():
        return _add_cors_headers(make_response())
    df = get_inventory_dataframe()
    data = df.to_dict(orient="records")
    return _add_cors_headers(jsonify(data))


@app.route("/api/summary", methods=["GET", "OPTIONS"])
def api_summary() -> Response:
    """Return summary statistics as JSON."""
    if flask_request_method_is_options():
        return _add_cors_headers(make_response())
    df = get_inventory_dataframe()
    summary = create_summary_data(df)
    return _add_cors_headers(jsonify(summary))


@app.route("/api/report", methods=["GET", "OPTIONS"])
def api_report() -> Response:
    """Return a full HTML report."""
    if flask_request_method_is_options():
        return _add_cors_headers(make_response())
    df = get_inventory_dataframe()
    summary = create_summary_data(df)
    html = generate_html_report(df, summary)
    resp = make_response(html)
    resp.mimetype = "text/html"
    return _add_cors_headers(resp)


def flask_request_method_is_options() -> bool:
    """Utility to check if current request method is OPTIONS without importing flask request globally."""
    # Import inside the function to avoid issues when running outside request context
    from flask import request as _request  # noqa: WPS433

    return _request.method == "OPTIONS"


if __name__ == "__main__":
    # Allow running directly via python main.py
    app.run(host="0.0.0.0", port=8000)
