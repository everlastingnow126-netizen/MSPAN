# -*- coding: utf-8 -*-
"""MSPAN 报表图表(matplotlib, 无 streamlit 依赖), lit_cli / GUI / 网页共用。

全部图表支持科研配色系统(PALETTES, ggsci 风格):
    set_palette("Classic (Nature)")  # 或 NPG / AAAS / Lancet / JAMA / NEJM
之后所有函数自动使用该配色的趋势色/分类色/连续色图。
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# ---------------------------------------------------------------- 配色系统
# seq: 连续型 matplotlib colormap(矩阵/注意力); up/down/mixed/none: 文献趋势色;
# ctrl: 对照组条形; src: 四个数据源分类色; accent: 热点图强调色。
PALETTES = {
    "Classic (Nature)": {
        "seq": "YlOrRd", "up": "#c0392b", "down": "#2471a3",
        "mixed": "#7f8c8d", "none": "#b0b0b0", "ctrl": "#aeb6bf",
        "src": ["#1f77b4", "#2ca02c", "#9467bd", "#ff7f0e"],
        "accent": "#d95f02"},
    "NPG (Nature Publishing)": {
        "seq": "viridis", "up": "#E64B35", "down": "#4DBBD5",
        "mixed": "#00A087", "none": "#8491B4", "ctrl": "#91D1C2",
        "src": ["#E64B35", "#4DBBD5", "#00A087", "#3C5488"],
        "accent": "#E64B35"},
    "AAAS (Science)": {
        "seq": "plasma", "up": "#EE0000", "down": "#3B4992",
        "mixed": "#631879", "none": "#737373", "ctrl": "#008B45",
        "src": ["#3B4992", "#EE0000", "#631879", "#008B45"],
        "accent": "#EE0000"},
    "Lancet": {
        "seq": "YlGnBu", "up": "#ED0000", "down": "#00468B",
        "mixed": "#42B540", "none": "#925E9F", "ctrl": "#0099B4",
        "src": ["#00468B", "#ED0000", "#42B540", "#0099B4"],
        "accent": "#ED0000"},
    "JAMA": {
        "seq": "cividis", "up": "#DF8F4D", "down": "#374E55",
        "mixed": "#B24745", "none": "#79AF97", "ctrl": "#6A6571",
        "src": ["#374E55", "#DF8F4D", "#00A1D5", "#B24745"],
        "accent": "#DF8F4D"},
    "NEJM": {
        "seq": "BuPu", "up": "#BC3C29", "down": "#0072B5",
        "mixed": "#E18727", "none": "#8B8B8B", "ctrl": "#20854E",
        "src": ["#BC3C29", "#0072B5", "#E18727", "#20854E"],
        "accent": "#BC3C29"},
}
_ACTIVE = PALETTES["Classic (Nature)"]


def set_palette(name: str):
    """切换全局配色; 未知名称回退 Classic。"""
    global _ACTIVE
    _ACTIVE = PALETTES.get(name, PALETTES["Classic (Nature)"])
    return _ACTIVE


def _P() -> dict:
    return _ACTIVE


def _trend_key(trend: str) -> str:
    s = str(trend)
    if "Predominantly up" in s or "Mostly up" in s:
        return "up"
    if "Predominantly down" in s or "Mostly down" in s:
        return "down"
    if s:
        return "mixed"
    return "none"


def _trend_color(trend: str) -> str:
    return _P()[_trend_key(trend)]


def _src_color(i: int) -> str:
    src = _P()["src"]
    return src[i % len(src)]


# ---------------------------------------------------------------- 基础图表
def matrix_png(mat: pd.DataFrame, out):
    """Substance × region normalized heatmap (values 0-1, per-substance max=1)."""
    region_cols = [c for c in mat.columns
                   if c not in ("Substance", "Name (zh)", "Source")]
    z = mat[region_cols].to_numpy(dtype=float)
    ylab = list(mat["Substance"])
    fig, ax = plt.subplots(
        figsize=(max(0.62 * len(region_cols) + 4, 8),
                 max(0.42 * len(mat) + 2.2, 4)))
    im = ax.imshow(z, cmap=_P()["seq"], vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(len(region_cols)), region_cols, rotation=45,
                  ha="right", fontsize=9)
    ax.set_yticks(range(len(ylab)), ylab, fontsize=9)
    for i in range(z.shape[0]):
        for j in range(z.shape[1]):
            if not np.isnan(z[i, j]):
                ax.text(j, i, f"{z[i, j]:.2f}", ha="center", va="center",
                        fontsize=7.5,
                        color="black" if z[i, j] < 0.7 else "white")
    fig.colorbar(im, ax=ax, shrink=0.8,
                 label="Normalized (max region = 1)")
    ax.set_title("Substance × brain-region matrix (per-substance normalized)",
                 fontsize=12)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def hotspot_png(hot: pd.DataFrame, out):
    """Hotspot regions: how many substances put the region in their top-3."""
    fig, ax = plt.subplots(figsize=(7.5, max(0.5 * len(hot) + 1.8, 3)))
    y = np.arange(len(hot))[::-1]
    ax.barh(y, hot["Top-3 count"], color=_P()["accent"])
    ax.set_yticks(y, hot["Region name"], fontsize=9)
    for yi, (n, v) in zip(y, zip(hot["Top-3 count"], hot["Mean norm."])):
        ax.text(n + 0.05, yi, f"{n} × · mean {v:.2f}", va="center",
                fontsize=8.5)
    ax.set_xlabel("Number of substances with region in top-3")
    ax.set_title("Hotspot brain regions (enriched by differential substances)",
                 fontsize=12)
    ax.set_xlim(0, max(hot["Top-3 count"]) * 1.32 + 1)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def diff_bar_png(summary: pd.DataFrame, out, top_n: int = 25):
    """文献对比图: 每物质 差异文献数/对照文献总数 分组条形, 颜色=趋势方向。"""
    d = summary.sort_values("Differential studies", ascending=False).head(top_n)
    n = len(d)
    fig, ax = plt.subplots(figsize=(max(8, 0.55 * n + 3), 5.2))
    x = np.arange(n)
    colors = [_trend_color(t) for t in d["Trend"]]
    ax.bar(x - 0.2, d["Differential studies"], width=0.4, color=colors,
           label="Differential studies")
    ax.bar(x + 0.2, d["Control studies"], width=0.4, color=_P()["ctrl"],
           label="Control studies (total)")
    ax.set_xticks(x, d["Substance"], rotation=45, ha="right", fontsize=9)
    for xi, v in zip(x - 0.2, d["Differential studies"]):
        if v:
            ax.text(xi, v + 0.08 * max(1, d["Differential studies"].max()),
                    str(int(v)), ha="center", fontsize=8)
    ax.set_ylabel("Number of publications")
    ax.set_title("Literature evidence per substance (PubMed direction voting)",
                 fontsize=12)
    P = _P()
    handles = [plt.Rectangle((0, 0), 1, 1, color=P[k])
               for k in ("up", "down", "mixed")]
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=P["ctrl"])] + handles,
              ["Control studies", "Up-trend", "Down-trend", "Mixed/unclear"],
              fontsize=8.5)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def ml_embedding_png(emb: pd.DataFrame, out, evr=None):
    """ML 学习到的物质潜空间嵌入: PC1-PC2 散点, 颜色=文献趋势方向。"""
    fig, ax = plt.subplots(figsize=(7.5, 6))
    for _, r in emb.iterrows():
        ax.scatter(r["PC1"], r["PC2"], s=60 + 9 * r["Differential studies"],
                   color=_trend_color(r["Trend"]), edgecolors="white",
                   zorder=3)
        ax.annotate(str(r["Substance"])[:14], (r["PC1"], r["PC2"]),
                    fontsize=7.5, xytext=(4, 4),
                    textcoords="offset points")
    xl = ("PC1 (%.0f%% var)" % (100 * evr[0])) if evr is not None else "PC1"
    yl = ("PC2 (%.0f%% var)" % (100 * evr[1])) if evr is not None else "PC2"
    ax.set_xlabel(xl)
    ax.set_ylabel(yl)
    ax.set_title("Self-supervised embedding of substance profiles "
                 "(DTIAM-style, pre-training)", fontsize=12)
    P = _P()
    handles = [plt.Line2D([], [], marker="o", ls="", color=P[k],
                          markersize=8)
               for k in ("up", "down", "mixed", "none")]
    ax.legend(handles, ["Up-trend", "Down-trend", "Mixed", "No direction"],
              fontsize=8.5)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def ml_attention_png(att: pd.DataFrame, out):
    """区域×区域自注意力热图 (DTIAM Eq.1)。"""
    z = att.to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(0.55 * z.shape[0] + 3.6,
                                    0.5 * z.shape[1] + 2.6))
    im = ax.imshow(z, cmap=_P()["seq"], vmin=0, aspect="auto")
    ax.set_xticks(range(z.shape[1]), att.columns, rotation=45, ha="right",
                  fontsize=8)
    ax.set_yticks(range(z.shape[0]), att.index, fontsize=8)
    fig.colorbar(im, shrink=0.8, label="Attention weight")
    ax.set_title("Region-by-region self-attention (scaled dot-product, Eq.1)",
                 fontsize=11)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


# ------------------------------------------------ A-lib result analytics
def coverage_png(cov: pd.DataFrame, out):
    """Per-source matching coverage (web-version parity)."""
    fig, ax = plt.subplots(figsize=(6.8, 0.6 * len(cov) + 1.9))
    y = np.arange(len(cov))[::-1]
    colors = [_src_color(i) for i in range(len(cov))]
    ax.barh(y, cov["Coverage"] * 100, color=colors, height=0.55)
    ax.set_yticks(y, cov["Source"], fontsize=9)
    for yi, (pct, m, n) in zip(y, zip(cov["Coverage"] * 100,
                                      cov["Matched"], cov["Input"])):
        ax.text(pct + 1.2, yi, f"{m}/{n}  ({pct:.0f}%)", va="center",
                fontsize=8.5)
    ax.set_xlim(0, 112)
    ax.set_xticks([0, 25, 50, 75, 100],
                  ["0%", "25%", "50%", "75%", "100%"])
    ax.set_xlabel("Matched substances")
    ax.set_title("Per-source matching coverage", fontsize=12)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def trend_donut_png(summary: pd.DataFrame, out):
    """Literature direction composition (up/down/mixed/none donut)."""
    keys = [_trend_key(t) for t in summary["Trend"]]
    lab_en = {"up": "Up-trend", "down": "Down-trend",
              "mixed": "Mixed/unclear", "none": "No direction"}
    order = ["up", "down", "mixed", "none"]
    counts = {k: keys.count(k) for k in order}
    total = max(len(keys), 1)
    sizes = [counts[k] for k in order]
    P = _P()
    colors = [P[k] for k in order]
    fig, ax = plt.subplots(figsize=(5.6, 4.6))
    wedges, _, autotexts = ax.pie(
        sizes, colors=colors, startangle=90, counterclock=False,
        autopct=lambda p_: f"{p_:.0f}%" if p_ >= 4 else "",
        pctdistance=0.78, wedgeprops=dict(width=0.42, edgecolor="white"))
    for t_ in autotexts:
        t_.set_fontsize(8.5)
        t_.set_color("white")
    ax.legend(wedges,
              [f"{lab_en[k]}  {counts[k]}" for k in order],
              loc="center left", bbox_to_anchor=(1.0, 0.5), fontsize=9)
    ax.text(0, 0, f"{total} substances", ha="center", va="center",
            fontsize=12, fontweight="bold")
    ax.set_title("Literature direction composition", fontsize=12)
    fig.tight_layout()
    fig.savefig(out, dpi=160, bbox_inches="tight")
    plt.close(fig)


def evidence_scatter_png(summary: pd.DataFrame, out):
    """Evidence landscape: control vs differential studies per substance."""
    d = summary.copy()
    x = np.maximum(d["Control studies"].to_numpy(dtype=float), 0.5)
    y = np.maximum(d["Differential studies"].to_numpy(dtype=float), 0.5)
    colors = [_trend_color(t) for t in d["Trend"]]
    sizes = 24 + 7 * (d["Differential studies"].to_numpy(dtype=float))
    fig, ax = plt.subplots(figsize=(7.6, 5.8))
    ax.scatter(x, y, s=sizes, c=colors, alpha=0.75, edgecolors="white",
               zorder=3)
    lim = max(x.max(), y.max()) * 1.15
    ax.plot([0.5, lim], [0.5, lim], ls="--", lw=1, color="#95a5a6",
            zorder=1)
    ax.text(lim * 0.86, lim * 0.80, "100% differential", rotation=38,
            fontsize=8, color="#7f8c8d", ha="center")
    order = d.sort_values("Differential studies", ascending=False)
    for _, r in order.head(10).iterrows():
        xi = max(float(r["Control studies"]), 0.5)
        yi = max(float(r["Differential studies"]), 0.5)
        ax.annotate(str(r["Substance"])[:14], (xi, yi), fontsize=7.5,
                    xytext=(5, 5), textcoords="offset points")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(0.5, lim)
    ax.set_ylim(0.5, lim)
    ax.set_xlabel("Control studies (log)")
    ax.set_ylabel("Differential studies (log)")
    ax.set_title("Literature evidence landscape per substance", fontsize=12)
    P = _P()
    handles = [plt.Line2D([], [], marker="o", ls="", color=P[k],
                          markersize=8)
               for k in ("up", "down", "mixed", "none")]
    ax.legend(handles, ["Up-trend", "Down-trend", "Mixed/unclear",
                        "No direction"], fontsize=8.5, loc="lower right")
    ax.grid(alpha=0.25, which="both", zorder=0)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)
