"""Blind-review results (prereg §6): agreement between the Claude reviewer and the author (weighted
Cohen's kappa, quadratic weights, on the packets both scored) and scores by condition. Reads
review/scores_claude.csv and review/scores_author.csv; unblinds with review/build_packets.key()."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "review"))
CRITERIA = ["intent", "minimality", "readability", "consistency"]


def weighted_kappa(a, b, k=5):
    """Cohen's kappa with quadratic weights for ratings 1..k."""
    a, b = np.asarray(a, int) - 1, np.asarray(b, int) - 1
    obs = np.zeros((k, k))
    np.add.at(obs, (a, b), 1)
    obs /= obs.sum()
    exp = np.outer(obs.sum(1), obs.sum(0))
    w = (np.subtract.outer(np.arange(k), np.arange(k)) ** 2) / (k - 1) ** 2
    return 1 - (w * obs).sum() / (w * exp).sum()


def load_scores(name):
    p = ROOT / "review" / f"scores_{name}.csv"
    if not p.exists():
        return None
    s = pd.read_csv(p).dropna(subset=CRITERIA)
    return s if len(s) else None


def agreement(claude, author):
    both = claude.merge(author, on="review_id", suffixes=("_claude", "_author"))
    return pd.DataFrame({c: {"packets": len(both), "kappa_quadratic": weighted_kappa(both[c + "_claude"], both[c + "_author"]),
                             "exact_agreement": (both[c + "_claude"] == both[c + "_author"]).mean(),
                             "mean_claude": both[c + "_claude"].mean(), "mean_author": both[c + "_author"].mean()}
                         for c in CRITERIA}).T


def by_condition(scores):
    from build_packets import key
    d = scores.merge(key(), on="review_id")
    d["total"] = d[CRITERIA].sum(axis=1)
    means = d.groupby("condition")[CRITERIA + ["total"]].mean()
    means["n"] = d.groupby("condition").size()
    kw = {c: stats.kruskal(*[g[c] for _, g in d.groupby("condition")]).pvalue for c in CRITERIA + ["total"]}
    means.loc["Kruskal–Wallis p"] = pd.Series(kw)
    return means
