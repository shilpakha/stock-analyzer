"""Shared look: colours, page styles, chart styling and HTML building blocks."""
from html import escape
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

ASSETS = Path(__file__).parent / "assets"

LIGHT = dict(
    card="#ffffff", ink="#14202e", muted="#5a6878", line="#dbe2ea", track="#e4eaf0",
    accent="#257de0", good="#0aac23", bad="#dc3c3d", up="#006c10", down="#b82a2b",
    shadow="rgba(20,32,46,.06)",
    series=["#257de0", "#f47230", "#00b894", "#f2a600"], fill="rgba(37,125,224,.09)",
)
DARK = dict(
    card="#141a21", ink="#e9eef4", muted="#9aa8b7", line="#28313c", track="#2a3440",
    accent="#338ced", good="#0aac23", bad="#dc3c3d", up="#53c556", down="#f08182",
    shadow="transparent",
    series=["#338ced", "#e76624", "#00a888", "#d28e05"], fill="rgba(51,140,237,.13)",
)


def colors() -> dict:
    return DARK if st.context.theme.type == "dark" else LIGHT


def apply_styles():
    names = ("card", "ink", "muted", "line", "track", "accent", "good", "bad", "up", "down", "shadow")
    # light-dark() follows the page's theme at once, even if it changes while open.
    variables = "".join(f"--{n}:light-dark({LIGHT[n]},{DARK[n]});" for n in names)
    css = (ASSETS / "style.css").read_text(encoding="utf-8")
    st.html(f"<style>:root{{{variables}}}{css}</style>")


def html(body: str):
    st.html(f'<div class="sa">{body}</div>')


def page_header(title, subtitle, right=""):
    html(f'<div class="sa-head"><div><h1>{escape(title)}</h1>'
         f'<p class="muted">{escape(subtitle)}</p></div>{right}</div>')


def price_block(price, currency, change):
    tone, arrow = ("up", "▲") if change >= 0 else ("down", "▼")
    return (f'<div class="sa-price"><b><small>{escape(currency)}</small>{price:,.2f}</b>'
            f'<div class="sa-move {tone}">{arrow} {abs(change):.2f}% '
            '<span class="muted">from previous close</span></div></div>')


def stat_strip(stats):
    """stats: (label, value, note) tuples."""
    cells = "".join(
        f"<div><dt>{escape(label)}</dt><dd>{escape(value)}"
        f"{f' <small>{escape(note)}</small>' if note else ''}</dd></div>"
        for label, value, note in stats)
    html(f'<dl class="sa-strip" style="margin:0;padding:0">{cells}</dl>')


def duration(seconds):
    return f"{max(5, round(seconds / 5) * 5)} seconds" if seconds < 55 else (
        "a minute" if seconds < 90 else f"{seconds / 60:.0f} minutes")


def bars(table, title, key, colors, hover="%{y:,.1f}", height=330):
    """A bar chart with one colour for each column of the table."""
    fig = go.Figure([go.Bar(x=table.index, y=table[name], name=name, marker_color=color,
                            width=0.4 if len(table.columns) == 1 else None, hovertemplate=hover)
                     for name, color in zip(table, colors)])
    fig.update_layout(bargap=0.35, bargroupgap=0.06)
    fig.update_xaxes(type="category")
    chart_card(fig, height, title, key)


def range_bar(low, high, value):
    place = min(max((value - low) / (high - low), 0), 1) * 100 if high > low else 50
    html(f'<div class="sa-range"><span class="cap">Price within its 52-week range</span>'
         f'<span>{low:,.2f}</span><div class="sa-track"><i style="left:{place:.1f}%"></i></div>'
         f'<span>{high:,.2f}</span></div>')


def segments(checks):
    """One block per check. The text beside it always gives the count too."""
    names = {True: "pass", False: "fail", None: ""}
    order = sorted(checks, key=lambda c: (c["passed"] is None, not c["passed"]))
    return '<div class="sa-seg">' + "".join(
        f'<i class="{names[c["passed"]]}"></i>' for c in order) + "</div>"


def check_group(area, checks):
    tags = {True: ("up", "✓ Pass"), False: ("down", "✕ Fail"), None: ("muted", "– No data")}
    rows = "".join(
        f'<div class="sa-check"><span>{escape(c["rule"])}</span><b>{escape(c["value"])}</b>'
        f'<span class="sa-tag {tags[c["passed"]][0]}">{tags[c["passed"]][1]}</span></div>'
        for c in checks)
    html(f'<div class="sa-area"><h3>{escape(area)}</h3>{rows}</div>')


def style_chart(fig, height):
    c = colors()
    fig.update_layout(
        height=height, margin=dict(l=55, r=10, t=12, b=30),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="IBM Plex Sans, Segoe UI, sans-serif", size=12, color=c["muted"]),
        hovermode="x unified", barcornerradius=4,
        hoverlabel=dict(bgcolor=c["card"], bordercolor=c["line"], font=dict(color=c["ink"])),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0),
    )
    fig.update_xaxes(showgrid=False, linecolor=c["line"], automargin=True)
    fig.update_yaxes(gridcolor=c["line"], zeroline=False, automargin=True, tickformat=",")
    return fig


def chart_card(fig, height, title, key):
    """Pass height=None for a chart that is already styled."""
    with st.container(key=f"card-{key}"):
        html(f'<h3 class="sa-title">{escape(title)}</h3>')  # wraps on phones, unlike Plotly's title
        st.plotly_chart(style_chart(fig, height) if height else fig, width="stretch", theme=None,
                        config={"displayModeBar": False}, key=f"chart-{key}")
