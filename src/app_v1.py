# -*- coding: utf-8 -*-
"""
【存档】v1 最初版本网页界面(2026-11-01 首次交付形态):
  静态多图网格(矢状层面热图 + 脑区×层面矩阵)+ 排名/疾病对比/数据表/MBSMA 五个标签页。
  无交互层面滑块、无真冠状面、无 METASPACE —— 这些是后来迭代加入的。

运行(端口 8767, 不与现版本 8766 冲突):
  .venv/Scripts/streamlit run src/app_v1.py --server.port 8767

与原始代码的差异(均为当时数据模型变化后必须的最小适配, 其余逐行保留原样):
  [适配1] row.name -> row["name"]           (pandas Series.name 是行索引, 原版即有此 bug)
  [适配2] 冠状矩阵/疾病对比改由 atlas 空间聚合得到 (原版依赖 region_stats 中的
          "coronal" 伪行, 现聚合脚本已不再生成该行)
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
import query_engine as qe  # noqa: E402
import render as rd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
TMP = PROC / "tmp"
TMP.mkdir(exist_ok=True, parents=True)

st.set_page_config(page_title="小鼠脑代谢物分布查询 v1", layout="wide")
st.title("🐭 小鼠脑空间代谢分布查询系统")
st.caption("【v1 存档版】数据源: MetaVision3D (WT/5xFAD阿尔茨海默/Gaa-/-庞贝病, "
           "矢状MALDI-MSI) · 脑区: Allen CCF · 跨库对照: MBSMA")

with st.sidebar:
    st.header("查询设置")
    stats = qe.load_stats()
    mb = qe.load_mbsma()
    if stats.empty:
        st.error("尚未构建数据库: 请先运行 data/src 各构建脚本 (见 README)。")
        st.stop()

    samples = st.multiselect("样本(疾病组)", ["wt", "wt2", "5x", "gaa"],
                             default=["wt", "5x"],
                             format_func=lambda s: qe.SAMPLE_LABEL.get(s, s))
    omics = st.multiselect("组学", ["lipid", "sm"], default=["lipid", "sm"],
                           format_func=lambda o: qe.OMIC_LABEL.get(o, o))
    level = st.radio("脑区粒度", ["major", "fine"],
                     format_func=lambda x: "主要脑区 (推荐)" if x == "major"
                     else "Allen 细分脑区")
    top_n = st.slider("排名 Top N", 5, 30, 12)

query = st.text_input("🔍 输入物质名称 / HMDB / KEGG / mz",
                      placeholder="例如: LPA 18:1、ATP、HMDB0011747、C03557、126.03")
cand = qe.search(query) if query else pd.DataFrame()

if query and cand.empty:
    st.warning("未找到匹配物质,换个关键词试试(支持物质名片段、HMDB/KEGG 编号、mz 前缀)。")
    st.stop()
if cand.empty:
    st.info("👆 输入物质名开始查询。也可以先看下面的数据库概览。")
    cat = qe.mv3d_catalog()
    if not cat.empty:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("物质数(去重)", cat.compound.nunique())
        c2.metric("样本", cat["sample"].nunique())
        c3.metric("组学", cat.omic.nunique())
        c4.metric("MBSMA 条目", 0 if mb.empty else mb.metabolites.nunique())
        st.dataframe(cat, height=300)
    st.stop()

pick = st.selectbox("选择物质", cand.apply(
    lambda r: f"[{r.source}] {r['name']}  ({r.detail})", axis=1).tolist(),
    index=0)
row = cand.iloc[cand.index.tolist().index(
    [i for i, v in enumerate(
        cand.apply(lambda r: f"[{r.source}] {r['name']}  ({r.detail})", axis=1))
        if v == pick][0])]  # [适配1] 原版为 row.name

st.success(f"匹配: [{row.source}] {row.matched}")

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["🗺️ 层面分布热图", "📊 脑区排名", "🧪 疾病对比", "📋 数据表", "🔁 MBSMA 对照"])

if row.source == "MetaVision3D":
    compound = row["name"]  # [适配1] 原版为 row.name
    samples_sel = samples or None
    omics_sel = omics or None
    sel = qe.query_mv3d(compound, samples=samples_sel, omics=omics_sel,
                        region_level="all")
    if sel.empty:
        st.error("该物质暂无聚合数据。")
        st.stop()

    with tab1:
        st.subheader(f"{compound} · 层面强度热图(脑区边界为青色)")
        for (sample, omic), g in sel[sel.region_level == "major"].groupby(
                ["sample", "omic"]):
            secs = sorted(g.section_ord.unique())
            if not secs:
                continue
            picks = [secs[i] for i in np.linspace(
                0, len(secs) - 1, min(8, len(secs))).astype(int)]
            png = TMP / f"s_{sample}_{omic}.png"
            rd.section_montage(sample, omic, g.compound_raw.iloc[0], compound,
                               sorted(set(picks)), png)
            st.image(str(png), caption=f"{qe.SAMPLE_LABEL.get(sample, sample)} · "
                                       f"{qe.OMIC_LABEL.get(omic, omic)}")
            # [适配2] 原版: rd.level_region_matrix_chart(sel, sample, png)
            cstats = rd.coronal_stats(sample, omic, g.compound_raw.iloc[0])
            png_m = TMP / f"m_{sample}.png"
            if rd.level_region_matrix_chart(cstats, sample, png_m):
                st.image(str(png_m), caption="脑区 × 冠状层面 强度矩阵")

    with tab2:
        st.subheader("各疾病组脑区强度排名")
        rank = qe.region_ranking(sel, top_n=top_n)
        if rank.empty:
            st.info("无排名数据")
        else:
            for sample in rank["sample"].unique():
                d = rank[rank["sample"] == sample]
                st.markdown(f"**{qe.SAMPLE_LABEL.get(sample, sample)}**")
                st.dataframe(
                    d[["rank", "region_label", "mean", "pos_rate", "n_pixels",
                       "tissue_id", "omic"]].rename(columns={
                           "region_label": "脑区", "mean": "平均强度",
                           "pos_rate": "阳性率", "n_pixels": "像素数",
                           "tissue_id": "切片", "omic": "组学", "rank": "名次"}),
                    height=320)

    with tab3:
        st.subheader("疾病 vs WT · log2 倍数变化")
        # [适配2] 原版: qe.disease_comparison(sel, level_type="coronal")
        cframes = []
        for (sample, omic), g in sel[sel.region_level == "major"].groupby(
                ["sample", "omic"]):
            cframes.append(rd.coronal_stats(sample, omic,
                                            g.compound_raw.iloc[0]))
        cstats_all = pd.concat(cframes, ignore_index=True) if cframes \
            else pd.DataFrame()
        comp = qe.disease_comparison_atlas(cstats_all)
        if comp.empty:
            st.info("需要同时选择 WT 与疾病样本才有对比。")
        else:
            rd.comparison_chart(comp, TMP / "cmp.png")
            st.image(str(TMP / "cmp.png"))
            st.dataframe(comp.rename(columns={
                "region_key": "脑区", "ap_bin": "冠状分箱", "disease": "疾病组",
                "mean_disease": "疾病均值", "mean_wt": "WT 均值",
                "fold_change": "倍数", "log2fc": "log2倍数"}))

    with tab4:
        st.subheader("明细数据(可下载)")
        d1 = sel[sel.region_level == "coronal"] if "coronal" in set(
            sel.region_level) else sel[sel.region_level == "major"]
        d2 = sel[sel.region_level.isin(["major", "fine"])]
        st.markdown("**层面 × 脑区**")
        st.dataframe(d1, height=280)
        st.download_button("下载 CSV", d1.to_csv(index=False).encode("utf-8-sig"),
                           f"{compound}_coronal.csv", "text/csv")
        st.markdown("**矢状切片 × 脑区**")
        st.dataframe(d2, height=280)
        st.download_button("下载 矢状CSV", d2.to_csv(index=False).encode("utf-8-sig"),
                           f"{compound}_sagittal.csv", "text/csv")

    with tab5:
        st.subheader("MBSMA 跨库对照 (清醒/麻醉状态, 11 脑区)")
        x = qe.cross_match(compound)
        if x.empty:
            m = qe.mbsma_lookup(compound)
            if m.empty:
                st.info("MBSMA 中没有该物质的直接对应条目。")
        if not x.empty:
            st.dataframe(x)
        m = qe.mbsma_lookup(compound)
        if not m.empty:
            piv = m.pivot_table(index="region_name", columns="condition_label",
                                values="mean", aggfunc="mean")
            st.markdown("**各脑区平均丰度**")
            st.dataframe(piv)
            st.markdown("**明细**")
            st.dataframe(m[["condition_label", "region_name", "mean", "median",
                            "mz", "ion_mode", "adduct", "hmdb", "kegg"]],
                         height=280)
else:
    tab1.info("该条目来自 MBSMA,请查看 MBSMA 对照页。")
    with tab5:
        m = qe.mbsma_lookup(row["name"])  # [适配1]
        if m.empty:
            st.info("无数据")
        else:
            piv = m.pivot_table(index="region_name", columns="condition_label",
                                values="mean", aggfunc="mean")
            st.dataframe(piv)
            st.dataframe(m, height=300)
