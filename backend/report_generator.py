"""
Core report generation utilities.

This module contains helper functions for retrieving inventory data from a Google Sheet
using a service account, computing summary statistics and constructing a rich
HTML report with embedded charts.  The HTML generated here closely follows
the notebook example provided by the user and can be sent via email or served
through an API.

Environment variables can override configuration values such as the sheet ID,
the range, the service account file path and alert thresholds.  See the
defaults defined below for more information.

Note: do not commit your real `service_account.json` to a public repository.
Store it privately and reference it via the `GOOGLE_SERVICE_ACCOUNT_FILE`
environment variable or copy it into this backend directory (as
`service_account.json`) locally.
"""

from __future__ import annotations

import base64
import os
from datetime import datetime
from io import BytesIO
from typing import Dict, List

import matplotlib.pyplot as plt
import pandas as pd
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build


# -----------------------------------------------------------------------------
# Configuration
# -----------------------------------------------------------------------------

# Google Sheet containing the inventory data.  Override via environment
SHEET_ID: str = os.getenv("INVENTORY_SHEET_ID", "YOUR_SHEET_ID_HERE")
# Range within the sheet to read.  Should include header row.  Override via env
SHEET_RANGE: str = os.getenv("INVENTORY_SHEET_RANGE", "Sheet1!A1:D")
# Path to the service account JSON credentials.  By default it expects a file
# named `service_account.json` in this backend directory.  For security,
# override via the environment variable `GOOGLE_SERVICE_ACCOUNT_FILE`.
SERVICE_ACCOUNT_FILE: str = os.getenv(
    "GOOGLE_SERVICE_ACCOUNT_FILE",
    os.path.join(os.path.dirname(__file__), "service_account.json"),
)

# Alert thresholds for low and high stock levels.  These can be customised via
# environment variables `LOW_STOCK_THRESHOLD` and `HIGH_STOCK_THRESHOLD`.  See
# README for details.
LOW_STOCK_THRESHOLD: int = int(os.getenv("LOW_STOCK_THRESHOLD", "10"))
HIGH_STOCK_THRESHOLD: int = int(os.getenv("HIGH_STOCK_THRESHOLD", "500"))

# Scopes needed for reading Sheets, uploading to Drive and sending email.  When
# using domain‑wide delegation you will also need to impersonate a user in
# your organisation.  See README for instructions.
SCOPES: List[str] = [
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/gmail.send",
]


# -----------------------------------------------------------------------------
# Google API helpers
# -----------------------------------------------------------------------------

def _get_credentials() -> Credentials:
    """Load service account credentials for Google APIs.

    Returns
    -------
    google.oauth2.service_account.Credentials
        Authorised credentials object.
    """
    if not os.path.exists(SERVICE_ACCOUNT_FILE):
        raise FileNotFoundError(
            f"Service account file not found: {SERVICE_ACCOUNT_FILE}. "
            "Please provide your credentials as described in README.md"
        )
    creds = Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE, scopes=SCOPES
    )
    # If your Google Workspace admin has enabled domain‑wide delegation for this
    # service account and you need to send email on behalf of a user, set the
    # environment variable DELEGATED_USER_EMAIL to that user's address and
    # uncomment the next line.
    delegated_user = os.getenv("DELEGATED_USER_EMAIL")
    if delegated_user:
        creds = creds.with_subject(delegated_user)
    return creds


def get_inventory_dataframe() -> pd.DataFrame:
    """Read inventory data from the Google Sheet and return a DataFrame.

    The sheet is expected to have a header row with at least the following
    columns: ``Barcode``, ``Tên sản phẩm`` (product name), ``Nhóm SP`` (product
    group) and ``Số lượng tồn`` (inventory quantity).  Additional columns are
    preserved but ignored in summary calculations.

    Returns
    -------
    pandas.DataFrame
        DataFrame containing the inventory data with numeric quantities.
    """
    creds = _get_credentials()
    service = build("sheets", "v4", credentials=creds)
    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=SHEET_ID, range=SHEET_RANGE)
        .execute()
    )
    values = result.get("values", [])
    if not values:
        return pd.DataFrame(
            columns=["Barcode", "Tên sản phẩm", "Nhóm SP", "Số lượng tồn"]
        )
    # Use first row as header
    header, *rows = values
    df = pd.DataFrame(rows, columns=header)
    # Ensure the quantity column is numeric; invalid entries become NaN then 0
    if "Số lượng tồn" in df.columns:
        df["Số lượng tồn"] = pd.to_numeric(
            df["Số lượng tồn"], errors="coerce"
        ).fillna(0)
    return df


# -----------------------------------------------------------------------------
# Summary calculation
# -----------------------------------------------------------------------------

def create_summary_data(df: pd.DataFrame) -> Dict:
    """Compute summary statistics and detailed lists from inventory data.

    Parameters
    ----------
    df : pandas.DataFrame
        Inventory data with at least ``Nhóm SP`` and ``Số lượng tồn`` columns.

    Returns
    -------
    dict
        Dictionary containing overall statistics, group statistics, lists of
        products with negative, low and high inventory levels and any alert
        thresholds used.
    """
    # Total distinct products and total inventory
    total_products = len(df)
    total_inventory = df["Số lượng tồn"].sum()
    avg_inventory = total_inventory / total_products if total_products else 0

    # Products with negative stock
    negative_df = df[df["Số lượng tồn"] < 0]
    negative_count = len(negative_df)
    negative_products = negative_df.to_dict("records")

    # Low stock (positive but below threshold)
    low_df = df[(df["Số lượng tồn"] > 0) & (df["Số lượng tồn"] < LOW_STOCK_THRESHOLD)]
    low_count = len(low_df)
    low_products = low_df.to_dict("records")

    # High stock (above threshold)
    high_df = df[df["Số lượng tồn"] > HIGH_STOCK_THRESHOLD]
    high_count = len(high_df)
    high_products = high_df.to_dict("records")

    # Group statistics
    group_stats: List[Dict] = []
    if "Nhóm SP" in df.columns:
        grouped = df.groupby("Nhóm SP")
        for name, subdf in grouped:
            count = len(subdf)
            group_total = subdf["Số lượng tồn"].sum()
            avg = group_total / count if count else 0
            group_stats.append(
                {
                    "Nhóm SP": name,
                    "Số loại SP": count,
                    "Tổng tồn kho": int(group_total),
                    "Trung bình tồn/SP": avg,
                }
            )

    # Sort group stats by total descending
    group_stats.sort(key=lambda g: g["Tổng tồn kho"], reverse=True)

    # Determine the group with largest total
    top_group = None
    if group_stats:
        top_group = max(group_stats, key=lambda g: g["Tổng tồn kho"])["Nhóm SP"]

    return {
        "total_products": total_products,
        "total_inventory": int(total_inventory),
        "avg_inventory": avg_inventory,
        "negative_count": negative_count,
        "negative_products": negative_products,
        "low_count": low_count,
        "low_products": low_products,
        "high_count": high_count,
        "high_products": high_products,
        "group_stats": group_stats,
        "top_group": top_group,
        "thresholds": {
            "low": LOW_STOCK_THRESHOLD,
            "high": HIGH_STOCK_THRESHOLD,
        },
    }


# -----------------------------------------------------------------------------
# Report rendering
# -----------------------------------------------------------------------------

def _fig_to_base64(fig) -> str:
    """Convert a Matplotlib figure to a base64 encoded PNG string."""
    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    buf.seek(0)
    img_str = base64.b64encode(buf.read()).decode("utf-8")
    buf.close()
    return img_str


def generate_html_report(df: pd.DataFrame, summary: Dict) -> str:
    """Generate an HTML report with embedded charts from inventory data.

    Parameters
    ----------
    df : pandas.DataFrame
        Cleaned inventory data.
    summary : dict
        Summary dictionary returned from :func:`create_summary_data`.

    Returns
    -------
    str
        Complete HTML content representing the report.
    """
    # Create charts using matplotlib (avoid seaborn per guidelines)
    charts: Dict[str, str] = {}

    # Chart 1: Total inventory by group (bar chart)
    if "Nhóm SP" in df.columns:
        fig1, ax1 = plt.subplots(figsize=(8, 4))
        group_totals = df.groupby("Nhóm SP")["Số lượng tồn"].sum().sort_values(ascending=False)
        ax1.bar(group_totals.index, group_totals.values)
        ax1.set_title("Phân Bố Tồn Kho Theo Nhóm Sản Phẩm")
        ax1.set_xlabel("Nhóm Sản Phẩm")
        ax1.set_ylabel("Tổng Số Lượng Tồn")
        plt.setp(ax1.get_xticklabels(), rotation=45, ha="right")
        charts["bar_group"] = _fig_to_base64(fig1)
        plt.close(fig1)

    # Chart 2: Negative inventory products (bar chart if any)
    neg_df = df[df["Số lượng tồn"] < 0]
    if not neg_df.empty:
        fig2, ax2 = plt.subplots(figsize=(8, 4))
        # Limit name length for readability
        names = [name if len(name) <= 25 else name[:22] + "..." for name in neg_df["Tên sản phẩm"]]
        ax2.bar(names, neg_df["Số lượng tồn"])
        ax2.set_title("Sản Phẩm Có Tồn Kho Âm")
        ax2.set_xlabel("Tên Sản Phẩm")
        ax2.set_ylabel("Số Lượng Tồn")
        plt.setp(ax2.get_xticklabels(), rotation=45, ha="right")
        charts["bar_negative"] = _fig_to_base64(fig2)
        plt.close(fig2)

    # Chart 3: Top 10 products by stock (bar chart)
    fig3, ax3 = plt.subplots(figsize=(8, 4))
    top10 = df.nlargest(10, "Số lượng tồn")
    names_top = [n if len(n) <= 20 else n[:17] + "..." for n in top10["Tên sản phẩm"]]
    ax3.bar(names_top, top10["Số lượng tồn"])
    ax3.set_title("Top 10 Sản Phẩm Có Tồn Kho Cao Nhất")
    ax3.set_xlabel("Tên Sản Phẩm")
    ax3.set_ylabel("Số Lượng Tồn")
    plt.setp(ax3.get_xticklabels(), rotation=45, ha="right")
    charts["bar_top10"] = _fig_to_base64(fig3)
    plt.close(fig3)

    # Chart 4: Distribution of positive inventory (histogram)
    fig4, ax4 = plt.subplots(figsize=(8, 4))
    pos_qty = df[df["Số lượng tồn"] > 0]["Số lượng tồn"]
    ax4.hist(pos_qty, bins=min(10, len(pos_qty) or 1))
    ax4.set_title("Phân Phối Số Lượng Tồn Kho")
    ax4.set_xlabel("Số Lượng Tồn")
    ax4.set_ylabel("Số Lượng Sản Phẩm")
    charts["hist_distribution"] = _fig_to_base64(fig4)
    plt.close(fig4)

    # Chart 5: Pie chart for product group distribution by count
    if "Nhóm SP" in df.columns:
        fig5, ax5 = plt.subplots(figsize=(5, 5))
        group_counts = df["Nhóm SP"].value_counts()
        ax5.pie(
            group_counts.values,
            labels=group_counts.index,
            autopct="%1.1f%%",
            startangle=90,
        )
        ax5.axis("equal")
        ax5.set_title("Tỷ Lệ Số Lượng Sản Phẩm Theo Nhóm")
        charts["pie_group"] = _fig_to_base64(fig5)
        plt.close(fig5)

    # Build HTML content
    today_str = datetime.now().strftime("%d/%m/%Y")
    html = [
        "<!DOCTYPE html>",
        "<html lang=\"vi\">",
        "<head>",
        "    <meta charset=\"UTF-8\">",
        "    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">",
        "    <title>Báo Cáo Tồn Kho</title>",
        "    <link href=\"https://cdn.jsdelivr.net/npm/bootstrap@5.3.0-alpha1/dist/css/bootstrap.min.css\" rel=\"stylesheet\">",
        "    <link rel=\"stylesheet\" href=\"https://cdn.jsdelivr.net/npm/font-awesome@4.7.0/css/font-awesome.min.css\">",
        "    <style>"
        "        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f8f9fa; color: #212529; padding-top: 2rem; }"
        "        .header { background-color: #343a40; color: white; padding: 2rem 0; margin-bottom: 2rem; border-radius: 0.5rem; }"
        "        .card { margin-bottom: 1.5rem; border: none; box-shadow: 0 0.5rem 1rem rgba(0, 0, 0, 0.1); border-radius: 0.5rem; overflow: hidden; }"
        "        .card-header { background-color: #343a40; color: white; font-weight: bold; }"
        "        .stat-card { text-align: center; padding: 1.5rem; }"
        "        .stat-value { font-size: 2.5rem; font-weight: bold; margin-bottom: 0.5rem; }"
        "        .stat-label { font-size: 1rem; color: #6c757d; }"
        "        .alert-negative { background-color: #f8d7da; color: #721c24; border-color: #f5c6cb; }"
        "        .chart-container img { max-width: 100%; height: auto; }"
        "        .footer { background-color: #343a40; color: white; padding: 1rem 0; margin-top: 2rem; border-radius: 0.5rem; text-align: center; }"
        "        .table-warning { background-color: #fff3cd; }"
        "        .table-danger { background-color: #f8d7da; }"
        "        .icon-warning { color: #ffc107; }"
        "        .icon-danger { color: #dc3545; }"
        "        .icon-info { color: #17a2b8; }"
        "        .icon-success { color: #28a745; }"
        "    </style>",
        "</head>",
        "<body>",
        "    <div class=\"container\">",
        "        <div class=\"header text-center\">",
        "            <h1><i class=\"fa fa-cubes\"></i> BÁO CÁO TỒN KHO</h1>",
        "            <h3>Kho Hà Nội</h3>",
        f"            <p>Ngày: {today_str}</p>",
        "        </div>",
        "        <div class=\"row mb-4\">",
        "            <div class=\"col-md-4\">",
        "                <div class=\"card stat-card\">",
        f"                    <div class=\"stat-value text-primary\">{summary['total_products']}</div>",
        "                    <div class=\"stat-label\">Tổng số loại sản phẩm</div>",
        "                    <i class=\"fa fa-tags fa-3x icon-info\"></i>",
        "                </div>",
        "            </div>",
        "            <div class=\"col-md-4\">",
        "                <div class=\"card stat-card\">",
        f"                    <div class=\"stat-value text-success\">{summary['total_inventory']:,}</div>",
        "                    <div class=\"stat-label\">Tổng số lượng tồn kho</div>",
        "                    <i class=\"fa fa-archive fa-3x icon-success\"></i>",
        "                </div>",
        "            </div>",
        "            <div class=\"col-md-4\">",
        "                <div class=\"card stat-card\">",
        f"                    <div class=\"stat-value text-danger\">{summary['negative_count']}</div>",
        "                    <div class=\"stat-label\">Sản phẩm tồn kho âm</div>",
        "                    <i class=\"fa fa-exclamation-triangle fa-3x icon-danger\"></i>",
        "                </div>",
        "            </div>",
        "        </div>",
        "        <div class=\"row mb-4\">",
        "            <div class=\"col-md-4\">",
        "                <div class=\"card stat-card\">",
        f"                    <div class=\"stat-value text-warning\">{summary['low_count']}</div>",
        f"                    <div class=\"stat-label\">SP tồn kho thấp (<{LOW_STOCK_THRESHOLD})</div>",
        "                    <i class=\"fa fa-exclamation-circle fa-3x icon-warning\"></i>",
        "                </div>",
        "            </div>",
        "            <div class=\"col-md-4\">",
        "                <div class=\"card stat-card\">",
        f"                    <div class=\"stat-value text-warning\">{summary['high_count']}</div>",
        f"                    <div class=\"stat-label\">SP tồn kho cao (>{HIGH_STOCK_THRESHOLD})</div>",
        "                    <i class=\"fa fa-exclamation-circle fa-3x icon-warning\"></i>",
        "                </div>",
        "            </div>",
        "            <div class=\"col-md-4\">",
        "                <div class=\"card stat-card\">",
        f"                    <div class=\"stat-value text-info\">{summary['avg_inventory']:.1f}</div>",
        "                    <div class=\"stat-label\">Trung bình tồn/SP</div>",
        "                    <i class=\"fa fa-info-circle fa-3x icon-info\"></i>",
        "                </div>",
        "            </div>",
        "        </div>",
        "        <!-- Group statistics and charts -->",
        "        <div class=\"card mb-4\">",
        "            <div class=\"card-header\">",
        "                <h4><i class=\"fa fa-pie-chart\"></i> Phân Bố Tồn Kho Theo Nhóm Sản Phẩm</h4>",
        "            </div>",
        "            <div class=\"card-body\">",
        "                <div class=\"row\">",
        "                    <div class=\"col-md-7\">",
        "                        <div class=\"chart-container\">",
        f"                            <img src=\"data:image/png;base64,{charts.get('bar_group','')}\" alt=\"Phân bố tồn kho\">",
        "                        </div>",
        "                    </div>",
        "                    <div class=\"col-md-5\">",
        "                        <div class=\"chart-container\">",
        f"                            <img src=\"data:image/png;base64,{charts.get('pie_group','')}\" alt=\"Tỷ lệ nhóm sản phẩm\">",
        "                        </div>",
        "                    </div>",
        "                </div>",
        "                <div class=\"table-responsive mt-3\">",
        "                    <table class=\"table table-striped\">",
        "                        <thead class=\"table-dark\">",
        "                            <tr><th>Nhóm sản phẩm</th><th>Số loại SP</th><th>Tổng tồn kho</th><th>Trung bình tồn/SP</th></tr>",
        "                        </thead>",
        "                        <tbody>",
    ]
    # Add rows for group statistics
    for grp in summary.get("group_stats", []):
        html.append(
            f"<tr><td>{grp['Nhóm SP']}</td><td>{grp['Số loại SP']}</td><td>{grp['Tổng tồn kho']}</td><td>{grp['Trung bình tồn/SP']:.2f}</td></tr>"
        )
    html.extend(
        [
            "                        </tbody>",
            "                    </table>",
            "                </div>",
            "            </div>",
            "        </div>",
        ]
    )

    # Top 10 products section
    html.extend(
        [
            "        <div class=\"card mb-4\">",
            "            <div class=\"card-header\">",
            "                <h4><i class=\"fa fa-sort-amount-desc\"></i> Top 10 Sản Phẩm Tồn Kho Cao Nhất</h4>",
            "            </div>",
            "            <div class=\"card-body\">",
            "                <div class=\"chart-container mb-3\">",
            f"                    <img src=\"data:image/png;base64,{charts.get('bar_top10','')}\" alt=\"Top sản phẩm tồn kho cao\">",
            "                </div>",
            "                <div class=\"table-responsive\">",
            "                    <table class=\"table table-striped\">",
            "                        <thead class=\"table-dark\">",
            "                            <tr><th>Barcode</th><th>Tên sản phẩm</th><th>Nhóm SP</th><th>Số lượng tồn</th></tr>",
            "                        </thead>",
            "                        <tbody>",
        ]
    )
    for _, row in df.nlargest(10, "Số lượng tồn").iterrows():
        html.append(
            f"<tr><td>{row.get('Barcode','')}</td><td>{row.get('Tên sản phẩm','')}</td><td>{row.get('Nhóm SP','')}</td><td>{row.get('Số lượng tồn')}</td></tr>"
        )
    html.extend(
        [
            "                        </tbody>",
            "                    </table>",
            "                </div>",
            "            </div>",
            "        </div>",
        ]
    )

    # Negative inventory section
    if summary.get("negative_count", 0) > 0:
        html.extend(
            [
                "        <div class=\"card mb-4\">",
                "            <div class=\"card-header bg-danger text-white\">",
                "                <h4><i class=\"fa fa-exclamation-triangle\"></i> Cảnh Báo: Sản Phẩm Tồn Kho Âm</h4>",
                "            </div>",
                "            <div class=\"card-body alert-negative\">",
                "                <div class=\"chart-container mb-3\">",
                f"                    <img src=\"data:image/png;base64,{charts.get('bar_negative','')}\" alt=\"Sản phẩm tồn kho âm\">",
                "                </div>",
                "                <div class=\"table-responsive\">",
                "                    <table class=\"table table-striped\">",
                "                        <thead class=\"table-danger\">",
                "                            <tr><th>Barcode</th><th>Tên sản phẩm</th><th>Nhóm SP</th><th>Số lượng tồn</th></tr>",
                "                        </thead>",
                "                        <tbody>",
            ]
        )
        for item in summary.get("negative_products", []):
            html.append(
                f"<tr class=\"table-danger\"><td>{item.get('Barcode','')}</td>"
                f"<td>{item.get('Tên sản phẩm','')}</td>"
                f"<td>{item.get('Nhóm SP','')}</td>"
                f"<td>{item.get('Số lượng tồn')}</td></tr>"
            )
        html.extend(
            [
                "                        </tbody>",
                "                    </table>",
                "                </div>",
                "                <div class=\"alert alert-danger mt-3\">",
                "                    <strong>Lưu ý:</strong> Các sản phẩm có tồn kho âm cần được kiểm tra lại trong hệ thống và điều chỉnh theo dõi thực tế!",
                "                </div>",
                "            </div>",
                "        </div>",
            ]
        )

    # Low stock section
    if summary.get("low_count", 0) > 0:
        html.extend(
            [
                "        <div class=\"card mb-4\">",
                "            <div class=\"card-header bg-warning\">",
                f"                <h4><i class=\"fa fa-exclamation-circle\"></i> Cảnh Báo: Sản Phẩm Tồn Kho Thấp (<{LOW_STOCK_THRESHOLD})</h4>",
                "            </div>",
                "            <div class=\"card-body\">",
                "                <div class=\"table-responsive\">",
                "                    <table class=\"table table-striped\">",
                "                        <thead class=\"table-warning\">",
                "                            <tr><th>Barcode</th><th>Tên sản phẩm</th><th>Nhóm SP</th><th>Số lượng tồn</th></tr>",
                "                        </thead>",
                "                        <tbody>",
            ]
        )
        for item in summary.get("low_products", []):
            html.append(
                f"<tr class=\"table-warning\"><td>{item.get('Barcode','')}</td>"
                f"<td>{item.get('Tên sản phẩm','')}</td>"
                f"<td>{item.get('Nhóm SP','')}</td>"
                f"<td>{item.get('Số lượng tồn')}</td></tr>"
            )
        html.extend(
            [
                "                        </tbody>",
                "                    </table>",
                "                </div>",
                "                <div class=\"alert alert-warning mt-3\">",
                "                    <strong>Lưu ý:</strong> Các sản phẩm trong danh sách này sắp hết hàng, hãy cân nhắc bổ sung!",
                "                </div>",
                "            </div>",
                "        </div>",
            ]
        )

    # High stock section
    if summary.get("high_count", 0) > 0:
        html.extend(
            [
                "        <div class=\"card mb-4\">",
                "            <div class=\"card-header bg-warning\">",
                f"                <h4><i class=\"fa fa-exclamation-circle\"></i> Cảnh Báo: Sản Phẩm Tồn Kho Cao (>{HIGH_STOCK_THRESHOLD})</h4>",
                "            </div>",
                "            <div class=\"card-body\">",
                "                <div class=\"table-responsive\">",
                "                    <table class=\"table table-striped\">",
                "                        <thead class=\"table-warning\">",
                "                            <tr><th>Barcode</th><th>Tên sản phẩm</th><th>Nhóm SP</th><th>Số lượng tồn</th></tr>",
                "                        </thead>",
                "                        <tbody>",
            ]
        )
        for item in summary.get("high_products", []):
            html.append(
                f"<tr class=\"table-warning\"><td>{item.get('Barcode','')}</td>"
                f"<td>{item.get('Tên sản phẩm','')}</td>"
                f"<td>{item.get('Nhóm SP','')}</td>"
                f"<td>{item.get('Số lượng tồn')}</td></tr>"
            )
        html.extend(
            [
                "                        </tbody>",
                "                    </table>",
                "                </div>",
                "                <div class=\"alert alert-warning mt-3\">",
                "                    <strong>Lưu ý:</strong> Các sản phẩm này có tồn kho vượt ngưỡng cao, hãy kiểm tra lại kế hoạch bán hàng hoặc điều chuyển!",
                "                </div>",
                "            </div>",
                "        </div>",
            ]
        )

    # Distribution chart section
    html.extend(
        [
            "        <div class=\"card mb-4\">",
            "            <div class=\"card-header\">",
            "                <h4><i class=\"fa fa-bar-chart\"></i> Phân Phối Số Lượng Tồn Kho</h4>",
            "            </div>",
            "            <div class=\"card-body\">",
            "                <div class=\"chart-container\">",
            f"                    <img src=\"data:image/png;base64,{charts.get('hist_distribution','')}\" alt=\"Phân phối tồn kho\">",
            "                </div>",
            "            </div>",
            "        </div>",
        ]
    )

    # Conclusions and recommendations
    html.extend(
        [
            "        <div class=\"card mb-4\">",
            "            <div class=\"card-header\">",
            "                <h4><i class=\"fa fa-comment\"></i> Kết Luận & Khuyến Nghị</h4>",
            "            </div>",
            "            <div class=\"card-body\">",
            "                <h5>Tổng quan</h5>",
            f"                <p>Kho Hà Nội hiện đang quản lý {summary['total_products']} loại sản phẩm với tổng số lượng tồn kho là {summary['total_inventory']}. Trung bình mỗi sản phẩm có {summary['avg_inventory']:.1f} đơn vị tồn kho.</p>",
            "                <h5>Vấn đề cần lưu ý</h5>",
            "                <ul>",
        ]
    )
    # Negative stock note
    if summary["negative_count"] > 0:
        html.append(
            f"<li class=\"text-danger\"><strong>Tồn kho âm:</strong> Có {summary['negative_count']} sản phẩm đang có tồn kho âm. Cần kiểm tra lại quy trình nhập xuất và điều chỉnh lại số lượng thực tế.</li>"
        )
    else:
        html.append(
            "<li class=\"text-success\"><strong>Tồn kho âm:</strong> Không có sản phẩm nào có tồn kho âm.</li>"
        )
    # Low stock note
    if summary["low_count"] > 0:
        html.append(
            f"<li class=\"text-warning\"><strong>Tồn kho thấp:</strong> Có {summary['low_count']} sản phẩm dưới ngưỡng thấp ({LOW_STOCK_THRESHOLD}).</li>"
        )
    else:
        html.append(
            "<li><strong>Tồn kho thấp:</strong> Không có sản phẩm nào dưới ngưỡng thấp.</li>"
        )
    # High stock note
    if summary["high_count"] > 0:
        html.append(
            f"<li class=\"text-warning\"><strong>Tồn kho cao:</strong> Có {summary['high_count']} sản phẩm vượt ngưỡng cao ({HIGH_STOCK_THRESHOLD}).</li>"
        )
    else:
        html.append(
            "<li><strong>Tồn kho cao:</strong> Không có sản phẩm nào vượt ngưỡng cao.</li>"
        )
    # Top group note
    if summary.get("top_group"):
        html.append(
            f"<li><strong>Phân bố tồn kho:</strong> Nhóm \"{summary['top_group']}\" chiếm tỷ trọng lớn nhất trong tổng số lượng tồn kho của kho Hà Nội.</li>"
        )
    html.extend(
        [
            "                </ul>",
            "                <h5>Khuyến nghị</h5>",
            "                <ol>",
        ]
    )
    if summary["negative_count"] > 0:
        html.append("<li>Kiểm tra và điều chỉnh ngay các sản phẩm có tồn kho âm.</li>")
    if summary["low_count"] > 0:
        html.append(
            "<li>Xem xét đặt thêm hàng cho các sản phẩm tồn kho thấp để tránh hết hàng.</li>"
        )
    if summary["high_count"] > 0:
        html.append(
            "<li>Cân nhắc giảm lượng mua vào hoặc đẩy mạnh bán hàng đối với sản phẩm tồn kho cao.</li>"
        )
    html.extend(
        [
            "<li>Đánh giá lại mức tồn kho an toàn cho từng nhóm sản phẩm.</li>",
            "<li>Cân đối lại tỷ lệ sản phẩm giữa các nhóm để tối ưu sử dụng không gian kho.</li>",
            "<li>Thực hiện kiểm kê thực tế và đối chiếu với số liệu hệ thống để đảm bảo tính chính xác.</li>",
            "                </ol>",
            "            </div>",
            "        </div>",
        ]
    )

    # Footer
    html.extend(
        [
            "        <div class=\"footer\">",
            "            <p>Báo cáo được tạo tự động từ dữ liệu hệ thống.</p>",
            "            <p>Email liên hệ: [email protected]</p>",
            "        </div>",
            "    </div>",
            "    <script src=\"https://cdn.jsdelivr.net/npm/bootstrap@5.3.0-alpha1/dist/js/bootstrap.bundle.min.js\"></script>",
            "</body>",
            "</html>",
        ]
    )

    return "\n".join(html)