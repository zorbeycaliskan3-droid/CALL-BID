"""Option skew monitor: risk reversal, wing premium and skew term structure
for equity indices, single stocks and FX pairs. Pure functions, no streamlit.

Input is the Skew sheet of Skew_Bloomberg.xlsx saved as CSV. The sheet holds
one BDH history group per series; each group starts with a `skew_date` column.
The row above the header names the asset, the row below holds the Bloomberg
field or ticker (ignored here), and data starts two rows under the header.

Two shapes of group are understood:

* equity / index - one group per asset with keys px, put_1m, atm_1m, call_1m,
  put_3m, atm_3m, call_3m (implied vols at fixed moneyness, percent points);
* FX - one group per series with keys spot, atm_1m, rr25_1m, bf25_1m, atm_3m,
  rr25_3m, bf25_3m. Put and call vols are rebuilt from ATM, RR and BF.

Every measure is reported in one convention: rr = call vol - put vol, so a
negative number means the downside is dearer, exactly as the FX tab reads.
Percentiles are always against the asset's own history; nothing here says
that one asset's skew is "high" compared with another's.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .io import _read_text, _to_float
from .vol import percentile, smile_vols, zscore

MARKER = "skew_date"
EQUITY_KEYS: list[str] = ["px", "put_1m", "atm_1m", "call_1m", "put_3m", "atm_3m", "call_3m"]
FX_KEYS: list[str] = ["spot", "atm_1m", "rr25_1m", "bf25_1m", "atm_3m", "rr25_3m", "bf25_3m"]
KNOWN_KEYS: set[str] = set(EQUITY_KEYS) | set(FX_KEYS)
HIST_COLUMNS: list[str] = ["date", "asset", "kind"] + EQUITY_KEYS

DEFAULT_WINDOW: int = 252        # rows of history behind every percentile
DEFAULT_HORIZON: int = 5         # trading days for change and residual
MIN_ROWS: int = 60               # below this, percentiles are not reported
EXTREME_LOW: float = 0.10
EXTREME_HIGH: float = 0.90
RESID_Z_STRONG: float = 1.5
RESID_Z_MILD: float = 1.0


# ── Parsing ───────────────────────────────────────────────────────────────────

def _split(line: str, delimiter: str) -> list[str]:
    return [f.strip().strip('"') for f in line.split(delimiter)]


def _sniff_skew(lines: list[str]) -> tuple[int, str, str]:
    """(header index, delimiter, decimal) of the first line carrying the marker."""
    for i, line in enumerate(lines):
        for delimiter in (";", ",", "\t", "|"):
            if MARKER in [f.lower() for f in _split(line, delimiter)]:
                return i, delimiter, ("," if delimiter != "," else ".")
    raise ValueError(f"no header row containing '{MARKER}' found")


def has_skew_block(path: Path | str) -> bool:
    try:
        _sniff_skew(_read_text(Path(path)))
    except ValueError:
        return False
    return True


def _parse_date(text: str) -> pd.Timestamp:
    text = text.strip()
    if not text or text.startswith("#"):
        return pd.NaT
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y"):
        stamp = pd.to_datetime(text, format=fmt, errors="coerce")
        if not pd.isna(stamp):
            return stamp.normalize()
    return pd.NaT


def parse_skew(path: Path | str) -> pd.DataFrame:
    """Long history table: one row per (date, asset), columns HIST_COLUMNS.

    Vols in percent points. FX groups are folded into put/atm/call vols with
    the same reconstruction the FX tab uses (put = ATM + BF - RR/2).
    """
    lines = _read_text(Path(path))
    header_idx, delimiter, decimal = _sniff_skew(lines)
    header = [h.lower() for h in _split(lines[header_idx], delimiter)]
    labels = _split(lines[header_idx - 1], delimiter) if header_idx > 0 else []

    # Locate every group: marker column, asset label above it, keys to its right.
    groups: list[tuple[str, int, list[tuple[int, str]]]] = []
    for j, name in enumerate(header):
        if name != MARKER:
            continue
        asset = labels[j].upper() if j < len(labels) else ""
        if not asset:
            continue
        keys: list[tuple[int, str]] = []
        for k in range(j + 1, len(header)):
            if header[k] == MARKER or not header[k]:
                break
            if header[k] in KNOWN_KEYS:
                keys.append((k, header[k]))
        if keys:
            groups.append((asset, j, keys))
    if not groups:
        raise ValueError("skew header found but no asset groups under it")

    records: dict[tuple[pd.Timestamp, str], dict[str, float]] = {}
    for line in lines[header_idx + 2:]:
        fields = _split(line, delimiter)
        for asset, j, keys in groups:
            if j >= len(fields):
                continue
            stamp = _parse_date(fields[j])
            if pd.isna(stamp):
                continue
            rec = records.setdefault((stamp, asset), {})
            for k, key in keys:
                if k < len(fields):
                    value = _to_float(fields[k], decimal)
                    if not math.isnan(value):
                        rec[key] = value

    if not records:
        raise ValueError("skew block has no dated rows - is the Bloomberg pull finished?")

    frame = pd.DataFrame(
        [{"date": d, "asset": a, **v} for (d, a), v in records.items()]
    )
    for key in KNOWN_KEYS:
        if key not in frame.columns:
            frame[key] = np.nan

    is_fx = frame["rr25_1m"].notna() | frame["bf25_1m"].notna()
    frame["kind"] = np.where(is_fx, "fx", "equity")
    # An FX asset keeps the kind even on dates where only spot printed.
    fx_assets = set(frame.loc[is_fx, "asset"])
    frame.loc[frame["asset"].isin(fx_assets), "kind"] = "fx"

    fx = frame["kind"] == "fx"
    frame.loc[fx, "px"] = frame.loc[fx, "spot"]
    for tenor in ("1m", "3m"):
        put, call = smile_vols(
            frame.loc[fx, f"atm_{tenor}"], frame.loc[fx, f"rr25_{tenor}"], frame.loc[fx, f"bf25_{tenor}"]
        )
        frame.loc[fx, f"put_{tenor}"] = put
        frame.loc[fx, f"call_{tenor}"] = call

    frame = frame[HIST_COLUMNS].sort_values(["asset", "date"]).reset_index(drop=True)
    return frame


# ── Measures ──────────────────────────────────────────────────────────────────

def add_measures(hist: pd.DataFrame) -> pd.DataFrame:
    """Per-row skew measures, all in vol points unless stated.

    rr_1m / rr_3m   call vol - put vol (negative = downside dearer)
    rr_norm_1m      rr_1m / atm_1m, unitless; removes the vol-level effect
    bf_1m           average wing vol - ATM vol (tail premium)
    term            rr_1m - rr_3m (negative = near-term skew steeper)
    log_ret         daily log return of px
    """
    out = hist.sort_values(["asset", "date"]).copy()
    out["rr_1m"] = out["call_1m"] - out["put_1m"]
    out["rr_3m"] = out["call_3m"] - out["put_3m"]
    out["rr_norm_1m"] = out["rr_1m"] / out["atm_1m"].where(out["atm_1m"] > 0)
    out["bf_1m"] = (out["put_1m"] + out["call_1m"]) / 2.0 - out["atm_1m"]
    out["term"] = out["rr_1m"] - out["rr_3m"]
    out["log_ret"] = out.groupby("asset")["px"].transform(lambda s: np.log(s / s.shift(1)))
    return out.reset_index(drop=True)


@dataclass(frozen=True)
class Residual:
    """How far the skew moved beyond what the spot move alone explains.

    beta: daily change in rr_norm per unit log return over the window.
    resid: cumulative unexplained change over the horizon (rr_norm units).
    z: that residual against every other horizon-day residual in the window.
    """

    beta: float
    resid: float
    z: float


def spot_adjusted_residual(asset_hist: pd.DataFrame, window: int, horizon: int) -> Residual:
    nan = Residual(float("nan"), float("nan"), float("nan"))
    data = asset_hist.dropna(subset=["rr_norm_1m", "px"]).sort_values("date").tail(window + 1)
    if len(data) < MIN_ROWS:
        return nan
    d_rr = data["rr_norm_1m"].diff()
    ret = np.log(data["px"] / data["px"].shift(1))
    pair = pd.concat([d_rr, ret], axis=1, keys=["d", "r"]).dropna()
    var = float(pair["r"].var(ddof=1))
    if len(pair) < MIN_ROWS - 1 or not var > 0:
        return nan
    beta = float(pair["d"].cov(pair["r"])) / var
    daily = pair["d"] - beta * pair["r"]
    rolling = daily.rolling(horizon).sum().dropna()
    if len(rolling) < 2:
        return nan
    latest = float(rolling.iloc[-1])
    return Residual(beta, latest, zscore(rolling.iloc[:-1], latest))


@dataclass(frozen=True)
class AssetSkew:
    asset: str
    kind: str
    date: pd.Timestamp
    n_obs: int
    px: float
    ret_horizon: float          # log return over the horizon
    atm_1m: float
    rr_1m: float
    rr_3m: float
    rr_norm_1m: float
    bf_1m: float
    term: float
    rr_pctile: float            # percentile of rr_norm_1m
    rr_z: float
    rr_chg: float               # change in rr_1m over the horizon, vol points
    bf_pctile: float
    term_pctile: float
    atm_pctile: float
    residual: Residual
    level: float                # -1..+1, where skew sits vs its history
    change: float               # -1..+1, unexplained move over the horizon
    score: float                # 0.35 level + 0.65 change
    flags: list[str] = field(default_factory=list)

    @property
    def lean(self) -> str:
        if pd.isna(self.score):
            return "No read"
        if self.score > 0.20:
            return "Upside favoured"
        if self.score < -0.20:
            return "Downside favoured"
        return "Neutral"


def _clip(x: float) -> float:
    return float("nan") if pd.isna(x) else max(-1.0, min(1.0, x))


def _pct(series: pd.Series, value: float, enough: bool) -> float:
    if not enough or pd.isna(value):
        return float("nan")
    return percentile(series, value)


def analyse_asset(
    asset_hist: pd.DataFrame,
    window: int = DEFAULT_WINDOW,
    horizon: int = DEFAULT_HORIZON,
    latest_date: pd.Timestamp | None = None,
) -> AssetSkew:
    """Today's skew read for one asset. `asset_hist` must come from add_measures."""
    data = asset_hist.dropna(subset=["rr_norm_1m"]).sort_values("date")
    if data.empty:
        raise ValueError(f"{asset_hist['asset'].iloc[0]}: no rows with put, ATM and call vols")
    recent = data.tail(window)
    row = recent.iloc[-1]
    enough = len(recent) >= MIN_ROWS

    rr_pctile = _pct(recent["rr_norm_1m"], row["rr_norm_1m"], enough)
    rr_z = zscore(recent["rr_norm_1m"], float(row["rr_norm_1m"])) if enough else float("nan")
    past = data["rr_1m"].iloc[-1 - horizon] if len(data) > horizon else float("nan")
    rr_chg = float(row["rr_1m"]) - float(past)

    px = data["px"].dropna()
    ret_h = float(np.log(px.iloc[-1] / px.iloc[-1 - horizon])) if len(px) > horizon else float("nan")

    residual = spot_adjusted_residual(data, window, horizon)

    level_parts = [x for x in (_clip(rr_z / 2.0), (rr_pctile - 0.5) * 2.0) if not pd.isna(x)]
    level = float(np.mean(level_parts)) if level_parts else float("nan")
    change = _clip(residual.z / 2.0)
    if pd.isna(level) or pd.isna(change):
        score = float("nan")
    else:
        score = 0.35 * level + 0.65 * change

    result = AssetSkew(
        asset=str(row["asset"]),
        kind=str(row["kind"]),
        date=pd.Timestamp(row["date"]),
        n_obs=len(recent),
        px=float(row["px"]),
        ret_horizon=ret_h,
        atm_1m=float(row["atm_1m"]),
        rr_1m=float(row["rr_1m"]),
        rr_3m=float(row["rr_3m"]),
        rr_norm_1m=float(row["rr_norm_1m"]),
        bf_1m=float(row["bf_1m"]),
        term=float(row["term"]),
        rr_pctile=rr_pctile,
        rr_z=rr_z,
        rr_chg=rr_chg,
        bf_pctile=_pct(recent["bf_1m"], row["bf_1m"], enough),
        term_pctile=_pct(recent["term"], row["term"], enough),
        atm_pctile=_pct(recent["atm_1m"], row["atm_1m"], enough),
        residual=residual,
        level=level,
        change=change,
        score=score,
    )
    result.flags.extend(skew_flags(result, horizon, latest_date))
    return result


def skew_flags(s: AssetSkew, horizon: int, latest_date: pd.Timestamp | None = None) -> list[str]:
    """Plain-language observations, most important first. Positioning, not forecasts."""
    flags: list[str] = []
    if s.n_obs < MIN_ROWS:
        flags.append(f"Only {s.n_obs} rows of history - percentiles withheld until {MIN_ROWS}.")
    if latest_date is not None and s.date < latest_date:
        flags.append(f"Last print {s.date:%Y-%m-%d}, behind the rest of the file.")

    z = s.residual.z
    if not pd.isna(z) and not pd.isna(s.ret_horizon):
        if s.ret_horizon > 0 and z <= -RESID_Z_MILD:
            flags.append(
                f"Rallied {s.ret_horizon:+.1%} over {horizon}d while downside skew richened "
                f"beyond what the move explains (resid z {z:+.1f}) - hedging into strength."
            )
        elif s.ret_horizon < 0 and z >= RESID_Z_MILD:
            flags.append(
                f"Fell {s.ret_horizon:+.1%} over {horizon}d but downside skew cheapened "
                f"(resid z {z:+.1f}) - no fresh demand for protection on the dip."
            )
        elif z <= -RESID_Z_STRONG:
            flags.append(f"Downside skew richened beyond the spot move (resid z {z:+.1f}).")
        elif z >= RESID_Z_STRONG:
            flags.append(f"Downside skew cheapened beyond the spot move (resid z {z:+.1f}).")

    if not pd.isna(s.rr_pctile):
        if s.rr_pctile <= EXTREME_LOW:
            flags.append(f"Downside protection unusually expensive - RR at {s.rr_pctile:.0%} of its range.")
        elif s.rr_pctile >= EXTREME_HIGH:
            flags.append(f"Downside unusually cheap / upside bid - RR at {s.rr_pctile:.0%} of its range.")
    if not pd.isna(s.term_pctile) and s.term_pctile <= EXTREME_LOW:
        flags.append("1M skew steep against 3M - near-term event hedging.")
    if not pd.isna(s.bf_pctile) and s.bf_pctile >= EXTREME_HIGH:
        flags.append(f"Wings expensive - tail premium at {s.bf_pctile:.0%} of its range.")
    return flags


def analyse_all(
    hist: pd.DataFrame, window: int = DEFAULT_WINDOW, horizon: int = DEFAULT_HORIZON
) -> tuple[list[AssetSkew], list[str]]:
    """(reads, problems). Assets that cannot be read are reported, not raised."""
    measured = add_measures(hist)
    latest = measured.dropna(subset=["rr_norm_1m"])["date"].max()
    reads: list[AssetSkew] = []
    problems: list[str] = []
    for asset, group in measured.groupby("asset", sort=False):
        try:
            reads.append(analyse_asset(group, window, horizon, latest))
        except ValueError as error:
            problems.append(str(error))
    return reads, problems


def overview_table(reads: list[AssetSkew]) -> pd.DataFrame:
    """One row per asset for the summary grid. Percentiles as 0-1 fractions."""
    return pd.DataFrame(
        [
            {
                "asset": r.asset,
                "date": r.date.date(),
                "ret_5d": r.ret_horizon,
                "atm_1m": r.atm_1m,
                "rr_1m": r.rr_1m,
                "rr_norm": r.rr_norm_1m,
                "rr_pctile": r.rr_pctile,
                "rr_chg": r.rr_chg,
                "resid_z": r.residual.z,
                "term": r.term,
                "bf_1m": r.bf_1m,
                "score": r.score,
                "lean": r.lean,
                "flag": r.flags[0] if r.flags else "",
            }
            for r in reads
        ]
    )
