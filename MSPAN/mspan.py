# -*- coding: utf-8 -*-
"""MSPAN desktop application — Multi-omics Spatial Prediction framework for
Amino acid and polyamine Networks.

A fully standalone desktop program (no web browser involved):
  Tab ①  Query  — online PubMed search (disease × tissue × substance
                  category) or import an A-lib result Excel;
  Tab ②  Results — substance summary table + per-substance top regions;
  Tab ③  Figures — matrix heatmap, hotspot chart, literature comparison,
                  ML embedding/attention, and per-substance brain maps
                  (Allen 25 µm filled-atlas renders), all inside the app.

Outputs land in results/MSPAN_GUI_<timestamp>/ (MSPAN_report.xlsx + PNGs).

Launch via Launch_MSPAN.bat, or:
    B库\\.venv\\Scripts\\pythonw MSPAN\\mspan.py
"""
from __future__ import annotations

import math
import queue
import re
import shutil
import sys
import threading
import traceback
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import (BOTH, END, LEFT, X, Y, BooleanVar, StringVar, Tk, Toplevel,
                     filedialog, messagebox, ttk)
from tkinter.scrolledtext import ScrolledText
from tkinter.font import Font

ROOT = Path(__file__).resolve().parents[1]      # project root
sys.path.insert(0, str(ROOT / "src"))

import lit_bridge as lb                          # noqa: E402
import lit_charts as lc                          # noqa: E402
import mspan_ml as ml                            # noqa: E402

APP_NAME = ("MSPAN — Multi-omics Spatial Prediction framework for "
            "Amino acid and polyamine Networks")
RESULTS = ROOT / "results"
IMG_TARGET = 640        # max displayed image dimension (px)


def _safe_name(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(s))[:40]


ERRLOG = ROOT / "results" / "MSPAN_last_error.log"


def _log_exc(where: str, exc: BaseException):
    """Append uncaught exceptions to a log file (pythonw has no stderr)."""
    try:
        ERRLOG.parent.mkdir(parents=True, exist_ok=True)
        with open(ERRLOG, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {where}\n")
            f.write(traceback.format_exc())
    except Exception:
        pass


class App:
    def __init__(self, root: Tk):
        self.root = root
        root.title(APP_NAME)
        root.geometry("1060x780")
        self.q: queue.Queue = queue.Queue()
        self.cancel = threading.Event()
        self.worker: threading.Thread | None = None
        self.out_dir: Path | None = None
        self.summary_df = None
        self.top_df = None
        self.fig_items: list[tuple[str, Path]] = []
        self._img_ref = None
        self._brain_maps: dict[str, dict] = {}

        ttk.Label(root, text="🐭 " + APP_NAME,
                  font=("Segoe UI", 11, "bold")).pack(pady=6)

        # pythonw 下的异常黑洞对策: tkinter 回调与后台线程的未捕获异常
        # 一律写日志并在界面提示, 绝不静默消失
        def _tk_error(exc_type, exc, tb):
            _log_exc("tkinter callback", exc)
            messagebox.showerror("MSPAN — unexpected error",
                                 f"{exc}\n\n(details: {ERRLOG.name})")
        root.report_callback_exception = _tk_error

        self.nb = ttk.Notebook(root)
        self.nb.pack(fill=BOTH, expand=True, padx=10, pady=(0, 4))
        self._tab_query()
        self._tab_tables()
        self._tab_figures()

        self.root.after(150, self._drain)

    # ================================================== Tab ① query
    def _tab_query(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text=" ① Query ")

        box = ttk.LabelFrame(f, text=" Input ", padding=6)
        box.pack(fill=X)

        r1 = ttk.Frame(box); r1.pack(fill=X, pady=2)
        ttk.Label(r1, text="Disease (zh/en):", width=16).pack(side=LEFT)
        self.e_dis = ttk.Entry(r1)
        self.e_dis.pack(side=LEFT, fill=X, expand=True)
        self.e_dis.insert(0, "depression")
        ttk.Label(r1, text="Tissue (zh/en):", width=14).pack(side=LEFT, padx=(8, 0))
        self.e_tis = ttk.Entry(r1)
        self.e_tis.pack(side=LEFT, fill=X, expand=True)
        self.e_tis.insert(0, "serum")

        r2 = ttk.Frame(box); r2.pack(fill=X, pady=2)
        ttk.Label(r2, text="Category:", width=16).pack(side=LEFT)
        self.c_cat = ttk.Combobox(r2, state="readonly")
        self.c_cat.pack(side=LEFT, fill=X, expand=True)
        r3 = ttk.Frame(box); r3.pack(fill=X, pady=2)
        ttk.Label(r3, text="Custom substances:", width=16).pack(side=LEFT)
        self.e_custom = ttk.Entry(r3)
        self.e_custom.pack(side=LEFT, fill=X, expand=True)

        r4 = ttk.Frame(box); r4.pack(fill=X, pady=4)
        self.v_human = BooleanVar(value=True)
        self.v_review = BooleanVar(value=True)
        self.v_neg = BooleanVar(value=True)
        ttk.Checkbutton(r4, text="Human studies only",
                        variable=self.v_human).pack(side=LEFT)
        ttk.Checkbutton(r4, text="Exclude reviews",
                        variable=self.v_review).pack(side=LEFT, padx=6)
        ttk.Checkbutton(r4, text="Drop explicit no-difference",
                        variable=self.v_neg).pack(side=LEFT)
        ttk.Label(r4, text="Years:").pack(side=LEFT, padx=(12, 0))
        self.e_yf = ttk.Entry(r4, width=6); self.e_yf.pack(side=LEFT)
        ttk.Label(r4, text="–").pack(side=LEFT)
        self.e_yt = ttk.Entry(r4, width=6); self.e_yt.pack(side=LEFT)
        ttk.Label(r4, text="API Key:").pack(side=LEFT, padx=(12, 0))
        self.e_key = ttk.Entry(r4, width=16); self.e_key.pack(side=LEFT)

        r6 = ttk.Frame(box); r6.pack(fill=X, pady=2)
        ttk.Label(r6, text="Color palette:", width=16).pack(side=LEFT)
        self.c_palette = ttk.Combobox(r6, state="readonly",
                                      values=list(lc.PALETTES.keys()))
        self.c_palette.set("Classic (Nature)")
        self.c_palette.pack(side=LEFT, fill=X, expand=True)
        ttk.Label(r6, text="(applies to the next analysis)",
                  foreground="#777").pack(side=LEFT, padx=6)

        box2 = ttk.LabelFrame(f, text=" …or import an A-lib result Excel ",
                              padding=6)
        box2.pack(fill=X, pady=(6, 4))
        r5 = ttk.Frame(box2); r5.pack(fill=X)
        self.e_excel = ttk.Entry(r5)
        self.e_excel.pack(side=LEFT, fill=X, expand=True)
        ttk.Button(r5, text="Browse…", command=self.pick_excel).pack(
            side=LEFT, padx=6)

        bar = ttk.Frame(f); bar.pack(fill=X, pady=6)
        self.b_run = ttk.Button(bar, text="🚀 Start analysis",
                                command=self.start)
        self.b_run.pack(side=LEFT)
        self.b_stop = ttk.Button(bar, text="Cancel", command=self.stop,
                                 state="disabled")
        self.b_stop.pack(side=LEFT, padx=6)
        self.b_open = ttk.Button(bar, text="📂 Open output folder",
                                 command=self.open_out, state="disabled")
        self.b_open.pack(side=LEFT, padx=6)
        self.progress = ttk.Progressbar(bar, mode="determinate")
        self.progress.pack(side=LEFT, fill=X, expand=True, padx=8)

        lf = ttk.LabelFrame(f, text=" Log ", padding=4)
        lf.pack(fill=BOTH, expand=True)
        self.log = ScrolledText(lf, height=14, font=("Consolas", 9),
                                state="disabled")
        self.log.pack(fill=BOTH, expand=True)

        self.refresh_categories()

    # ================================================== Tab ② tables
    def _tab_tables(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text=" ② Results ")

        cols = ("Substance", "Control", "Differential", "Trend",
                "Primary source", "Matched name")
        wrap = ttk.Frame(f)
        wrap.grid(row=0, column=0, sticky="nswe", pady=(0, 2))
        f.rowconfigure(0, weight=1)
        f.columnconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=3)
        wrap.columnconfigure(1, weight=2)
        wrap.rowconfigure(0, weight=1)

        lf = ttk.LabelFrame(wrap, text=" Substances (click a row for detail) ",
                            padding=4)
        lf.grid(row=0, column=0, sticky="nsw e")
        self.tv = ttk.Treeview(lf, columns=cols, show="headings", height=22)
        widths = (110, 55, 80, 190, 110, 110)
        for c, w in zip(cols, widths):
            self.tv.heading(c, text=c)
            self.tv.column(c, width=w, anchor="w")
        ysb = ttk.Scrollbar(lf, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=ysb.set)
        self.tv.pack(side=LEFT, fill=BOTH, expand=True)
        ysb.pack(side=LEFT, fill=Y)
        self.tv.bind("<<TreeviewSelect>>", self._on_row)

        self.detail = ttk.LabelFrame(wrap, text=" Detail ", padding=6)
        self.detail.grid(row=0, column=1, sticky="nswe")
        self.d_name = ttk.Label(self.detail, text="—",
                                font=("Segoe UI", 10, "bold"))
        self.d_name.pack(anchor="w")
        dcols = ("Rank", "Region", "Value", "Normalized")
        self.dt = ttk.Treeview(self.detail, columns=dcols, show="headings",
                               height=10)
        for c, w in zip(dcols, (40, 150, 90, 80)):
            self.dt.heading(c, text=c)
            self.dt.column(c, width=w, anchor="w")
        self.dt.pack(fill=BOTH, expand=True, pady=4)
        self.d_img = ttk.Label(self.detail, text="(brain map appears here)")
        self.d_img.pack(anchor="center", pady=4)
        self._current_map = None
        ttk.Button(self.detail, text="💾 Save current map as…",
                   command=self.save_map).pack(anchor="w", pady=(2, 0))

        # ---- overview chart strip (click a thumbnail to enlarge) ----
        strip = ttk.LabelFrame(f, text=" Overview charts "
                                "(click to enlarge in the Figures tab) ",
                               padding=4)
        strip.grid(row=1, column=0, columnspan=2, sticky="we", pady=(6, 0))
        f.rowconfigure(1, weight=0)
        self.strip_inner = ttk.Frame(strip)
        self.strip_inner.pack(fill=X)
        self._thumb_refs: list = []
        self._thumb_targets: list = []

    # ================================================== Tab ③ figures
    def _tab_figures(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text=" ③ Figures ")

        top = ttk.Frame(f); top.pack(fill=X)
        ttk.Label(top, text="Figure:").pack(side=LEFT)
        self.c_fig = ttk.Combobox(top, state="readonly",
                                  textvariable=StringVar(), width=52)
        self.c_fig.pack(side=LEFT, padx=6)
        self.c_fig.bind("<<ComboboxSelected>>", lambda e: self.show_fig())
        ttk.Button(top, text="◀ Prev", command=lambda: self.step_fig(-1)) \
            .pack(side=LEFT, padx=2)
        ttk.Button(top, text="Next ▶", command=lambda: self.step_fig(1)) \
            .pack(side=LEFT, padx=2)
        ttk.Button(top, text="💾 Save as…", command=self.save_fig) \
            .pack(side=LEFT, padx=8)
        ttk.Button(top, text="Open folder", command=self.open_out) \
            .pack(side=LEFT, padx=2)

        self.fig_area = ttk.Label(f, text="Run an analysis first — figures "
                                  "will appear here.", anchor="center")
        self.fig_area.pack(fill=BOTH, expand=True, pady=8)

    # ================================================== helpers
    def refresh_categories(self):
        try:
            cats = lb.en_categories() + ["Custom…"]
        except FileNotFoundError as exc:
            self.say(f"[!] {exc}")
            cats = ["Custom…"]
        cur = self.c_cat.get()
        self.c_cat["values"] = cats
        self.c_cat.set(cur if cur in cats else cats[0])

    def pick_excel(self):
        p = filedialog.askopenfilename(
            title="Choose an A-lib result Excel",
            filetypes=[("Excel", "*.xlsx")])
        if p:
            self.e_excel.delete(0, END)
            self.e_excel.insert(0, p)

    def say(self, msg: str):
        self.q.put(("log", str(msg)))

    def _drain(self):
        try:
            while True:
                try:
                    kind, val = self.q.get_nowait()
                except queue.Empty:
                    break
                try:
                    if kind == "log":
                        self.log.configure(state="normal")
                        self.log.insert(END, val + "\n")
                        self.log.see(END)
                        self.log.configure(state="disabled")
                    elif kind == "progress":
                        i, n = val
                        self.progress.configure(maximum=max(n, 1), value=i)
                    elif kind == "show_results":
                        self._populate_results()
                        self.nb.select(1)
                    elif kind == "done":
                        self.b_run.configure(state="normal")
                        self.b_stop.configure(state="disabled")
                        self.b_open.configure(state="normal")
                        if val:
                            messagebox.showinfo("MSPAN", val)
                    elif kind == "error":
                        self.b_run.configure(state="normal")
                        self.b_stop.configure(state="disabled")
                        messagebox.showerror("MSPAN", val)
                except Exception as exc:   # 单条消息失败不断循环
                    _log_exc("drain message", exc)
        finally:
            self.root.after(150, self._drain)   # 永远续订, 不被异常杀死

    def _populate_results(self):
        # summary table (iid = row index; substance names may repeat)
        self.tv.delete(*self.tv.get_children())
        for i, (_, r) in enumerate(self.summary_df.iterrows()):
            self.tv.insert("", "end", iid=f"row{i}",
                           values=(r["Substance"], r["Control studies"],
                                   r["Differential studies"], r["Trend"] or "-",
                                   r["Primary source"],
                                   str(r["Matched name"])[:24]),
                           tags=(str(r["Substance"]),))
        # figure list
        items = []
        if self.out_dir:
            for p in sorted(self.out_dir.glob("*.png")):
                label = p.stem.replace("_", " ")
                if p.stem.startswith("brainmap_"):
                    label = p.stem.replace("brainmap_", "Brain map — ") \
                                  .replace("_sagittal", " (sagittal)") \
                                  .replace("_coronal", " (coronal)")
                items.append((label, p))
        self.fig_items = items
        self.c_fig["values"] = [lab for lab, _ in items]
        if items:
            self.c_fig.current(0)
            self.show_fig()

        # ---- overview thumbnails in the Results tab ----
        for w in self.strip_inner.winfo_children():
            w.destroy()
        self._thumb_refs, self._thumb_targets = [], []
        wanted = ["literature_comparison", "trend_donut", "matrix_heatmap",
                  "coverage_chart", "evidence_scatter", "hotspot_regions"]
        by_stem = {p.stem: (lab, p) for lab, p in items}
        picked = [by_stem[s] for s in wanted if s in by_stem]
        for idx, (lab, path) in enumerate(picked[:6]):
            cell = ttk.Frame(self.strip_inner, padding=(2, 2))
            cell.grid(row=0, column=idx, sticky="we")
            self.strip_inner.columnconfigure(idx, weight=1)
            ph = self._load_photo(path, target=220)
            th = ttk.Label(cell, image=ph, anchor="center")
            th.pack(fill=X)
            cap = ttk.Label(cell, text=lab.split(" (")[0][:26],
                            anchor="center", foreground="#555")
            cap.pack(fill=X)
            self._thumb_refs.append(ph)
            self._thumb_targets.append(lab)
            for wid in (th, cap):
                wid.bind("<Button-1>",
                         lambda e, L=lab: self._enlarge(L))
        self.nb.select(1)

    def save_fig(self):
        """Save the current Figures-tab image to any location."""
        labels = [lab for lab, _ in self.fig_items]
        if not labels or self.c_fig.get() not in labels:
            messagebox.showinfo("MSPAN", "No figure selected.")
            return
        path = self.fig_items[labels.index(self.c_fig.get())][1]
        dest = filedialog.asksaveasfilename(
            title="Save figure as", initialfile=Path(path).name,
            defaultextension=".png",
            filetypes=[("PNG image", "*.png")])
        if dest:
            shutil.copyfile(path, dest)
            messagebox.showinfo("MSPAN", "Saved: " + dest)

    def save_map(self):
        """Save the brain map shown in the Results detail pane."""
        if not self._current_map or not self._current_map.exists():
            messagebox.showinfo("MSPAN", "No brain map selected — click "
                               "a substance row first.")
            return
        dest = filedialog.asksaveasfilename(
            title="Save brain map as",
            initialfile=self._current_map.name,
            defaultextension=".png",
            filetypes=[("PNG image", "*.png")])
        if dest:
            shutil.copyfile(self._current_map, dest)
            messagebox.showinfo("MSPAN", "Saved: " + dest)

    def _enlarge(self, label: str):
        labels = [lab for lab, _ in self.fig_items]
        if label in labels:
            self.c_fig.set(label)
            self.show_fig()
        self.nb.select(2)

    # ------------------------------------------------ detail pane
    def _on_row(self, _e=None):
        sel = self.tv.selection()
        if not sel or self.top_df is None or self.top_df.empty:
            return
        tags = self.tv.item(sel[0], "tags")
        sub = tags[0] if tags else sel[0]
        self.d_name.configure(text=sub)
        self.dt.delete(*self.dt.get_children())
        if "Substance" not in self.top_df.columns:
            return
        hit = self.top_df[self.top_df["Substance"] == sub]
        for _, r in hit.iterrows():
            self.dt.insert("", "end", values=(
                int(r["Rank"]), r["Region name"], f"{r['Value']:.4g}",
                f"{r['Normalized']:.3f}"))
        p = self._brain_maps.get(sub, {}).get("sagittal")
        self._current_map = Path(p) if p else None
        if p is None or not Path(p).exists():
            self.d_img.configure(image="", text="(brain map not rendered)")
            self.d_img.image = None
        else:
            self._img_ref = self._load_photo(Path(p))
            self.d_img.configure(image=self._img_ref, text="")
            self.d_img.image = self._img_ref

    # ------------------------------------------------ figure pane
    def _load_photo(self, path: Path, target: int | None = None):
        from tkinter import PhotoImage as TKPhoto
        ph = TKPhoto(file=str(path))
        w, h = ph.width(), ph.height()
        factor = max(1, math.ceil(max(w, h) / (target or IMG_TARGET)))
        if factor > 1:
            try:
                ph = ph.subsample(factor, factor)
            except Exception:
                pass
        return ph

    def show_fig(self):
        labels = [lab for lab, _ in self.fig_items]
        if self.c_fig.get() not in labels:
            return
        path = self.fig_items[labels.index(self.c_fig.get())][1]
        self._img_ref = self._load_photo(path)
        self.fig_area.configure(image=self._img_ref, text="")
        self.fig_area.image = self._img_ref

    def step_fig(self, delta: int):
        labels = [lab for lab, _ in self.fig_items]
        if not labels:
            return
        try:
            i = labels.index(self.c_fig.get())
        except ValueError:
            i = 0
        i = (i + delta) % len(labels)
        self.c_fig.current(i)
        self.show_fig()

    # ================================================== run / stop
    def start(self):
        mode = "excel" if self.e_excel.get().strip() else "online"
        self.b_run.configure(state="disabled")
        self.b_stop.configure(state="normal")
        self.b_open.configure(state="disabled")
        self.cancel.clear()
        self.log.configure(state="normal")
        self.log.delete("1.0", END)
        self.log.configure(state="disabled")
        self.worker = threading.Thread(
            target=self._work, args=(mode,), daemon=True)
        self.worker.start()

    def stop(self):
        self.cancel.set()
        self.say("[!] Cancellation requested — takes effect at the next "
                 "substance boundary…")

    def open_out(self):
        if self.out_dir and self.out_dir.exists():
            webbrowser.open(self.out_dir.as_uri())

    def _work(self, mode: str):
        try:
            log = self.say
            lc.set_palette(self.c_palette.get()
                           if hasattr(self, "c_palette")
                           else "Classic (Nature)")
            if mode == "excel":
                path = Path(self.e_excel.get().strip())
                if not path.exists():
                    self.q.put(("error", f"File not found: {path}"))
                    return
                res = lb.parse_result_excel(path)
                label = path.stem
                log(f"Imported: {label}")
            else:
                dis = self.e_dis.get().strip()
                tis = self.e_tis.get().strip()
                cat = self.c_cat.get()
                custom = (self.e_custom.get().strip()
                          if cat == "Custom…" else "")
                if not dis or not tis or (cat == "Custom…" and not custom):
                    self.q.put(("error", "Fill in disease, tissue and a "
                               "substance category (or custom list) first"))
                    return
                log("Connecting to PubMed (NCBI E-utilities)…")
                res = lb.run_pubmed(
                    dis, tis, cat, custom,
                    humans_only=self.v_human.get(),
                    exclude_reviews=self.v_review.get(),
                    filter_negation=self.v_neg.get(),
                    year_from=self.e_yf.get().strip(),
                    year_to=self.e_yt.get().strip(),
                    api_key=self.e_key.get().strip(),
                    log=log,
                    progress=lambda i, n, s: (
                        self.q.put(("progress", (i, n))),
                        log(f"[{i}/{n}] {s}")),
                    cancel_event=self.cancel)

            subs = res["substances"]
            subs = subs[subs["diff"] > 0]
            if subs.empty:
                self.q.put(("error", "No substance with >0 differential "
                           "studies — nothing to analyse"))
                return
            log(f"{len(subs)} differential substances; matching local "
                "brain atlases… (first MetaVision3D run is slow)")
            rep = lb.build_report(
                subs, top_n=5,
                progress=lambda i, n, s: (
                    self.q.put(("progress", (i, n))),
                    log(f"  [{i}/{n}] {s}")))

            log("Running DTIAM-style machine-learning module…")
            ml_evr = None
            try:
                ml_out = ml.run_ml(rep["Matrix"], rep["Summary"])
                if "ML note" in ml_out:
                    log("  " + ml_out["ML note"].iloc[0, 0])
                else:
                    ml_evr = ml_out.get("_pc_explained")
                    for k, v in ml_out.items():
                        if not k.startswith("_"):
                            rep[k] = v
                    log("  ML module finished")
            except Exception as exc:
                log(f"  ML module skipped: {exc}")

            tag = datetime.now().strftime("%Y%m%d_%H%M%S")
            out = RESULTS / f"MSPAN_GUI_{tag}"
            out.mkdir(parents=True, exist_ok=True)
            self.out_dir = out
            lb.export_excel(out / "MSPAN_report.xlsx", rep,
                            label=res.get("meta", {}).get("disease", ""))

            pngs = []
            if not rep["Matrix"].empty:
                lc.matrix_png(rep["Matrix"], out / "matrix_heatmap.png")
                pngs.append("matrix_heatmap")
            if not rep["Hotspots"].empty:
                lc.hotspot_png(rep["Hotspots"], out / "hotspot_regions.png")
                pngs.append("hotspot_regions")
            if not rep["Summary"].empty:
                lc.diff_bar_png(rep["Summary"],
                                out / "literature_comparison.png")
                lc.trend_donut_png(rep["Summary"], out / "trend_donut.png")
                lc.evidence_scatter_png(rep["Summary"],
                                        out / "evidence_scatter.png")
                pngs += ["literature_comparison", "trend_donut",
                         "evidence_scatter"]
            if not rep["Coverage"].empty:
                lc.coverage_png(rep["Coverage"], out / "coverage_chart.png")
                pngs.append("coverage_chart")
            if "ML embeddings" in rep:
                lc.ml_embedding_png(rep["ML embeddings"],
                                    out / "ml_embedding.png", ml_evr)
                lc.ml_attention_png(rep["ML attention (regions)"],
                                    out / "ml_attention.png")
                pngs += ["ml_embedding", "ml_attention"]

            # ---- in-app brain maps (Allen 25 µm filled atlases) ----
            log("Rendering brain maps… (first run loads the Allen atlas, "
                "about 1-3 minutes)")
            import mspan_maps as mp
            self._brain_maps = {}
            located = rep["Summary"][rep["Summary"]["Primary source"]
                                     != "Not found"]
            for i, (_, r) in enumerate(located.iterrows(), 1):
                if self.cancel.is_set():
                    log("[!] cancelled — brain maps truncated")
                    break
                vals = rep["_region_values"].get(r["Substance"], {})
                if not vals:
                    continue
                safe = _safe_name(r["Substance"])
                try:
                    p1 = mp.substance_png(vals, out / f"brainmap_{safe}"
                                          "_sagittal.png", coronal=False)
                    p2 = mp.substance_png(vals, out / f"brainmap_{safe}"
                                          "_coronal.png", coronal=True)
                    self._brain_maps[r["Substance"]] = {
                        "sagittal": p1, "coronal": p2}
                    pngs.append(f"brainmap:{safe}")
                except Exception as exc:
                    log(f"  brain map failed for {r['Substance']}: {exc}")
                self.q.put(("progress", (i, len(located))))
                log(f"  [{i}/{len(located)}] brain map: {r['Substance']}")

            self.summary_df = rep["Summary"]
            self.top_df = rep["Top regions"]
            located_n = int((self.summary_df["Primary source"]
                             != "Not found").sum())
            self.q.put(("show_results", None))
            self.q.put(("done",
                        f"Done: located {located_n}/{len(subs)} substances\n"
                        f"Output: {out}\n(MSPAN_report.xlsx + "
                        f"{len(pngs)} figures)"))
        except Exception:
            self.q.put(("error", traceback.format_exc()))


def main():
    root = Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    if "--selftest" in sys.argv:      # dependency check only, no GUI
        print("MSPAN selftest OK:", APP_NAME)
        print("ROOT:", ROOT)
    else:
        main()
