"""How fast did prices move when the cut began and when it ended?"""

from __future__ import annotations

import pandas as pd

from tankrabatt.config import PHASES, STATUTORY_CUT_EUR_L
from tankrabatt.models.common import in_window

# Change name -> (phase, baseline phase).
CHANGES = {
    "entry_w1": ("jun_w1", "may"),
    "entry_month": ("jun", "may"),
    "expiry_w1": ("sep_w1", "aug"),
    "expiry_month": ("sep", "aug"),
}


def on_off_dynamics(gap: pd.Series, fuel: str, outcome: str) -> pd.DataFrame:
    """Mean gap by phase, entry and expiry changes, and their asymmetry.

    ``asymmetry`` is the size of the expiry jump minus the size of the entry drop. For pump
    prices, positive values mean that prices rose faster than they had fallen ("rockets and
    feathers"). It is only given for pump prices: pre-tax prices should not jump at either
    date, so the sign would have no such reading there.

    ``pct_of_cut`` relates pump-price gaps and changes to the statutory amount.
    """
    rows = []
    for phase, window in PHASES.items():
        inside = gap[in_window(gap.index, window)]
        if inside.empty:
            raise ValueError(f"No observations in phase {phase!r}")
        rows.append(("phase", phase, len(inside), inside.mean()))
    level = {name: value for _, name, _, value in rows}

    change = {name: level[after] - level[before] for name, (after, before) in CHANGES.items()}
    rows += [("change", name, pd.NA, value) for name, value in change.items()]
    is_pump_price = outcome == "price_with_tax_eur_l"
    if is_pump_price:
        for horizon in ("w1", "month"):
            # The entry change is a fall, so adding it subtracts its size.
            difference = change[f"expiry_{horizon}"] + change[f"entry_{horizon}"]
            rows.append(("asymmetry", f"asymmetry_{horizon}", pd.NA, difference))

    table = pd.DataFrame(rows, columns=["kind", "metric", "n_weeks", "value_eur_l"])
    table["n_weeks"] = table["n_weeks"].astype("Int64")
    cut = STATUTORY_CUT_EUR_L[fuel]
    table["pct_of_cut"] = table["value_eur_l"] / cut * 100 if is_pump_price else float("nan")
    return table
