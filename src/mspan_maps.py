# -*- coding: utf-8 -*-
"""Brain-map PNG rendering for the MSPAN desktop app (no Streamlit runtime).

atlas_view caches the 25 µm atlas with st.cache_resource; outside Streamlit
there is no runtime, so we patch the decorators to passthroughs before
importing (see project memory: offscreen MemoryError otherwise).
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

if not globals().get("_ST_PATCHED", False):
    _passthrough = lambda *a, **k: (lambda f: f)   # noqa: E731
    try:
        st.cache_data = _passthrough
        st.cache_resource = _passthrough
    except Exception:
        pass
    globals()["_ST_PATCHED"] = True

import atlas_view as av                              # noqa: E402

_ALLEN = None


def get_allen25():
    """Load (and memoize per process) the Allen 25 µm template/annotation."""
    global _ALLEN
    if _ALLEN is None:
        _ALLEN = av.allen25()
    return _ALLEN


def substance_png(values: dict, out_png, coronal: bool = False) -> Path:
    """Render one substance's region values as a filled Allen map PNG."""
    tpl, ann = get_allen25()
    if coronal:
        ann2d = ann[ann.shape[0] // 2]
        mirror = True
    else:
        ann2d = ann[:, :, ann.shape[2] // 2].T
        mirror = False
    png = av.render_main_png(ann2d, values, mirror_lr=mirror)
    out = Path(out_png)
    out.write_bytes(png)
    return out
