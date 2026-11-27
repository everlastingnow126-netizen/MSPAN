# -*- coding: utf-8 -*-
"""
P3 Allen CCF 配准:
把样本参考体积(TIC)与 Allen 小鼠图谱(CCF 25µm)配准,
得到样本空间中每个体素的脑区标签。

注意:SimpleITK 在 Windows 上无法读写含非 ASCII 字符的路径,
故全部用 numpy/nibabel 传递,SimpleITK 只做内存内计算;
变换文件先写到 ASCII 临时目录再移动。

用法: python src/register_ccf.py wt2 lipid [--bspline]
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

import nibabel as nib
import numpy as np
import pandas as pd
import SimpleITK as sitk
from scipy.ndimage import zoom

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
REF = ROOT / "data" / "ref"

SAMPLE_UM = 50.0


# ---------------------------------------------------------------- 工具
def nmi(a, b, bins=64):
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    a = (a - a.min()) / (np.ptp(a) + 1e-9)
    b = (b - b.min()) / (np.ptp(b) + 1e-9)
    h, _, _ = np.histogram2d(a.ravel(), b.ravel(), bins=bins)
    p = h / h.sum()
    px = p.sum(1, keepdims=True)
    py = p.sum(0, keepdims=True)
    nz = p > 0
    mi = (p[nz] * (np.log(p[nz]) - np.log(px.repeat(bins, 1)[nz])
                   - np.log(py.repeat(bins, 0)[nz]))).sum()
    hx = -(px[px > 0] * np.log(px[px > 0])).sum()
    hy = -(py[py > 0] * np.log(py[py > 0])).sum()
    return mi / (np.sqrt(hx * hy) + 1e-9)


def write_transform_safely(tx, target: Path):
    tmp = Path(tempfile.mkdtemp()) / "t.tfm"
    sitk.WriteTransform(tx, str(tmp))
    shutil.move(str(tmp), str(target))


def load_allen():
    from brainglobe_atlasapi import BrainGlobeAtlas
    return BrainGlobeAtlas("allen_mouse_25um")


# ---------------------------------------------------------------- 方向判定
def _arrange(a50, layout):
    """a50:(AP,DV,LR)@50µm → 按 layout 排成 (z=LR, y, x)。"""
    src = {"AP": 0, "DV": 1, "LR": 2}
    perm = [src[layout[i][0]] for i in ("z", "y", "x")]
    v = np.transpose(a50, perm)
    if layout["z"][1]:
        v = v[::-1]
    if layout["y"][1]:
        v = v[:, ::-1]
    if layout["x"][1]:
        v = v[:, :, ::-1]
    return v


def _fit_window(v_tpl, v_mask, ref_zyx, step=3):
    """沿 LR 滑窗选与样本最匹配的 Allen 板块。
    v_tpl: 强度模板 (LRz, DVy, APx);v_mask: 脑掩膜(同形状, bool)。
    评分: 组织掩膜 IoU(质心平移对齐后),窗口长度尝试 1x/1.5x/2x。
    返回 (score, slab_tpl, (s0, L, y0, x0, dy, dx)) — s0 为原 a50 坐标。"""
    N, H, W = ref_zyx.shape
    ref_mask = ref_zyx > 0
    zz, ys, xs = np.nonzero(ref_mask)
    sy, sx = ys.mean(), xs.mean()
    sy_t, sx_t = int(round(H / 2 - sy)), int(round(W / 2 - sx))
    ref_mask_c = np.roll(np.roll(ref_mask, sy_t, axis=1), sx_t, axis=2)

    best = None
    for L in (N, int(N * 1.5), int(N * 2)):
        if L > v_tpl.shape[0]:
            continue
        f = N / L
        t_all = zoom(v_tpl.astype(np.float32), (f, 1, 1), order=1)
        m_all = zoom(v_mask.astype(np.float32), (f, 1, 1), order=1) > 0.5
        Lz = t_all.shape[0]
        zstep = max(1, int(round(step * f)))
        for s in range(0, max(1, Lz - N + 1), zstep):
            slab_m = m_all[s:s + N]
            if not slab_m.any():
                continue
            slab_t = t_all[s:s + N]
            dv, ap = slab_m.shape[1], slab_m.shape[2]
            y0 = max(0, (dv - H) // 2)
            x0 = max(0, (ap - W) // 2)
            out_m = np.zeros((N, H, W), dtype=bool)
            out_t = np.zeros((N, H, W), dtype=np.float32)
            hh, ww = min(H, dv), min(W, ap)
            out_m[:, :hh, :ww] = slab_m[:, y0:y0 + hh, x0:x0 + ww]
            out_t[:, :hh, :ww] = slab_t[:, y0:y0 + hh, x0:x0 + ww]
            if not out_m.any():
                continue
            _, mys, mxs = np.nonzero(out_m)
            dy = int(round(H / 2 - mys.mean()))
            dx = int(round(W / 2 - mxs.mean()))
            out_m = np.roll(np.roll(out_m, dy, axis=1), dx, axis=2)
            out_t = np.roll(np.roll(out_t, dy, axis=1), dx, axis=2)
            inter = (out_m & ref_mask_c).sum()
            union = (out_m | ref_mask_c).sum()
            iou = inter / union if union else 0.0
            if best is None or iou > best[0]:
                best = (float(iou), out_t, (int(round(s / f)), L, y0, x0, dy, dx))
    return best


def find_orientation(ref_zyx, atlas_arr, atlas_ann):
    """16 假设 × LR 滑窗,掩膜 IoU 最优者胜出。"""
    f = 25.0 / SAMPLE_UM
    a50 = zoom(atlas_arr.astype(np.float32), f, order=1)
    a50m = zoom((atlas_ann > 0).astype(np.float32), f, order=1) > 0.5
    best = None
    for xy_swap in (False, True):
        for fz in (False, True):
            for fy in (False, True):
                for fx in (False, True):
                    if not xy_swap:
                        layout = {"z": ("LR", fz), "y": ("DV", fy), "x": ("AP", fx)}
                    else:
                        layout = {"z": ("LR", fz), "y": ("AP", fy), "x": ("DV", fx)}
                    vt = _arrange(a50, layout)
                    vm = _arrange(a50m, layout)
                    score, _, _ = _fit_window(vt, vm, ref_zyx)
                    if best is None or score > best[0]:
                        best = (score, layout)
                    print(f"  {layout}  IoU={score:.4f}")
    return best


def allen_to_sample(atlas_arr, atlas_ann, layout, ref_zyx):
    """按最优窗口把 allen 模板/注释放进样本网格(质心已对齐)。
    返回 (slab_tpl, slab_ann, info)。"""
    f = 25.0 / SAMPLE_UM
    a50 = zoom(atlas_arr.astype(np.float32), f, order=1)
    a50m = zoom((atlas_ann > 0).astype(np.float32), f, order=1) > 0.5
    vt = _arrange(a50, layout)
    vm = _arrange(a50m, layout)
    score, slab_t, (s0, L, y0, x0, dy, dx) = _fit_window(vt, vm, ref_zyx, step=1)
    N = slab_t.shape[0]
    # 注释: 同窗口、同重采样、同裁剪、同平移
    ma = zoom(vm[s0:s0 + L].astype(np.float32), (N / L, 1, 1), order=1) > 0.5
    dv, ap = ma.shape[1], ma.shape[2]
    out_a = np.zeros(slab_t.shape, dtype=np.int32)
    hh, ww = min(slab_t.shape[1], dv), min(slab_t.shape[2], ap)
    out_a[:, :hh, :ww] = ma[:, y0:y0 + hh, x0:x0 + ww]
    out_a = np.roll(np.roll(out_a, dy, axis=1), dx, axis=2)
    return slab_t, out_a, {"window": [int(s0), int(L), int(y0), int(x0),
                                      int(dy), int(dx)], "iou": float(score)}


# ---------------------------------------------------------------- 配准
def register(ref_zyx, allen_tpl_zyx, labels_ann_zyx, out_dir: Path):
    """返回 (labels_zyx, tx)。固定=样本,运动=allen 模板。"""
    fixed = sitk.GetImageFromArray(ref_zyx.astype(np.float32))
    fixed.SetSpacing((SAMPLE_UM,) * 3)
    moving = sitk.GetImageFromArray(allen_tpl_zyx.astype(np.float32))
    moving.CopyInformation(fixed)

    R = sitk.ImageRegistrationMethod()
    R.SetMetricAsMattesMutualInformation(numberOfHistogramBins=64)
    R.SetMetricSamplingStrategy(R.RANDOM)
    R.SetMetricSamplingPercentage(0.3)
    R.SetOptimizerScalesFromIndexShift()
    R.SetOptimizerAsRegularStepGradientDescent(learningRate=2.0, minStep=1e-4,
                                               numberOfIterations=400,
                                               gradientMagnitudeTolerance=1e-8)
    R.SetShrinkFactorsPerLevel([4, 2, 1])
    R.SetSmoothingSigmasPerLevel([2, 1, 0])
    R.SmoothingSigmasAreSpecifiedInPhysicalUnitsOn()
    init = sitk.CenteredTransformInitializer(fixed, moving, sitk.AffineTransform(3),
                                             sitk.CenteredTransformInitializerFilter.GEOMETRY)
    R.SetInitialTransform(init)
    tx = R.Execute(fixed, moving)
    print("  仿射配准完成")

    out_dir.mkdir(parents=True, exist_ok=True)
    write_transform_safely(tx, out_dir / "transform_allen_to_sample.tfm")

    ann = sitk.GetImageFromArray(labels_ann_zyx.astype(np.int32))
    ann.CopyInformation(fixed)
    labels = sitk.Resample(ann, fixed, tx, sitk.sitkNearestNeighbor, 0, sitk.sitkUInt32)
    return sitk.GetArrayFromImage(labels), tx


# ---------------------------------------------------------------- 脑区映射
def build_region_tables(atlas):
    structures = (atlas.structures.values() if hasattr(atlas.structures, "values")
                  else atlas.structures)
    rows = []
    for s in structures:
        rows.append({
            "region_id": int(s["id"]), "acronym": str(s["acronym"]),
            "name": str(s["name"]),
            "depth": len(s["structure_id_path"]) - 2,
            "path_ids": "-".join(str(int(i)) for i in s["structure_id_path"]),
        })
    df = pd.DataFrame(rows)

    major_defs = [
        ("CTX", ["ctx", "isocortex"], "大脑皮层(新皮层)"),
        ("OLF", ["olf"], "嗅觉系统"),
        ("HP", ["hpf", "hippocampal"], "海马结构"),
        ("CNU", ["cnu", "striatum", "pal"], "大脑核团(纹状体/苍白球)"),
        ("TH", ["th"], "丘脑"),
        ("HY", ["hy"], "下丘脑"),
        ("MB", ["mb"], "中脑"),
        ("P", ["p", "pons"], "脑桥"),
        ("MY", ["my", "medulla"], "延髓"),
        ("CB", ["cb", "cerebellar"], "小脑"),
        ("CC", ["cc"], "胼胝体"),
        ("FT", ["ft", "fiber"], "其他纤维束(白质)"),
        ("VS", ["vs", "ventricle"], "脑室系统"),
        ("CTXsp", ["ctxsp"], "皮层下板"),
    ]

    # 最深优先 acronym 精确匹配键(Allen 谱系把 HPF/OLF/CTXsp 嵌套在 CTX 之下,
    # 必须从最具体分区向根遍历, 否则海马/嗅球会被误判为皮层)
    ACRONYM2MAJOR = {
        "hpf": "HP", "hip": "HP", "hp": "HP",
        "ctxsp": "CTXsp", "ctx": "CTX", "ctxpl": "CTX",
        "olf": "OLF",
        "cnu": "CNU", "str": "CNU", "pal": "CNU", "sep": "CNU",
        "acb": "CNU", "nts": "CNU",
        "th": "TH", "hy": "HY", "mb": "MB", "p": "P", "my": "MY",
        "cb": "CB", "arb": "CB",
        "cc": "CC", "ft": "FT", "vs": "VS",
    }

    def match_major(path_ids):
        ids = [int(x) for x in path_ids.split("-")]
        ids_rev = list(reversed(ids))          # 最深(最具体)优先
        for rid in ids_rev:
            row = df[df.region_id == rid]
            if row.empty:
                continue
            a = str(row.iloc[0]["acronym"]).lower()
            if a in ACRONYM2MAJOR:
                return ACRONYM2MAJOR[a]
        # 兜底: 名称包含(极少需要)
        for rid in ids_rev:
            row = df[df.region_id == rid]
            if row.empty:
                continue
            n = str(row.iloc[0]["name"]).lower()
            for code, keys, _ in major_defs:
                if any(len(k) > 3 and k in n for k in keys):
                    return code
        return None

    df["major"] = df.path_ids.map(match_major)
    major_names = pd.DataFrame(
        [{"major": code, "major_zh": zh} for code, _, zh in major_defs])
    REF.mkdir(parents=True, exist_ok=True)
    df.to_parquet(REF / "region_names.parquet", index=False)
    major_names.to_parquet(REF / "major_regions.parquet", index=False)
    return df


# ---------------------------------------------------------------- QC
def qc_overlays(ref_zyx, labels_zyx, out_dir: Path, n=10):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from skimage import measure

    out_dir.mkdir(parents=True, exist_ok=True)
    N = ref_zyx.shape[0]
    sel = np.unique(np.linspace(0, N - 1, n).astype(int))
    for i in sel:
        ref = ref_zyx[i]
        lab = labels_zyx[i]
        fig, ax = plt.subplots(figsize=(4.5, 7))
        v = np.percentile(ref[ref > 0], 99) if (ref > 0).any() else 1
        ax.imshow(np.clip(ref / (v + 1e-9), 0, 1), cmap="gray")
        for e in measure.find_contours((lab > 0).astype(float), 0.5):
            ax.plot(e[:, 1], e[:, 0], color="#00ffcc", lw=0.5, alpha=0.8)
        ax.set_title(f"section {i}")
        ax.axis("off")
        fig.savefig(out_dir / f"qc_s{i:03d}.png", dpi=100, bbox_inches="tight")
        plt.close(fig)


def qc_orientation(ref_zyx, allen_r, out_dir: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out_dir.mkdir(parents=True, exist_ok=True)
    k = ref_zyx.shape[0] // 2
    fig, axes = plt.subplots(1, 2, figsize=(7, 7))
    for ax, img, t in zip(axes, [ref_zyx[k], allen_r[k]],
                          ["sample TIC", "allen template"]):
        v = np.percentile(img[img > 0], 99) if (img > 0).any() else 1
        ax.imshow(np.clip(img / (v + 1e-9), 0, 1), cmap="gray")
        ax.set_title(t)
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(out_dir / "qc_orientation.png", dpi=110, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- 主流程
def main():
    sample = sys.argv[1]
    omic = sys.argv[2] if len(sys.argv) > 2 else "lipid"
    sample_dir = PROC / sample / omic
    ref_path = sample_dir / "reference_tic.nii.gz"
    assert ref_path.exists(), f"缺少 {ref_path}, 先运行 rebuild_volumes.py"

    print("加载 Allen 图谱…")
    atlas = load_allen()
    build_region_tables(atlas)
    ann = atlas.annotation
    tpl = atlas.template

    ref_img = nib.load(ref_path)
    ref_xyz = np.asarray(ref_img.dataobj, dtype=np.float32)
    ref_zyx = np.transpose(ref_xyz, (2, 1, 0))
    print("样本参考体积:", ref_zyx.shape)

    print("方向判定…")
    score, layout = find_orientation(ref_zyx, tpl, ann)
    print(f"最优方向: {layout} (IoU={score:.4f})")
    (sample_dir / "orientation.json").write_text(
        json.dumps({"layout": layout, "iou": float(score)}, ensure_ascii=False),
        encoding="utf-8")

    tpl_r, ann_r, win_info = allen_to_sample(tpl.astype(np.float32), ann, layout,
                                             ref_zyx)
    ann_r = np.rint(ann_r).astype(np.int32)
    qc_dir = sample_dir / "qc"
    qc_orientation(ref_zyx, tpl_r, qc_dir)

    print("配准…")
    labels_zyx, tx = register(ref_zyx, tpl_r, ann_r, sample_dir)
    geometry = json.loads((sample_dir / "geometry.json").read_text(encoding="utf-8"))
    np.savez_compressed(sample_dir / "labels_sections.npz",
                        labels=labels_zyx.astype(np.uint32),
                        section_order=np.array(geometry["section_order"]))

    # 每切片 AP 位置(µm, 50µm 网格): 逆变换样本切片中心 → tpl_r 索引 → a50 索引
    N, H, W = ref_zyx.shape
    s0, L, y0, x0, dy, dx = win_info["window"]
    fixed = sitk.GetImageFromArray(ref_zyx.astype(np.float32))
    fixed.SetSpacing((SAMPLE_UM,) * 3)
    inv = tx.GetInverse()
    ap_axis = "x" if layout["x"][0] == "AP" else "y"
    f50 = 25.0 / SAMPLE_UM
    ap_len = int(round(tpl.shape[0] * f50))  # a50 的 AP 轴长度
    ap_um = []
    for k in range(N):
        phys = fixed.TransformIndexToPhysicalPoint([W // 2, H // 2, k])
        p = inv.TransformPoint(phys)
        cont = fixed.TransformPhysicalPointToContinuousIndex(p)
        if ap_axis == "x":
            v_pre = cont[0] - dx + x0
            ap_flip_eff = layout["x"][1]
        else:
            v_pre = cont[1] - dy + y0
            ap_flip_eff = layout["y"][1]
        i_ap = (ap_len - 1 - v_pre) if ap_flip_eff else v_pre
        ap_um.append(float(i_ap) * SAMPLE_UM)
    (sample_dir / "section_ap.json").write_text(
        json.dumps({"section_order": geometry["section_order"], "ap_um": ap_um,
                    "layout": layout, "window": win_info["window"],
                    "iou": win_info["iou"]},
                   ensure_ascii=False), encoding="utf-8")

    print("QC 图…")
    qc_overlays(ref_zyx, labels_zyx, qc_dir)
    print("完成:", sample_dir)


if __name__ == "__main__":
    main()
