"""Plotly figures for the FX pair view. No streamlit imports: the core stays reusable."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

PERCENTILE_BANDS: list[tuple[float, float, str, str]] = [
    (0.0, 0.25, "#1b7f3b", "Low"),
    (0.25, 0.60, "#b26a00", "Mid"),
    (0.60, 1.0, "#b3261e", "High"),
]


def percentile_strip(values: dict[str, float], title: str = "") -> go.Figure:
    """Where today sits on 0-100% for each named measure.

    `values` maps a label to a percentile as a fraction 0-1; NaN entries are
    dropped. Bands mark the low / mid / high vol regimes.
    """
    clean = {k: float(v) for k, v in values.items() if not pd.isna(v)}
    labels = list(clean)
    fig = go.Figure()

    for low, high, colour, name in PERCENTILE_BANDS:
        fig.add_shape(
            type="rect", x0=low * 100, x1=high * 100, y0=-0.5, y1=len(labels) - 0.5,
            fillcolor=colour, opacity=0.13, line_width=0, layer="below",
        )
        fig.add_annotation(
            x=(low + high) / 2 * 100, y=len(labels) - 0.4, text=name, showarrow=False,
            font=dict(size=10, color=colour), yanchor="bottom",
        )

    fig.add_scatter(
        x=[v * 100 for v in clean.values()],
        y=labels,
        mode="markers+text",
        marker=dict(size=16, symbol="diamond", color="#1f2933",
                    line=dict(width=2, color="#ffffff")),
        text=[f"{v:.0%}" for v in clean.values()],
        textposition="top center",
        showlegend=False,
    )
    fig.update_layout(
        title=title or None,
        height=90 + 52 * max(len(labels), 1),
        margin=dict(t=46 if title else 26, b=26, l=10, r=10),
        xaxis=dict(range=[0, 100], title="percentile", ticksuffix="%"),
        yaxis=dict(autorange="reversed"),
    )
    return fig


def iv_rv_chart(history: pd.DataFrame, days: int = 10, title: str = "") -> go.Figure:
    """Implied against realised vol over the last `days` stored snapshots.

    Both in percent points. The shaded band is the gap: red where implied sits
    above realised (the market charges more than the pair delivers), green
    where it sits below.
    """
    recent = history.sort_values("date").tail(days)
    fig = go.Figure()
    if recent.empty:
        return fig

    gap_positive = (recent["iv_1m"] - recent["rv_30"]).ge(0).all()
    fig.add_scatter(
        x=recent["date"], y=recent["rv_30"], name="RV 30d", mode="lines+markers",
        line=dict(color="#5f6368", width=2),
    )
    fig.add_scatter(
        x=recent["date"], y=recent["iv_1m"], name="IV 1M", mode="lines+markers",
        line=dict(color="#2f6fdb", width=2),
        fill="tonexty",
        fillcolor="rgba(179,38,30,0.16)" if gap_positive else "rgba(27,127,59,0.16)",
    )
    fig.update_layout(
        title=title or None,
        height=330,
        margin=dict(t=46 if title else 16, b=16),
        yaxis_title="percent points",
        legend=dict(orientation="h", y=1.14),
    )
    return fig


# ── Skew tab ──────────────────────────────────────────────────────────────────

SKEW_HEATMAP_COLUMNS: list[tuple[str, str]] = [
    ("rr_pctile", "RR 1M"),
    ("term_pctile", "1M−3M skew"),
    ("bf_pctile", "Wing premium"),
    ("atm_pctile", "ATM vol"),
]


def skew_heatmap(reads: list, title: str = "") -> go.Figure:
    """Each asset's percentile against its own history, one column per measure.

    `reads` is a list of fxvol.skew.AssetSkew. Low (red) on RR and 1M−3M means
    the downside is unusually dear; high (red) on wings and ATM means
    protection is expensive overall. Blank cells have too little history.
    """
    assets = [r.asset for r in reads]
    z, text = [], []
    for r in reads:
        values = [getattr(r, attr) for attr, _ in SKEW_HEATMAP_COLUMNS]
        z.append([None if pd.isna(v) else v * 100 for v in values])
        text.append(["" if pd.isna(v) else f"{v:.0%}" for v in values])

    fig = go.Figure(
        go.Heatmap(
            z=z, x=[label for _, label in SKEW_HEATMAP_COLUMNS], y=assets,
            text=text, texttemplate="%{text}", zmin=0, zmax=100,
            colorscale=[[0.0, "#b3261e"], [0.5, "#f1f3f4"], [1.0, "#2f6fdb"]],
            colorbar=dict(title="pctile", ticksuffix="%"),
            hovertemplate="%{y} · %{x}: %{text}<extra></extra>",
        )
    )
    fig.update_layout(
        title=title or None,
        height=120 + 30 * max(len(assets), 1),
        margin=dict(t=46 if title else 16, b=16, l=10, r=10),
        yaxis=dict(autorange="reversed"),
        xaxis=dict(side="top"),
    )
    return fig


def skew_history_chart(asset_hist: pd.DataFrame, window: int = 252, title: str = "") -> go.Figure:
    """Normalised 1M risk reversal (left) against spot (right) over the window.

    Dashed lines mark the 10th and 90th percentile of the window, the bands
    the flags use. `asset_hist` comes from fxvol.skew.add_measures.
    """
    data = asset_hist.dropna(subset=["rr_norm_1m"]).sort_values("date").tail(window)
    fig = go.Figure()
    if data.empty:
        return fig
    fig.add_scatter(
        x=data["date"], y=data["rr_norm_1m"], name="RR 1M / ATM", mode="lines",
        line=dict(color="#2f6fdb", width=2),
    )
    fig.add_scatter(
        x=data["date"], y=data["px"], name="Spot", mode="lines", yaxis="y2",
        line=dict(color="#5f6368", width=1.5),
    )
    for q in (0.10, 0.90):
        level = float(data["rr_norm_1m"].quantile(q))
        fig.add_hline(y=level, line=dict(color="#b3261e", width=1, dash="dash"),
                      annotation_text=f"p{int(q * 100)}", annotation_position="right")
    fig.update_layout(
        title=title or None,
        height=340,
        margin=dict(t=46 if title else 16, b=16),
        yaxis=dict(title="RR / ATM (neg = puts dearer)"),
        yaxis2=dict(title="spot", overlaying="y", side="right", showgrid=False),
        legend=dict(orientation="h", y=1.14),
    )
    return fig


def smile_chart(asset_hist: pd.DataFrame, lag: int = 21, title: str = "") -> go.Figure:
    """Put wing, ATM and call wing vols: 1M today, 1M `lag` rows ago, 3M today."""
    data = asset_hist.dropna(subset=["put_1m", "atm_1m", "call_1m"]).sort_values("date")
    fig = go.Figure()
    if data.empty:
        return fig
    x = ["Put wing", "ATM", "Call wing"]
    today = data.iloc[-1]
    series = [(f"1M {today['date']:%d %b}", today, "1m", "#2f6fdb", "solid")]
    if len(data) > lag:
        then = data.iloc[-1 - lag]
        series.append((f"1M {then['date']:%d %b}", then, "1m", "#9aa0a6", "dot"))
    if not pd.isna(today.get("atm_3m")):
        series.append((f"3M {today['date']:%d %b}", today, "3m", "#1b7f3b", "dash"))
    for name, row, tenor, colour, dash in series:
        fig.add_scatter(
            x=x, y=[row[f"put_{tenor}"], row[f"atm_{tenor}"], row[f"call_{tenor}"]],
            name=name, mode="lines+markers", line=dict(color=colour, width=2, dash=dash),
        )
    fig.update_layout(
        title=title or None,
        height=340,
        margin=dict(t=46 if title else 16, b=16),
        yaxis_title="percent points",
        legend=dict(orientation="h", y=1.14),
    )
    return fig
