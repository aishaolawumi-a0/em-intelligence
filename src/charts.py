"""
Plotly chart builders with one consistent house style.

Every chart in the app is made here, so changing a colour or font in this
file changes it everywhere.
"""

import plotly.graph_objects as go
import plotly.io as pio

from src import config

# ------------------------------------------------------------------ palette
BG = "#1A1C1E"
PANEL = "#232629"
GRID = "#2E3236"
AXIS = "#3A3F44"
TEXT = "#E8E6E1"
MUTED = "#9A9A93"
ACCENT = "#7FA889"        # muted green
POSITIVE = "#7FA889"
NEGATIVE = "#C8695A"
NEUTRAL = "#8C9196"
FONT = "Inter, -apple-system, 'Segoe UI', Roboto, sans-serif"

pio.templates["em"] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, color=TEXT, size=12),
        paper_bgcolor=BG,
        plot_bgcolor=BG,
        colorway=list(config.COUNTRY_COLOURS.values()),
        margin=dict(l=8, r=16, t=40, b=8),
        title=dict(font=dict(size=13, color=TEXT), x=0, xanchor="left", y=0.98),
        xaxis=dict(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=MUTED), showgrid=False),
        yaxis=dict(gridcolor=GRID, linecolor=AXIS, zerolinecolor=AXIS, tickfont=dict(color=MUTED)),
        legend=dict(orientation="h", y=-0.12, x=0, font=dict(color=MUTED, size=11), bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor=PANEL, bordercolor=AXIS, font=dict(family=FONT, color=TEXT, size=12)),
        hovermode="x unified",
    )
)
pio.templates.default = "em"


def colour_for(iso3: str) -> str:
    return config.COUNTRY_COLOURS.get(iso3, NEUTRAL)


def line_by_country(df, y_col: str, title: str, y_title: str, step: bool = False, height: int = 380):
    """One line per country. df needs columns: iso3, country, date, <y_col>."""
    fig = go.Figure()
    for iso3, sub in df.groupby("iso3"):
        fig.add_trace(go.Scatter(
            x=sub["date"], y=sub[y_col], name=sub["country"].iloc[0], mode="lines",
            line=dict(color=colour_for(iso3), width=2, shape="hv" if step else "linear"),
            hovertemplate="%{y:,.2f}",
        ))
    fig.update_layout(title=title, height=height, yaxis_title=y_title)
    return fig


def bar_by_country(df, y_col: str, title: str, y_title: str, height: int = 340, fmt: str = ",.1f"):
    """Horizontal bars, one per country, sorted by value."""
    df = df.sort_values(y_col)
    fig = go.Figure(go.Bar(
        x=df[y_col], y=df["country"], orientation="h",
        marker=dict(color=[colour_for(i) for i in df["iso3"]], line=dict(width=0)),
        text=df[y_col].map(lambda v: f"{v:{fmt}}"), textposition="outside",
        textfont=dict(color=TEXT, size=11), cliponaxis=False,
        hovertemplate="%{y}: %{x:" + fmt + "}<extra></extra>",
    ))
    lo, hi = min(df[y_col].min(), 0), max(df[y_col].max(), 0)
    pad = (hi - lo) * 0.22   # room for the value labels
    fig.update_layout(title=title, height=height, xaxis_title=y_title, hovermode="closest",
                      xaxis=dict(showgrid=True, range=[lo - (pad if lo < 0 else 0), hi + pad]),
                      yaxis=dict(showgrid=False), bargap=0.35)
    return fig


def world_map(df, value_col: str, title: str, unit: str, diverging: bool = False):
    """Choropleth of the ten markets. Untracked countries are drawn in a flat grey."""
    if diverging:
        bound = max(abs(df[value_col].min()), abs(df[value_col].max()))
        colours, zmin, zmax = [[0, NEGATIVE], [0.5, "#3A3F44"], [1, POSITIVE]], -bound, bound
    else:
        colours, zmin, zmax = [[0, "#2F4536"], [1, "#B9D8BF"]], df[value_col].min(), df[value_col].max()
    fig = go.Figure(go.Choropleth(
        locations=df["iso3"], z=df[value_col], text=df["country"],
        colorscale=colours, zmin=zmin, zmax=zmax,
        marker_line_color=BG, marker_line_width=0.6,
        colorbar=dict(title=dict(text=unit, font=dict(color=MUTED, size=11)), thickness=10, len=0.6,
                      tickfont=dict(color=MUTED, size=10), outlinewidth=0, x=0.98),
        hovertemplate="<b>%{text}</b><br>%{z:,.2f} " + unit + "<extra></extra>",
    ))
    fig.update_geos(
        projection_type="natural earth", showframe=False, showcoastlines=False,
        showland=True, landcolor="#2A2D31", showcountries=True, countrycolor=BG,
        showocean=True, oceancolor=BG, bgcolor=BG, lataxis_range=[-50, 70], lonaxis_range=[-120, 150],
    )
    fig.update_layout(title=title, height=420, margin=dict(l=0, r=0, t=36, b=0), hovermode="closest")
    return fig


def indexed_lines(df_wide, labels: dict, colours: dict, title: str, height: int = 420):
    """Rebased series (start = 100). df_wide: index = date, columns = keys of labels."""
    fig = go.Figure()
    for col in df_wide.columns:
        fig.add_trace(go.Scatter(
            x=df_wide.index, y=df_wide[col], name=labels.get(col, col), mode="lines",
            line=dict(color=colours.get(col, NEUTRAL), width=2), hovertemplate="%{y:,.1f}",
        ))
    fig.add_hline(y=100, line=dict(color=AXIS, width=1, dash="dot"))
    fig.update_layout(title=title, height=height, yaxis_title="Indexed (start = 100)")
    return fig


def ranking_bars(df, value_col: str, label_col: str, colour_col: str, title: str, height: int = 520):
    """Horizontal ranking with positive/negative colouring; values are fractions (0.1 = 10%)."""
    df = df.dropna(subset=[value_col]).sort_values(value_col)
    lo, hi = min(df[value_col].min() * 100, 0), max(df[value_col].max() * 100, 0)
    pad = (hi - lo) * 0.22
    fig = go.Figure(go.Bar(
        x=df[value_col] * 100, y=df[label_col], orientation="h",
        marker=dict(color=[POSITIVE if v >= 0 else NEGATIVE for v in df[value_col]], line=dict(width=0)),
        text=(df[value_col] * 100).map(lambda v: f"{v:+.1f}%"), textposition="outside",
        textfont=dict(color=TEXT, size=11), cliponaxis=False,
        customdata=df[colour_col], hovertemplate="%{y} (%{customdata})<br>%{x:+.1f}%<extra></extra>",
    ))
    fig.update_layout(title=title, height=height, xaxis_title="%", hovermode="closest",
                      xaxis=dict(showgrid=True, zeroline=True, zerolinecolor=AXIS,
                                 range=[lo - (pad if lo < 0 else 0), hi + pad]), bargap=0.3)
    return fig


def fx_calculator_chart(path, currency: str):
    """Value of the investment through time: local-currency return vs GBP-adjusted return."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=path.index, y=path["Local currency"], name=f"Return in {currency} (local)",
        line=dict(color="#338ced", width=2), hovertemplate="£%{y:,.0f}",
    ))
    fig.add_trace(go.Scatter(
        x=path.index, y=path["GBP-adjusted"], name="Return to a UK investor (GBP)",
        line=dict(color=ACCENT, width=2.5), hovertemplate="£%{y:,.0f}",
        fill="tonexty", fillcolor="rgba(200,105,90,0.10)",
    ))
    start_value = path["Local currency"].iloc[0]
    fig.add_hline(y=start_value, line=dict(color=MUTED, width=1, dash="dot"))   # amount invested
    fig.update_layout(height=420, yaxis_title="Value of investment (£)", yaxis_tickprefix="£",
                      title="Local-currency return vs GBP-adjusted return")
    return fig


def money(x: float) -> str:
    """Signed pounds, e.g. +£1,200 / −£350."""
    return f"{'+' if x >= 0 else '−'}£{abs(x):,.0f}"


def decomposition_chart(result):
    """Waterfall: amount invested -> local market gain -> currency effect -> final GBP value."""
    a = result.amount_gbp
    local_gain = a * result.local_return
    fx_effect = result.final_value_gbp - a - local_gain   # currency effect incl. the cross term
    fig = go.Figure(go.Waterfall(
        x=["Invested", "Local market return", "Currency effect", "Final value"],
        measure=["absolute", "relative", "relative", "total"],
        y=[a, local_gain, fx_effect, result.final_value_gbp],
        text=[f"£{a:,.0f}", money(local_gain), money(fx_effect), f"£{result.final_value_gbp:,.0f}"],
        textposition="outside", textfont=dict(color=TEXT, size=11), cliponaxis=False,
        connector=dict(line=dict(color=AXIS, width=1)),
        increasing=dict(marker=dict(color=POSITIVE)), decreasing=dict(marker=dict(color=NEGATIVE)),
        totals=dict(marker=dict(color="#5B6670")),
        hovertemplate="%{x}: %{text}<extra></extra>",
    ))
    fig.update_layout(title="Where the return came from (GBP)", height=420, hovermode="closest",
                      yaxis_tickprefix="£", showlegend=False)
    return fig


def fx_line(df, title: str, height: int = 380):
    """GBP per currency, rebased to 100: below 100 = the currency lost value against sterling."""
    fig = go.Figure()
    for iso3, sub in df.groupby("iso3"):
        fig.add_trace(go.Scatter(
            x=sub["date"], y=sub["index"], name=f"{sub['country'].iloc[0]} ({sub['currency'].iloc[0]})",
            mode="lines", line=dict(color=colour_for(iso3), width=2), hovertemplate="%{y:,.1f}",
        ))
    fig.add_hline(y=100, line=dict(color=AXIS, width=1, dash="dot"))
    fig.update_layout(title=title, height=height, yaxis_title="Value vs GBP (start = 100)")
    return fig
