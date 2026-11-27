# -*- coding: utf-8 -*-
"""
P6 渲染:层面热图(含脑区边界)、真冠状面(物质体积 warp 到 Allen 空间)、
排名条形图、疾病对比图、Excel 导出。
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from matplotlib.colors import LinearSegmentedColormap
from scipy.ndimage import map_coordinates, zoom
from skimage import measure

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
REF = ROOT / "data" / "ref"

# 中文字体(Windows)
for f in ("Microsoft YaHei", "SimHei", "DengXian"):
    if f in [x.name for x in matplotlib.font_manager.fontManager.ttflist]:
        plt.rcParams["font.sans-serif"] = [f]
        break
plt.rcParams["axes.unicode_minus"] = False

SAMPLE_LABEL = {"wt": "WT #1", "wt2": "WT #2",
                "5x": "5xFAD (Alzheimer's)", "gaa": "Gaa-/- (Pompe)"}
OMIC_LABEL = {"lipid": "lipidomics", "sm": "metabolomics"}

_cmap = LinearSegmentedColormap.from_list(
    "mv3d", [(0, "#000000"), (0.25, "#3b0f70"), (0.5, "#8c2981"),
             (0.75, "#de4968"), (1, "#fef975")])


def _geometry(sample, omic):
    return json.loads(
        (PROC / sample / omic / "geometry.json").read_text(encoding="utf-8"))


def _labels(sample):
    for p in [PROC / sample / "lipid" / "labels_sections.npz",
              PROC / sample / "sm" / "labels_sections.npz"]:
        if p.exists():
            return np.load(p)["labels"]
    raise FileNotFoundError(sample)


def _reg_info(sample):
    for p in [PROC / sample / "lipid" / "section_ap.json",
              PROC / sample / "sm" / "section_ap.json"]:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(sample)


def _allen():
    """缓存加载 allen 50µm 网格的模板/注释 (AP,DV,LR)。"""
    if "allen" in _allen.__dict__:
        return _allen.allen
    from brainglobe_atlasapi import BrainGlobeAtlas
    atlas = BrainGlobeAtlas("allen_mouse_25um")
    f = 25.0 / 50.0
    tpl = zoom(atlas.template.astype(np.float32), f, order=1)
    ann = np.rint(zoom(atlas.annotation.astype(np.float32), f, order=1)).astype(np.int32)
    _allen.allen = (tpl, ann)
    return _allen.allen


def compound_section_image(sample, omic, compound_raw, section_ord):
    """某物质在某切片的像素画布图像 (H,W)。"""
    geom = _geometry(sample, omic)
    H, W = geom["H"], geom["W"]
    tbl = pq.read_table(PROC / sample / omic / "pixels.parquet",
                        columns=["tissue_ord", "cx", "cy", compound_raw],
                        filters=[("tissue_ord", "=", section_ord)])
    img = np.zeros((H, W), dtype=np.float32)
    cx = tbl["cx"].to_numpy()
    cy = tbl["cy"].to_numpy()
    v = tbl[compound_raw].to_numpy(zero_copy_only=False)
    np.add.at(img, (cx, cy), v)
    return img


def compound_volume(sample, omic, compound_raw):
    """某物质的三维体积 (N,H,W)。"""
    geom = _geometry(sample, omic)
    N, H, W = len(geom["section_order"]), geom["H"], geom["W"]
    vol = np.zeros((N, H, W), dtype=np.float32)
    tbl = pq.read_table(PROC / sample / omic / "pixels.parquet",
                        columns=["tissue_ord", "cx", "cy", compound_raw])
    np.add.at(vol, (tbl["tissue_ord"].to_numpy(), tbl["cx"].to_numpy(),
                    tbl["cy"].to_numpy()),
              tbl[compound_raw].to_numpy(zero_copy_only=False))
    return vol


def _warp_to_atlas(sample, vol_zyx):
    """把样本体积 (N,H,W) warp 到 allen 50µm 网格 (AP,DV,LR)。
    用 section_ap.json 里的 layout/window 反解坐标映射。"""
    info = _reg_info(sample)
    layout = info["layout"]
    s0, L, y0, x0, dy, dx = info["window"]
    N, H, W = vol_zyx.shape
    tpl, ann = _allen()
    APn, DVn, LRn = tpl.shape
    src = {"AP": 0, "DV": 1, "LR": 2}
    # a50 数组索引 (ap,dv,lr) → tpl_r 数组索引 (z,y,x)
    ap = np.arange(APn)
    dv = np.arange(DVn)
    lr = np.arange(LRn)
    if layout["x"][1]:  # x 轴翻转: v_x = Xlen-1 - a_x
        pass
    # x 轴对应 allen 轴:
    ax_x = src[layout["x"][0]]
    ax_y = src[layout["y"][0]]
    ax_z = src[layout["z"][0]]
    n_x = (APn, DVn, LRn)[ax_x]
    n_y = (APn, DVn, LRn)[ax_y]
    n_z = (APn, DVn, LRn)[ax_z]

    # 对每个 a50 索引求 tpl_r 索引
    def axis_map(n_len, flip):
        a = np.arange(n_len, dtype=np.float32)
        if flip:
            a = n_len - 1 - a
        return a

    ax_x_arr = axis_map(n_x, layout["x"][1])  # a50 该轴索引 → 排列后 v 的索引
    ax_y_arr = axis_map(n_y, layout["y"][1])
    ax_z_arr = axis_map(n_z, layout["z"][1])

    # v 的三轴索引: v_z = ax_z_arr[lr], v_y = ax_y_arr[dv], v_x = ax_x_arr[ap]
    # 窗口: z: (v_z - s0) * (N / L); y: v_y - y0 + dy(roll); x: v_x - x0 + dx
    fz = (N / L)
    vz = (ax_z_arr[lr] - s0) * fz
    vy = ax_y_arr[dv] - y0 + dy
    vx = ax_x_arr[ap] - x0 + dx

    APg, DVg, LRg = np.meshgrid(ap, dv, lr, indexing="ij")
    zt = np.take(vz, LRg)
    yt = np.take(vy, DVg)
    xt = np.take(vx, APg)
    # 有效范围(超出样本网格处置 0)
    valid = ((zt >= 0) & (zt <= N - 1) & (yt >= 0) & (yt <= H - 1)
             & (xt >= 0) & (xt <= W - 1))
    coords = np.stack([np.clip(zt, 0, N - 1), np.clip(yt, 0, H - 1),
                       np.clip(xt, 0, W - 1)])
    warped = map_coordinates(vol_zyx.astype(np.float32), coords, order=1,
                             mode="constant", cval=0.0)
    warped[~valid] = 0.0
    return warped


def coronal_stats(sample, omic, compound_raw, n_bins=12):
    """warp 到 atlas 空间后按原生注释(大区映射)聚合,返回 DataFrame。"""
    vol = compound_volume(sample, omic, compound_raw)
    warped = _warp_to_atlas(sample, vol)
    tpl, ann = _allen()
    region_names = pd.read_parquet(REF / "region_names.parquet")
    id2major = {int(r.region_id): (r.major if isinstance(r.major, str) else None)
                for _, r in region_names.iterrows()}
    acro = {int(r.region_id): r.acronym for _, r in region_names.iterrows()}
    majors = sorted({m for m in id2major.values() if m})
    slot = {m: i for i, m in enumerate(majors)}
    lab_slot = np.full(ann.max() + 1, -1, dtype=np.int32)
    for rid, m in id2major.items():
        if m and rid < lab_slot.size:
            lab_slot[rid] = slot[m]
    sl = lab_slot[ann]
    ap_span = np.array_split(np.arange(ann.shape[0]), n_bins)
    rows = []
    for bi, idxs in enumerate(ap_span):
        sub = sl[idxs]          # (dv,lr) 各 AP 位置 × …
        vals = warped[idxs]
        m = sub >= 0
        codes = sub[m]
        v = vals[m]
        cnt = np.bincount(codes, minlength=len(majors))
        s = np.bincount(codes, weights=v, minlength=len(majors))
        p = np.bincount(codes, weights=(v > 0).astype(np.float32),
                        minlength=len(majors))
        for mi, mm in enumerate(majors):
            if cnt[mi] < 50:
                continue
            rows.append({"sample": sample, "omic": omic,
                         "region_level": "coronal_atlas", "region_key": mm,
                         "region_label": mm, "ap_bin": bi,
                         "ap_lo_um": idxs[0] * 50.0, "ap_hi_um": idxs[-1] * 50.0,
                         "n_voxels": int(cnt[mi]), "mean": s[mi] / cnt[mi],
                         "pos_rate": p[mi] / cnt[mi]})
    return pd.DataFrame(rows)


def coronal_montage(sample, omic, compound_raw, out_png, n_planes=6,
                    overlay_annotation=True):
    """真冠状面: 物质体积 warp 到 allen 空间,取 AP 均布平面。"""
    vol = compound_volume(sample, omic, compound_raw)
    warped = _warp_to_atlas(sample, vol)
    tpl, ann = _allen()
    APn = warped.shape[0]
    planes = np.linspace(int(APn * 0.15), int(APn * 0.9), n_planes).astype(int)
    cols = 3
    rows = int(np.ceil(n_planes / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(cols * 3.4, rows * 3.0))
    axes = np.atleast_2d(axes)
    for k, ap in enumerate(planes):
        ax = axes[k // cols, k % cols]
        img = warped[ap]        # (DV, LR)
        img = img[:, ::-1]      # 左右镜像,使图左侧=脑左
        vmax = np.percentile(img[img > 0], 99) if (img > 0).any() else 1
        ax.imshow(np.clip(img / (vmax + 1e-9), 0, 1), cmap=_cmap,
                  interpolation="nearest")
        if overlay_annotation:
            a = ann[ap][:, ::-1]
            for e in measure.find_contours((a > 0).astype(float), 0.5):
                ax.plot(e[:, 1], e[:, 0], color="#00ffcc", lw=0.5, alpha=0.7)
        ax.set_title(f"AP ≈ {ap * 50 / 1000:.1f} mm", fontsize=9)
        ax.axis("off")
    for k in range(n_planes, rows * cols):
        axes[k // cols, k % cols].axis("off")
    fig.suptitle(f"{_clean(compound_raw)} · {SAMPLE_LABEL.get(sample, sample)} · "
                 f"{OMIC_LABEL.get(omic, omic)} · Coronal (Allen space)", fontsize=12)
    fig.tight_layout()
    fig.savefig(out_png, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return warped


def _clean(c):
    import re
    s = str(c).strip()
    s = re.sub(r"_\d+$", "", s)
    s = re.sub(r"\.+$", "", s)
    m = re.match(r"^(.*?)\.*(\d+)\.(\d+)$", s)
    if m and m.group(1).strip(". "):
        base = re.sub(r"\.+", " ", m.group(1)).strip()
        return f"{base} {m.group(2)}:{m.group(3)}"
    s = s.replace(".", " ").strip()
    return re.sub(r"\s+", " ", s)


def section_montage(sample, omic, compound_raw, compound, section_ords,
                    out_png, cols=4, region_boundaries=True):
    """多切片热图网格 + 脑区边界。"""
    labels = _labels(sample)
    geom = _geometry(sample, omic)
    section_order = geom["section_order"]
    n = len(section_ords)
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(cols * 3.2, rows * 4.4))
    axes = np.atleast_2d(axes)
    for k, so in enumerate(section_ords):
        ax = axes[k // cols, k % cols]
        img = compound_section_image(sample, omic, compound_raw, so)
        vmax = np.percentile(img[img > 0], 99) if (img > 0).any() else 1
        ax.imshow(np.clip(img / (vmax + 1e-9), 0, 1), cmap=_cmap,
                  interpolation="nearest")
        if region_boundaries:
            b = major_boundary_mask(labels[so])
            if b.any():
                ys, xs = np.nonzero(b)
                ax.scatter(xs, ys, s=0.15, c="#00ffcc", alpha=0.6, linewidths=0)
        ax.set_title(f"Sagittal section {so + 1}/{len(section_order)}", fontsize=9)
        ax.axis("off")
    for k in range(n, rows * cols):
        axes[k // cols, k % cols].axis("off")
    fig.suptitle(f"{_clean(compound_raw)} · {SAMPLE_LABEL.get(sample, sample)} · "
                 f"{OMIC_LABEL.get(omic, omic)} · Sagittal sections", fontsize=12)
    fig.tight_layout()
    fig.savefig(out_png, dpi=120, bbox_inches="tight")
    plt.close(fig)


def major_boundary_mask(labels_sec: np.ndarray) -> np.ndarray:
    lab = labels_sec
    b = np.zeros_like(lab, dtype=bool)
    b[1:, :] |= lab[1:, :] != lab[:-1, :]
    b[:-1, :] |= lab[1:, :] != lab[:-1, :]
    b[:, 1:] |= lab[:, 1:] != lab[:, :-1]
    b[:, :-1] |= lab[:, 1:] != lab[:, :-1]
    return b & (lab > 0)


def ranking_chart(rank_df: pd.DataFrame, out_png, top_n=12):
    samples = rank_df["sample"].unique().tolist()
    fig, axes = plt.subplots(1, len(samples),
                             figsize=(5 * len(samples), 0.42 * top_n + 1.8),
                             sharey=False)
    axes = np.atleast_1d(axes)
    for ax, sample in zip(axes, samples):
        d = rank_df[(rank_df["sample"] == sample) & (rank_df["rank"] <= top_n)]
        d = d.sort_values("mean")
        label_col = ("region_label" if "region_label" in d.columns
                     else "region_key")
        ax.barh(d[label_col].astype(str), d["mean"], color="#8c2981")
        ax.set_title(SAMPLE_LABEL.get(sample, sample), fontsize=11)
        ax.tick_params(labelsize=8)
        if ax is axes[0]:
            ax.set_xlabel("Mean intensity")
    fig.suptitle("Top brain regions by mean intensity", fontsize=13)
    fig.tight_layout()
    fig.savefig(out_png, dpi=130, bbox_inches="tight")
    plt.close(fig)


def comparison_chart(comp_df: pd.DataFrame, out_png):
    """疾病/WT 倍数变化热图 (脑区 × 冠状 AP 分箱, 按疾病分面)。"""
    if comp_df.empty:
        return
    d = comp_df
    diseases = sorted(d.disease.unique())
    fig, axes = plt.subplots(1, len(diseases),
                             figsize=(3.4 * len(diseases) + 3, 6.5), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, dis in zip(axes, diseases):
        dd = d[d.disease == dis]
        piv = dd.pivot_table(index="region_key", columns="ap_bin",
                             values="log2fc", aggfunc="mean")
        im = ax.imshow(piv.values, cmap="RdBu_r", vmin=-2, vmax=2, aspect="auto")
        ax.set_xticks(range(len(piv.columns)),
                      [f"{c + 1}" for c in piv.columns], fontsize=8)
        ax.set_yticks(range(len(piv.index)), piv.index, fontsize=8)
        ax.set_title(SAMPLE_LABEL.get(dis, dis), fontsize=11)
        ax.set_xlabel("Coronal AP bin (1 = anterior)")
        fig.colorbar(im, ax=ax, shrink=0.7, label="log2 (disease/WT)")
    fig.suptitle("Disease vs WT · log2 fold change (region × coronal level)", fontsize=13)
    fig.tight_layout()
    fig.savefig(out_png, dpi=130, bbox_inches="tight")
    plt.close(fig)


def level_region_matrix_chart(cstats: pd.DataFrame, sample, out_png):
    """单个样本:冠状 AP 分箱 × 大区 平均强度矩阵(来自 atlas 空间聚合)。"""
    d = cstats[cstats["sample"] == sample]
    if d.empty:
        return False
    piv = d.pivot_table(index="region_key", columns="ap_bin", values="mean",
                        aggfunc="mean").sort_index()
    fig, ax = plt.subplots(figsize=(10, 0.34 * len(piv) + 2))
    im = ax.imshow(piv.values, cmap=_cmap, aspect="auto")
    ax.set_xticks(range(len(piv.columns)), [f"{c + 1}" for c in piv.columns])
    ax.set_yticks(range(len(piv.index)), piv.index, fontsize=8)
    ax.set_xlabel("Coronal AP bin (1 = anterior → 12 = posterior)")
    fig.colorbar(im, shrink=0.75, label="Mean intensity")
    ax.set_title(f"{SAMPLE_LABEL.get(sample, sample)} · region × coronal-level intensity matrix")
    fig.tight_layout()
    fig.savefig(out_png, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return True


def export_excel(path: Path, sheets: dict):
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        for name, df in sheets.items():
            (df if isinstance(df, pd.DataFrame) else pd.DataFrame(df)).to_excel(
                w, sheet_name=name[:31], index=False)
