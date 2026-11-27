# -*- coding: utf-8 -*-
"""
图谱总览渲染:脑区分区填色图(MBSMA 风格示意图 + digital-brain 三栏布局)。
- filled_plane_rgb : 把 脑区→数值 映射成分区填色的 2D 图(冠状/矢状)
- render_main_png  : 主视图(含 acronym 标注)
- cut_position_png : 右栏小图——矢状轮廓+切面位置线(或反向)
- top_bar_png      : 右栏 Top 脑区柱状图
"""
from io import BytesIO
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.cm as cm
import numpy as np
import pandas as pd
import streamlit as st
from matplotlib import font_manager
from matplotlib.patheffects import withStroke

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "data" / "ref"

for f in ("Microsoft YaHei", "SimHei", "DengXian"):
    if f in [x.name for x in font_manager.fontManager.ttflist]:
        plt.rcParams["font.sans-serif"] = [f]
        break
plt.rcParams["axes.unicode_minus"] = False

MAJOR_INFO = {   # code -> (acronym, 中文名, English name)
    "CTX": ("CTX", "大脑皮层", "Cerebral cortex"),
    "OLF": ("OLF", "嗅觉系统", "Olfactory areas"),
    "HP": ("HP", "海马结构", "Hippocampal formation"),
    "CNU": ("CNU", "大脑核团", "Cerebral nuclei"),
    "TH": ("TH", "丘脑", "Thalamus"),
    "HY": ("HY", "下丘脑", "Hypothalamus"),
    "MB": ("MB", "中脑", "Midbrain"),
    "P": ("P", "脑桥", "Pons"),
    "MY": ("MY", "延髓", "Medulla"),
    "CB": ("CB", "小脑", "Cerebellum"),
    "CC": ("CC", "胼胝体", "Corpus callosum"),
    "FT": ("FT", "纤维束", "Fiber tracts"),
    "VS": ("VS", "脑室", "Ventricular systems"),
    "CTXsp": ("CTXsp", "皮层下板", "Cortical subplate"),
}
_CMAP = plt.get_cmap("YlOrRd")


@st.cache_resource(show_spinner=False)
def allen25():
    """Allen CCF 原生 25µm 注释与模板 (AP,DV,LR) = (528,320,456)。
    cache_resource 避免大数组拷贝。"""
    from brainglobe_atlasapi import BrainGlobeAtlas
    a = BrainGlobeAtlas("allen_mouse_25um")
    return a.template, a.annotation


@st.cache_data(show_spinner=False)
def major_setup():
    """region id → major slot 查找表 + majors 列表。"""
    rn = pd.read_parquet(REF / "region_names.parquet")
    id2major = {int(r.region_id): (r.major if isinstance(r.major, str) else None)
                for _, r in rn.iterrows()}
    majors = sorted({m for m in id2major.values() if m})
    slot = {m: i + 1 for i, m in enumerate(majors)}
    lut_size = max(id2major) + 1
    lut = np.zeros(lut_size, dtype=np.int64)
    for rid, m in id2major.items():
        lut[rid] = slot.get(m, 20000 + rid)   # 无 major 的分区:各自独立,便于画边界
    return lut, majors, slot


def _major_plane(ann2d: np.ndarray) -> np.ndarray:
    """region id 平面 → major 槽位平面(无 major 的分区保留原 id+20000)。"""
    lut, _, _ = major_setup()
    lut_full = np.zeros(int(ann2d.max()) + 1, dtype=np.int64)
    n = min(lut.size, lut_full.size)
    lut_full[:n] = lut[:n]
    for i in range(lut.size, lut_full.size):
        lut_full[i] = 20000 + i
    return lut_full[np.clip(ann2d, 0, lut_full.size - 1)]


# 兼容旧名
_slot_plane = _major_plane


def filled_plane_rgb(ann2d: np.ndarray, values: dict, mirror_lr=False,
                     bg=(255, 255, 255), missing=(0.90, 0.90, 0.90),
                     draw_edges=True) -> np.ndarray:
    """values: {major_code: float} → 分区填色 RGB(H,W,3) uint8。无值脑区浅灰。"""
    mid = _slot_plane(ann2d)
    lut, majors, slot = major_setup()
    vmaj = np.full(len(majors) + 1, np.nan)
    for k, v in (values or {}).items():
        if k in slot:
            vmaj[slot[k]] = float(v)
    known = np.array([vmaj[i] for i in range(len(majors) + 1)])
    fin = np.isfinite(known)
    if fin.sum() > 1 and np.nanmax(known) > np.nanmin(known):
        lo, hi = np.nanmin(known), np.nanmax(known)
        known_n = (known - lo) / (hi - lo + 1e-12)
    else:
        known_n = np.where(fin, 0.75, np.nan)
    rgb = np.ones((*mid.shape, 3), dtype=np.float32) * np.array(bg) / 255.0
    vm = np.zeros(mid.shape, dtype=np.float64)
    okm = mid > 0
    vm[okm] = known_n[np.clip(mid[okm], 0, len(majors))]
    has_val = np.isfinite(vm) & okm
    colors4 = _CMAP(np.clip(vm, 0, 1))
    rgb[has_val] = colors4[has_val][:, :3]
    rgb[okm & ~has_val] = missing
    if draw_edges:
        b = np.zeros(mid.shape, dtype=bool)
        b[1:, :] |= mid[1:, :] != mid[:-1, :]
        b[:-1, :] |= mid[1:, :] != mid[:-1, :]
        b[:, 1:] |= mid[:, 1:] != mid[:, :-1]
        b[:, :-1] |= mid[:, 1:] != mid[:, :-1]
        b &= okm
        rgb[b] = (0.28, 0.28, 0.28)
    if mirror_lr:
        rgb = rgb[:, ::-1]
    return (np.clip(rgb, 0, 1) * 255).astype(np.uint8)


def plane_arrays(ann2d: np.ndarray, values: dict, lang: str = "zh"):
    """填色所需各平面: mid(slot), norm2(归一值, NaN=无值), 掩膜与悬停文本数组。"""
    mid = _slot_plane(ann2d)
    lut, majors, slot = major_setup()
    H, W = mid.shape
    norm2 = np.full((H, W), np.nan)
    acro2 = np.full((H, W), "", dtype=object)
    name2 = np.full((H, W), "", dtype=object)
    val2 = np.full((H, W), "", dtype=object)
    vals = np.array(list(values.values()), dtype=float) if values \
        else np.array([0.0])
    lo, hi = vals.min(), vals.max()
    for code, v in (values or {}).items():
        s = slot.get(code)
        if not s:
            continue
        m = mid == s
        a, zh, en = MAJOR_INFO.get(code, (code, code, code))
        norm2[m] = (float(v) - lo) / (hi - lo + 1e-12)
        acro2[m] = a
        name2[m] = en if lang == "en" else zh
        val2[m] = f"{float(v):.4g}"
    return mid, norm2, acro2, name2, val2


def boundary_pixels(mid: np.ndarray) -> tuple:
    """边界像素坐标 (ys, xs)(slot 不同的相邻像素)。"""
    b = np.zeros(mid.shape, dtype=bool)
    b[1:, :] |= mid[1:, :] != mid[:-1, :]
    b[:-1, :] |= mid[1:, :] != mid[:-1, :]
    b[:, 1:] |= mid[:, 1:] != mid[:, :-1]
    b[:, :-1] |= mid[:, 1:] != mid[:, :-1]
    b &= mid > 0
    ys, xs = np.nonzero(b)
    return ys, xs


def render_main_plotly(ann2d: np.ndarray, values: dict, mirror_lr=False,
                       fine_boundary=True, height=540, lw_scale=1.0,
                       highlight=None, lang: str = "zh"):
    """交互版主视图: 悬停脑区显示 名称+数值; 细线边界; 无文字标签。
    lw_scale: 边界线宽倍率(1.0=标准)。
    highlight: major code, 高亮该脑区(其余调暗, 边界青色加粗)。
    lang: 悬停脑区名称语言。"""
    import plotly.graph_objects as go

    mid, norm2, acro2, name2, val2 = plane_arrays(ann2d, values, lang=lang)
    maj = _major_plane(ann2d)
    okm = mid > 0
    if mirror_lr:
        mid, norm2, acro2, name2, val2, maj = [a[:, ::-1] for a in
                                               (mid, norm2, acro2, name2,
                                                val2, maj)]
    H, W = mid.shape

    fig = go.Figure()
    # 1) 无值脑区: 浅灰(先画在底层, 悬停让位给数值层)
    novalue = okm & ~np.isfinite(norm2)
    if novalue.any():
        cd2 = np.stack([acro2, name2], axis=-1)
        cd2_nan = np.where(novalue[..., None], cd2, "")
        fig.add_trace(go.Heatmap(
            z=np.where(novalue, 1.0, np.nan),
            customdata=cd2_nan,
            colorscale=[[0, "#dcdcdc"], [1, "#dcdcdc"]], showscale=False,
            x=np.arange(W), y=np.arange(H), hoverinfo="none",
            hovertemplate="<b>%{customdata[0]} %{customdata[1]}</b>"
                          "<br>无数值<extra></extra>"))
    # 2) 有值脑区: 热图(顶层, 悬停显示数值)
    cd = np.stack([acro2, name2, val2], axis=-1)
    cd_nan = np.where(np.isfinite(norm2)[..., None], cd, "")
    fig.add_trace(go.Heatmap(
        z=np.where(np.isfinite(norm2), norm2, np.nan),
        customdata=cd_nan, colorscale="YlOrRd", zmin=0, zmax=1,
        showscale=False, x=np.arange(W), y=np.arange(H),
        hovertemplate="<b>%{customdata[0]} %{customdata[1]}</b>"
                      "<br>数值: %{customdata[2]}<extra></extra>"))
    # 3) 边界: 细分区(浅)+ 大区(深); 线宽可调
    if fine_boundary:
        ys, xs = boundary_pixels(mid)
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="markers",
            marker=dict(size=max(0.2, 1.0 * lw_scale), color="#6a6a6a"),
            hoverinfo="skip", showlegend=False))
    mys, mxs = boundary_pixels(maj)
    fig.add_trace(go.Scatter(
        x=mxs, y=mys, mode="markers",
        marker=dict(size=max(0.2, 1.8 * lw_scale), color="#1d1d1d"),
        hoverinfo="skip", showlegend=False))

    # 4) 高亮选中脑区: 其它区域调暗 + 选中区边界青色加粗
    if highlight:
        lut, majors, slot = major_setup()
        hslot = slot.get(highlight)
        if hslot:
            mask = maj == hslot
            w_dim = np.where(mask, 1.0, 0.22)
            # 用亮度乘子重上色: 重建填色(仅选中区全亮)
            fig.add_trace(go.Heatmap(
                z=np.where(mask, 1.0, np.nan), showscale=False,
                colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(255,255,255,0.28)"]],
                x=np.arange(W), y=np.arange(H), hoverinfo="skip",
                showlegend=False))
            hb = np.zeros(mid.shape, dtype=bool)
            hb[1:, :] |= mask[1:, :] != mask[:-1, :]
            hb[:-1, :] |= mask[1:, :] != mask[:-1, :]
            hb[:, 1:] |= mask[:, 1:] != mask[:, :-1]
            hb[:, :-1] |= mask[:, 1:] != mask[:, :-1]
            hb &= mask
            hys, hxs = np.nonzero(hb)
            if mirror_lr:
                hxs = W - 1 - hxs
            acro_h = MAJOR_INFO.get(highlight, (highlight, highlight))[0]
            fig.add_trace(go.Scatter(
                x=hxs, y=hys, mode="markers",
                marker=dict(size=3.2, color="#00e5ff"),
                hoverinfo="skip", showlegend=False,
                name=f"高亮: {acro_h}"))

    fig.update_layout(
        height=height, margin=dict(l=0, r=0, t=0, b=0),
        paper_bgcolor="white", plot_bgcolor="white",
        xaxis=dict(visible=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(visible=False, autorange="reversed"),
        hoverlabel=dict(font_size=12, bgcolor="white"),
    )
    return fig


def render_main_png(ann2d: np.ndarray, values: dict, mirror_lr=False,
                    boundary="major", dpi=155, fig_w=9.4, lw_scale=1.0) -> bytes:
    """静态高分辨率 PNG(无文字标签, 供下载/论文用)。"""
    rgb = filled_plane_rgb(ann2d, values, mirror_lr=mirror_lr, draw_edges=False)
    h, w = rgb.shape[:2]
    fig, ax = plt.subplots(figsize=(fig_w, fig_w * h / w), dpi=dpi)
    ax.imshow(rgb, interpolation="nearest")
    if boundary and boundary != "none":
        lvl_arr = _major_plane(ann2d) if boundary == "major" else \
            _slot_plane(ann2d)
        lw = (0.6 if boundary == "major" else 0.3) * lw_scale
        lvls = np.arange(0.5, float(lvl_arr.max()) + 0.6, 1.0)
        ax.contour(lvl_arr.astype(np.float64), levels=lvls, colors="#3a3a3a",
                   linewidths=max(0.1, lw))
    ax.axis("off")
    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight",
                facecolor="white", pad_inches=0.04)
    plt.close(fig)
    return buf.getvalue()


def cut_position_png(plane_type: str, pos01: float, dpi=110,
                     lang: str = "zh") -> bytes:
    """右栏小图:矢状脑轮廓 + 切面位置线。
    plane_type='coronal' → 在矢状轮廓上画竖线(AP 位置);
    plane_type='sagittal' → 在冠状轮廓上画竖线(LR 位置)。"""
    from overlay import _allen50
    tpl, _ = _allen50()
    title = {"coronal": {"zh": "冠状切面位置", "en": "Coronal cut position"},
             "sagittal": {"zh": "矢状切面位置", "en": "Sagittal cut position"}}
    fig, ax = plt.subplots(figsize=(2.6, 1.9), dpi=dpi)
    if plane_type == "coronal":
        mid = tpl[:, :, tpl.shape[2] // 2].T      # (DV, AP) 矢状轮廓
        ax.imshow(mid, cmap="gray", interpolation="nearest",
                  extent=[0, tpl.shape[0], tpl.shape[1], 0], aspect="auto")
        ax.axvline(pos01 * tpl.shape[0], color="#e63946", lw=2, ls="--")
        ax.set_title(title["coronal"][lang], fontsize=8)
    else:
        mid = tpl[tpl.shape[0] // 2]              # (DV, LR) 冠状轮廓
        ax.imshow(mid, cmap="gray", interpolation="nearest",
                  extent=[0, tpl.shape[2], tpl.shape[1], 0], aspect="auto")
        ax.axvline(pos01 * tpl.shape[2], color="#e63946", lw=2, ls="--")
        ax.set_title(title["sagittal"][lang], fontsize=8)
    ax.axis("off")
    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def top_bar_png(values: dict, topn=8, dpi=110, cm_conf=None,
                lang: str = "zh") -> bytes:
    """右栏 Top 脑区柱状图(颜色与填色一致)。"""
    items = sorted((values or {}).items(), key=lambda kv: -kv[1])[:topn]
    if not items:
        fig, ax = plt.subplots(figsize=(2.8, 2.2), dpi=dpi)
        ax.text(0.5, 0.5, "无数值" if lang == "zh" else "no values",
                ha="center", va="center")
        ax.axis("off")
        buf = BytesIO(); fig.savefig(buf, format="png", facecolor="white")
        plt.close(fig); return buf.getvalue()
    labels = []
    for k, _ in items:
        acro, zh, en = MAJOR_INFO.get(k, (k, k, k))
        labels.append(f"{acro} {zh}" if lang == "zh" else f"{acro} {en}")
    vals = [v for _, v in items]
    lo, hi = min(vals), max(vals)
    norm = [(v - lo) / (hi - lo + 1e-12) for v in vals]
    colors = [_CMAP(0.25 + 0.7 * n) for n in norm]
    fig, ax = plt.subplots(figsize=(2.9, 2.4), dpi=dpi)
    y = np.arange(len(items))[::-1]
    ax.barh(y, vals, color=colors, height=0.62)
    ax.set_yticks(y, labels, fontsize=8)
    ax.set_xticks([])
    ax.spines[["top", "right"]].set_visible(False)
    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def norm_dict(values: dict) -> dict:
    """P99 风格归一(跨脑区相对比较用 min-max)。"""
    if not values:
        return {}
    vals = np.array(list(values.values()), dtype=float)
    lo, hi = vals.min(), vals.max()
    if hi <= lo:
        return {k: 0.5 for k in values}
    return {k: float((v - lo) / (hi - lo)) for k, v in values.items()}
