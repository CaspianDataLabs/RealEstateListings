"""
visualization.py  –  Plotly Dash dashboard for real estate listings.
"""

from __future__ import annotations

from pathlib import Path

import dash
from dash import dcc, html
from dash.dependencies import Input, Output
import plotly.express as px
import plotly.graph_objects as go

from .database import Database

DEFAULT_DB_PATH = "listings.duckdb"


def create_dashboard(db_path: str | Path = DEFAULT_DB_PATH, debug: bool = False):
    db = Database(db_path)

    app = dash.Dash(__name__)

    df = db.query("SELECT * FROM listings")
    sources = df["source"].unique().tolist() if not df.empty else []
    states = df["state"].unique().tolist() if not df.empty else []

    app.layout = html.Div(
        style={"fontFamily": "Arial, sans-serif", "padding": "20px"},
        children=[
            html.H1("Real Estate Listings Dashboard", style={"textAlign": "center"}),
            html.Div(
                style={
                    "display": "flex",
                    "justifyContent": "center",
                    "gap": "20px",
                    "marginBottom": "20px",
                },
                children=[
                    html.Label("Source:"),
                    dcc.Dropdown(
                        id="source-filter",
                        options=[{"label": s, "value": s} for s in sources],
                        multi=True,
                        placeholder="Select source(s)",
                        style={"width": "200px"},
                    ),
                    html.Label("State:"),
                    dcc.Dropdown(
                        id="state-filter",
                        options=[{"label": st, "value": st} for st in states],
                        multi=True,
                        placeholder="Select state(s)",
                        style={"width": "200px"},
                    ),
                ],
            ),
            html.Div(
                style={
                    "display": "grid",
                    "gridTemplateColumns": "1fr 1fr",
                    "gap": "20px",
                },
                children=[
                    html.Div(
                        style={
                            "border": "1px solid #ddd",
                            "padding": "10px",
                            "borderRadius": "5px",
                        },
                        children=[
                            html.H3(
                                "Price Distribution", style={"textAlign": "center"}
                            ),
                            dcc.Graph(id="price-histogram"),
                        ],
                    ),
                    html.Div(
                        style={
                            "border": "1px solid #ddd",
                            "padding": "10px",
                            "borderRadius": "5px",
                        },
                        children=[
                            html.H3(
                                "Listings by Source", style={"textAlign": "center"}
                            ),
                            dcc.Graph(id="source-pie"),
                        ],
                    ),
                    html.Div(
                        style={
                            "border": "1px solid #ddd",
                            "padding": "10px",
                            "borderRadius": "5px",
                        },
                        children=[
                            html.H3("Listings by State", style={"textAlign": "center"}),
                            dcc.Graph(id="state-bar"),
                        ],
                    ),
                    html.Div(
                        style={
                            "border": "1px solid #ddd",
                            "padding": "10px",
                            "borderRadius": "5px",
                        },
                        children=[
                            html.H3(
                                "Average Price by City", style={"textAlign": "center"}
                            ),
                            dcc.Graph(id="city-bar"),
                        ],
                    ),
                ],
            ),
            html.Div(
                style={"marginTop": "20px"},
                children=[
                    html.H3("Sample Listings"),
                    html.Div(id="listings-table"),
                ],
            ),
        ],
    )

    @app.callback(
        Output("price-histogram", "figure"),
        Output("source-pie", "figure"),
        Output("state-bar", "figure"),
        Output("city-bar", "figure"),
        Output("listings-table", "children"),
        Input("source-filter", "value"),
        Input("state-filter", "value"),
    )
    def update_charts(selected_sources, selected_states):
        filtered_df = df.copy()

        if selected_sources:
            filtered_df = filtered_df[filtered_df["source"].isin(selected_sources)]
        if selected_states:
            filtered_df = filtered_df[filtered_df["state"].isin(selected_states)]

        if filtered_df.empty:
            empty_fig = go.Figure()
            empty_fig.update_layout(xaxis_title="No data", yaxis_title="")
            return (
                empty_fig,
                empty_fig,
                empty_fig,
                empty_fig,
                html.P("No listings found"),
            )

        price_hist = px.histogram(
            filtered_df,
            x="price",
            nbins=30,
            title="Price Distribution",
            labels={"price": "Price ($)"},
        )
        price_hist.update_layout(bargap=0.1)

        source_counts = filtered_df["source"].value_counts().reset_index()
        source_counts.columns = ["source", "count"]
        source_pie = px.pie(
            source_counts,
            values="count",
            names="source",
            title="Listings by Source",
        )

        state_counts = filtered_df["state"].value_counts().reset_index()
        state_counts.columns = ["state", "count"]
        state_bar = px.bar(
            state_counts,
            x="state",
            y="count",
            title="Listings by State",
            labels={"state": "State", "count": "Count"},
        )

        avg_price_city = (
            filtered_df.groupby("city")["price"]
            .mean()
            .reset_index()
            .sort_values("price", ascending=False)
            .head(15)
        )
        city_bar = px.bar(
            avg_price_city,
            x="city",
            y="price",
            title="Average Price by City (Top 15)",
            labels={"city": "City", "price": "Avg Price ($)"},
        )

        table = html.Table(
            style={"width": "100%", "borderCollapse": "collapse"},
            children=[
                html.Tr(
                    style={"backgroundColor": "#f2f2f2"},
                    children=[
                        html.Th(
                            "Address",
                            style={"padding": "8px", "border": "1px solid #ddd"},
                        ),
                        html.Th(
                            "City", style={"padding": "8px", "border": "1px solid #ddd"}
                        ),
                        html.Th(
                            "State",
                            style={"padding": "8px", "border": "1px solid #ddd"},
                        ),
                        html.Th(
                            "Price",
                            style={"padding": "8px", "border": "1px solid #ddd"},
                        ),
                        html.Th(
                            "Link",
                            style={"padding": "8px", "border": "1px solid #ddd"},
                        ),
                    ],
                )
            ]
            + [
                html.Tr(
                    style={"backgroundColor": "white" if idx % 2 else "#f9f9f9"},
                    children=[
                        html.Td(
                            row["address"],
                            style={"padding": "8px", "border": "1px solid #ddd"},
                        ),
                        html.Td(
                            row["city"],
                            style={"padding": "8px", "border": "1px solid #ddd"},
                        ),
                        html.Td(
                            row["state"],
                            style={"padding": "8px", "border": "1px solid #ddd"},
                        ),
                        html.Td(
                            f"${row['price']:,.0f}" if row["price"] else "N/A",
                            style={"padding": "8px", "border": "1px solid #ddd"},
                        ),
                        html.Td(
                            row["source"],
                            style={"padding": "8px", "border": "1px solid #ddd"},
                        ),
                        html.Td(
                            html.A(
                                "View",
                                href=row["url"],
                                target="_blank",
                                style={"color": "#007bff", "textDecoration": "none"},
                            ),
                            style={"padding": "8px", "border": "1px solid #ddd"},
                        ),
                    ],
                )
                for idx, (_, row) in enumerate(filtered_df.head(20).iterrows())
            ],
        )

        return price_hist, source_pie, state_bar, city_bar, table

    return app


def run_dashboard(
    db_path: str | Path = DEFAULT_DB_PATH, port: int = 8050, debug: bool = False
):
    app = create_dashboard(db_path, debug)
    app.run(debug=debug, port=port)


if __name__ == "__main__":
    run_dashboard()
