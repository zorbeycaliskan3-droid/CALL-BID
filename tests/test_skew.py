from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fxvol.charts import skew_heatmap, skew_history_chart, smile_chart
from fxvol.io import has_chain_block, parse_snapshot
from fxvol.skew import (
    EQUITY_KEYS,
    FX_KEYS,
    MIN_ROWS,
    add_measures,
    analyse_all,
    analyse_asset,
    has_skew_block,
    overview_table,
    parse_skew,
    spot_adjusted_residual,
)


def equity_series(n: int, seed: int, shock: float = 0.0) -> pd.DataFrame:
    """Spot and a 90/100/110 smile whose RR follows spot with beta 2, plus an
    optional unexplained drop in the RR over the last five days."""
    rng = np.random.default_rng(seed)
    ret = rng.normal(0.0004, 0.01, n)
    px = 100 * np.exp(np.cumsum(ret))
    atm = 20 + rng.normal(0, 0.3, n)
    rr_norm = -0.20 + 2.0 * (np.log(px) - np.log(px[0])) * 0.1 + rng.normal(0, 0.002, n)
    rr_norm[-5:] += np.linspace(shock / 5, shock, 5)
    rr = rr_norm * atm
    bf = 1.0 + rng.normal(0, 0.05, n)
    put, call = atm + bf - rr / 2, atm + bf + rr / 2
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2025-10-01", periods=n),
            "px": px, "put_1m": put, "atm_1m": atm, "call_1m": call,
            "put_3m": put - 0.5, "atm_3m": atm + 0.3, "call_3m": call - 0.2,
        }
    )


def fx_series(n: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2025-10-01", periods=n),
            "spot": 1.10 * np.exp(np.cumsum(rng.normal(0, 0.004, n))),
            "atm_1m": 7 + rng.normal(0, 0.2, n),
            "rr25_1m": -0.4 + rng.normal(0, 0.1, n),
            "bf25_1m": 0.2 + rng.normal(0, 0.01, n),
            "atm_3m": 7.2 + rng.normal(0, 0.2, n),
            "rr25_3m": -0.3 + rng.normal(0, 0.1, n),
            "bf25_3m": 0.25 + rng.normal(0, 0.01, n),
        }
    )


def write_sheet(path: Path, equities: dict[str, pd.DataFrame], fx: dict[str, pd.DataFrame],
                excel_dialect: bool = True) -> Path:
    """Mimic the Skew sheet saved as CSV: equity blocks of 8 columns, FX blocks
    of seven (date, value) groups, a blank column between blocks."""
    sep, dec = (";", ",") if excel_dialect else (",", ".")

    def num(v: float) -> str:
        return "#N/A N/A" if pd.isna(v) else f"{v:.6f}".replace(".", dec)

    labels, header, fields, columns = [], [], [], []
    for name, df in equities.items():
        labels += [name, f"{name} Index"] + [""] * 6 + [""]
        header += ["skew_date"] + EQUITY_KEYS + [""]
        fields += ["field"] + ["BBG"] * 7 + [""]
        columns.append(("eq", df))
    for name, df in fx.items():
        for key in FX_KEYS:
            labels += [name, ""]
            header += ["skew_date", key]
            fields += ["ticker", "PX_LAST"]
        labels += [""]; header += [""]; fields += [""]
        columns.append(("fx", df))

    length = max(len(df) for _, df in columns) + 3    # trailing #N/A rows like BDH
    lines = ["OPTION SKEW HISTORY" + sep * (len(header) - 1),
             "Lookback start" + sep + "2025-09-01" + sep * (len(header) - 2),
             sep.join(labels), sep.join(header), sep.join(fields)]
    for i in range(length):
        cells: list[str] = []
        for kind, df in columns:
            row = df.iloc[i] if i < len(df) else None
            if kind == "eq":
                cells += ([row["date"].strftime("%Y-%m-%d")] + [num(row[k]) for k in EQUITY_KEYS]
                          if row is not None else ["#N/A N/A"] * 8) + [""]
            else:
                for key in FX_KEYS:
                    cells += ([row["date"].strftime("%Y-%m-%d"), num(row[key])]
                              if row is not None else ["#N/A N/A", ""])
                cells += [""]
        lines.append(sep.join(cells))
    path.write_text("\n".join(lines), encoding="utf-8-sig")
    return path


@pytest.fixture
def sheet(tmp_path: Path) -> Path:
    return write_sheet(
        tmp_path / "skew.csv",
        {"SPX": equity_series(260, 1, shock=-0.06), "NVDA": equity_series(260, 2)},
        {"EURUSD": fx_series(260, 3)},
    )


@pytest.mark.parametrize("excel_dialect", [True, False])
def test_parse_reads_every_asset_in_both_dialects(tmp_path, excel_dialect):
    path = write_sheet(tmp_path / "s.csv", {"SPX": equity_series(80, 1)},
                       {"EURUSD": fx_series(80, 3)}, excel_dialect)
    hist = parse_skew(path)
    assert set(hist["asset"]) == {"SPX", "EURUSD"}
    assert (hist.groupby("asset").size() == 80).all()
    spx = hist[hist["asset"] == "SPX"].iloc[0]
    assert spx["kind"] == "equity"
    assert spx["px"] == pytest.approx(equity_series(80, 1)["px"].iloc[0], rel=1e-6)


def test_fx_groups_fold_into_put_and_call_vols(sheet):
    hist = parse_skew(sheet)
    fx = hist[hist["asset"] == "EURUSD"].iloc[0]
    src = fx_series(260, 3).iloc[0]
    assert fx["kind"] == "fx"
    assert fx["px"] == pytest.approx(src["spot"], rel=1e-6)
    wing = src["atm_1m"] + src["bf25_1m"]
    assert fx["put_1m"] == pytest.approx(wing - src["rr25_1m"] / 2, abs=1e-5)
    assert fx["call_1m"] - fx["put_1m"] == pytest.approx(src["rr25_1m"], abs=1e-5)


def test_skew_file_is_invisible_to_the_existing_parsers(sheet):
    assert has_skew_block(sheet)
    assert not has_chain_block(sheet)
    with pytest.raises(ValueError):
        parse_snapshot(sheet)


def test_existing_export_is_not_mistaken_for_skew():
    sample = Path(__file__).resolve().parents[1] / "data" / "sample" / "combined_export_sample.csv"
    assert not has_skew_block(sample)


def test_header_without_groups_is_an_error(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("x;y\n;\nskew_date;px\n", encoding="utf-8")
    with pytest.raises(ValueError):
        parse_skew(path)


def test_measures_use_call_minus_put(sheet):
    measured = add_measures(parse_skew(sheet))
    row = measured.iloc[0]
    assert row["rr_1m"] == pytest.approx(row["call_1m"] - row["put_1m"])
    assert row["rr_norm_1m"] == pytest.approx(row["rr_1m"] / row["atm_1m"])
    assert row["bf_1m"] == pytest.approx((row["put_1m"] + row["call_1m"]) / 2 - row["atm_1m"])
    assert row["term"] == pytest.approx(row["rr_1m"] - row["rr_3m"])


def test_residual_recovers_spot_beta_and_flags_unexplained_put_buying(sheet):
    measured = add_measures(parse_skew(sheet))
    spx = measured[measured["asset"] == "SPX"]
    res = spot_adjusted_residual(spx, window=252, horizon=5)
    assert res.beta == pytest.approx(0.2, abs=0.03)     # 2.0 * 0.1 in equity_series
    assert res.z < -3                                   # the injected -0.06 shock

    nvda = spot_adjusted_residual(measured[measured["asset"] == "NVDA"], 252, 5)
    assert abs(nvda.z) < 3


def test_analyse_asset_reads_and_flags(sheet):
    reads, problems = analyse_all(parse_skew(sheet))
    assert problems == []
    spx = next(r for r in reads if r.asset == "SPX")
    assert spx.n_obs == 252
    assert 0 <= spx.rr_pctile <= 1
    assert spx.score < -0.20 and spx.lean == "Downside favoured"
    assert any("resid z" in f for f in spx.flags)


def test_short_history_withholds_percentiles(tmp_path):
    path = write_sheet(tmp_path / "s.csv", {"SPX": equity_series(MIN_ROWS - 10, 1)}, {})
    read = analyse_asset(add_measures(parse_skew(path)))
    assert np.isnan(read.rr_pctile) and np.isnan(read.score)
    assert read.lean == "No read"
    assert read.flags[0].startswith("Only")


def test_stale_asset_is_flagged(tmp_path):
    short = equity_series(200, 2).iloc[:-3]
    path = write_sheet(tmp_path / "s.csv", {"SPX": equity_series(200, 1), "NVDA": short}, {})
    reads, _ = analyse_all(parse_skew(path))
    nvda = next(r for r in reads if r.asset == "NVDA")
    assert any("behind the rest" in f for f in nvda.flags)


def test_asset_without_vols_is_reported_not_raised(tmp_path):
    empty = equity_series(100, 1).assign(put_1m=np.nan, atm_1m=np.nan, call_1m=np.nan)
    path = write_sheet(tmp_path / "s.csv", {"SPX": equity_series(100, 1), "VST": empty}, {})
    reads, problems = analyse_all(parse_skew(path))
    assert [r.asset for r in reads] == ["SPX"]
    assert len(problems) == 1 and "VST" in problems[0]


def test_overview_and_charts_render(sheet):
    hist = parse_skew(sheet)
    reads, _ = analyse_all(hist)
    table = overview_table(reads)
    assert list(table["asset"]) == ["EURUSD", "NVDA", "SPX"]
    fig = skew_heatmap(reads)
    assert list(fig.data[0].y) == ["EURUSD", "NVDA", "SPX"]
    spx = add_measures(hist)
    spx = spx[spx["asset"] == "SPX"]
    assert len(skew_history_chart(spx).data) == 2
    assert len(smile_chart(spx).data) == 3
