# -*- coding: utf-8 -*-
"""中英双语 UI 文案。t(lang, key, **kw) 取词; REGION/SAMPLE/OMIC/AGE 提供双语实体名。"""

T = {
    # ---- 全局
    "APP_TITLE": {"zh": "🐭 MSPAN · 小鼠脑空间代谢分布查询系统",
                  "en": "🐭 MSPAN · Mouse Brain Metabolite Atlas"},
    "APP_CAPTION": {
        "zh": "Multi-omics Spatial Prediction framework for Amino acid and "
              "polyamine Networks · 数据源: MetaVision3D / METASPACE / Allen CCF / "
              "MBSMA / 衰老图谱 / 空间转录组",
        "en": "Multi-omics Spatial Prediction framework for Amino acid and "
              "polyamine Networks (MSPAN) · Data: MetaVision3D (WT×2 / 5xFAD "
              "Alzheimer's / Gaa-/- Pompe) · METASPACE (142 public mouse-brain MSI "
              "datasets) · Atlas: Allen CCF · Cross-ref: MBSMA · Aging atlas · "
              "Spatial transcriptomics"},
    "LANG_LABEL": {"zh": "🌐 Language / 语言", "en": "🌐 Language / 语言"},
    "VIEW_ATLAS": {"zh": "🧠 图谱总览", "en": "🧠 Atlas Overview"},
    "VIEW_OVERLAY": {"zh": "🎨 多物质叠加", "en": "🎨 Multi-metabolite Overlay"},
    "VIEW_PIXEL": {"zh": "🗺️ 层面浏览(像素级)", "en": "🗺️ Section Browser (pixels)"},
    "VIEW_TABLES": {"zh": "📊 排名 / 对比 / 数据表",
                    "en": "📊 Ranking / Comparison / Tables"},
    "VIEW_MBSMA": {"zh": "🔁 MBSMA 明细", "en": "🔁 MBSMA Details"},
    "VIEW_META": {"zh": "🌐 METASPACE 离子图", "en": "🌐 METASPACE Ion Images"},
    "VIEW_LIT": {"zh": "📚 文献→脑区(A库整合)", "en": "📚 Literature→Brain (A-lib)"},
    # ---- 文献→脑区 视图
    "LIT_TITLE": {"zh": "📚 文献差异物质 → 脑区定位与总统计",
                  "en": "📚 Literature Hits → Brain Regions & Stats"},
    "LIT_CAPTION": {"zh": "输入 A库(PubMed 文献挖掘)的检索条件或导入其结果 Excel,"
                         "程序自动把物质匹配到 B库 各数据库,输出对应脑区位置和总统计。",
                    "en": "Enter A-lib (PubMed mining) query or import its result "
                          "Excel; substances are matched to local atlases to give "
                          "brain-region locations and summary statistics."},
    "LIT_MODE": {"zh": "输入方式", "en": "Input mode"},
    "LIT_MODE_IMPORT": {"zh": "📄 导入 A库 结果 Excel", "en": "📄 Import A-lib Excel"},
    "LIT_MODE_ONLINE": {"zh": "🔎 在线检索 PubMed(调 A库)", "en": "🔎 Online PubMed search (A-lib)"},
    "LIT_PICK_FILE": {"zh": "选择 A库 已有结果(含示例)", "en": "Pick an existing A-lib result"},
    "LIT_UPLOAD": {"zh": "或上传 A库 结果 Excel", "en": "Or upload an A-lib result Excel"},
    "LIT_UPLOAD_HELP": {"zh": "即 pubmed_meta_miner 输出的 Excel(含“汇总”表)",
                        "en": "The Excel workbook written by pubmed_meta_miner"},
    "LIT_DISEASE": {"zh": "① 疾病(中/英)", "en": "① Disease (zh/en)"},
    "LIT_TISSUE": {"zh": "② 组织/部位(中/英)", "en": "② Tissue (zh/en)"},
    "LIT_CATEGORY": {"zh": "③ 物质种类", "en": "③ Substance category"},
    "LIT_CUSTOM": {"zh": "自定义…", "en": "Custom…"},
    "LIT_CUSTOM_SUBS": {"zh": "物质列表(逗号/分号分隔, 中文需在 A库 词典内)",
                        "en": "Substances (comma/semicolon separated)"},
    "LIT_OPTS": {"zh": "检索选项", "en": "Search options"},
    "LIT_HUMANS": {"zh": "仅人类研究", "en": "Humans only"},
    "LIT_NOREVIEW": {"zh": "排除综述", "en": "Exclude reviews"},
    "LIT_NEGATION": {"zh": "剔除“明确无差异”", "en": "Drop no-difference"},
    "LIT_YFROM": {"zh": "年份从", "en": "Year from"},
    "LIT_YTO": {"zh": "年份到", "en": "Year to"},
    "LIT_RUN": {"zh": "🚀 开始检索并定位脑区", "en": "🚀 Search & locate"},
    "LIT_RUNNING": {"zh": "正在检索 PubMed…", "en": "Searching PubMed…"},
    "LIT_DONE": {"zh": "检索完成", "en": "Done"},
    "LIT_NEED_INPUT": {"zh": "请先填写 疾病、组织 和 物质(或选类别)",
                       "en": "Fill disease, tissue and substances first"},
    "LIT_ONLYDIFF": {"zh": "只看提示有差异的物质", "en": "Differential substances only"},
    "LIT_NO_DIFF": {"zh": "没有“提示差异>0”的物质,可关闭上方开关查看全部",
                    "en": "No differential substances; toggle off the filter to see all"},
    "LIT_SUBS_TABLE": {"zh": "物质文献统计表", "en": "Substance literature stats"},
    "LIT_BUILDING": {"zh": "匹配本地数据库并计算脑区统计…(MV3D 首次较慢)",
                     "en": "Matching local atlases… (first MV3D run is slow)"},
    "LIT_M_TOTAL": {"zh": "输入物质", "en": "Substances"},
    "LIT_M_DIFF": {"zh": "提示差异", "en": "Differential"},
    "LIT_M_LOCATED": {"zh": "可定位脑区", "en": "Located"},
    "LIT_M_MISS": {"zh": "无法定位", "en": "Not located"},
    "LIT_COVERAGE": {"zh": "各库覆盖率", "en": "Coverage by source"},
    "LIT_TOPREG": {"zh": "每物质 Top 脑区", "en": "Top regions per substance"},
    "LIT_HOTSPOT": {"zh": "热点脑区(被最多差异物质富集)", "en": "Hotspot regions"},
    "LIT_MATRIX": {"zh": "物质 × 脑区 矩阵", "en": "Substance × region matrix"},
    "LIT_MATRIX_NOTE": {"zh": "数值为按物质归一化的相对值(最高脑区=1);跨库来源不同,"
                             "可比的是排名而非绝对浓度。",
                        "en": "Values are per-substance normalized (max region = 1); "
                              "compare rankings, not absolute concentrations."},
    "LIT_NORM_V": {"zh": "归一化值", "en": "Normalized"},
    "LIT_DIFF_N": {"zh": "差异 {n}/{t} 篇", "en": "{n}/{t} differential"},
    "LIT_PRIMARY": {"zh": "主源 {s}", "en": "source {s}"},
    "LIT_HITS": {"zh": "各库命中", "en": "Hits"},
    "LIT_NO_REGION": {"zh": "该物质在 B库 定量库中未命中, 无法给出脑区值",
                      "en": "Not found in quantitative atlases; no region values"},
    "LIT_UNMATCHED": {"zh": "全部库均未命中", "en": "Unmatched in all sources"},
    "LIT_DL_XLSX": {"zh": "⬇️ 下载完整 Excel(多表)", "en": "⬇️ Download Excel (multi-sheet)"},
    "LIT_DL_CSV": {"zh": "⬇️ 下载矩阵 CSV", "en": "⬇️ Download matrix CSV"},
    # ---- 文献→脑区 · 物质脑区图谱
    "LIT_ATLAS": {"zh": "🧠 物质脑区图谱(选择物质查看分布)",
                  "en": "🧠 Substance brain map (pick a substance)"},
    "LIT_ATLAS_PICK": {"zh": "选择物质(按差异文献数排序)",
                       "en": "Substance (sorted by differential counts)"},
    "LIT_PLANE": {"zh": "切面", "en": "Plane"},
    "LIT_SAG_MID": {"zh": "矢状(正中)", "en": "Sagittal (midline)"},
    "LIT_COR_MID": {"zh": "冠状(中部)", "en": "Coronal (middle)"},
    "LIT_ATLAS_LOADING": {"zh": "加载 Allen 25µm 图谱…(首次约 2-4 分钟, 之后秒开)",
                          "en": "Loading Allen 25µm atlas… (first run 2-4 min)"},
    "LIT_ATLAS_FAIL": {"zh": "脑区图谱渲染失败: {err}", "en": "Brain map failed: {err}"},
    "LIT_DL_MAP": {"zh": "⬇️ 下载本图 PNG", "en": "⬇️ Download PNG"},
    "LIT_LITBAR": {"zh": "📚 文献证据对比图", "en": "📚 Literature evidence per substance"},
    # ---- DTIAM-style ML 模块
    "ML_TITLE": {"zh": "机器学习模块 (DTIAM 式自监督多任务学习)",
                 "en": "Machine-learning module (DTIAM-style self-supervised multi-task learning)"},
    "ML_CAPTION": {"zh": "按 Lu et al. (DTIAM, Nat Commun 2025) 范式适配: 掩码重建预训练"
                         "(公式4-7类比)+自注意力(公式1-3)+k折袋装堆叠下游预测(公式9-10)。",
                   "en": "Adapted from the DTIAM paradigm (Lu et al., Nat Commun 2025): "
                         "masked-reconstruction pre-training (analogues of Eqs. 4-7), "
                         "self-attention (Eqs. 1-3) and bagged k-fold stacked downstream "
                         "prediction (Eqs. 9-10)."},
    "ML_RUNNING": {"zh": "训练自监督模型并做交叉验证预测…",
                   "en": "Training self-supervised model and cross-validated prediction…"},
    "ML_NOTE": {"zh": "注意: 该模块为 DTIAM 范式在小样本表格数据上的适配, 不是 DTIAM 原模型; "
                      "OOF 指标反映当前样本量下的真实可预测性。",
                "en": "Note: this module adapts the DTIAM paradigm to small tabular "
                      "profiles; it is not the original DTIAM model. OOF metrics reflect "
                      "predictability at the current sample size."},
    "SIDEBAR": {"zh": "查询设置", "en": "Query settings"},
    "SIDEBAR_SAMPLES": {"zh": "样本(疾病组)", "en": "Samples (disease groups)"},
    "SIDEBAR_OMICS": {"zh": "组学", "en": "Omics"},
    "SIDEBAR_GRAN": {"zh": "脑区粒度(表格)", "en": "Region granularity (tables)"},
    "GRAN_MAJOR": {"zh": "主要脑区(推荐)", "en": "Major regions (recommended)"},
    "GRAN_FINE": {"zh": "Allen 细分脑区", "en": "Allen fine regions"},
    "SIDEBAR_TOPN": {"zh": "排名 Top N", "en": "Ranking Top N"},
    # ---- 跨库搜索
    "SEARCH_LABEL": {"zh": "🔍 物质 / 基因 (跨库自动匹配, 多库命中可自选; 回车提交)",
                     "en": "🔍 Substance / gene (cross-database auto-match; "
                           "multiple hits selectable; press Enter)"},
    "SEARCH_HELP": {"zh": "示例: Glucose · LPA 18:1 · Penk · Lactic acid · "
                          "中文不支持, 请用英文名",
                    "en": "Examples: Glucose · LPA 18:1 · Penk · Lactic acid"},
    "HITS_N": {"zh": "命中 {n} 条 (多库), 选择:", "en": "{n} hits (databases) — pick one:"},
    "HIT_CAPTION": {"zh": "命中: [{src}] {key}", "en": "Hit: [{src}] {key}"},
    "NO_MATCH": {"zh": "未找到 “{q}”。可试: Glucose / LPA 18:1 / Penk / Lactic acid",
                 "en": "No match for “{q}”. Try: Glucose / LPA 18:1 / Penk / Lactic acid"},
    "EMPTY_SEARCH": {"zh": "👆 输入名称开始跨库检索",
                     "en": "👆 Type a name to search across databases"},
    # ---- 总览控件
    "PLANE": {"zh": "切面", "en": "Plane"},
    "CORONAL": {"zh": "冠状", "en": "Coronal"},
    "SAGITTAL": {"zh": "矢状", "en": "Sagittal"},
    "SAMPLE_OMICS": {"zh": "样本 · 组学", "en": "Sample · Omics"},
    "AGE_LABEL": {"zh": "年龄段", "en": "Age group"},
    "SEX_LABEL": {"zh": "性别", "en": "Sex"},
    "SEX_ALL": {"zh": "全部", "en": "All"},
    "SEX_F": {"zh": "雌性", "en": "Female"},
    "SEX_M": {"zh": "雄性", "en": "Male"},
    "MBSMA_COND": {"zh": "MBSMA 状态", "en": "MBSMA condition"},
    "SUB_META": {"zh": "物质(代谢物)", "en": "Substance (metabolite)"},
    "SUB_MV": {"zh": "物质", "en": "Substance"},
    "SUB_MV_HELP": {"zh": "110 种物质, 可输入筛选",
                    "en": "110 substances — type to filter"},
    "AGING_MISS": {"zh": "衰老图谱未导入 (src/import_aging.py)",
                   "en": "Aging atlas not imported (src/import_aging.py)"},
    "NOT_BUILT": {"zh": "尚未构建数据库,请先运行 README 中的构建脚本。",
                  "en": "Database not built yet — run the build scripts in README."},
    "MBSMA_MISS": {"zh": "MBSMA 数据未导入。", "en": "MBSMA data not imported."},
    "NO_PAIR": {"zh": "所选样本/组学下无该物质数据。",
                "en": "No data for this substance under the selected samples/omics."},
    "SRC_LABEL": {"zh": "数据来源", "en": "Data source"},
    "SRC_MV": {"zh": "MetaVision3D 样本", "en": "MetaVision3D samples"},
    "SRC_MBSMA": {"zh": "MBSMA 脑区均值", "en": "MBSMA region means"},
    "SRC_STA": {"zh": "🌐 空间转录组(基因)", "en": "🌐 Spatial transcriptomics (gene)"},
    "SRC_AGING": {"zh": "🧓 衰老脑代谢图谱(定量)", "en": "🧓 Aging brain metabolome (quant.)"},
    "SRC_HELP": {"zh": "Digital Brain 空间转录组: 29,655 基因 × 1377 脑区 "
                     "(Stereo-seq, mouse_f001 左半球); 衰老图谱: Ding et al. 2021, "
                     "853 代谢物 × 10 脑区定量 (ng/g 鲜重)",
                 "en": "Digital Brain spatial transcriptomics: 29,655 genes × "
                       "1,377 regions (Stereo-seq, mouse_f001 left hemisphere); "
                       "Aging atlas: Ding et al. 2021, 853 metabolites × "
                       "10 regions, concentration ng/g fresh weight"},
    "GENE_IN": {"zh": "基因名 (如 Penk / Pvalb / Gad1 / Slc17a7)",
                "en": "Gene (e.g. Penk / Pvalb / Gad1 / Slc17a7)"},
    # ---- 总览面板
    "RANK_TITLE": {"zh": "脑区数值排名", "en": "Region value ranking"},
    "SEARCH_REGION": {"zh": "搜索脑区", "en": "Search region",
                      "ph_zh": "如 CB / 小脑 / HP", "ph_en": "e.g. CB / cortex / HP"},
    "RANK_NOTE": {"zh": "数值 = 脑区内平均信号(跨样本/层面相对比较)",
                  "en": "Value = mean signal per region (relative comparison)"},
    "SHOW_FINE": {"zh": "显示细分区边界", "en": "Show fine region boundaries"},
    "BOUND_W": {"zh": "边界粗细 ×", "en": "Boundary width ×"},
    "BOUND_W_HELP": {"zh": "实时调整分区边界线宽, 下载 PNG 同步",
                     "en": "Adjust boundary width in real time; applied to PNG too"},
    "HIGHLIGHT": {"zh": "🎯 高亮脑区(对应左侧排名)",
                  "en": "🎯 Highlight region (matches left ranking)"},
    "NONE_OPT": {"zh": "(无)", "en": "(none)"},
    "DL_PNG": {"zh": "下载 PNG(无标注, 论文用)",
               "en": "Download PNG (no labels, publication-ready)"},
    "CUT_POS": {"zh": "切面位置", "en": "Cut position"},
    "TOP_REGIONS": {"zh": "Top 脑区", "en": "Top regions"},
    "PLANE_NAV": {"zh": "层面导航(点击缩略图跳转)",
                  "en": "Plane navigator (click a thumbnail to jump)"},
    "AP_AXIS": {"zh": "AP 层面轴", "en": "AP plane axis"},
    "SAG_AXIS": {"zh": "矢状切片轴", "en": "Sagittal section axis"},
    "MIRRORED": {"zh": "左右已镜像(左=脑左)", "en": "mirrored (left = brain left)"},
    "ANT_LEFT": {"zh": "前(嗅球)在左", "en": "anterior (olfactory) on the left"},
    "HOVER_TIP": {"zh": "鼠标悬停脑区可查看名称与数值",
                  "en": "hover a region to see its name & value"},
    "HDR_CORONAL": {"zh": "冠状 AP≈{ap:.2f} mm (分箱 B{b}/12)",
                    "en": "coronal AP≈{ap:.2f} mm (bin B{b}/12)"},
    "HDR_SAG": {"zh": "矢状切片 {i}/{n}", "en": "sagittal section {i}/{n}"},
    "AGE_ALL": {"zh": "全年龄(3周–92周)", "en": "all ages (3–92 weeks)"},
    "CONC_UNIT": {"zh": "定量浓度 ng/g 鲜重", "en": "concentration, ng/g fresh weight"},
    "HDR_DING": {"zh": "{k} · Ding 2021 衰老脑代谢图谱 · {age} · {sex} · 定量浓度 ng/g 鲜重",
                 "en": "{k} · Ding 2021 Aging Brain Metabolome Atlas · {age} · "
                       "{sex} · ng/g fresh weight"},
    "HDR_STA": {"zh": "{k} · Digital Brain 空间转录组 · mouse_f001 (左半球, 123 冠状切片)",
                "en": "{k} · Digital Brain spatial transcriptomics · mouse_f001 "
                      "(left hemisphere, 123 coronal sections)"},
    "HDR_MBSMA": {"zh": "{k} · MBSMA · {cond}", "en": "{k} · MBSMA · {cond}"},
    "AGE_ALL_TXT": {"zh": "全年龄(3周–92周)", "en": "all ages (3–92 weeks)"},
    "SEX_MERGED": {"zh": "雌雄合并", "en": "males + females"},
    "SAG_NOTE_RB": {"zh": "MBSMA / 空间转录组为脑区均值数据(无逐切片信息),"
                        "矢状视图显示正中切面分区填色。",
                    "en": "MBSMA / spatial transcriptomics are region-level means "
                          "(no per-section data); sagittal view shows the midline "
                          "region map."},
    "NO_SIGNAL": {"zh": "当前层面无信号,拖动 AP 轴试试。",
                  "en": "No signal at this plane — try the AP axis."},
    # ---- 其它视图
    "NO_MATCH_GLOBAL": {"zh": "未找到匹配物质(MetaVision3D / MBSMA / METASPACE 均无)。",
                        "en": "No match (MetaVision3D / MBSMA / METASPACE all empty)."},
    "EMPTY_INFO": {"zh": "👆 输入物质名开始查询。下面是当前数据库概览。",
                   "en": "👆 Type a substance name to query. Database overview below."},
    "M_MV_SUB": {"zh": "MetaVision3D 物质", "en": "MetaVision3D substances"},
    "M_SAMPLES": {"zh": "样本", "en": "Samples"},
    "M_OMICS": {"zh": "组学", "en": "Omics"},
    "M_MBSMA": {"zh": "MBSMA 条目", "en": "MBSMA entries"},
    "M_DS": {"zh": "METASPACE 小鼠脑数据集", "en": "METASPACE mouse-brain datasets"},
    "M_ANN": {"zh": "METASPACE 注释", "en": "METASPACE annotations"},
    "M_NAMES": {"zh": "METASPACE 物质名", "en": "METASPACE substance names"},
    "M_DBS": {"zh": "注释数据库", "en": "Annotation databases"},
    "PICK_SUB": {"zh": "选择物质", "en": "Pick substance"},
    "MATCHED": {"zh": "匹配: [{src}] {matched}", "en": "Matched: [{src}] {matched}"},
    "TAB_OVERLAY": {"zh": "🎨 多物质叠加(统一图谱)",
                    "en": "🎨 Multi-metabolite overlay (unified atlas)"},
    "TAB_BROWSE": {"zh": "🗺️ 层面浏览(拖动切层)",
                   "en": "🗺️ Section browser (drag to switch)"},
    "TAB_RANK": {"zh": "📊 脑区排名", "en": "📊 Region ranking"},
    "TAB_CMP": {"zh": "🧪 疾病对比", "en": "🧪 Disease comparison"},
    "TAB_MBSMA": {"zh": "🔁 MBSMA 对照", "en": "🔁 MBSMA cross-ref"},
    "TAB_META": {"zh": "🌐 METASPACE 离子图", "en": "🌐 METASPACE ion images"},
    "NO_DATA": {"zh": "无数据", "en": "No data"},
    "IMG_UNAVAILABLE": {"zh": "(图片暂不可用)", "en": "(image unavailable)"},
    "DL_CSV": {"zh": "下载 CSV", "en": "Download CSV"},
    # ---- 表格列名
    "C_REGION": {"zh": "脑区", "en": "Region"},
    "C_NAME": {"zh": "名称", "en": "Name"},
    "C_VALUE": {"zh": "数值", "en": "Value"},
    "C_MEAN": {"zh": "平均强度", "en": "Mean"},
    "C_VOXELS": {"zh": "体素数", "en": "Voxels"},
    "C_RANK": {"zh": "名次", "en": "Rank"},
    "C_POSRATE": {"zh": "阳性率", "en": "Positive rate"},
    "C_PIXELS": {"zh": "像素数", "en": "Pixels"},
    "C_SECTION": {"zh": "切片", "en": "Section"},
    "C_OMICS": {"zh": "组学", "en": "Omics"},
    "C_APBIN": {"zh": "AP分箱", "en": "AP bin"},
    "C_DISEASE": {"zh": "疾病组", "en": "Disease"},
    "C_MEAN_D": {"zh": "疾病均值", "en": "Disease mean"},
    "C_MEAN_W": {"zh": "WT均值", "en": "WT mean"},
    "C_FOLD": {"zh": "倍数", "en": "Fold"},
    "C_LOG2FC": {"zh": "log2倍数", "en": "log2 FC"},
    # ---- 多物质叠加
    "OV_MULTI_TITLE": {"zh": "多物质彩色叠加 · 统一 Allen CCF 图谱",
                       "en": "Multi-metabolite overlay · unified Allen CCF atlas"},
    "OV_MULTI_CAPTION": {
        "zh": "所有图层归一到同一 Allen 50µm 画布后 screen 混色;每物质 P99 归一化;"
              "青/灰线为脑区分区边界。METASPACE 图层由 2D 自动配准近似放置(标注 IoU)。",
        "en": "All layers are registered to one Allen 50µm canvas and blended in "
              "screen mode; per-substance P99 normalisation; cyan/gray lines are "
              "region boundaries. METASPACE layers are 2D auto-registered "
              "(approximate, IoU shown)."},
    "OV_MV_LAYERS": {"zh": "MetaVision3D 图层(最多 4 个)",
                     "en": "MetaVision3D layers (max 4)"},
    "OV_MS_LAYERS": {"zh": "METASPACE 图层(最多 4 个,2D 近似配准)",
                     "en": "METASPACE layers (max 4, 2D approx. registration)"},
    "OV_PICK_LAYER": {"zh": "选择至少 1 个图层。", "en": "Pick at least one layer."},
    "OV_LAYER_COLORS": {"zh": "图层颜色", "en": "Layer colors"},
    "OV_MODE_COR": {"zh": "冠状(统一 Allen 图谱)", "en": "Coronal (unified atlas)"},
    "OV_MODE_SAG": {"zh": "矢状(原生, 单样本)", "en": "Sagittal (native, single sample)"},
    "OV_GAMMA": {"zh": "对比度 γ", "en": "Contrast γ"},
    "OV_SHOW_BOUND": {"zh": "显示脑区分区边界", "en": "Show region boundaries"},
    "OV_BOUND_LEVEL": {"zh": "边界粒度", "en": "Boundary granularity"},
    "OV_BND_MAJOR": {"zh": "主要脑区", "en": "Major regions"},
    "OV_BND_ALL": {"zh": "全部细分", "en": "All fine regions"},
    "OV_SMOOTH": {"zh": "信号平滑 σ(像素)", "en": "Signal smoothing σ (px)"},
    "OV_REG_SPINNER": {"zh": "METASPACE 配准: mz {mz:.2f} …",
                       "en": "METASPACE registration: mz {mz:.2f} …"},
    "OV_REG_FAIL": {"zh": "⚠️ METASPACE mz{mz:.2f} 未配准({reason})",
                    "en": "⚠️ METASPACE mz{mz:.2f} not registered ({reason})"},
    "OV_REG_LOW": {"zh": "⚠️ METASPACE mz{mz:.2f} 配准置信低(IoU {iou:.2f} < 0.3),已跳过",
                   "en": "⚠️ METASPACE mz{mz:.2f} low-confidence registration "
                         "(IoU {iou:.2f} < 0.3) — skipped"},
    "OV_SAG_NEED_MV3D": {"zh": "矢状模式需要 MetaVision3D 数据。",
                         "en": "Sagittal mode requires MetaVision3D data."},
    "OV_SAG_AXIS_LBL": {"zh": "矢状层面轴", "en": "Sagittal plane axis"},
    "OV_MV_ONLY": {"zh": "仅 MetaVision3D 图层", "en": "MetaVision3D layers only"},
    "OV_MS_NOTE": {"zh": "METASPACE 层 {name} 位于 AP≈{ap:.2f} mm "
                        "(IoU {iou:.2f}), 移到其它层面时该层不可见",
                   "en": "METASPACE layer {name} sits at AP≈{ap:.2f} mm "
                         "(IoU {iou:.2f}); invisible at other planes"},
    "OV_NO_SIGNAL": {"zh": "当前层面无信号,拖动 AP 轴试试。",
                     "en": "No signal at this plane — try the AP axis."},
    # ---- 层面浏览
    "SAG_NATIVE": {"zh": "矢状(原生切片)", "en": "Sagittal (native sections)"},
    "COR_ATLAS": {"zh": "冠状(Allen 空间)", "en": "Coronal (Allen space)"},
    "PLANE_SLIDER": {"zh": "层面轴(拖动切换)", "en": "Plane axis (drag to switch)"},
    "CUR_PLANE": {"zh": "当前层面:", "en": "Current plane:"},
    "RAW_DIR": {"zh": "原始方向", "en": "native orientation"},
    # ---- 排名/对比
    "RANK_SUB": {"zh": "各疾病组脑区强度排名(冠状 AP 全箱汇总)",
                 "en": "Region ranking per group (coronal AP bins pooled)"},
    "CMP_SUB": {"zh": "疾病 vs WT · log2 倍数变化(冠状 AP 分箱)",
                "en": "Disease vs WT · log2 fold change (coronal AP bins)"},
    "CMP_NEED_WT": {"zh": "需要同时选择 WT 与疾病样本。",
                    "en": "Select both WT and disease samples to compare."},
    "DL_CMP_CSV": {"zh": "下载疾病对比 CSV", "en": "Download disease-vs-WT CSV"},
    # ---- MBSMA / METASPACE
    "MBSMA_TAB_TITLE": {"zh": "MBSMA 跨库对照 (清醒/麻醉, 11 脑区)",
                        "en": "MBSMA cross-reference (wake/anesthesia, 11 regions)"},
    "MBSMA_CAND": {"zh": "可能的对应条目", "en": "Possible matching entries"},
    "MBSMA_REGION_MEANS": {"zh": "各脑区平均丰度", "en": "Mean abundance per region"},
    "MBSMA_NO_HIT": {"zh": "MBSMA 中没有直接对应条目。",
                     "en": "No direct entry in MBSMA."},
    "META_TAB_TITLE": {"zh": "METASPACE 公开数据集离子图(原始分辨率)",
                       "en": "METASPACE ion images from public datasets (native)"},
    "META_NO_HIT": {"zh": "当前搜索词在 METASPACE 中没有命中。",
                    "en": "No METASPACE hit for the current query."},
    "META_IS_ENTRY_HINT": {
        "zh": "该条目来自 METASPACE;可在「🎨 多物质叠加」中把它配准到统一图谱。",
        "en": "This entry is from METASPACE; register it onto the unified atlas "
              "in the Multi-metabolite Overlay view."},
}

REGION = {
    "CTX": {"zh": "大脑皮层", "en": "Cerebral cortex"},
    "OLF": {"zh": "嗅觉系统", "en": "Olfactory areas"},
    "HP": {"zh": "海马结构", "en": "Hippocampal formation"},
    "CNU": {"zh": "大脑核团", "en": "Cerebral nuclei"},
    "TH": {"zh": "丘脑", "en": "Thalamus"},
    "HY": {"zh": "下丘脑", "en": "Hypothalamus"},
    "MB": {"zh": "中脑", "en": "Midbrain"},
    "P": {"zh": "脑桥", "en": "Pons"},
    "MY": {"zh": "延髓", "en": "Medulla"},
    "CB": {"zh": "小脑", "en": "Cerebellum"},
    "CC": {"zh": "胼胝体", "en": "Corpus callosum"},
    "FT": {"zh": "纤维束", "en": "Fiber tracts"},
    "VS": {"zh": "脑室", "en": "Ventricular systems"},
    "CTXsp": {"zh": "皮层下板", "en": "Cortical subplate"},
}

SAMPLE_LABEL = {
    "wt": {"zh": "WT 野生型 #1", "en": "WT wild-type #1"},
    "wt2": {"zh": "WT 野生型 #2", "en": "WT wild-type #2"},
    "5x": {"zh": "5xFAD 阿尔茨海默", "en": "5xFAD Alzheimer's"},
    "gaa": {"zh": "Gaa-/- 庞贝病", "en": "Gaa-/- Pompe disease"},
}

OMIC_LABEL = {"lipid": {"zh": "脂质组", "en": "Lipidomics"},
              "sm": {"zh": "代谢物组", "en": "Metabolomics"}}

AGE_LABEL = {
    "3 weeks": {"zh": "3 周·幼年", "en": "3 weeks · adolescent"},
    "16 weeks": {"zh": "16 周·青年", "en": "16 weeks · young adult"},
    "59 weeks": {"zh": "59 周·中年", "en": "59 weeks · middle-aged"},
    "92 weeks": {"zh": "92 周·老年", "en": "92 weeks · aged"},
}
AGE_ORDER = ["3 weeks", "16 weeks", "59 weeks", "92 weeks"]


def t(lang: str, key: str, **kw) -> str:
    entry = T.get(key)
    if entry is None:
        return key
    s = entry.get(lang, entry.get("zh", key))
    if kw:
        try:
            s = s.format(**kw)
        except Exception:
            pass
    return s


def name(d: dict, code: str, lang: str, fallback=None) -> str:
    entry = d.get(code)
    if entry is None:
        return fallback if fallback is not None else code
    return entry.get(lang, entry.get("zh", code))
