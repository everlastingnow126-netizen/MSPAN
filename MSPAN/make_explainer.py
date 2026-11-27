# -*- coding: utf-8 -*-
"""生成零基础也能看懂的 MSPAN 机器学习模块解释文档(docx)。

运行: .venv/Scripts/python MSPAN/make_explainer.py
输出: MSPAN/机器学习模块_零基础解读.docx
"""
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt

OUT = Path(__file__).resolve().parent
ZH_BODY, ZH_HEAD = "宋体", "黑体"


def _zh(run, font=ZH_BODY):
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)


def add_h(doc, text, size=14):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(size)
    _zh(r, ZH_HEAD)
    return p


def add_p(doc, text, indent=True):
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.line_spacing = 1.3
    pf.space_after = Pt(4)
    if indent:
        pf.first_line_indent = Pt(21)
    for r in p.runs:
        _zh(r)
    return p


SECTIONS = [
    ("一、一句话总览",
     ["MSPAN 新增的“机器学习模块”做的事情, 用一句大白话说就是: 让电脑先"
      "做大量“填空题”来熟悉每种物质在各个脑区的分布规律(自学阶段), 然后用它"
      "学到的规律去回答两个问题——①这个物质的文献差异数大概会是多少? ②文献"
      "里说它升高还是降低? 回答完还要“闭卷考试”检查它是不是真学会了, 而不是"
      "死记硬背。",
      "这套做法借鉴自 2025 年《Nature Communications》上的 DTIAM 框架(原文用"
      "来预测药物和靶点蛋白的结合关系), 我们把它的核心思路搬到了“物质×脑区”"
      "的数据上。"]),

    ("二、它在哪里使用?",
     ["网页版: 「📚 Literature→Brain」结果页最下方的 “Machine-learning "
      "module (DTIAM-style self-supervised multi-task learning)” 区段;",
      "桌面程序/命令行: 点击 Start 后自动运行, 结果写进输出文件夹 —— "
      "MSPAN_report.xlsx 里的 4 张新表(ML embeddings / ML attention (regions) / "
      "ML predictions / ML metrics), 外加 2 张新图(ml_embedding.png 嵌入散点图、"
      "ml_attention.png 注意力热图)。",
      "需要至少 6 个能定位到脑区的物质才会运行, 否则会提示数据不足并跳过。"]),

    ("三、它到底做了什么? (三步, 每步一个生活类比)",
     ["第 1 步 · 掩码重建“预训练” —— 先做填空题学规律。",
      "把每个物质在十几个脑区里的数值想象成一句话: “谷氨酸在延髓 1923、脑桥 "
      "1892、中脑 1869……”。电脑随机把 15% 的数字遮住(比如遮住“脑桥 1892”), "
      "然后逼自己根据剩下的内容把被遮的数猜回来。猜得越准, 说明它越掌握“哪些"
      "脑区喜欢一起高、一起低”的搭配规律。这一步对应原论文的公式 4-7(三种"
      "不同类型的填空: 猜区间、猜具体数值、猜“这个物质出自哪个数据库”)。",
      "学完之后, 电脑给每个物质发一张“名片”(专业叫法: 嵌入向量 embedding), "
      "名片上的数字浓缩了这个物质的全脑分布特征。",
      "第 2 步 · 自注意力 —— 看看哪些脑区“关系好”。",
      "像开圆桌会议: 每个脑区给其他所有脑区打一个“关注分”, 分数越高代表两个"
      "脑区的物质分布模式越相似(经常同涨同落)。公式 1(Attention = softmax(QK^T/"
      "√d)·V)算的就是这张“关注分”表, 结果画成一张脑区×脑区的热图, 哪两个"
      "脑区块越亮, 关系越紧密。",
      "第 3 步 · 堆叠预测 + 闭卷考试 —— 委员会投票, 并用没见过的题检验。",
      "用第 1 步的“名片”去预测: ①该物质的文献差异数(回归任务); ②文献方向是"
      "升高还是降低(分类任务)。预测由一个“两级委员会”完成: 第一级是 25 个"
      "小评委(5 折交叉 × 5 次重复, 公式 9), 第二级把小评委的意见汇总再投一次"
      "票(公式 10)。",
      "关键在“闭卷”: 每个评委打分时都看不到自己负责的那部分答案(术语: 样本外"
      "预测 OOF), 所以最终成绩(Spearman 相关系数、AUROC、AUPR)反映的是电脑对"
      "“没见过的物质”的真实预测能力, 而不是背诵能力。"]),

    ("四、输出怎么看?",
     ["嵌入散点图(ml_embedding.png): 每个点是一个物质, 位置由电脑学到的“名片”"
      "压缩而来——离得近的点, 全脑分布模式相似; 点越大文献差异越多; 红点=文献"
      "说升高, 蓝点=降低。如果红蓝自动分成两团, 说明“空间分布模式”确实和“疾病"
      "方向”有联系, 这本身就是研究发现。",
      "注意力热图(ml_attention.png): 脑区×脑区“关注分”, 亮块=模式相似的脑区"
      "组合, 可与已知神经环路对照。",
      "预测表(ML predictions): 每物质的“闭卷预测差异数/升高概率”与真实文献"
      "结果并排, 可一眼看出哪些物质被预测得很准。",
      "指标表(ML metrics): 前五行是“填空题自学成绩”; 后三行是“闭卷考试成"
      "绩”——Spearman rho 越接近 1 预测越准; AUROC 越接近 1 分类越准, 0.5 等"
      "于瞎猜。若当前样本少导致分数低(比如低于 0.5), 意义是“目前数据量下还不"
      "可预测”, 这同样是诚实的科学结论。"]),

    ("五、有什么意义?",
     ["① 把“文献证据”和“脑区空间”用数学连起来: 过去这两类信息只能分开看, "
      "现在可以检验“文献差异大的物质, 空间分布是否也特殊”。",
      "② 自动发现隐藏分组: 嵌入散点图可能把功能相关的物质聚到一起(比如都富集"
      "在海马的一组), 提示共同的代谢通路。",
      "③ 可复现、可检验: 固定随机种子(42)、全部本地计算、指标全部用“没见过的"
      "数据”评估, 论文里可以放心写。"]),

    ("六、重要提醒",
     ["本模块是 DTIAM 论文范式的“简化适配版”, 不是原模型复刻: 原文用分子结构"
      "和蛋白序列训练大型神经网络, 我们用的是“物质×脑区”小表格 + 轻量模型。"
      "论文中引用请引 DTIAM 原文: Lu Z, Song G, Zhu H, et al. DTIAM: a unified "
      "framework for predicting drug-target interactions, binding affinities and "
      "drug mechanisms. Nature Communications. 2025;16:2548.",
      "小样本(几十个物质)下, 下游预测指标波动大, 请按 Methods 中的表述作描述"
      "性解读; 样本增多后指标会更稳定。"]),

    ("附: 术语小词典(每条一句话)",
     ["预训练(pre-training): 先在无人批改的海量“填空题”上自学, 学完再去解正式"
      "的题。",
      "掩码(masking): 把部分信息遮住让模型猜, 是自学的出题方式。",
      "嵌入(embedding): 把一个复杂对象(如物质的全脑分布)压缩成一串数字“名片”, "
      "相似的物体名片也相似。",
      "注意力(attention): 让模型自己学“该多看谁一眼”的打分机制, 分数即关联强度。",
      "交叉验证(cross-validation): 把数据切成几份轮流当“考卷”, 保证考试成绩"
      "来自没见过的题。",
      "过拟合(overfitting): 死记硬背训练题、一遇新题就崩; “闭卷考试”就是为了"
      "识破它。",
      "AUROC: 分类考试的总分, 1=完美, 0.5=瞎猜。",
      "OOF(out-of-fold): 样本外预测, 即“闭卷”状态下给出的答案。"]),
]


def build():
    doc = Document()
    h = doc.add_paragraph()
    r = h.add_run("MSPAN 机器学习模块: 零基础解读")
    r.bold = True
    r.font.size = Pt(17)
    _zh(r, ZH_HEAD)
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph()
    rs = sub.add_run("—— 这个“DTIAM 式学习算法”用在哪里、怎么工作、为什么值得做")
    rs.font.size = Pt(11)
    _zh(rs)
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER

    for title, paras in SECTIONS:
        add_h(doc, title)
        for p in paras:
            add_p(doc, p)

    doc.save(OUT / "机器学习模块_零基础解读.docx")
    print("OK:", OUT / "机器学习模块_零基础解读.docx")


if __name__ == "__main__":
    build()
