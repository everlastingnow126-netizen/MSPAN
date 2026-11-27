# -*- coding: utf-8 -*-
"""
解析《A metabolome atlas of the aging mouse brain》(Ding et al., Nat Commun 2021,
PMC8519999) 补充材料 MOESM6: 860 代谢物 × 10 脑区 × 4 年龄段 × 2 性别 的
定量浓度矩阵 (ng/g fresh weight), 聚合为 tidy 长表。

来源: Europe PMC supplementaryFiles 接口下载的 supplementary.zip (本网络可达,
Metabolomics Workbench 原始库不可达)。

输出: data/processed/db/aging_brain.parquet
  列: metabolite, metabolite_id, region_full, major, age, sex, conc_mean, n
"""
import io
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SUPP = ROOT / "data" / "ref" / "aging_brain" / "supplementary.zip"
OUT = ROOT / "data" / "processed" / "db" / "aging_brain.parquet"

XLSX = "41467_2021_26310_MOESM6_ESM.xlsx"
META_ROWS = {"species": 1, "organ": 2, "region": 3, "age": 4, "gender": 5}

REGION2MAJOR = {
    "Basal ganglia": "CNU",
    "Cerebellum": "CB",
    "Cerebral cortex": "CTX",
    "Hippocampus": "HP",
    "Hypothalamus": "HY",
    "Medulla": "MY",
    "Midbrain": "MB",
    "Olfactory bulb": "OLF",
    "Pons": "P",
    "Thalamus": "TH",
}
AGE_ZH = {
    "3 weeks": "3 周(幼年)",
    "16 weeks": "16 周(青年)",
    "59 weeks": "59 周(中年)",
    "92 weeks": "92 周(老年)",
}
SEX_ZH = {"Female": "雌性", "Male": "雄性"}


def main():
    assert SUPP.exists(), f"缺少 {SUPP}, 先运行 Europe PMC supplementaryFiles 下载"
    z = zipfile.ZipFile(SUPP)
    raw = pd.read_excel(io.BytesIO(z.read(XLSX)), sheet_name="Sheet 1", header=None)
    print("原始矩阵:", raw.shape)

    # 源表列布局: 0=#编号, 1=Annotation(代谢名), 2=定量方法, 3 起=样本浓度
    sample_cols = raw.columns[3:]
    region_row = raw.iloc[META_ROWS["region"], 2:]
    age_row = raw.iloc[META_ROWS["age"], 2:]
    sex_row = raw.iloc[META_ROWS["gender"], 2:]

    # 代谢物行 = 第 8 行起; 代谢名在第 1 列(Annotation), 第 0 列是 # 编号
    meta_block = raw.iloc[8:, :].copy()
    meta_block[1] = meta_block[1].astype(str).str.strip().str.rstrip(";")
    meta_block[0] = meta_block[0].astype(str).str.strip()
    metabolites = meta_block[1].tolist()
    metab_ids = meta_block[0].tolist()
    print(f"代谢物 {len(metabolites)}, 样本 {len(sample_cols)}")

    # 展开为 tidy
    frames = []
    for col in sample_cols:
        region = region_row.get(col)
        age = age_row.get(col)
        sex = sex_row.get(col)
        if region is None or region == "Region" or region not in REGION2MAJOR:
            continue
        vals = pd.to_numeric(meta_block[col], errors="coerce")
        d = pd.DataFrame({
            "metabolite": metabolites,
            "metabolite_id": metab_ids,
            "conc": vals.to_numpy(),
        })
        d = d.dropna()
        d["region_full"] = region
        d["major"] = REGION2MAJOR[region]
        d["age"] = age
        d["sex"] = sex
        d["sample"] = str(raw.iloc[0].get(col, col))
        frames.append(d)
    tidy = pd.concat(frames, ignore_index=True)
    print("tidy 行数:", len(tidy))

    # 聚合: (代谢物, 脑区, 年龄, 性别) → 浓度均值
    agg = (tidy.groupby(["metabolite", "metabolite_id", "region_full", "major",
                         "age", "sex"], as_index=False)
                .agg(conc_mean=("conc", "mean"), sd=("conc", "std"),
                     n=("conc", "size")))
    agg.to_parquet(OUT, index=False)
    print(f"输出 {OUT}: {len(agg):,} 行, "
          f"代谢物 {agg.metabolite.nunique()}, "
          f"组合 {agg.groupby(['age','sex']).ngroups} 个 (年龄×性别)")

    # 抽查: 皮层 vs 小脑, 3 weeks, GABA? 用乳酸校验
    chk = agg[(agg.metabolite.str.contains("Lactic acid", case=False, na=False))
              & (agg.age == "3 weeks")]
    print(chk[["metabolite", "region_full", "conc_mean"]].head(10).to_string(
        index=False))


if __name__ == "__main__":
    main()
