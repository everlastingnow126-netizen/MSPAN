# -*- coding: utf-8 -*-
"""
统一图谱多物质彩色叠加:
- 所有图层先归一到 Allen CCF 50µm 画布 (AP,DV,LR):
  * MetaVision3D 物质: 3D 体积 warp(复用 plane_browser)
  * METASPACE 离子图:  2D 自动配准(8 朝向 × AP 滑窗, 脑掩膜 IoU 选位)
- 颜色混合: screen 模式(1 - Π(1-w·c)),每物质独立颜色 + P99 归一化。
"""
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
CACHE_IMG = PROC / "tmp" / "metaspace_img"
CACHE_REG = PROC / "tmp" / "metaspace_reg"
for p in (CACHE_IMG, CACHE_REG):
    p.mkdir(exist_ok=True, parents=True)

DEFAULT_PALETTE = ["#ff3b30", "#34c759", "#2f7cf6", "#ffcc00",
                   "#af52de", "#ff9500", "#00c7be", "#ff2d55"]


def hex_to_rgb(h: str):
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)],
                    dtype=np.float64)


def norm01(img: np.ndarray, pct=99) -> np.ndarray:
    """P99 归一到 [0,1] 的软截断。"""
    img = img.astype(np.float32)
    v = np.percentile(img[img > 0], pct) if (img > 0).any() else 1.0
    if v <= 0:
        v = 1.0
    return np.clip(img / v, 0, 1)


def screen_blend(layers) -> np.ndarray:
    """layers: [(w01, rgb255), ...] → (H,W,3) float 0-1。"""
    if not layers:
        return np.zeros((10, 10, 3), dtype=np.float32)
    shape = layers[0][0].shape
    out = np.zeros((*shape, 3), dtype=np.float64)
    for w, rgb in layers:
        out = 1.0 - (1.0 - out) * (1.0 - w[..., None] * (rgb[None, None, :] / 255.0))
    return out


def draw_region_boundary(canvas_rgb: np.ndarray, ann2d: np.ndarray,
                         level="all", color=(230, 230, 230)):
    """在 RGB 画布上描脑区分界。level='major' 只画大区分界(更清爽)。"""
    lab = ann2d
    if level == "major":
        lab = major_id_array(ann2d)
    b = np.zeros_like(lab, dtype=bool)
    b[1:, :] |= lab[1:, :] != lab[:-1, :]
    b[:-1, :] |= lab[1:, :] != lab[:-1, :]
    b[:, 1:] |= lab[:, 1:] != lab[:, :-1]
    b[:, :-1] |= lab[:, 1:] != lab[:, :-1]
    b &= lab > 0
    canvas_rgb[b] = color
    return canvas_rgb


@st.cache_data(show_spinner=False)
def _major_lookup() -> pd.DataFrame:
    ROOT_ = Path(__file__).resolve().parents[1]
    return pd.read_parquet(ROOT_ / "data" / "ref" / "region_names.parquet")


def major_id_array(ann2d: np.ndarray) -> np.ndarray:
    """region id → major 槽位数组(1..n), 无 major 归 20000+id 以保留各自边界。"""
    import pandas as pd
    rn = _major_lookup()
    id2m = {int(r.region_id): (r.major if isinstance(r.major, str) else None)
            for _, r in rn.iterrows()}
    majors = sorted({m for m in id2m.values() if m})
    slot = {m: i + 1 for i, m in enumerate(majors)}
    lut = np.zeros(int(ann2d.max()) + 1, dtype=np.int64)
    for rid, m in id2m.items():
        if rid < lut.size:
            lut[rid] = slot.get(m, 20000 + rid)
    return lut[np.clip(ann2d, 0, lut.size - 1)]


# ---------------------------------------------------------------- METASPACE 2D 配准
def _allen50():
    if hasattr(_allen50, "cache"):
        return _allen50.cache
    from brainglobe_atlasapi import BrainGlobeAtlas
    from scipy.ndimage import zoom
    atlas = BrainGlobeAtlas("allen_mouse_25um")
    f = 25.0 / 50.0
    tpl = zoom(atlas.template.astype(np.float32), f, order=1)
    ann = np.rint(zoom(atlas.annotation.astype(np.float32), f, order=1)).astype(np.int32)
    _allen50.cache = (tpl, ann)
    return _allen50.cache


def metaspace_image_bytes(url: str):
    """下载(带磁盘缓存)并解码为灰度图。"""
    key = hashlib.md5(url.encode()).hexdigest()
    cache = CACHE_IMG / (key + ".png")
    if cache.exists():
        data = cache.read_bytes()
    else:
        import urllib.request
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        data = urllib.request.urlopen(req, timeout=30).read()
        cache.write_bytes(data)
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    return img


def _ion_mask(img: np.ndarray) -> np.ndarray:
    """从灰度离子图提取组织掩膜:
    高斯平滑 → Otsu → 开运算去噪点 → 最大连通域 → 闭运算+孔洞填充 →
    填充率校验(脑切片是较实的凸块, bbox 填充率应 >0.45)。"""
    img = img.astype(np.float32)
    if img.max() <= 0:
        return np.zeros_like(img, dtype=bool)
    g = cv2.GaussianBlur(img, (5, 5), 0)
    g8 = cv2.normalize(g, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    th, m = cv2.threshold(g8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # Otsu 失效时(全黑/全白)退回百分位
    if m.mean() > 0.95 or m.mean() < 0.01:
        pos = img[img > 0]
        th = max(0.05 * float(np.percentile(pos, 99)), float(np.percentile(img, 60))) \
            if pos.size else 1
        m = (img > th).astype(np.uint8) * 255
    k5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k5)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    if n <= 1:
        return np.zeros_like(img, dtype=bool)
    # 按 bbox 填充率 × 面积选最佳连通域
    best_lab, best_score = 0, 0.0
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        fill = area / float(w * h)
        score = area * min(1.0, fill / 0.5)
        if fill >= 0.35 and score > best_score:
            best_lab, best_score = i, score
    if best_lab == 0:
        # 全部太瘦 → 取面积最大者再校验
        big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        x, y, w, h, area = stats[big]
        if area / float(w * h) < 0.3:
            return np.zeros_like(img, dtype=bool)
        best_lab = big
    m = (lab == best_lab).astype(np.uint8)
    k9 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k9)
    # 孔洞填充
    ff = m.copy()
    h, w = m.shape
    mask2 = np.zeros((h + 2, w + 2), np.uint8)
    cv2.floodFill(ff, mask2, (0, 0), 255)
    m = m | cv2.bitwise_not(ff)
    return m.astype(bool)


def _orientations(img):
    """8 种轴对齐朝向: rot90(k) × flip。"""
    for k in range(4):
        r = np.rot90(img, k)
        yield (k, False), r
        yield (k, True), r[:, ::-1]


@st.cache_data(show_spinner=False)
def metaspace_register(url: str) -> dict:
    """把一张 METASPACE 离子图自动配准到 Allen 冠状面。
    返回 {ap, orient, iou, box:(dv0,lr0,dv1,lr1), img_shape}。"""
    key = hashlib.md5(url.encode()).hexdigest()
    cache = CACHE_REG / (key + ".json")
    if cache.exists():
        return json.loads(cache.read_text())
    img = metaspace_image_bytes(url)
    if img is None:
        out = {"ok": False, "reason": "下载失败"}
        cache.write_text(json.dumps(out))
        return out
    tpl, ann = _allen50()
    brain = ann > 0
    m_img = _ion_mask(img)
    if m_img.sum() < 50:
        out = {"ok": False, "reason": "信号掩膜过小"}
        cache.write_text(json.dumps(out))
        return out

    best = None
    Hl, Ll = brain.shape[1], brain.shape[2]
    ys_i, xs_i = np.nonzero(m_img)
    ion_aspect = (ys_i.max() - ys_i.min() + 1) / (xs_i.max() - xs_i.min() + 1)
    for ap in range(8, brain.shape[0] - 8, 3):
        slab = brain[ap]
        ys, xs = np.nonzero(slab)
        if ys.size < 200:
            continue
        dv0, dv1 = ys.min(), ys.max() + 1
        lr0, lr1 = xs.min(), xs.max() + 1
        ref = slab[dv0:dv1, lr0:lr1]
        ref_aspect = ref.shape[0] / ref.shape[1]
        aspect_pen = min(ion_aspect, ref_aspect) / max(ion_aspect, ref_aspect)
        if aspect_pen < 0.45:   # 长宽比差太多,跳过该 AP
            continue
        for (k, flip), om in _orientations(m_img):
            tgt = cv2.resize(om.astype(np.uint8), (ref.shape[1], ref.shape[0]),
                             interpolation=cv2.INTER_NEAREST).astype(bool)
            inter = (tgt & ref).sum()
            union = (tgt | ref).sum()
            iou = inter / union if union else 0.0
            score = iou * aspect_pen
            if best is None or score > best["score"]:
                best = {"score": float(score), "ap": int(ap),
                        "orient": [k, bool(flip)], "iou": float(iou),
                        "box": [int(dv0), int(lr0), int(dv1), int(lr1)],
                        "img_shape": list(img.shape)}
    if best is None:
        out = {"ok": False, "reason": "无匹配(长宽比不符)"}
        cache.write_text(json.dumps(out))
        return out
    out = {"ok": True, **best}
    cache.write_text(json.dumps(out))
    return out


def orient_image(img: np.ndarray, orient) -> np.ndarray:
    k, flip = orient
    r = np.rot90(img, k)
    return r[:, ::-1] if flip else r


def metaspace_layer_canvas(reg: dict, img: np.ndarray) -> np.ndarray:
    """把已配准的离子图放进 Allen 冠状画布 (DV,LR),未覆盖处为 0。"""
    tpl, _ = _allen50()
    _, Ll = tpl.shape[1], tpl.shape[2]
    canvas = np.zeros(tpl.shape[1:], dtype=np.float32)
    dv0, lr0, dv1, lr1 = reg["box"]
    om = orient_image(img.astype(np.float32), reg["orient"])
    tgt = cv2.resize(om, (lr1 - lr0, dv1 - dv0), interpolation=cv2.INTER_LINEAR)
    canvas[dv0:dv1, lr0:lr1] = tgt
    return canvas


def legend_html(items) -> str:
    """items: [(color_hex, label)] → 彩色图例 HTML。"""
    spans = " &nbsp; ".join(
        f'<span style="color:{c}; font-size:0.95em">■</span>'
        f'<span style="font-size:0.9em"> {n}</span>' for c, n in items)
    return spans
