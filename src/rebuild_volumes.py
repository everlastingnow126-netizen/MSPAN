# -*- coding: utf-8 -*-
"""
P2 三维重建/数据整理:
把 MetaVision3D 逐像素 CSV 转为紧凑 Parquet,并生成
- 每样本每 omic 的 TIC(总离子流)参考体积 NIfTI(供 Allen CCF 配准)
- 几何信息 JSON(切片顺序、每切片原点/尺寸、物质清单)

坐标处理:每个切片的 (x,y) 是独立的样本台坐标(50µm 光栅,含小数相位)。
对每个切片按其包围盒角点(min x, min y)归一化到画布原点:
  cx = round((x - x0_sec)/50), cy = round((y - y0_sec)/50)
z 维按 tissue_id 升序。物理体素 xy=50µm, z=50µm(切片间隔)。

用法:
  python src/rebuild_volumes.py wt2 lipid
  python src/rebuild_volumes.py wt2            # 该样本全部 omic
"""
import json
import sys
from pathlib import Path

import nibabel as nib
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"

PIXEL_UM = 50.0
Z_STEP_UM = 50.0
GROUP_DISEASE = {
    "wt": "WT (C57BL/6J 野生型) #1",
    "wt2": "WT (C57BL/6J 野生型) #2",
    "5x": "5xFAD (阿尔茨海默病模型)",
    "gaa": "Gaa-/- (庞贝病模型)",
}
META_COLS = ["Unnamed: 0", "spotId", "spot_id", "tissue_id", "x", "y", "z",
             "Date", "slide_id", "sample_id"]


def find_csv(sample: str, omic: str):
    hits = list(RAW.rglob(f"3d_brain_{sample}_pbp_{omic}_preprocessed.csv"))
    if not hits:
        hits = list(RAW.rglob(f"*{sample}*pbp*{omic}*.csv"))
    return hits[0] if hits else None


def find_shell(sample: str):
    hits = list(RAW.rglob(f"{sample}_shell.csv")) + list(RAW.rglob(f"*{sample}*shell*.csv"))
    return hits[0] if hits else None


def compound_columns(path: Path):
    header = pd.read_csv(path, nrows=0)
    cols = header.columns.tolist()
    start = 0
    for i, c in enumerate(cols):
        if c in META_COLS or c.startswith("Unnamed:"):
            start = i + 1
        else:
            break
    return cols[start:]


def scan_layout(path: Path):
    """扫描 (tissue_id,x,y):切片顺序、每切片包围盒、全局画布尺寸。"""
    tids, xs, ys = [], [], []
    for chunk in pd.read_csv(path, usecols=["tissue_id", "x", "y"], chunksize=2_000_000):
        tids.append(chunk["tissue_id"])
        xs.append(chunk["x"]); ys.append(chunk["y"])
    t = pd.concat(tids); x = pd.concat(xs); y = pd.concat(ys)
    order = sorted(t.unique().tolist())
    g = pd.DataFrame({"t": t.values, "x": x.values, "y": y.values}).groupby("t")
    boxes = {}
    for tid, sub in g:
        boxes[int(tid)] = (float(sub.x.min()), float(sub.x.max()),
                           float(sub.y.min()), float(sub.y.max()))
    # 画布:最大切片跨度(50µm 网格)
    nx = max(int(round((v[1] - v[0]) / PIXEL_UM)) + 1 for v in boxes.values())
    ny = max(int(round((v[3] - v[2]) / PIXEL_UM)) + 1 for v in boxes.values())
    return order, boxes, nx + 6, ny + 6


def convert(path: Path, shell_path, out_parquet: Path, geometry: dict):
    """pbp CSV → Parquet(tissue_ord, cx, cy, tic, 物质列 float32)。"""
    compounds = geometry["compounds"]
    boxes = {int(k): v for k, v in geometry["boxes"].items()}
    order = geometry["section_order"]
    tord = {t: i for i, t in enumerate(order)}
    H, W = geometry["H"], geometry["W"]

    bad = set()
    if shell_path:
        for chunk in pd.read_csv(shell_path, usecols=["tissue_id", "x", "y", "shell"],
                                 chunksize=2_000_000):
            b = chunk[chunk["shell"] == 1]
            for tid, x, y in zip(b["tissue_id"], b["x"], b["y"]):
                bad.add((int(tid), float(x), float(y)))
        print(f"  shell 掩膜: {len(bad):,} 个离体像素将被剔除")

    schema = pa.schema([
        ("tissue_ord", pa.uint16()), ("cx", pa.uint16()), ("cy", pa.uint16()),
        ("tic", pa.float32()),
    ] + [(c, pa.float32()) for c in compounds])

    writer = None
    n_out, n_drop = 0, 0
    tic_vol = np.zeros((len(order), H, W), dtype=np.float64)
    meta_chunk = pd.read_csv(path, usecols=["tissue_id", "x", "y"] +
                             compounds, chunksize=200_000)
    for chunk in meta_chunk:
        tvals = chunk["tissue_id"].to_numpy()
        xvals = chunk["x"].to_numpy()
        yvals = chunk["y"].to_numpy()
        # 每切片归一化(向量化:按行映射)
        x0 = np.array([boxes[int(t)][0] for t in tvals])
        y0 = np.array([boxes[int(t)][2] for t in tvals])
        cx = np.rint((xvals - x0) / PIXEL_UM).astype(np.int64)
        cy = np.rint((yvals - y0) / PIXEL_UM).astype(np.int64)
        toff = np.array([tord[int(t)] for t in tvals], dtype=np.int64)
        if bad:
            keep = ~np.array([(int(t), float(x), float(y)) in bad
                              for t, x, y in zip(tvals, xvals, yvals)])
            toff, cx, cy, chunk = toff[keep], cx[keep], cy[keep], chunk[keep]
            tvals = tvals[keep]
            n_drop += int((~keep).sum())
        if len(chunk) == 0:
            continue
        inb = (cx >= 0) & (cx < H) & (cy >= 0) & (cy < W)
        if not inb.all():
            toff, cx, cy = toff[inb], cx[inb], cy[inb]
            chunk = chunk[inb]
        tic = np.zeros(len(chunk), dtype=np.float32)
        arrays = {"tissue_ord": pa.array(toff.astype(np.uint16)),
                  "cx": pa.array(cx.astype(np.uint16)),
                  "cy": pa.array(cy.astype(np.uint16)),
                  "tic": None}
        for c in compounds:
            v = chunk[c].to_numpy(dtype=np.float32, na_value=0.0)
            tic += v
            arrays[c] = pa.array(v)
        arrays["tic"] = pa.array(tic)
        table = pa.table(arrays, schema=schema)
        if writer is None:
            writer = pq.ParquetWriter(out_parquet, schema)
        writer.write_table(table)
        n_out += len(chunk)
        np.add.at(tic_vol, (toff, cx, cy), tic)
    if writer:
        writer.close()
    geometry.update({"n_pixels_out": int(n_out), "n_pixels_dropped": int(n_drop)})
    return tic_vol


def save_nii(vol_zyx: np.ndarray, out_path: Path, z_step_um: float = Z_STEP_UM,
             xy_um: float = PIXEL_UM):
    img_arr = np.transpose(vol_zyx, (2, 1, 0)).astype(np.float32)
    affine = np.diag([xy_um, xy_um, z_step_um, 1.0]).astype(np.float64)
    nib.save(nib.Nifti1Image(img_arr, affine=affine), str(out_path))


def main():
    sample = sys.argv[1] if len(sys.argv) > 1 else "wt2"
    omics = sys.argv[2:] or ["lipid", "sm"]

    for omic in omics:
        path = find_csv(sample, omic)
        if path is None:
            print(f"[{sample}/{omic}] 未找到 pbp CSV, 跳过")
            continue
        print(f"[{sample}/{omic}] {path.name} ({path.stat().st_size/1e6:.0f}MB)")

        out_dir = PROC / sample / omic
        out_dir.mkdir(parents=True, exist_ok=True)
        geom_path = out_dir / "geometry.json"
        parquet_path = out_dir / "pixels.parquet"

        if geom_path.exists():
            geometry = json.loads(geom_path.read_text(encoding="utf-8"))
            print("  使用缓存几何信息")
        else:
            order, boxes, H, W = scan_layout(path)
            geometry = {
                "sample": sample, "omic": omic,
                "disease": GROUP_DISEASE.get(sample, sample),
                "section_order": [int(t) for t in order],
                "boxes": {str(k): v for k, v in boxes.items()},
                "H": int(H), "W": int(W),
                "compounds": compound_columns(path),
            }
            print(f"  切片 {len(order)}, 画布 H={H} W={W}, 物质 {len(geometry['compounds'])}")

        if parquet_path.exists():
            print("  Parquet 已存在, 跳过转换")
        else:
            shell = find_shell(sample)
            tic = convert(path, shell, parquet_path, geometry)
            geom_path.write_text(json.dumps(geometry, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
            log_vol = np.log1p(tic)
            save_nii(log_vol, out_dir / "reference_tic.nii.gz")
            print(f"  输出 {parquet_path.name} "
                  f"({parquet_path.stat().st_size/1e6:.0f}MB), 参考体积 "
                  f"reference_tic.nii.gz, 像素 {geometry['n_pixels_out']:,}")

    print("完成")


if __name__ == "__main__":
    main()
