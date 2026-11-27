# -*- coding: utf-8 -*-
"""
交互式层面浏览器:单幅图 + 层面轴(滑块),拖动即时切换切片。
- sagittal: 数据原生矢状切片(逐张)
- coronal : 物质体积 warp 到 Allen 空间后的 AP 冠状面(逐 AP)

供 cli.py 与 app.py 共用。
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import streamlit as st
from scipy.ndimage import map_coordinates, zoom

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"

STDMIN = float("inf")  # placeholder to keep lints quiet


@st.cache_data(show_spinner=False)
def cached_volume(sample: str, omic: str, raw: str) -> np.ndarray:
    """读取某物质的完整三维体积 (N,H,W),带缓存(拖动滑块零等待)。"""
    geom = json.loads((PROC / sample / omic / "geometry.json").read_text(encoding="utf-8"))
    N, H, W = len(geom["section_order"]), geom["H"], geom["W"]
    vol = np.zeros((N, H, W), dtype=np.float32)
    tbl = pq.read_table(PROC / sample / omic / "pixels.parquet",
                        columns=["tissue_ord", "cx", "cy", raw])
    np.add.at(vol, (tbl["tissue_ord"].to_numpy(), tbl["cx"].to_numpy(),
                    tbl["cy"].to_numpy()),
              tbl[raw].to_numpy(zero_copy_only=False))
    return vol


@st.cache_data(show_spinner=False)
def cached_warp(sample: str, vol_key: tuple) -> np.ndarray:
    """把样本体积 warp 到 allen 50µm 网格 (AP,DV,LR),带缓存。"""
    vol = np.frombuffer(vol_key[0], dtype=np.float32).reshape(vol_key[1])
    return _warp_to_atlas(sample, vol)


def _reg_info(sample: str):
    for p in [PROC / sample / "lipid" / "section_ap.json",
              PROC / sample / "sm" / "section_ap.json"]:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(sample)


@st.cache_data(show_spinner=False)
def _allen_cached():
    from brainglobe_atlasapi import BrainGlobeAtlas
    atlas = BrainGlobeAtlas("allen_mouse_25um")
    f = 25.0 / 50.0
    tpl = zoom(atlas.template.astype(np.float32), f, order=1)
    ann = np.rint(zoom(atlas.annotation.astype(np.float32), f, order=1)).astype(np.int32)
    return tpl, ann


def _warp_to_atlas(sample: str, vol_zyx: np.ndarray) -> np.ndarray:
    info = _reg_info(sample)
    layout = info["layout"]
    s0, L, y0, x0, dy, dx = info["window"]
    N, H, W = vol_zyx.shape
    tpl, _ = _allen_cached()
    APn, DVn, LRn = tpl.shape
    src = {"AP": 0, "DV": 1, "LR": 2}
    ax_x, ax_y, ax_z = src[layout["x"][0]], src[layout["y"][0]], src[layout["z"][0]]
    n_x, n_y, n_z = (APn, DVn, LRn)[ax_x], (APn, DVn, LRn)[ax_y], (APn, DVn, LRn)[ax_z]

    def axis_map(n_len, flip):
        a = np.arange(n_len, dtype=np.float32)
        return (n_len - 1 - a) if flip else a

    vz = (axis_map(n_z, layout["z"][1])[np.arange(LRn)] - s0) * (N / L)
    vy = axis_map(n_y, layout["y"][1])[np.arange(DVn)] - y0 + dy
    vx = axis_map(n_x, layout["x"][1])[np.arange(APn)] - x0 + dx
    APg, DVg, LRg = np.meshgrid(np.arange(APn), np.arange(DVn), np.arange(LRn),
                                indexing="ij")
    zt = vz[LRg]; yt = vy[DVg]; xt = vx[APg]
    valid = ((zt >= 0) & (zt <= N - 1) & (yt >= 0) & (yt <= H - 1)
             & (xt >= 0) & (xt <= W - 1))
    coords = np.stack([np.clip(zt, 0, N - 1), np.clip(yt, 0, H - 1),
                       np.clip(xt, 0, W - 1)])
    warped = map_coordinates(vol_zyx.astype(np.float32), coords, order=1,
                             mode="constant", cval=0.0)
    warped[~valid] = 0.0
    return warped


def plane_labels_sagittal(sample, omic):
    geom = json.loads((PROC / sample / omic / "geometry.json").read_text(encoding="utf-8"))
    n = len(geom["section_order"])
    return [f"切片 {i + 1}/{n}" for i in range(n)]


def plane_labels_coronal(sample):
    tpl, _ = _allen_cached()
    APn = tpl.shape[0]
    return [f"AP ≈ {ap * 50 / 1000:.2f} mm" for ap in range(APn)]


def get_plane_volume(sample, omic, raw, mode):
    """返回 (planes, labels): planes[pl] = 2D 图像。"""
    vol = cached_volume(sample, omic, raw)
    if mode == "sagittal":
        return vol, plane_labels_sagittal(sample, omic)
    key = (vol.tobytes(), vol.shape)
    warped = cached_warp(sample, key)
    return warped, plane_labels_coronal(sample)


def render_plane(fig_ax_img, img, label, vmax_pct=99):
    """在给定 ax 上刷新单层图像(浏览器模式下用)。"""
    ax = fig_ax_img
    ax.clear()
    v = np.percentile(img[img > 0], vmax_pct) if (img > 0).any() else 1
    ax.imshow(np.clip(img / (v + 1e-9), 0, 1), cmap="mv3d" if False else "magma",
              interpolation="nearest")
    ax.set_title(label, fontsize=10)
    ax.axis("off")


def slice_image(img2d, mirror_lr=False):
    img = img2d[:, ::-1] if mirror_lr else img2d
    v = np.percentile(img[img > 0], 99) if (img > 0).any() else 1
    return np.clip(img / (v + 1e-9), 0, 1)
