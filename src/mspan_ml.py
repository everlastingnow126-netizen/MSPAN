# -*- coding: utf-8 -*-
"""MSPAN machine-learning module — DTIAM-style self-supervised multi-task
learning adapted to substance × brain-region profiles.

Paradigm adapted from Lu Z. et al., "DTIAM: a unified framework for
predicting drug-target interactions, binding affinities and drug
mechanisms", Nature Communications 16:2548 (2025):

1. Self-supervised pre-training with three auxiliary tasks on the
   substance × region matrix, mirroring DTIAM's Eqs. 4-7:
   - masked-token reconstruction over discretized value bins
     (analogue of Masked Language Modeling, cross-entropy, Eq. 4);
   - continuous masked-value regression
     (analogue of Molecular Descriptor Prediction, MSE, Eq. 5);
   - multi-label database-membership prediction
     (analogue of Molecular Functional Group Prediction, BCE, Eq. 6);
   - total loss = weighted sum of task losses (Eq. 7, weights = 1).
2. Scaled dot-product self-attention over regional profiles (Eq. 1-3),
   reported as a region-by-region attention map for interpretability.
3. AutoML-style downstream prediction with repeated k-fold bagged
   out-of-fold (OOF) averaging (Eq. 9) and a second stacking layer that
   concatenates embeddings with OOF predictions (Eq. 10); performance is
   reported with AUROC/AUPR (classification) and Spearman correlation
   (regression), following the original benchmark protocol.

Inputs come from lit_bridge.build_report: the per-substance normalized
Matrix, and the Summary table (literature labels + per-source hits).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import KFold
from sklearn.neural_network import MLPClassifier, MLPRegressor

MASK_FRAC = 0.15      # BERT-style corruption rate
N_BINS = 5            # vocabulary size of the MLM-analogue task
SEED = 42
MIN_SUBSTANCES = 6    # below this the module reports "insufficient data"


# ---------------------------------------------------------------- Eq. 1-3
def attention_map(mat: pd.DataFrame) -> pd.DataFrame:
    """Scaled dot-product self-attention (Eq. 1-3) over region profiles.

    Regions are queries/keys/values; the returned region-by-region
    attention matrix shows which regions share substance-level profiles.
    """
    M = mat.to_numpy(dtype=float)
    M = np.nan_to_num(M - np.nanmean(M, axis=0, keepdims=True))
    d = M.shape[1]
    scores = M.T @ M / np.sqrt(d)            # (regions × regions)
    scores = scores - scores.max(axis=1, keepdims=True)
    w = np.exp(scores)
    att = w / w.sum(axis=1, keepdims=True)
    return pd.DataFrame(att, index=mat.columns, columns=mat.columns)


# ---------------------------------------------------------------- Eq. 4-7
def pretrain(mat: pd.DataFrame, membership: pd.DataFrame,
             seed: int = SEED) -> tuple[np.ndarray, dict]:
    """Masked multi-task pre-training (DTIAM Eqs. 4-7 analogues).

    Returns (embeddings [n_substances × latent], pre-training metrics).
    """
    rng = np.random.default_rng(seed)
    M = mat.to_numpy(dtype=float)
    n, d = M.shape
    mask = rng.random(M.shape) < MASK_FRAC
    X_ctx = M.copy()
    X_ctx[mask] = 0.0                          # input corruption (BERT-style)

    # value bins (vocabulary) for the MLM-analogue task
    edges = np.nanquantile(M, np.linspace(0, 1, N_BINS + 1)[1:-1])
    bins = np.digitize(np.nan_to_num(M), edges)

    # --- Task 1: masked-token classification (Eq. 4 analogue) -----------
    rows, cols = np.where(mask)
    onehot = np.eye(d)[cols]                   # which token is masked
    X_tok = np.hstack([X_ctx[rows], onehot])
    y_tok = bins[rows, cols]
    if len(set(y_tok)) >= 2:
        clf = MLPClassifier(hidden_layer_sizes=(32,), max_iter=3000,
                            random_state=seed).fit(X_tok, y_tok)
        acc_mlm = clf.score(X_tok, y_tok)
    else:
        acc_mlm = float("nan")

    # --- Task 2: full-profile reconstruction (Eq. 5 analogue) -----------
    reg = MLPRegressor(hidden_layer_sizes=(32, 16), max_iter=5000,
                       random_state=seed).fit(X_ctx, M)
    rec = reg.predict(X_ctx)
    mse_mdp = float(np.mean((rec - M) ** 2))
    r2_mdp = float(1 - np.sum((rec - M) ** 2)
                   / max(np.sum((M - M.mean()) ** 2), 1e-12))

    # --- Task 3: multi-label membership prediction (Eq. 6 analogue) -----
    bce_mfgp, src_acc = [], []
    for c in membership.columns:
        y = membership[c].to_numpy().astype(int)
        if 0 < y.sum() < len(y):
            lr = LogisticRegression(max_iter=2000, random_state=seed)
            lr.fit(M, y)
            p = np.clip(lr.predict_proba(M)[:, 1], 1e-6, 1 - 1e-6)
            bce_mfgp.append(float(-np.mean(y * np.log(p)
                                           + (1 - y) * np.log(1 - p))))
            src_acc.append(float(lr.score(M, y)))

    # --- embeddings: hidden activations of the reconstruction MLP -------
    H = M
    for i in range(len(reg.coefs_) - 1):
        H = np.maximum(0, H @ reg.coefs_[i] + reg.intercepts_[i])
    emb = H                                    # (n × 16)

    metrics = {
        "Masked-token accuracy (train fit, Eq.4)": acc_mlm,
        "Reconstruction MSE (MDP analogue, Eq.5)": mse_mdp,
        "Reconstruction R2 (train fit, Eq.5)": r2_mdp,
        "Membership BCE (MFGP analogue, Eq.6)":
            float(np.mean(bce_mfgp)) if bce_mfgp else float("nan"),
        "Membership accuracy (MFGP analogue, Eq.6)":
            float(np.mean(src_acc)) if src_acc else float("nan"),
    }
    return emb, metrics


# ---------------------------------------------------------------- Eq. 9-10
def _bagged_oof(X, y, seed, is_cls, n_bags=5, k=5):
    """Repeated k-fold bagged OOF predictions (DTIAM Eq. 9)."""
    preds = np.zeros_like(y, dtype=float)
    reps = 0
    for b in range(n_bags):
        kf = KFold(n_splits=min(k, len(np.unique(y)) if is_cls else k),
                   shuffle=True, random_state=seed + b)
        try:
            for tr, te in kf.split(X):
                if is_cls:
                    m = LogisticRegression(max_iter=3000,
                                           random_state=seed + b)
                else:
                    m = Ridge(alpha=1.0)
                m.fit(X[tr], y[tr])
                preds[te] += (m.predict_proba(X[te])[:, 1] if is_cls
                              else m.predict(X[te]))
            reps += 1
        except ValueError:
            continue
    return preds / max(reps, 1)


def downstream(emb: np.ndarray, summary: pd.DataFrame, seed: int = SEED):
    """Stacked multi-task prediction (DTIAM Eqs. 9-10 analogues).

    Task A (regression, DTA-analogue): literature differential-study count.
    Task B (classification, MoA-analogue): predominant up- vs down-trend.
    """
    sub = summary.reset_index(drop=True)
    y_reg = np.log1p(sub["Differential studies"].to_numpy(dtype=float))
    trend = sub["Trend"].astype(str)
    is_up = trend.str.contains("up").to_numpy()
    is_down = trend.str.contains("down").to_numpy()
    rows, oof_r, oof_c, mask_cls = [], None, None, is_up | is_down

    oof_r = _bagged_oof(emb, y_reg, seed, is_cls=False)

    X2 = np.hstack([emb, oof_r[:, None]])      # stacking layer (Eq. 10)
    final_r = _bagged_oof(X2, y_reg, seed, is_cls=False)
    rho = spearmanr(final_r, y_reg).statistic

    auroc = aupr = float("nan")
    if is_up.sum() >= 3 and is_down.sum() >= 3:
        y_cls = is_up[mask_cls].astype(int)
        oof_c = _bagged_oof(emb[mask_cls], y_cls, seed, is_cls=True)
        X2c = np.hstack([emb[mask_cls], oof_c[:, None]])
        final_c = _bagged_oof(X2c, y_cls, seed, is_cls=True)
        if 0 < y_cls.sum() < len(y_cls):
            auroc = roc_auc_score(y_cls, final_c)
            aupr = average_precision_score(y_cls, final_c)
        oof_c_full = np.full(len(sub), np.nan)
        oof_c_full[mask_cls] = final_c
        oof_c = oof_c_full

    rows.append({"Task": "Differential-study regression (DTA analogue)",
                 "Metric": "Spearman rho (OOF)", "Value": rho})
    rows.append({"Task": "Up/down direction (MoA analogue)",
                 "Metric": "AUROC (OOF)", "Value": auroc})
    rows.append({"Task": "Up/down direction (MoA analogue)",
                 "Metric": "AUPR (OOF)", "Value": aupr})

    pred = pd.DataFrame({
        "Substance": sub["Substance"],
        "Trend (literature)": sub["Trend"],
        "Differential studies (true)": sub["Differential studies"],
        "Predicted differential score (OOF)": np.expm1(final_r),
        "Predicted up-probability (OOF)": oof_c,
    })
    return pred, pd.DataFrame(rows)


# ---------------------------------------------------------------- glue
def run_ml(matrix: pd.DataFrame, summary: pd.DataFrame) -> dict:
    """End-to-end DTIAM-style module on an MSPAN report. Returns dict of
    DataFrames (empty 'note' frame when data are insufficient)."""
    mat = matrix.set_index("Substance") if "Substance" in matrix.columns \
        else matrix.set_index(matrix.columns[0])
    region_cols = [c for c in mat.columns if c not in ("Name (zh)", "Source")]
    mat = mat[region_cols].astype(float)
    # missing = region not covered by the substance's source atlas →
    # per-region median imputation (kept explicit for the Methods)
    mat = mat.dropna(axis=1, how="all").fillna(mat.median())
    sub = summary.set_index("Substance") if "Substance" in summary.columns \
        else summary
    sub = sub.loc[mat.index]

    if len(mat) < MIN_SUBSTANCES or len(region_cols) < 3:
        return {"ML note": pd.DataFrame({
            "Note": [f"DTIAM-style learning needs ≥{MIN_SUBSTANCES} located "
                     f"substances and ≥3 regions; got {len(mat)} substances, "
                     f"{len(region_cols)} regions. Skipped."]})}

    membership = pd.DataFrame({
        "MV3D": sub["MV3D hit"].astype(bool).astype(int),
        "Aging atlas": sub["Aging hit"].astype(bool).astype(int),
        "MBSMA": sub["MBSMA hit"].astype(bool).astype(int),
    }, index=sub.index)

    emb, pre = pretrain(mat, membership)
    pred, post = downstream(emb, sub.reset_index())

    # PCA of embeddings (numpy SVD)
    E = emb - emb.mean(axis=0)
    U, S, Vt = np.linalg.svd(E, full_matrices=False)
    pc = U[:, :2] * S[:2]
    evr = (S ** 2 / np.sum(S ** 2))[:2]

    emb_df = pd.DataFrame({
        "Substance": mat.index,
        "PC1": pc[:, 0], "PC2": pc[:, 1],
        "Trend": sub["Trend"].to_numpy(),
        "Differential studies": sub["Differential studies"].to_numpy(),
        "Primary source": sub["Primary source"].to_numpy(),
    })
    metrics = pd.concat([
        pd.DataFrame({"Phase": "Pre-training (self-supervised)",
                      "Metric": list(pre.keys()),
                      "Value": list(pre.values())}),
        post.assign(Phase="Downstream (stacked, OOF)")[["Phase", "Task",
                                                        "Metric", "Value"]],
    ], ignore_index=True)
    return {
        "ML embeddings": emb_df,
        "ML attention (regions)": attention_map(mat),
        "ML predictions": pred,
        "ML metrics": metrics,
        "_pc_explained": evr,
    }
