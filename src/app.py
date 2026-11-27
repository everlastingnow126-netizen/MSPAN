# -*- coding: utf-8 -*-
"""
中英双语 Streamlit 界面(语言切换在页面顶部):
  .venv/Scripts/streamlit run src/app.py

视图: 🧠 图谱总览(跨库统一搜索+分区填色) / 🎨 多物质叠加 / 🗺️ 层面浏览 /
     📊 排名·对比·数据表 / 🔁 MBSMA 明细 / 🌐 METASPACE 离子图
"""
import re
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
import i18n  # noqa: E402
import query_engine as qe  # noqa: E402
import render as rd  # noqa: E402
import plane_browser as pb  # noqa: E402
import overlay as ov  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
TMP = PROC / "tmp"
TMP.mkdir(exist_ok=True, parents=True)

st.set_page_config(page_title="MSPAN · Mouse Brain Metabolite Atlas", layout="wide")

# MSPAN v2: English-only interface (paper-oriented release)
L = "en"
t = lambda key, **kw: i18n.t(L, key, **kw)  # noqa: E731
sname = lambda s: i18n.name(i18n.SAMPLE_LABEL, s, L, s)  # noqa: E731
oname = lambda o: i18n.name(i18n.OMIC_LABEL, o, L, o)  # noqa: E731

st.title(t("APP_TITLE"))
st.caption(t("APP_CAPTION"))

VIEW_KEYS = ["atlas", "lit", "overlay", "pixel", "tables", "mbsma", "meta"]
VIEW_LABELS = [t("VIEW_ATLAS"), t("VIEW_LIT"), t("VIEW_OVERLAY"), t("VIEW_PIXEL"),
               t("VIEW_TABLES"), t("VIEW_MBSMA"), t("VIEW_META")]
view_i = st.radio("View", VIEW_LABELS, horizontal=True,
                  label_visibility="collapsed", key="view_i")
view = VIEW_KEYS[VIEW_LABELS.index(view_i)]
IS_ATLAS = view == "atlas"


@st.cache_data(show_spinner=False)
def cached_coronal_stats(sample, omic, raw):
    return rd.coronal_stats(sample, omic, raw)


@st.cache_data(ttl=3600, show_spinner=False)
def metaspace_tables():
    db = PROC / "db"
    dsn = db / "metaspace_datasets.parquet"
    ann = db / "metaspace_annotations.parquet"
    if not ann.exists():
        return pd.DataFrame(), pd.DataFrame()
    a = pd.read_parquet(ann)
    d = pd.read_parquet(dsn) if dsn.exists() else pd.DataFrame()
    return a, d


@st.cache_data(ttl=3600, show_spinner=False)
def metaspace_sumkeys(names) -> pd.Series:
    """METASPACE 结构名 → 总成分规范键: 'PC(16:0/18:1(9Z))' → 'pc341'。"""
    def sumkey(s: str) -> str:
        s = str(s)
        m = re.match(r"^([A-Za-z][A-Za-z0-9\-]+)\(([^)]*)\)", s)
        if not m:
            return qe._norm(s.split(";")[0])
        head, body = m.group(1), m.group(2)
        carbons = bonds = 0
        ok = False
        for part in body.split("/"):
            pm = re.match(r"^(\d+):(\d+)", part.strip())
            if pm:
                carbons += int(pm.group(1))
                bonds += int(pm.group(2))
                ok = True
        if not ok:
            return qe._norm(head + s[len(m.group(0)):20])
        return qe._norm(f"{head} {carbons}:{bonds}")

    return pd.Series(names).map(sumkey)


@st.cache_data(ttl=3600, show_spinner=False)
def metaspace_top(ann: pd.DataFrame, query: str, limit: int = 30) -> pd.DataFrame:
    """当前查询物质在 METASPACE 注释库的候选(重构遗留 ms_top 丢失后的重建):
    按总成分键/归一名匹配, 聚合出 nd=数据集数、fdr=最优值、image_urls 列表。"""
    if ann.empty or not query:
        return pd.DataFrame()
    qn = qe._norm(query)
    if not qn:
        return pd.DataFrame()
    uniq = pd.Series(ann["name"].unique())
    keys = metaspace_sumkeys(uniq)  # 索引与 uniq 对齐
    uniq_s = uniq.astype(str)
    ok = (keys == qn) | uniq_s.str.contains(qn, regex=False) \
        | keys.str.contains(qn, regex=False)
    if len(qn) >= 5:  # 归一名包含(如 choline ⊂ phosphocholine), 过短易噪声
        ok |= uniq_s.map(qe._norm).str.contains(qn, regex=False)
    names = uniq[ok].tolist()
    if not names:
        return pd.DataFrame()
    hit = ann[ann["name"].isin(names)]
    g = (hit.groupby(["name", "adduct", "mz"], as_index=False)
             .agg(nd=("dataset_id", "nunique"), fdr=("fdr", "min"),
                  database=("database", "first"),
                  image_urls=("image_url",
                              lambda s: list(pd.unique(s.dropna()))[:5])))
    return g.sort_values(["nd", "fdr"], ascending=[False, True]).head(limit)


def metaspace_image(url: str) -> bytes | None:
    return ov.metaspace_image_bytes(url) if url else None


# ---------------------------------------------------------------- 侧栏
with st.sidebar:
    st.header(t("SIDEBAR"))
    stats = qe.load_stats()
    mb = qe.load_mbsma()
    ms_ann, ms_ds = metaspace_tables()
    if stats.empty and ms_ann.empty:
        st.error(t("NOT_BUILT"))
        st.stop()

    samples = st.multiselect(t("SIDEBAR_SAMPLES"), ["wt", "wt2", "5x", "gaa"],
                             default=["wt", "5x"], format_func=sname)
    omics = st.multiselect(t("SIDEBAR_OMICS"), ["lipid", "sm"],
                           default=["lipid", "sm"], format_func=oname)
    level = st.radio(t("SIDEBAR_GRAN"), ["major", "fine"],
                     format_func=lambda x: t("GRAN_MAJOR") if x == "major"
                     else t("GRAN_FINE"))
    top_n = st.slider(t("SIDEBAR_TOPN"), 5, 30, 12)

# 全局搜索框仅用于非总览/非文献视图;图谱总览与文献视图有自己的输入区
query = ""
if not IS_ATLAS and view != "lit":
    query = st.text_input(t("SEARCH_LABEL"), key="q_global",
                          help=t("SEARCH_HELP"))
cand = qe.search(query) if query else pd.DataFrame()

# ================================================================
# 🧠 图谱总览(默认视图):跨库统一搜索 + 分区填色模型图三栏
# ================================================================
if IS_ATLAS:
    import atlas_view as av
    import digitalbrain as db

    stats_all = qe.load_stats()
    mv_pool = sorted(stats_all.compound.unique()) if not stats_all.empty else []

    AGING_PATH = PROC / "db" / "aging_brain.parquet"
    aging_df = pd.read_parquet(AGING_PATH) if AGING_PATH.exists() else None
    aging_pool = sorted(aging_df.metabolite.unique()) if aging_df is not None \
        else []

    if "ov_q" not in st.session_state:
        st.session_state.ov_q = "Glucose"
    q_ov = st.text_input(t("SEARCH_LABEL"), key="ov_q", help=t("SEARCH_HELP"))

    matches = []
    q = q_ov.strip()
    if q:
        qn = qe._norm(q)

        def _score(cn: str) -> int:
            if cn == qn:
                return 0
            if cn.startswith(qn):
                return 1
            return 2 if qn in cn else 99

        for c in mv_pool:
            sc = _score(qe._norm(c))
            if sc < 99:
                matches.append((sc, 0, "MetaVision3D", c))
        if aging_df is not None:
            for c in aging_pool:
                sc = _score(qe._norm(c))
                if sc < 99:
                    matches.append((sc, 1, "aging", c))
        if not mb.empty:
            seen = set()
            for nm in mb.metabolites.unique():
                for part in str(nm).split(";"):
                    p = part.strip()
                    pn = qe._norm(p)
                    if pn and qn and qn in pn:
                        sc = 0 if pn == qn else 2
                        if p not in seen:
                            seen.add(p)
                            matches.append((sc, 2, "MBSMA", p))
        try:
            for gn in db.gene_names(q)[:5]:
                matches.append((0, 3, "sta", gn))
        except Exception:
            pass
        matches.sort(key=lambda m_: (m_[0], m_[1], m_[3].lower()))
        matches = matches[:14]

    if q and not matches:
        st.warning(t("NO_MATCH").format(q=q))
        st.stop()

    src = key_val = None
    if matches:
        disp = [f"[{m_[2]}] {m_[3]}" for m_ in matches]
        if len(disp) > 1:
            pick = st.selectbox(t("HITS_N").format(n=len(disp)), disp,
                                key="ov_pick")
            src, key_val = matches[disp.index(pick)][2], \
                matches[disp.index(pick)][3]
        else:
            src, key_val = matches[0][2], matches[0][3]
            st.caption(t("HIT_CAPTION").format(src=src, key=key_val))
    else:
        st.info(t("EMPTY_SEARCH"))
        st.stop()

    # ---- 来源相关控件
    c1, c2, c3 = st.columns([2, 2, 2])
    with c1:
        plane_t = st.radio(t("PLANE"), [t("CORONAL"), t("SAGITTAL")],
                           horizontal=True, key="ov_plane_t")
    IS_COR = plane_t == t("CORONAL")
    age_sel = sex_sel = cond = None
    pair = None
    if src == "MetaVision3D":
        pairs = sorted({(s_, o_) for s_ in samples for o_ in omics
                        if not stats_all[(stats_all.compound == key_val)
                                         & (stats_all["sample"] == s_)
                                         & (stats_all.omic == o_)].empty})
        if not pairs:
            st.error(t("NO_PAIR"))
            st.stop()
        pair_labels = [f"{sname(p[0])} · {oname(p[1])}" for p in pairs]
        with c2:
            pick_pair = st.selectbox(t("SAMPLE_OMICS"), pair_labels,
                                     key="ov_pair")
            pair = pairs[pair_labels.index(pick_pair)]
    elif src == "aging":
        if aging_df is None:
            st.error(t("AGING_MISS"))
            st.stop()
        age_labels = [i18n.name(i18n.AGE_LABEL, a, L, a) for a in i18n.AGE_ORDER]
        with c2:
            pick_age = st.selectbox(t("AGE_LABEL"), age_labels, index=1,
                                    key="ov_ag_age")
            age_sel = i18n.AGE_ORDER[age_labels.index(pick_age)]
        with c3:
            sex_opts = ["all", "Female", "Male"]
            sex_labels = [t("SEX_ALL"), t("SEX_F"), t("SEX_M")]
            pick_sex = st.selectbox(t("SEX_LABEL"), sex_labels, index=0,
                                    key="ov_ag_sex")
            sex_sel = sex_opts[sex_labels.index(pick_sex)]
    elif src == "MBSMA":
        if mb.empty:
            st.error(t("MBSMA_MISS"))
            st.stop()
        with c2:
            cond = st.selectbox(t("MBSMA_COND"),
                                sorted(mb.condition_label.unique()),
                                index=0, key="ov_cond")

    tpl, ann = ov._allen50()
    tpl25, ann25 = av.allen25()
    if "ov_ap" not in st.session_state:
        st.session_state.ov_ap = int(ann.shape[0] * 0.45)
    pos = st.session_state.ov_ap
    values, pooled, header = {}, {}, ""
    s = o = None
    cstats = pd.DataFrame()
    n_sec = None

    if src == "MetaVision3D":
        s, o = pair
        raw = stats_all[(stats_all.compound == key_val)
                        & (stats_all["sample"] == s)
                        & (stats_all.omic == o)].compound_raw.iloc[0]
        cstats = cached_coronal_stats(s, o, raw)
        geo = rd._geometry(s, o)
        n_sec = len(geo["section_order"])

        if IS_COR:
            bin_ = int(np.clip(pos / ann.shape[0] * 12, 0, 11))
            d = cstats[cstats.ap_bin == bin_]
            if not d.empty:
                values = {k: float(np.average(g["mean"], weights=g["n_voxels"]))
                          for k, g in d.groupby("region_key")}
            pooled = {k: float(np.average(g["mean"], weights=g["n_voxels"]))
                      for k, g in cstats.groupby("region_key")}
            hdr_cor = t("HDR_CORONAL").format(ap=pos * 50 / 1000, b=bin_ + 1)
            header = (f"{key_val} · {sname(s)} · {oname(o)} · {hdr_cor}")
        else:
            sec = int(np.clip(st.session_state.ov_sec
                              if "ov_sec" in st.session_state else n_sec // 2,
                              0, n_sec - 1))
            d = stats_all[(stats_all.compound == key_val)
                          & (stats_all["sample"] == s)
                          & (stats_all.omic == o)
                          & (stats_all.region_level == "major")
                          & (stats_all.section_ord == sec)]
            if not d.empty:
                values = {k: float(np.average(g["mean"], weights=g["n_pixels"]))
                          for k, g in d.groupby("region_key")}
            pooled = {k: float(np.average(g["mean"], weights=g["n_pixels"]))
                      for k, g in stats_all[(stats_all.compound == key_val)
                                            & (stats_all["sample"] == s)
                                            & (stats_all.omic == o)
                                            & (stats_all.region_level == "major")
                                            ].groupby("region_key")}
            hdr_sag = t("HDR_SAG").format(i=sec + 1, n=n_sec)
            header = f"{key_val} · {sname(s)} · {oname(o)} · {hdr_sag}"
    elif src == "sta":
        values = db.values_by_major(db.DEFAULT_SAMPLE, key_val)
        pooled = values
        header = t("HDR_STA").format(k=key_val)
    elif src == "aging":
        d = aging_df[aging_df.metabolite == key_val]
        if age_sel != "all":
            d = d[d.age == age_sel]
        if sex_sel != "all":
            d = d[d.sex == sex_sel]
        if not d.empty:
            values = {k: float(np.average(g.conc_mean, weights=g.n))
                      for k, g in d.groupby("major")}
        pooled = {k: float(np.average(g.conc_mean, weights=g.n))
                  for k, g in d.groupby("major")}
        ag_txt = i18n.name(i18n.AGE_LABEL, age_sel, L, age_sel) \
            if age_sel != "all" else t("AGE_ALL_TXT")
        sx_map = {"all": t("SEX_MERGED"), "Female": t("SEX_F"), "Male": t("SEX_M")}
        header = t("HDR_DING").format(k=key_val, age=ag_txt, sex=sx_map[sex_sel])
    else:  # MBSMA
        rows = mb[mb.condition_label == cond]
        rows = rows[rows.metabolites.str.split(";").apply(
            lambda lst: key_val in [x.strip() for x in lst])]
        values = rows.groupby("region_code")["mean"].mean().to_dict()
        pooled = values
        header = t("HDR_MBSMA").format(k=key_val, cond=cond)

    # ---------- 三栏
    cl, cc, cr = st.columns([3, 6, 3], gap="small")
    with cl:
        st.markdown("##### " + t("RANK_TITLE"))
        flt = st.text_input(t("SEARCH_REGION"), "", key="ov_filt",
                            placeholder=t("SEARCH_REGION"))
        vd = pd.DataFrame(
            [(av.MAJOR_INFO.get(k, (k,))[0], i18n.name(i18n.REGION, k, L, k), v)
             for k, v in pooled.items()],
            columns=[t("C_REGION"), t("C_NAME"), t("C_VALUE")])
        if flt:
            m_ = vd[t("C_REGION")].str.contains(flt, case=False) | \
                vd[t("C_NAME")].str.contains(flt)
            vd = vd[m_]
        vd = vd.sort_values(t("C_VALUE"), ascending=False)
        vmax = vd[t("C_VALUE")].max() if len(vd) else 1
        st.dataframe(
            vd, height=430, hide_index=True,
            column_config={t("C_VALUE"): st.column_config.ProgressColumn(
                t("C_VALUE"), min_value=0.0, max_value=float(vmax or 1),
                format="%.4g", width="medium")})
        st.caption(t("RANK_NOTE"))
    with cc:
        if IS_COR:
            ap25 = int(np.clip(pos * 2 + 1, 0, ann25.shape[0] - 1))
            ann2d = ann25[ap25]
        else:
            info = ov._reg_info(s) if src == "MetaVision3D" else None
            if info:
                s0, Lw = info["window"][0], info["window"][1]
                sec = int(np.clip(st.session_state.ov_sec
                                  if "ov_sec" in st.session_state else n_sec // 2,
                                  0, n_sec - 1))
                lr = int(np.clip(s0 + (sec + 0.5) * Lw / n_sec, 0, ann.shape[2] - 1))
            else:
                lr = ann.shape[2] // 2
            lr25 = int(np.clip(lr * 2 + 1, 0, ann25.shape[2] - 1))
            ann2d = ann25[:, :, lr25].T
        mirror = IS_COR
        fine = st.checkbox(t("SHOW_FINE"), value=True, key="ov_fineb")
        lw_scale = st.slider(t("BOUND_W"), 0.3, 3.0, 1.0, 0.1, key="ov_lw",
                             help=t("BOUND_W_HELP"))
        hl_opts = [t("NONE_OPT")] + [
            f"{av.MAJOR_INFO.get(k, (k,))[0]} {i18n.name(i18n.REGION, k, L, k)}"
            f" · {v:.3g}" for k, v in sorted(pooled.items(),
                                             key=lambda kv: -kv[1])]
        hl_pick = st.selectbox(t("HIGHLIGHT"), hl_opts, key="ov_hl")
        highlight = None if hl_pick.startswith("(") else hl_pick.split(" ")[0]
        fig = av.render_main_plotly(ann2d, values, mirror_lr=mirror,
                                    fine_boundary=fine, height=520,
                                    lw_scale=lw_scale, highlight=highlight,
                                    lang=L)
        st.plotly_chart(fig, use_container_width=True,
                        config=dict(displayModeBar=False, scrollZoom=False))
        pos_note = t("MIRRORED") if mirror else t("ANT_LEFT")
        st.markdown(f"**{header}** · {pos_note} · {t('HOVER_TIP')}")
        png_bytes = av.render_main_png(ann2d, values, mirror_lr=mirror,
                                       lw_scale=lw_scale)
        st.download_button(t("DL_PNG"), png_bytes,
                           "atlas_overview.png", "image/png")
    with cr:
        st.markdown("##### " + t("CUT_POS"))
        pos01 = (pos / ann.shape[0]) if IS_COR else \
            ((lr / ann.shape[2]) if src == "MetaVision3D" else 0.5)
        st.image(av.cut_position_png(plane_t.lower(), float(pos01), lang=L))
        st.markdown("##### " + t("TOP_REGIONS"))
        st.image(av.top_bar_png(pooled, topn=8, lang=L))

    # ---------- 层面胶片条
    st.markdown("##### " + t("PLANE_NAV"))
    n_th = 12
    tcols = st.columns(n_th)
    if IS_COR:
        centers = [int((i + 0.5) * ann.shape[0] / n_th) for i in range(n_th)]
        for i, c in enumerate(tcols):
            ap_i = centers[i]
            if src == "MetaVision3D" and not cstats.empty:
                b_i = int(np.clip(ap_i / ann.shape[0] * 12, 0, 11))
                d_b = cstats[cstats.ap_bin == b_i]
                v_i = {k: float(np.average(g["mean"], weights=g["n_voxels"]))
                       for k, g in d_b.groupby("region_key")} if not d_b.empty \
                    else {}
            else:
                v_i = values
            with c:
                st.image(av.filled_plane_rgb(ann[ap_i], v_i, mirror_lr=True),
                         use_container_width=True)
                if st.button(f"B{i + 1}", key=f"th_c_{i}",
                             use_container_width=True):
                    st.session_state.ov_ap = ap_i
                    st.rerun()
        pos = st.slider(t("AP_AXIS"), 0, ann.shape[0] - 1, key="ov_ap")
    else:
        if src == "MetaVision3D":
            lrs = [int(np.clip(s0 + (i + 0.5) * Lw / n_sec, 0, ann.shape[2] - 1))
                   for i in range(n_th)]
            for i, c in enumerate(tcols):
                sec_i = int(np.clip(i * n_sec / n_th, 0, n_sec - 1))
                d_i = stats_all[(stats_all.compound == key_val)
                                & (stats_all["sample"] == s)
                                & (stats_all.omic == o)
                                & (stats_all.region_level == "major")
                                & (stats_all.section_ord == sec_i)]
                v_i = {k: float(np.average(g["mean"], weights=g["n_pixels"]))
                       for k, g in d_i.groupby("region_key")} if not d_i.empty \
                    else values
                with c:
                    st.image(av.filled_plane_rgb(ann[:, :, lrs[i]].T, v_i),
                             use_container_width=True)
                    if st.button(f"S{i + 1}", key=f"th_s_{i}",
                                 use_container_width=True):
                        st.session_state.ov_sec = sec_i
                        st.rerun()
            st.slider(t("SAG_AXIS"), 0, n_sec - 1, key="ov_sec")
        else:
            st.caption(t("SAG_NOTE_RB"))
    st.stop()

# ================================================================
# 📚 文献→脑区(A库整合): 检索/导入 PubMed 文献挖掘结果 → 脑区定位+总统计
# ================================================================
if view == "lit":
    import lit_view
    lit_view.render(L)
    st.stop()

# ================================================================
# 其余视图(原有标签页)
# ================================================================
if query and cand.empty:
    st.warning(t("NO_MATCH_GLOBAL"))
    st.stop()
if cand.empty:
    st.info(t("EMPTY_INFO"))
    cat = qe.mv3d_catalog()
    if not cat.empty:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric(t("M_MV_SUB"), cat.compound.nunique())
        c2.metric(t("M_SAMPLES"), cat["sample"].nunique())
        c3.metric(t("M_OMICS"), cat.omic.nunique())
        c4.metric(t("M_MBSMA"), 0 if mb.empty else mb.metabolites.nunique())
    if not ms_ann.empty:
        c5, c6, c7, c8 = st.columns(4)
        c5.metric(t("M_DS"), ms_ann.dataset_id.nunique())
        c6.metric(t("M_ANN"), f"{len(ms_ann):,}")
        c7.metric(t("M_NAMES"), ms_ann["name"].nunique())
        c8.metric(t("M_DBS"), ms_ann.database.nunique())
    st.stop()

labels = cand.apply(lambda r: f"[{r.source}] {str(r['name'])[:60]}  ({r.detail})",
                    axis=1)
pick = st.selectbox(t("PICK_SUB"), labels.tolist(), index=0)
row = cand.iloc[labels.tolist().index(pick)]
st.success(t("MATCHED").format(src=row.source, matched=row.matched))

# 当前查询的 METASPACE 注释候选(叠加页/离子图页共用)
ms_top = metaspace_top(ms_ann, query)

tab_over, tab_browse, tab_rank, tab_cmp, tab_mbsma, tab_meta = st.tabs(
    [t("TAB_OVERLAY"), t("TAB_BROWSE"), t("TAB_RANK"), t("TAB_CMP"),
     t("TAB_MBSMA"), t("TAB_META")])

stats_all = qe.load_stats()
todo = []
if row.source == "MetaVision3D":
    compound = row["name"]
    have = set(map(tuple, stats_all[stats_all.compound == compound]
                   [["sample", "omic"]].drop_duplicates().values)) \
        if not stats_all.empty else set()
    todo = [(s_, o_) for s_ in samples for o_ in omics if (s_, o_) in have]

# ================================================================
# 🎨 多物质叠加
# ================================================================
with tab_over:
    st.subheader(t("OV_MULTI_TITLE"))
    st.caption(t("OV_MULTI_CAPTION"))

    mv_options, mv_default = [], []
    if todo:
        pool = stats_all[[(s_, o_) in todo for s_, o_ in
                          zip(stats_all["sample"], stats_all.omic)]]
        mv_options = sorted(pool.compound.unique().tolist())
        mv_default = [compound] if compound in mv_options else mv_options[:1]
    sel_mv = st.multiselect(t("OV_MV_LAYERS"), mv_options,
                            default=mv_default[:1], max_selections=4,
                            format_func=lambda c: f"[MV3D] {c}") \
        if mv_options else st.multiselect(t("OV_MV_LAYERS"), [],
                                          max_selections=4)

    sel_ms = []
    if not ms_top.empty:
        ms_labels = [f"[MS] {str(n)[:44]} · {a} · mz {mz:.3f} · {int(nd)}"
                     for n, a, mz, nd in zip(ms_top["name"], ms_top.adduct,
                                             ms_top.mz, ms_top.nd)]
        pick_ms = st.multiselect(t("OV_MS_LAYERS"), ms_labels,
                                 max_selections=4)
        sel_ms = [ms_top.iloc[ms_labels.index(p)] for p in pick_ms]

    n_layers = len(sel_mv) + len(sel_ms)
    if n_layers == 0:
        st.info(t("OV_PICK_LAYER"))
        st.stop()

    st.markdown("**" + t("OV_LAYER_COLORS") + "**")
    color_cols = st.columns(max(n_layers, 1))
    colors = []
    for i in range(n_layers):
        with color_cols[i]:
            name = (sel_mv[i] if i < len(sel_mv)
                    else f"MS mz{sel_ms[i - len(sel_mv)]['mz']:.2f}")
            colors.append(st.color_picker(f"#{i + 1} {str(name)[:14]}",
                                          ov.DEFAULT_PALETTE[i % 8],
                                          key=f"col_{i}"))

    cset1, cset2, cset3 = st.columns(3)
    with cset1:
        mode = st.radio(t("PLANE"),
                        [t("OV_MODE_COR"), t("OV_MODE_SAG")],
                        horizontal=False, key="over_mode")
    with cset2:
        gamma = st.slider(t("OV_GAMMA"), 0.4, 1.6, 0.85, 0.05, key="over_gamma")
    with cset3:
        show_bound = st.checkbox(t("OV_SHOW_BOUND"), True, key="over_bound")
        bound_level = st.radio(t("OV_BOUND_LEVEL"), [t("OV_BND_MAJOR"),
                                                     t("OV_BND_ALL")],
                               index=0, key="over_blevel") if show_bound else None
    smooth = st.slider(t("OV_SMOOTH"), 0.0, 3.0, 1.0, 0.25, key="over_smooth")

    tpl, ann = ov._allen50()
    layers = []
    ap_note = []

    if mode == t("OV_MODE_COR"):
        for i, comp in enumerate(sel_mv):
            pairs = [(s_, o_) for s_, o_ in todo
                     if not stats_all[(stats_all.compound == comp)
                                      & (stats_all["sample"] == s_)
                                      & (stats_all.omic == o_)].empty]
            if not pairs:
                continue
            s_, o_ = pairs[0]
            raw = stats_all[(stats_all.compound == comp)
                            & (stats_all["sample"] == s_)
                            & (stats_all.omic == o_)].compound_raw.iloc[0]
            vol, _ = pb.get_plane_volume(s_, o_, raw, "coronal")
            layers.append({"kind": "mv3d", "name": f"{comp} ({s_})", "vol": vol,
                           "color": colors[i] if i < len(colors) else "#ff3b30"})
        for j, r in enumerate(sel_ms):
            i = len(sel_mv) + j
            reg, img, used_url = None, None, None
            with st.spinner(t("OV_REG_SPINNER").format(mz=r.mz)):
                for url in (r.image_urls or ()):
                    rg = ov.metaspace_register(url)
                    if rg.get("ok") and rg.get("iou", 0) >= 0.3:
                        reg, used_url = rg, url
                        break
                    reg = rg
            if reg is None or not reg.get("ok"):
                ap_note.append(t("OV_REG_FAIL").format(
                    mz=r.mz, reason=(reg or {}).get("reason", "-")))
                continue
            if reg.get("iou", 0) < 0.3:
                ap_note.append(t("OV_REG_LOW").format(
                    mz=r.mz, iou=reg["iou"]))
                continue
            img = ov.metaspace_image_bytes(used_url)
            canvas = ov.metaspace_layer_canvas(reg, img)
            vol = np.zeros((ann.shape[0], *canvas.shape), dtype=np.float32)
            vol[reg["ap"]] = canvas
            layers.append({"kind": "ms", "name": f"MS mz{r.mz:.2f} {r.adduct}",
                           "vol": vol, "color": colors[i],
                           "iou": reg["iou"], "ap": reg["ap"]}
                          | {"ap_mm": reg["ap"] * 50 / 1000})
    else:
        if not todo:
            st.info(t("OV_SAG_NEED_MV3D"))
            st.stop()
        s_, o_ = todo[0]

    if mode == t("OV_MODE_COR"):
        ms_aps = [ly["ap"] for ly in layers if ly["kind"] == "ms"]
        default_ap = ms_aps[0] if ms_aps else int(ann.shape[0] * 0.45)
        ap = st.slider(t("AP_AXIS"), 0, ann.shape[0] - 1, int(default_ap),
                       key="over_ap")
        blended = np.zeros((*ann.shape[1:], 3))
        for ly in layers:
            plane = ly["vol"][ap]
            if plane.max() <= 0:
                continue
            w = ov.norm01(plane, 99) ** gamma
            if smooth > 0:
                import cv2 as _cv2
                w = _cv2.GaussianBlur(w, (0, 0), smooth)
            blended = 1 - (1 - blended) * (1 - w[..., None] *
                                           (ov.hex_to_rgb(ly["color"]) / 255.0))
        if show_bound:
            blended = ov.draw_region_boundary(
                blended, ann[ap],
                level="major" if bound_level == t("OV_BND_MAJOR") else "all")
        st.image(np.clip(blended, 0, 1), use_container_width=True)
        st.markdown(f"**AP ≈ {ap * 50 / 1000:.2f} mm** · {t('MIRRORED')} · "
                    f"{len(layers)} × screen")
        for ly in layers:
            if ly["kind"] == "ms":
                ap_note.append(t("OV_MS_NOTE").format(
                    name=ly["name"], ap=ly["ap_mm"], iou=ly["iou"]))
        if not layers:
            st.info(t("OV_NO_SIGNAL"))
    else:
        raw0 = stats_all[(stats_all.compound == sel_mv[0])
                         & (stats_all["sample"] == s_)
                         & (stats_all.omic == o_)].compound_raw.iloc[0] \
            if sel_mv else None
        vol, plabels = pb.get_plane_volume(s_, o_, raw0, "sagittal") if raw0 \
            else (None, [])
        sec = st.slider(t("OV_SAG_AXIS_LBL"), 0, len(plabels) - 1,
                        int(len(plabels) * 0.45),
                        key="over_sag") if plabels else 0
        labels_lab = pb._labels(s_)
        blended = np.zeros((*vol.shape[1:], 3)) if vol is not None \
            else np.zeros((10, 10, 3))
        for i, comp in enumerate(sel_mv):
            try:
                rawc = stats_all[(stats_all.compound == comp)
                                 & (stats_all["sample"] == s_)
                                 & (stats_all.omic == o_)].compound_raw.iloc[0]
            except IndexError:
                continue
            plane = pb.cached_volume(s_, o_, rawc)[sec]
            if plane.max() <= 0:
                continue
            w = ov.norm01(plane, 99) ** gamma
            blended = 1 - (1 - blended) * (1 - w[..., None] *
                                           (ov.hex_to_rgb(colors[i]) / 255.0))
        if show_bound:
            lab2d = labels_lab[min(sec, labels_lab.shape[0] - 1)]
            blended = ov.draw_region_boundary(blended, lab2d)
        st.image(np.clip(blended, 0, 1), use_container_width=True)
        st.markdown(f"**{plabels[min(sec, len(plabels) - 1)] if plabels else ''}**"
                    f" · {sname(s_)} · {t('OV_MV_ONLY')}")

    items = [(ly["color"], f"[{'MV3D' if ly['kind'] == 'mv3d' else 'METASPACE'}] "
                           f"{ly['name']}") for ly in layers]
    if items:
        st.markdown(ov.legend_html(items), unsafe_allow_html=True)
    for n in ap_note:
        st.caption(n)

# ================================================================
# 其余标签页
# ================================================================
cstats_frames = []
if row.source == "MetaVision3D":
    if not todo:
        st.error(t("NO_PAIR"))
        st.stop()
    for sample, omic in todo:
        raw = stats_all[(stats_all.compound == compound)
                        & (stats_all["sample"] == sample)
                        & (stats_all.omic == omic)].compound_raw.iloc[0]
        with tab_browse:
            st.subheader(f"{sname(sample)} · {oname(omic)}")
            planes, plabels = pb.get_plane_volume(sample, omic, raw, "sagittal")
            mode2 = st.radio(t("PLANE"),
                             [t("SAG_NATIVE"), t("COR_ATLAS")],
                             horizontal=True, key=f"mode_{sample}_{omic}")
            if mode2 == t("COR_ATLAS"):
                planes, plabels = pb.get_plane_volume(sample, omic, raw,
                                                      "coronal")
            pl = st.slider(t("PLANE_SLIDER"), 0, len(plabels) - 1,
                           int(len(plabels) * 0.45),
                           key=f"sl_{sample}_{omic}_{mode2[:2]}")
            pl = int(min(pl, len(plabels) - 1))
            img2d = planes[pl]
            mirror = mode2 == t("COR_ATLAS")
            st.image(pb.slice_image(img2d, mirror_lr=mirror),
                     use_container_width=True)
            st.markdown(f"**{t('CUR_PLANE')} {plabels[pl]}** · "
                        + (t("MIRRORED") if mirror else t("RAW_DIR"))
                        + " · 0–P99")
        cstats_frames.append(cached_coronal_stats(sample, omic, raw))

    cstats_all = pd.concat(cstats_frames, ignore_index=True)

    with tab_rank:
        st.subheader(t("RANK_SUB"))
        rank_rows = []
        for (sample, omic), g in cstats_all.groupby(["sample", "omic"]):
            tot = g.groupby("region_key", as_index=False).agg(
                n_voxels=("n_voxels", "sum"))
            tot = tot[tot.n_voxels >= 200]
            m = g.groupby("region_key").apply(
                lambda x: np.average(x["mean"], weights=x["n_voxels"]),
                include_groups=False).rename("mean")
            tot = tot.join(m, on="region_key").sort_values("mean",
                                                           ascending=False)
            tot = tot.head(top_n)
            tot.insert(0, "rank", range(1, len(tot) + 1))
            tot.insert(0, "omic", omic)
            tot.insert(0, "sample", sample)
            rank_rows.append(tot)
        rank = pd.concat(rank_rows, ignore_index=True) if rank_rows \
            else pd.DataFrame()
        if rank.empty:
            st.info(t("NO_DATA"))
        else:
            png4 = TMP / "rank.png"
            rd.ranking_chart(rank, png4, top_n=top_n)
            st.image(str(png4))
            st.dataframe(rank.rename(columns={
                "region_key": t("C_REGION"), "mean": t("C_MEAN"),
                "n_voxels": t("C_VOXELS"), "rank": t("C_RANK")}))

    with tab_cmp:
        st.subheader(t("CMP_SUB"))
        comp = qe.disease_comparison_atlas(cstats_all)
        if comp.empty:
            st.info(t("CMP_NEED_WT"))
        else:
            png5 = TMP / "cmp.png"
            rd.comparison_chart(comp, png5)
            st.image(str(png5))
            st.dataframe(comp.rename(columns={
                "region_key": t("C_REGION"), "ap_bin": t("C_APBIN"),
                "disease": t("C_DISEASE"), "mean_disease": t("C_MEAN_D"),
                "mean_wt": t("C_MEAN_W"), "fold_change": t("C_FOLD"),
                "log2fc": t("C_LOG2FC")}))
            st.download_button(t("DL_CMP_CSV"),
                               comp.to_csv(index=False).encode("utf-8-sig"),
                               "disease_vs_wt.csv", "text/csv")

    with tab_mbsma:
        st.subheader(t("MBSMA_TAB_TITLE"))
        x = qe.cross_match(compound)
        if not x.empty:
            st.markdown("**" + t("MBSMA_CAND") + "**")
            st.dataframe(x)
        m = qe.mbsma_lookup(compound)
        if not m.empty:
            piv = m.pivot_table(index="region_name", columns="condition_label",
                                values="mean", aggfunc="mean")
            st.markdown("**" + t("MBSMA_REGION_MEANS") + "**")
            st.dataframe(piv)
        else:
            st.info(t("MBSMA_NO_HIT"))

    with tab_meta:
        st.subheader(t("META_TAB_TITLE"))
        if ms_top.empty:
            st.info(t("META_NO_HIT"))
        else:
            cols = st.columns(3)
            for i, (_, r) in enumerate(ms_top.head(9).iterrows()):
                with cols[i % 3]:
                    st.markdown(f"`{str(r['name'])[:40]}`<br>mz {r.mz:.3f} "
                                f"{r.adduct} · {r.database} · "
                                f"FDR {r.fdr:.0%} · {int(r.nd)}",
                                unsafe_allow_html=True)
                    img = metaspace_image(r.image_urls[0] if r.image_urls
                                          else None)
                    if img is not None:
                        st.image(img, use_container_width=True)
                    else:
                        st.caption(t("IMG_UNAVAILABLE"))
else:
    with tab_meta:
        st.subheader(t("META_TAB_TITLE"))
        if ms_top.empty:
            st.info(t("NO_DATA"))
        else:
            cols = st.columns(3)
            for i, (_, r) in enumerate(ms_top.head(9).iterrows()):
                with cols[i % 3]:
                    st.markdown(f"**{str(r['name'])[:36]}**<br>mz {r.mz:.3f} "
                                f"{r.adduct} · {r.database} · FDR {r.fdr:.0%}",
                                unsafe_allow_html=True)
                    img = metaspace_image(r.image_urls[0] if r.image_urls
                                          else None)
                    if img is not None:
                        st.image(img, use_container_width=True)
                    else:
                        st.caption(t("IMG_UNAVAILABLE"))
    tab_browse.info(t("META_IS_ENTRY_HINT"))
