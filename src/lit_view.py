# -*- coding: utf-8 -*-
"""📚 Literature → Brain view: A-lib (PubMed mining) × B-lib atlas integration.

Called from app.py as lit_view.render(L). Accepts A-lib search input (online
PubMed search or imported result Excel) → substance brain-region localization
plus summary statistics (per-substance top regions / hotspots / matrix /
coverage) with Excel download and per-substance brain maps.
English-only output (paper-oriented).
"""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import i18n
import lit_bridge as lb

_LANG = "en"

NO_MATCH = "Not found"
META_COLS = ("Substance", "Name (zh)", "Source")


def _t(key, **kw):
    return i18n.t(_LANG, key, **kw)


# ---------------------------------------------------------------- caches
@st.cache_data(show_spinner=False)
def _cached_report(substances: pd.DataFrame, top_n: int) -> dict:
    return lb.build_report(substances, top_n=top_n)


@st.cache_data(show_spinner=False)
def _cached_ml(matrix: pd.DataFrame, summary: pd.DataFrame) -> dict:
    import mspan_ml as ml
    return ml.run_ml(matrix, summary)


@st.cache_data(show_spinner=False)
def _parse_file(path_or_bytes, label: str) -> dict:
    src = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, (bytes, bytearray)) \
        else path_or_bytes
    res = lb.parse_result_excel(src)
    res["label"] = label
    return res


def _quick_files() -> list[tuple[Path, str]]:
    """(path, English label) — labels come from each file's own metadata
    so no Chinese filenames are displayed."""
    out = []
    for pat in ("结果/*.xlsx", "pubmed_meta_miner/示例结果*.xlsx"):
        d = lb.a_lib_dir().parent
        out += sorted(d.glob(pat))
    labeled = []
    for i, f in enumerate(out):
        try:
            meta = _parse_file(str(f), f.stem).get("meta", {})
            lab = " × ".join(x for x in [meta.get("disease", ""),
                                         meta.get("tissue", ""),
                                         meta.get("category", "")] if x)
            lab = lab or f"Result {i + 1}"
            if meta.get("run_time"):
                lab += f" · {meta['run_time'][:10]}"
        except Exception:
            lab = f"Result {i + 1}"
        labeled.append((f, lab[:80]))
    return labeled


# ---------------------------------------------------------------- input
def _panel_import():
    files = _quick_files()
    picked = None
    if files:
        labels = [lab for _, lab in files]
        i = st.selectbox(_t("LIT_PICK_FILE"), ["—"] + labels)
        if i != "—":
            picked = files[labels.index(i)]
    up = st.file_uploader(_t("LIT_UPLOAD"), type=["xlsx"],
                          help=_t("LIT_UPLOAD_HELP"))

    def _load(src, label):
        try:
            st.session_state["lit_res"] = _parse_file(src, label)
        except Exception as exc:
            st.error(f"{label}: {exc}")

    if up is not None:
        _load(up.getvalue(), up.name)
    elif picked:
        _load(str(picked[0]), picked[1])


def _panel_online():
    cats = lb.en_categories()
    c1, c2 = st.columns(2)
    disease = c1.text_input(_t("LIT_DISEASE"),
                            placeholder="depression / Alzheimer's disease")
    tissue = c2.text_input(_t("LIT_TISSUE"), placeholder="serum")
    cat = st.selectbox(_t("LIT_CATEGORY"), cats + [_t("LIT_CUSTOM")])
    custom = ""
    if cat == _t("LIT_CUSTOM"):
        custom = st.text_area(_t("LIT_CUSTOM_SUBS"),
                              placeholder="glutamate, GABA, lactate")
    with st.expander(_t("LIT_OPTS")):
        k1, k2 = st.columns(3), st.columns(3)
        humans_only = k1[0].checkbox(_t("LIT_HUMANS"), value=True)
        no_review = k1[1].checkbox(_t("LIT_NOREVIEW"), value=True)
        no_neg = k1[2].checkbox(_t("LIT_NEGATION"), value=True)
        year_from = k2[0].text_input(_t("LIT_YFROM"), placeholder="2010")
        year_to = k2[1].text_input(_t("LIT_YTO"), placeholder="2026")
        api_key = k2[2].text_input("API Key (optional)", type="password")

    if not st.button(_t("LIT_RUN"), type="primary", use_container_width=True):
        return
    if not disease or not tissue or (cat == _t("LIT_CUSTOM") and not custom.strip()):
        st.warning(_t("LIT_NEED_INPUT"))
        return
    with st.status(_t("LIT_RUNNING"), expanded=True) as stat:
        logbox = st.empty()
        bar = st.progress(0.0, text="")
        lines: list[str] = []

        def log(msg, _lines=lines):
            _lines.append(str(msg))
            logbox.code("\n".join(_lines[-14:]))

        def prog(i, n, s):
            bar.progress(min(i / max(n, 1), 1.0), text=f"{i}/{n} {s}")

        try:
            res = lb.run_pubmed(disease, tissue, cat, custom,
                                humans_only=humans_only, exclude_reviews=no_review,
                                filter_negation=no_neg, year_from=year_from,
                                year_to=year_to, api_key=api_key,
                                log=log, progress=prog)
        except Exception as exc:  # network / input errors
            stat.update(label=str(exc), state="error")
            return
        st.session_state["lit_res"] = res
        stat.update(label=_t("LIT_DONE"), state="complete")


# ---------------------------------------------------------------- results
def _render_results():
    res = st.session_state["lit_res"]
    meta = res.get("meta", {})
    label = res.get("label") or " × ".join(
        x for x in [meta.get("disease", ""), meta.get("tissue", ""),
                    meta.get("category", "")] if x)
    st.caption(f"🧾 {label}" + (
        f" · {meta['run_time']}" if meta.get("run_time") else ""))

    subs = res["substances"]
    only_diff = st.toggle(_t("LIT_ONLYDIFF"), value=True)
    if only_diff:
        subs = subs[subs["diff"] > 0]
    if subs.empty:
        st.info(_t("LIT_NO_DIFF"))
        return
    with st.expander(_t("LIT_SUBS_TABLE"), expanded=False):
        st.dataframe(subs, use_container_width=True, hide_index=True)

    with st.spinner(_t("LIT_BUILDING")):
        report = _cached_report(subs, top_n=5)
    summary = report["Summary"]

    located = int((summary["Primary source"] != NO_MATCH).sum())
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(_t("LIT_M_TOTAL"), len(subs))
    m2.metric(_t("LIT_M_DIFF"), int((subs["diff"] > 0).sum()))
    m3.metric(_t("LIT_M_LOCATED"), located)
    m4.metric(_t("LIT_M_MISS"), len(subs) - located)

    # Literature comparison chart (grouped bars, trend-coloured)
    st.subheader(_t("LIT_LITBAR"))
    d = summary.sort_values("Differential studies", ascending=False)
    fig = go.Figure()
    fig.add_bar(x=d["Substance"], y=d["Control studies"], name="Control studies",
                marker_color="#aeb6bf")
    fig.add_bar(x=d["Substance"], y=d["Differential studies"],
                name="Differential studies",
                marker_color=[{"Predominantly up": "#c0392b",
                               "Mostly up": "#c0392b",
                               "Predominantly down": "#2471a3",
                               "Mostly down": "#2471a3"}
                              .get(str(t).split(" (")[0], "#7f8c8d")
                              for t in d["Trend"]],
                customdata=np_round(
                    d["Differential studies"].to_numpy()),
                texttemplate="%{customdata}", textposition="outside")
    fig.update_layout(barmode="group", bargap=0.35,
                      margin=dict(t=8, l=0, b=0),
                      height=max(260, 40 * len(d) + 120),
                      xaxis=dict(tickangle=-45),
                      yaxis=dict(title="Publications"))
    st.plotly_chart(fig, use_container_width=True)

    # Coverage
    st.subheader(_t("LIT_COVERAGE"))
    cov = report["Coverage"].copy()
    c1, c2 = st.columns([2, 3])
    with c1:
        st.dataframe(cov.assign(Coverage=cov["Coverage"].map("{:.0%}".format)),
                     use_container_width=True, hide_index=True)
    with c2:
        fig = px.bar(cov, x="Source", y="Coverage", text="Coverage",
                     color="Source", title=None)
        fig.update_traces(texttemplate="%{y:.0%}", textposition="outside")
        fig.update_yaxes(tickformat=".0%", title=None)
        fig.update_layout(showlegend=False, margin=dict(t=8, l=0, b=0),
                          height=260)
        st.plotly_chart(fig, use_container_width=True)

    # Per-substance top regions
    st.subheader(_t("LIT_TOPREG"))
    top = report["Top regions"]
    for _, r in summary.iterrows():
        hit = top[top["Substance"] == r["Substance"]]
        head = (f"**{r['Substance']}** · "
                f"{r['Trend'] or '—'} · "
                f"{_t('LIT_DIFF_N').format(n=r['Differential studies'], t=r['Control studies'])} · "
                f"{_t('LIT_PRIMARY').format(s=r['Primary source'])}")
        with st.expander(head,
                         expanded=bool(len(hit)) and
                         r["Substance"] == summary.iloc[0]["Substance"]):
            cc1, cc2 = st.columns([3, 2])
            with cc1:
                if hit.empty:
                    st.caption(_t("LIT_NO_REGION"))
                else:
                    st.dataframe(
                        hit[["Rank", "Region name", "Value", "Normalized",
                             "Unit"]],
                        use_container_width=True, hide_index=True)
            with cc2:
                st.markdown(f"**{_t('LIT_HITS')}**")
                for col, disp in (("MV3D hit", "MV3D"),
                                  ("Aging hit", "Aging atlas"),
                                  ("MBSMA hit", "MBSMA"),
                                  ("METASPACE (ann/ds)", "METASPACE")):
                    st.markdown(f"- {disp}: `{r[col] or '—'}`")

    # Per-substance brain map
    located_df = summary[summary["Primary source"] != NO_MATCH]
    if not located_df.empty:
        st.subheader(_t("LIT_ATLAS"))
        loc_sorted = located_df.assign(_lab=[
            f"{en} · {src}"
            for en, src in zip(located_df["Substance"],
                               located_df["Primary source"])]).sort_values(
            "Differential studies", ascending=False)
        c_sel, c_pl = st.columns([5, 2])
        with c_sel:
            pick = st.selectbox(_t("LIT_ATLAS_PICK"),
                                loc_sorted["_lab"].tolist(), key="lit_atlas_pick")
        with c_pl:
            plane = st.radio(_t("LIT_PLANE"),
                             [_t("LIT_SAG_MID"), _t("LIT_COR_MID")],
                             horizontal=True, label_visibility="collapsed",
                             key="lit_atlas_plane")
        row_ = loc_sorted[loc_sorted._lab == pick].iloc[0]
        vals = report["_region_values"].get(row_["Substance"], {})
        try:
            import atlas_view as av
            with st.spinner(_t("LIT_ATLAS_LOADING")):
                tpl25, ann25 = av.allen25()
            if plane == _t("LIT_COR_MID"):
                ann2d = ann25[ann25.shape[0] // 2]
                mirror = True
            else:
                ann2d = ann25[:, :, ann25.shape[2] // 2].T
                mirror = False
            cm, cb = st.columns([7, 3], gap="small")
            with cm:
                fig = av.render_main_plotly(ann2d, vals, mirror_lr=mirror,
                                            fine_boundary=True, height=520,
                                            lw_scale=1.0, lang=_LANG)
                st.plotly_chart(fig, use_container_width=True,
                                config=dict(displayModeBar=False,
                                            scrollZoom=False))
                unit = report["_region_unit"].get(row_["Substance"], "")
                st.markdown(f"**{pick}** · {unit} · " + _t("HOVER_TIP"))
                st.download_button(
                    _t("LIT_DL_MAP"),
                    av.render_main_png(ann2d, vals, mirror_lr=mirror),
                    f"brain_map_{row_['Substance']}.png", "image/png")
            with cb:
                st.markdown("##### " + _t("TOP_REGIONS"))
                st.image(av.top_bar_png(vals, topn=8, lang=_LANG))
        except Exception as exc:
            st.warning(_t("LIT_ATLAS_FAIL").format(err=exc))

    # Hotspots
    st.subheader(_t("LIT_HOTSPOT"))
    hot = report["Hotspots"]
    if hot.empty:
        st.info(_t("LIT_NO_REGION"))
    else:
        fig = px.bar(hot, x="Top-3 count", y="Region name",
                     color="Mean norm.", orientation="h",
                     color_continuous_scale="OrRd",
                     hover_data=["Mean norm."])
        fig.update_layout(margin=dict(t=8, l=0, b=0),
                          height=max(220, 44 * len(hot)))
        st.plotly_chart(fig, use_container_width=True)

    # Matrix
    st.subheader(_t("LIT_MATRIX"))
    mat = report["Matrix"]
    if mat.empty:
        st.info(_t("LIT_NO_REGION"))
    else:
        region_cols = [c for c in mat.columns if c not in META_COLS]
        z = mat[region_cols].to_numpy(dtype=float)
        ylab = list(mat["Substance"])
        fig = go.Figure(go.Heatmap(
            z=z, x=region_cols, y=ylab, colorscale="YlOrRd",
            zmin=0, zmax=1, text=np_round(z), texttemplate="%{text:.2f}",
            textfont=dict(size=10),
            hovertemplate="%{y}<br>%{x}<br>" + _t("LIT_NORM_V") +
                          ": %{z:.2f}<extra></extra>"))
        fig.update_layout(margin=dict(t=8, l=0, b=0),
                          height=max(260, 46 * len(mat) + 90),
                          yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig, use_container_width=True)
        st.caption(_t("LIT_MATRIX_NOTE"))

    # Machine-learning module (DTIAM-style)
    st.subheader(_t("ML_TITLE"))
    st.caption(_t("ML_CAPTION"))
    with st.spinner(_t("ML_RUNNING")):
        ml_out = _cached_ml(report["Matrix"], report["Summary"])
    if "ML note" in ml_out:
        st.info(ml_out["ML note"].iloc[0, 0])
    else:
        c1, c2 = st.columns([3, 2])
        with c1:
            e = ml_out["ML embeddings"]
            fig = px.scatter(
                e, x="PC1", y="PC2", color="Trend",
                size="Differential studies", size_max=26,
                hover_data=["Substance", "Differential studies",
                            "Primary source"],
                color_discrete_map={
                    "Predominantly up": "#c0392b", "Mostly up": "#c0392b",
                    "Predominantly down": "#2471a3", "Mostly down": "#2471a3"},
                labels={"PC1": "PC1", "PC2": "PC2"})
            fig.update_layout(margin=dict(t=8, l=0, b=0), height=430)
            st.plotly_chart(fig, use_container_width=True)
        with c2:
            st.dataframe(ml_out["ML metrics"], use_container_width=True,
                         hide_index=True)
        att = ml_out["ML attention (regions)"]
        fig = go.Figure(go.Heatmap(
            z=att.to_numpy(dtype=float), x=list(att.columns),
            y=list(att.index), colorscale="Viridis",
            hovertemplate="%{y} ← %{x}<br>weight: %{z:.3f}<extra></extra>"))
        fig.update_layout(margin=dict(t=30, l=0, b=0),
                          height=140 + 26 * len(att),
                          yaxis=dict(autorange="reversed"),
                          title_text="Region-by-region self-attention (Eq. 1)")
        st.plotly_chart(fig, use_container_width=True)
        st.caption(_t("ML_NOTE"))

    # Unmatched + downloads
    if report["_unmatched"]:
        st.caption("⚠️ " + _t("LIT_UNMATCHED") + ": "
                   + ", ".join(report["_unmatched"]))
    d1, d2 = st.columns(2)
    with d1:
        xlsx = lb.export_excel(io.BytesIO(), report, label=label)
        st.download_button(_t("LIT_DL_XLSX"), xlsx,
                           f"MSPAN_report_{label[:40]}.xlsx",
                           "application/vnd.openxmlformats-officedocument"
                           ".spreadsheetml.sheet",
                           use_container_width=True)
    with d2:
        st.download_button(_t("LIT_DL_CSV"), _matrix_csv(report),
                           "substance_region_matrix.csv", "text/csv",
                           use_container_width=True)


def np_round(a):
    import numpy as np
    return np.round(a, 2)


def _matrix_csv(report: dict) -> bytes:
    return report["Matrix"].to_csv(index=False).encode("utf-8-sig")


# ---------------------------------------------------------------- entry
def render(lang: str = "en"):
    global _LANG
    _LANG = lang
    st.title(_t("LIT_TITLE"))
    st.caption(_t("LIT_CAPTION"))
    mode = st.radio(_t("LIT_MODE"), [_t("LIT_MODE_IMPORT"), _t("LIT_MODE_ONLINE")],
                    horizontal=True, label_visibility="collapsed")
    with st.container(border=True):
        if mode == _t("LIT_MODE_IMPORT"):
            _panel_import()
        else:
            _panel_online()
    if "lit_res" in st.session_state:
        _render_results()
