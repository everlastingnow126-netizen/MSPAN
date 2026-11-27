# -*- coding: utf-8 -*-
"""
P4 聚合入库(单遍流式):
逐行组读取 pixels.parquet,一次性算出全部物质在
  (层面=矢状切片, 脑区[大区/细分])
上的 sum/positive 计数,再派生冠状 AP 分箱,写出:
  data/processed/db/region_stats_{sample}.parquet

用法:
  python src/aggregate.py wt2 lipid
  python src/aggregate.py wt2            # 该样本全部 omic
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
REF = ROOT / "data" / "ref"

N_AP_BINS = 12
MIN_PIXELS = 20
BLOCK = 150  # 每批读多少个物质列


def clean_name(c: str) -> str:
    import re
    s = str(c).strip()
    s = re.sub(r"_\d+$", "", s)              # 去掉 _1 后缀
    s = re.sub(r"\.+$", "", s)
    m = re.match(r"^(.*?)\.*(\d+)\.(\d+)$", s)   # LPA.18.1 / LPA..20.4 → LPA 18:1
    if m and m.group(1).strip(". "):
        base = re.sub(r"\.+", " ", m.group(1)).strip()
        return f"{base} {m.group(2)}:{m.group(3)}"
    s = s.replace(".", " ").strip()
    s = re.sub(r"\s+", " ", s)
    return s


def build_luts(labels: np.ndarray, id2major: dict, major_codes: list):
    """构造像素→聚合槽位的查找表。
    major 槽位: sec*(nmaj+1) + mslot  (mslot=-1 视为无效)
    fine  槽位: fine_lut[sec, rid] → 槽位(-1 无效), 仅保留像素数>=MIN_PIXELS 的组合
    返回: fine_lut, major_lut (N,rid_max+1 的 major 槽位表也向量化)
    """
    N = labels.shape[0]
    rid_max = int(labels.max(initial=0))
    nmaj = len(major_codes)
    major_slot = {m: i for i, m in enumerate(major_codes)}

    major_lut = np.full((N, rid_max + 1), -1, dtype=np.int32)
    for rid, m in id2major.items():
        if m and rid <= rid_max:
            major_lut[:, rid] = major_slot[m]

    # 统计每个 (sec, rid) 的像素数
    sec_of = np.repeat(np.arange(N), labels.shape[1] * labels.shape[2])
    flat = labels.reshape(N, -1)
    fine_lut = np.full((N, rid_max + 1), -1, dtype=np.int32)
    fine_counts = {}
    for sec in range(N):
        u, c = np.unique(flat[sec], return_counts=True)
        for rid, cnt in zip(u.tolist(), c.tolist()):
            if rid > 0 and cnt >= MIN_PIXELS:
                fine_lut[sec, rid] = 0  # 先占位,槽位稍后统一编号
                fine_counts[(sec, int(rid))] = int(cnt)
    pairs = sorted(fine_counts.keys())
    fine_slot = {p: i for i, p in enumerate(pairs)}
    for (sec, rid), slot in fine_slot.items():
        fine_lut[sec, rid] = slot
    K_fine = len(pairs)
    return major_lut, fine_lut, K_fine, pairs, fine_counts, nmaj


def aggregate(sample: str, omic: str):
    sample_dir = PROC / sample / omic
    geometry = json.loads((sample_dir / "geometry.json").read_text(encoding="utf-8"))
    ap_file = sample_dir / "section_ap.json"
    if not ap_file.exists():
        alt = sorted((PROC / sample).glob("*/section_ap.json"))
        ap_file = alt[0]
    ap_info = json.loads(ap_file.read_text(encoding="utf-8"))
    lab_file = sample_dir / "labels_sections.npz"
    if not lab_file.exists():
        alt = sorted((PROC / sample).glob("*/labels_sections.npz"))
        lab_file = alt[0]
    z = np.load(lab_file)
    labels, section_order = z["labels"], z["section_order"].tolist()
    region_names = pd.read_parquet(REF / "region_names.parquet")
    id2major = {int(r.region_id): (r.major if isinstance(r.major, str) else None)
                for _, r in region_names.iterrows()}
    name_by_id = {int(r.region_id): (r.acronym, r.name) for _, r in region_names.iterrows()}

    major_codes = sorted({m for m in id2major.values() if m})
    major_lut, fine_lut, K_fine, pairs, fine_counts, nmaj = build_luts(
        labels, id2major, major_codes)
    N = len(section_order)
    K_major = N * (nmaj + 1)
    compounds = geometry["compounds"]
    print(f"[{sample}/{omic}] 物质 {len(compounds)}, 大区槽 {K_major}, "
          f"细分槽 {K_fine}, 行组 {pq.ParquetFile(sample_dir/'pixels.parquet').num_row_groups}")

    sumsM = np.zeros((len(compounds), K_major), dtype=np.float64)
    posM = np.zeros((len(compounds), K_major), dtype=np.float32)
    cntM = np.zeros(K_major, dtype=np.int64)          # 与物质无关
    sumsF = np.zeros((len(compounds), K_fine), dtype=np.float64)
    posF = np.zeros((len(compounds), K_fine), dtype=np.float32)
    cntF = np.zeros(K_fine, dtype=np.int64)

    pf = pq.ParquetFile(sample_dir / "pixels.parquet")
    for rg in range(pf.num_row_groups):
        tbl = pf.read_row_group(rg, columns=["tissue_ord", "cx", "cy"])
        toff = tbl["tissue_ord"].to_numpy().astype(np.int64)
        cx = tbl["cx"].to_numpy()
        cy = tbl["cy"].to_numpy()
        lab = labels[toff, cx, cy]
        mslot = major_lut[toff, lab]
        fslot = fine_lut[toff, lab]

        mkey = np.where(mslot >= 0, toff * (nmaj + 1) + mslot, -1)
        mvalid = mkey >= 0
        mk = mkey[mvalid]
        cntM += np.bincount(mk, minlength=K_major)
        fvalid = fslot >= 0
        fk = fslot[fvalid]
        cntF += np.bincount(fk, minlength=K_fine)

        compound_cols = [c for c in pf.schema_arrow.names
                         if c not in ("tissue_ord", "cx", "cy", "tic")]
        for s in range(0, len(compound_cols), BLOCK):
            block = compound_cols[s:s + BLOCK]
            tb = pf.read_row_group(rg, columns=block)
            for bi, c in enumerate(block):
                vals = tb[c].to_numpy(zero_copy_only=False).astype(np.float64)
                v = vals[mvalid]
                sumsM[s + bi] += np.bincount(mk, weights=v, minlength=K_major)
                posM[s + bi] += np.bincount(mk, weights=(v > 0).astype(np.float32),
                                            minlength=K_major)
                v = vals[fvalid]
                sumsF[s + bi] += np.bincount(fk, weights=v, minlength=K_fine)
                posF[s + bi] += np.bincount(fk, weights=(v > 0).astype(np.float32),
                                            minlength=K_fine)
        print(f"  行组 {rg + 1}/{pf.num_row_groups}")

    # ---- 组装长表
    ap_arr = np.array(ap_info["ap_um"])
    edges = np.linspace(np.nanmin(ap_arr), np.nanmax(ap_arr) + 1e-6, N_AP_BINS + 1)
    ap_bin = np.clip(np.digitize(ap_arr, edges) - 1, 0, N_AP_BINS - 1)

    rows = []
    ci_major = np.nonzero(cntM >= MIN_PIXELS)[0]
    nz_s, nz_c = np.nonzero(sumsM[:, ci_major] != 0)
    for ci, k in zip(ci_major[nz_c], ci_major[nz_c]):
        pass  # 占位(保持可读,下面直接向量化)

    # major 向量化展开
    comp_idx, slots = np.nonzero((cntM[None, :] >= MIN_PIXELS) & (sumsM != 0))
    n_arr = cntM[slots]
    mean_arr = sumsM[comp_idx, slots] / n_arr
    pos_arr = posM[comp_idx, slots] / n_arr
    sec_arr = slots // (nmaj + 1)
    ms_arr = slots % (nmaj + 1)
    dfm = pd.DataFrame({
        "sample": sample, "omic": omic,
        "compound_raw": [compounds[i] for i in comp_idx],
        "compound": [clean_name(compounds[i]) for i in comp_idx],
        "region_level": "major",
        "region_key": [major_codes[m] for m in ms_arr],
        "region_label": [major_codes[m] for m in ms_arr],
        "tissue_id": [section_order[s] for s in sec_arr],
        "section_ord": sec_arr,
        "ap_um": ap_arr[sec_arr],
        "ap_bin": ap_bin[sec_arr],
        "n_pixels": n_arr,
        "mean": mean_arr,
        "pos_rate": pos_arr,
    })
    rows.append(dfm)

    # fine 向量化展开
    comp_idx, slots = np.nonzero((cntF[None, :] >= MIN_PIXELS) & (sumsF != 0))
    if len(comp_idx):
        n_arr = cntF[slots]
        mean_arr = sumsF[comp_idx, slots] / n_arr
        pos_arr = posF[comp_idx, slots] / n_arr
        sec_rid = [pairs[s] for s in slots]
        sec_arr = np.array([p[0] for p in sec_rid])
        rid_arr = np.array([p[1] for p in sec_rid])
        dff = pd.DataFrame({
            "sample": sample, "omic": omic,
            "compound_raw": [compounds[i] for i in comp_idx],
            "compound": [clean_name(compounds[i]) for i in comp_idx],
            "region_level": "fine",
            "region_key": rid_arr,
            "region_label": [name_by_id.get(int(r), ("?", "?"))[0] for r in rid_arr],
            "tissue_id": [section_order[s] for s in sec_arr],
            "section_ord": sec_arr,
            "ap_um": ap_arr[sec_arr],
            "ap_bin": ap_bin[sec_arr],
            "n_pixels": n_arr,
            "mean": mean_arr,
            "pos_rate": pos_arr,
        })
        rows.append(dff)

    df = pd.concat(rows, ignore_index=True)
    df["region_key"] = df["region_key"].astype(str)
    df["region_label"] = df["region_label"].astype(str)

    out_dir = PROC / "db"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"region_stats_{sample}.parquet"
    n_this = len(df)
    # 同一样本不同 omic 逐次运行时合并,避免互相覆盖
    if out.exists():
        old = pd.read_parquet(out)
        old = old[old.omic != omic]
        df = pd.concat([old, df], ignore_index=True)
    df.sort_values(["compound_raw", "region_level", "section_ord"], inplace=True)
    df.to_parquet(out, index=False)
    print(f"输出 {out} 共 {len(df):,} 行 (本次 {omic}: {n_this:,})")


def main():
    sample = sys.argv[1]
    omics = sys.argv[2:] or ["lipid", "sm"]
    for omic in omics:
        if (PROC / sample / omic / "pixels.parquet").exists():
            aggregate(sample, omic)
        else:
            print(f"[{sample}/{omic}] 无 pixels.parquet, 跳过")


if __name__ == "__main__":
    main()
