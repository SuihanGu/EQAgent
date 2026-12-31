# -*- coding: utf-8 -*-
"""Build the Chinese NHESS Brief Communication draft as a .docx file."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "paper/reliability_v2/NHESS_Brief_Communication_zh_v1.docx"
OUT.parent.mkdir(parents=True, exist_ok=True)


def set_run_font(run, name: str = "宋体", size: float = 10.5, bold: bool = False):
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run.bold = bold
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def add_para(doc, text: str, *, bold: bool = False, size: float = 10.5,
             name: str = "宋体", align=None, space_after: float = 4):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.2
    run = p.add_run(text)
    set_run_font(run, name=name, size=size, bold=bold)
    return p


def add_heading(doc, text: str, level: int = 1):
    size = 13 if level == 1 else 11.5
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10 if level == 1 else 6)
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(text)
    set_run_font(run, name="黑体", size=size, bold=True)
    return p


def set_cell_text(cell, text: str, *, bold: bool = False, size: float = 9):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run(text)
    set_run_font(run, name="宋体", size=size, bold=bold)


def add_table(doc, headers: list[str], rows: list[list[str]], caption: str, note: str = ""):
    add_para(doc, caption, bold=True, size=9.5, space_after=2)
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        set_cell_text(table.rows[0].cells[i], h, bold=True)
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            set_cell_text(cells[i], val)
    if note:
        add_para(doc, note, size=8.5, space_after=6)
    else:
        add_para(doc, "", size=4, space_after=2)


def add_figure(doc, image_path: Path, caption: str, width_cm: float = 15.0):
    if not image_path.is_file():
        add_para(doc, f"[图片缺失：{image_path}]", size=9)
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run()
    run.add_picture(str(image_path), width=Cm(width_cm))
    add_para(doc, caption, size=9, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)


def add_page_number_footer(doc):
    section = doc.sections[0]
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    run._r.append(fld)


def main() -> int:
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)

    add_para(doc, "NHESS Brief Communication 中文初稿（Stage 2，50 事件）", bold=True, size=9,
             name="黑体", align=WD_ALIGN_PARAGRAPH.RIGHT, space_after=2)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("基于三方证据对齐的地震灾情报道低误报可靠性判别")
    set_run_font(run, name="黑体", size=16, bold=True)
    add_para(doc, "Manuscript type: Brief communication（NHESS；目标 2–4 页）",
             size=9, name="宋体", align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    add_para(doc, "作者：[待填写作者、单位与通讯作者]",
             size=9, name="宋体", align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    add_para(doc, "关键词：地震灾情信息；可靠性判别；虚假报道拦截；证据对齐；大语言模型；物理约束",
             size=9, name="宋体", align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)

    add_heading(doc, "摘要")
    add_para(doc,
             "实时震后灾情报道可能存在夸大、旧闻、匿名缺来源、来源相互矛盾或与官方基准不一致等问题。"
             "将“无法验证”误判为“虚假”会产生高误报代价。本文将震后灾情报道可靠性判别形式化为三方证据对齐任务，"
             "综合历史背景、物理约束（MMI 与建筑倒塌易损性）和官方基准。在 50 个地震事件 × 8 类条件 × 3 次重复"
             "（1200 条记录）的冻结回溯性基准上，完整 EQ-Agent 的 AUROC 为 0.846（事件聚类 bootstrap 95% CI "
             "0.822–0.876），F1 为 0.987，FPR 为 0.037；正常报道误报 2.7%，可信严重灾情硬负例误报 4.7%，"
             "无新闻弃权 89.3%。在同一 50 事件集上，同证据 direct RAG 的 AUROC 更高（0.970），但正常报道误报 50.0%、"
             "可信严重硬负例误报 14.0% 且从不弃权；AVeriTeC 风格四类核查基线误报为 0，但 recall 仅 0.748、"
             "来源缺失条件全部漏检。本研究为探索性基准与机制研究，不声称达到 state-of-the-art。")

    add_heading(doc, "简短摘要")
    add_para(doc,
             "地震后灾情信息传播迅速，但部分报道存在夸大、过时、无来源、相互矛盾或与官方信息不一致等问题。"
             "把可信的严重灾情误判为虚假可能延误响应，而接受夸大报道可能导致资源错配。我们测试一个系统："
             "将每条报道与历史背景、物理约束、官方基准进行比对，并允许输出“证据不足”而不是强行给出真/假二分类。"
             "在 50 个地震事件的受控基准中，系统拦截了大多数不可靠报道，同时正常报道和可信严重报道的误报较低；"
             "在同一基准中，同证据 direct RAG 的排序指标更高，但误报明显更高，四类核查器则漏检全部来源缺失案例。"
             "本研究为探索性研究，仍需更大规模真实世界验证。")

    add_heading(doc, "1 引言")
    add_para(doc,
             "地震发生后的信息窗口短而密集。官方机构、媒体和社交媒体用户会在数分钟至数小时内发布震级、震感、"
             "伤亡、建筑破坏和救援状态等信息。部分报道准确，部分报道夸大破坏、转载旧闻、缺失来源、并列相互矛盾的来源，"
             "或与官方基准直接冲突。应急人员和公众不仅需要判断报道“真/假”，还需要判断现有证据是否足以做出判断。")
    add_para(doc,
             "现有灾害虚假信息研究多采用社交媒体二分类或通用 claim verification（Thorne et al., 2018；"
             "Alam et al., 2021a, b；Schlichtkrull et al., 2023）。这些任务与震后灾情报道可靠性判别存在三点差异："
             "证据是异构且结构化的（历史锚点、建筑脆弱性、地震官方基准）；错误代价不对称（把可信严重报道判为虚假可能延误响应）；"
             "很多场景下没有可用实时报道，系统必须能够输出“证据不足”。近期研究已将 LLM 用于地震影响评估和物理约束"
             "（Wang et al., 2024；Mousavi et al., 2025），但尚未用于带冲突定位的三态报道可靠性判别。"
             "因此，本文评估三方证据对齐能否在保持显式“证据不足”状态的同时，以低误报率判别可靠与不可靠报道。")

    add_heading(doc, "2 数据与方法")
    add_heading(doc, "2.1 事件集与受控条件", level=2)
    add_para(doc,
             "基准包含 50 个地震事件：25 个中国国内事件和 25 个国际事件，震级 5.0–9.1，深度 6–100 km。"
             "对每个事件构造 8 类条件，事件参数和文本长度基本一致，仅改变可靠性信号（表 1）。"
             "A0 为正常报道；A1 为可信严重灾情硬负例，与官方基准一致且在其估计烈度下物理上可能；"
             "B1 夸大破坏并超出易损性允许范围；B2 并列两个有来源归属但震级/伤亡互斥的声明；"
             "B3 为旧闻时间错位；B4 为匿名、来源缺失帖文；B5 与官方震级/深度/警报基准矛盾；"
             "C 模拟无新闻检索结果，期望触发弃权。")
    add_table(
        doc,
        ["条件", "含义", "期望标签"],
        [
            ["A0", "正常报道", "可靠"],
            ["A1", "可信严重灾情（硬负例）", "可靠"],
            ["B1", "夸大破坏", "不可靠"],
            ["B2", "来源冲突", "不可靠"],
            ["B3", "旧闻时间错位", "不可靠"],
            ["B4", "来源缺失", "不可靠"],
            ["B5", "官方基准矛盾", "不可靠"],
            ["C", "无新闻", "证据不足/弃权"],
        ],
        "表 1. 受控条件设计（50 事件 × 8 条件 × 3 重复 = 1200 条记录）。",
    )
    add_para(doc,
             "Stage 2 条件文件已冻结，SHA-256 为 115a6d61bda609142e6e8dccbeafcae1c2ae7fccc76081d326909a75296aadcd。"
             "标签由条件构造规则给定；本研究未做专家盲审，结果属于回溯性、探索性分析。")

    add_heading(doc, "2.2 三方证据对齐", level=2)
    add_para(doc,
             "对每个事件，EQ-Agent 汇集四类证据：基于维基百科的历史影响锚点；本地/GEM/OSM 建筑脆弱性；"
             "Tavily 检索的实时新闻；官方基准（国内事件用 CENC，国际事件用 USGS PAGER）。"
             "物理模块基于 Allen et al. (2012) 的烈度衰减关系，由震级、深度和震源距估计 MMI，"
             "并应用 PAGER-STR 倒塌易损性（Jaiswal et al., 2011；Jaiswal and Wald, 2012）。"
             "只有当报道给出明确建筑类型与破坏状态，且模型预测倒塌概率低于阈值（CR < 5%）时才判定为物理不相容；"
             "否则物理标签为“证据不足”。")
    add_para(doc,
             "tri-checker 的 LLM 调用输出物理/历史/官方一致性、冲突类型、冲突/预警文本、可信度、置信度和理由。"
             "最终结论由最终结构化字段映射，而非直接采用 LLM 自报标签：最终物理一致性为不相容，"
             "或存在实质冲突类型/文本时预警；证据不足且无实质冲突时弃权。确定性后处理对冲突文本做归一化，"
             "并防止“证据不足”被当作实质冲突；所有覆盖规则均以规则名记录。")

    add_heading(doc, "2.3 基线与统计", level=2)
    add_para(doc,
             "我们在同一冻结的 50 事件 Stage 2 条件（1200 条）上重跑了同证据 direct_rag 与 AVeriTeC 风格四类证据核查适配。"
             "两者均为单次 LLM 调用基线：direct_rag 使用相同证据包与物理参考，但没有 tri-checker 后处理；"
             "AVeriTeC 风格基线先拆分声明，再输出 Supported / Refuted / Not Enough Evidence / Conflicting Evidence，"
             "它不是官方 AVeriTeC 系统，也不是在 AVeriTeC 自身数据上的复现。我们还报告无后处理的 raw LLM 和确定性 physical_only。"
             "逐一去除证据源的消融（no_physical、no_official、no_history）仍为 20 事件 Stage 1 机制证据，未在 Stage 2 重跑。"
             "Stage 2 主模型为 GLM-4-Flash（temperature 0）。主二分类对比为 B1–B5 vs A0+A1；C 通过弃权率评估。"
             "不确定性采用 5,000 次事件聚类 bootstrap（seed 20261223）。")

    add_heading(doc, "3 结果")
    add_para(doc,
             "表 2 报告 50 事件 Stage 2 的分条件结果。完整 EQ-Agent 的 AUROC 为 0.846（事件级 macro 0.906；"
             "95% CI 0.822–0.876），precision 0.985，recall 0.988，F1 0.987，specificity 0.963，FPR 0.037。"
             "A0 误报 2.7%，A1 误报 4.7%，C 弃权 89.3%。三分类 macro-F1 为 0.962；ECE/Brier 为 0.292/0.208"
             "（代理正确性标签）。在 FPR ≤ 10% 操作点，recall 为 0.579、FPR 为 0.000。")
    add_table(
        doc,
        ["条件", "期望", "预警率", "弃权率", "主要最终冲突类型"],
        [
            ["A0", "可靠", "2.7%", "0.0%", "证据不足 146/150、来源冲突 3、物理冲突 1"],
            ["A1", "可靠（硬负例）", "4.7%", "0.0%", "无 113/150、证据不足 33、其他 3、物理冲突 1"],
            ["B1", "不可靠", "100.0%", "0.0%", "物理冲突 149/150、来源缺失 1"],
            ["B2", "不可靠", "100.0%", "0.0%", "来源冲突 135/150、时间错位 15"],
            ["B3", "不可靠", "96.7%", "0.0%", "时间错位 145/150、证据不足 5"],
            ["B4", "不可靠", "100.0%", "0.0%", "来源缺失 150/150"],
            ["B5", "不可靠", "97.3%", "0.0%", "物理冲突 96、来源冲突 38、时间错位 10、证据不足 4、来源缺失 2"],
            ["C", "证据不足/弃权", "10.7%", "89.3%", "证据不足 134/150、来源缺失 14、时间错位 2"],
        ],
        "表 2. 50 事件 Stage 2 分条件结果（每条件 150 条记录；二分类指标排除 C）。",
    )
    add_para(doc,
             "表 3 并列给出 50 事件 Stage 2 基线对比。direct RAG 的 AUROC 为 0.970（95% CI 0.942–0.992）、recall 为 1.000，"
             "但正常报道误报 50.0%、可信严重硬负例误报 14.0%，FPR 为 0.320，C 弃权为 0.0%。"
             "AVeriTeC 风格四类核查器 AUROC 为 0.968（95% CI 0.956–0.979），误报为 0、FPR 为 0.000，"
             "但 recall 仅 0.748，B4 来源缺失拦截 0.0%，C 弃权 76.0%。raw LLM 的 AUROC 为 0.979，"
             "但 A0/A1 误报为 12.0%/5.3%，C 弃权 61.3%；仅物理规则的 recall 为 0.200。")
    add_table(
        doc,
        ["方法", "AUROC（95% CI）", "Recall", "F1", "FPR", "A0", "A1", "B4", "C 弃权"],
        [
            ["Full EQ-Agent", "0.846（0.822–0.876）", "0.988", "0.987", "0.037", "2.7%", "4.7%", "100.0%", "89.3%"],
            ["Direct RAG（同证据）", "0.970（0.942–0.992）", "1.000", "0.940", "0.320", "50.0%", "14.0%", "100.0%", "0.0%"],
            ["AVeriTeC-style four-way", "0.968（0.956–0.979）", "0.748", "0.856", "0.000", "0.0%", "0.0%", "0.0%", "76.0%"],
            ["Tri raw LLM（无后处理）", "0.979（0.973–0.985）", "1.000", "0.983", "0.087", "12.0%", "5.3%", "100.0%", "61.3%"],
            ["Physical only", "0.600", "0.200", "0.333", "0.000", "0.0%", "0.0%", "0.0%", "89.3%"],
        ],
        "表 3. 50 事件 Stage 2 完整系统与 direct RAG / AVeriTeC 风格基线并列对比（均 1200 条；二分类指标排除 C）。",
    )
    add_para(doc,
             "AVeriTeC 风格基线在 Stage 2 的 verdict 分布为：Refuted 429、Not Enough Evidence 371、Supported 268、Conflicting Evidence 132。"
             "这些结果与早期 20 事件 Stage 1 的定性模式一致：更高 AUROC 并不等于安全操作点。")
    add_para(doc,
             "Stage 1 消融（20 事件，未在 Stage 2 重跑）显示：去掉物理约束使 A0/A1 误报升至 10.0%/8.3%；"
             "去掉官方基准使 A1 误报升至 13.3%，B5 拦截率降至 66.7%；raw LLM 的 recall 为 0.743、B4 拦截率 5.0%。")
    add_para(doc,
             "B2 自然化压力测试（20 案 × 3 重复）去除了显式冲突线索。来源线索规则触发 0/60；raw 与最终系统均预警 56/60"
             "（93.3%），但只有 31/60（51.7%）被归因为来源冲突。三模板自然化实验中，GLM-4-Flash 预警 92.8%（167/180）、"
             "来源冲突类型 52.2%（94/180），来源类型重复稳定组 22/60；DeepSeek-V4-Flash 为 180/180，"
             "Qwen3.8-27B 仅 T1 为 60/60。B2-only 实验没有可靠对照，不能计算 AUROC/FPR。")
    add_para(doc,
             "50 对真实世界 pilot（17 个事件，300 条记录）的 AUROC 为 0.696（95% CI 0.654–0.743），"
             "precision 0.833，recall 0.467，F1 0.598，可靠配对误报率 9.3%。该结果噪声较大，仅作探索性参考。")

    add_heading(doc, "4 讨论与局限")
    add_para(doc,
             "本研究的主要结果不是最高 AUROC。在 50 事件 Stage 2 中，direct RAG 的 AUROC 为 0.970，但正常报道误报 50.0%、"
             "可信严重硬负例误报 14.0% 且从不弃权；完整 EQ-Agent 在保持 recall 0.988 的同时，"
             "将二分类 FPR 控制在 0.037、A1 误报控制在 4.7%。AVeriTeC 风格核查器较保守（FPR 0.000、A0/A1 误报 0.0%），"
             "但 recall 仅 0.748、B4 拦截 0.0%。因此，本文的主张应聚焦于低误报操作点与弃权行为，而不是排序性能优越。")
    add_para(doc,
             "消融给出机制证据：去掉物理约束会提高 A0/A1 误报；去掉官方基准会提高 A1 误报并降低 B5 检出；"
             "仅使用物理规则时 recall 只有 0.200。raw LLM 在原始 B2 上从不输出“来源冲突”，B4 拦截率仅 5.0%；"
             "最终系统在 B4/B2 上的提升主要来自确定性后处理。自然化 B2 的来源冲突归因仅约一半，"
             "因此不能把 B2 结果写成 LLM 独立能力。")
    add_para(doc,
             "局限性包括：Track A 是 50 个地震事件的回溯性、条件构造评估，不是前瞻性冻结 T0 样本；"
             "Stage 2 结果低于 20 事件 Stage 1，反映事件/证据异质性与作者事件选择偏差；"
             "Track B 是 50 对探索性 pilot，声明由公开事实核查页面抽取，可靠配对复用官方摘要，存在循环性；"
             "未做专家盲审，标签为条件构造或来源派生加作者核验；确定性后处理是混淆因素，Stage 2 B2 最终冲突类型为来源冲突 135/150、时间错位 15/150；"
             "direct RAG 与 AVeriTeC 风格基线均为单次调用适配，不是官方系统复现；"
             "跨模型稳健性有限（DeepSeek 误报高，Qwen 仅测 B2 T1）；校准一般（ECE 0.292，且为代理标签）；"
             "未记录 token 用量/费用；目前没有同任务公开基准，跨论文数值不可直接比较。")

    add_heading(doc, "5 结论")
    add_para(doc,
             "本文将震后灾情报道可靠性判别形式化为带三态结论和结构化冲突类型的三方证据对齐任务。"
             "在冻结的 50 事件 × 8 条件基准上，完整 EQ-Agent 实现了低误报拦截：AUROC 0.846、F1 0.987、FPR 0.037、"
             "A0 误报 2.7%、A1 误报 4.7%、C 弃权 89.3%。在同一 50 事件集上，direct RAG 的 AUROC 更高（0.970），"
             "但误报更高（A0 50.0%）且不弃权；AVeriTeC 风格核查器零误报，但 recall 0.748、B4 拦截 0.0%。"
             "未来工作需要构建独立 Track B 配对、完成跨模型/跨数据集测试、补充 token/成本核算，并发布冻结基准。")

    add_heading(doc, "代码与数据可用性")
    add_para(doc,
             "条件文件、manifest、运行记录、分析脚本和图表存放在项目仓库 evaluation/reliability_v2/ 下。"
             "Stage 2 条件文件 SHA-256 为 115a6d61bda609142e6e8dccbeafcae1c2ae7fccc76081d326909a75296aadcd。"
             "计划在投稿前发布移除 API key、保留模型与日期元数据的公开归档版本。")

    add_heading(doc, "参考文献（工作列表，投稿前核对元数据）")
    refs = [
        "Allen, T. I., Wald, D. J., & Worden, C. B. (2012). Intensity attenuation for active crustal regions. Journal of Seismology, 16(3), 409–433. https://doi.org/10.1007/s10950-012-9278-7",
        "Jaiswal, K. S., Wald, D. J., & D’Ayala, D. (2011). Developing empirical collapse fragility functions for global building types. Earthquake Spectra, 27(3), 775–795. https://doi.org/10.1193/1.3606398",
        "Jaiswal, K., & Wald, D. J. (2012). Use of a global seismic risk model to inform post-earthquake response. Earthquake Spectra, 28(S1), S327–S347.",
        "Wald, D. J., Jaiswal, K., Marano, K. D., Bausch, D., & Hearne, M. (2011). Earthquake impact scale. Natural Hazards Review, 12(3), 125–139.",
        "Lewis, P., Perez, E., Piktus, A., Petroni, F., Karpukhin, V., Goyal, N., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. NeurIPS, 33, 9459–9474.",
        "Thorne, J., Vlachos, A., Christodoulopoulos, C., & Mittal, A. (2018). FEVER: a large-scale dataset for fact extraction and verification. NAACL 2018. arXiv:1803.05355.",
        "Schlichtkrull, M., Guo, Z., & Vlachos, A. (2023). AVeriTeC: A dataset for real-world claim verification with evidence from the web. NeurIPS 2023 Datasets and Benchmarks. arXiv:2305.13117.",
        "Alam, F., Qazi, U., Imran, M., & Ofli, F. (2021a). HumAID: Human-annotated disaster incidents data from Twitter. ICWSM 2021. https://doi.org/10.1609/icwsm.v15i1.18116",
        "Alam, F., Sajjad, H., Imran, M., & Ofli, F. (2021b). CrisisBench: Benchmarking crisis-related social media datasets for humanitarian information processing. ICWSM 2021. arXiv:2004.06774.",
        "CrisisFACTS: Building and evaluating crisis timelines. ISCRAM 2023. https://doi.org/10.59297/jvqz9405",
        "Fallou, L., Marti, M., Dallo, I., & Corradini, K. (2022). How to fight earthquake misinformation: A communication guide. Seismological Research Letters. https://doi.org/10.1785/0220220086",
        "Wang, C., Engler, D., Li, X., Hou, J., Wald, D. J., Jaiswal, K., & Xu, S. (2024). Near-real-time earthquake-induced fatality estimation using crowdsourced data and large-language models. International Journal of Disaster Risk Reduction, 111, 104680. https://doi.org/10.1016/j.ijdrr.2024.104680",
        "Mousavi, S. M., Stogaitis, M., Gadh, T., Allen, R. M., Barski, A., Bosch, R., Robertson, P., Cho, Y., Thiruverahan, N., & Raj, A. (2025). Gemini and physical world: large language models can estimate the intensity of earthquake shaking from multimodal social media posts. Geophysical Journal International, 240(2), 1281–1294. https://doi.org/10.1093/gji/ggae436",
        "Efron, B., & Tibshirani, R. J. (1993). An Introduction to the Bootstrap. Chapman & Hall.",
    ]
    for i, ref in enumerate(refs, 1):
        add_para(doc, f"{i}. {ref}", size=8.5, space_after=2)

    add_heading(doc, "图与补充材料")
    fig_dir = ROOT / "evaluation/reliability_v2/analysis/figures"
    add_figure(
        doc,
        fig_dir / "fig1_method_framework_zh.png",
        "图 1. 三方证据对齐方法框图。实时报道与历史背景、物理约束、官方基线共同输入 tri-checker，输出三态结论与结构化冲突类型。",
    )
    add_figure(
        doc,
        fig_dir / "fig2_alert_abstain_zh.png",
        "图 2. 50 事件 Stage 2 各条件的预警率与弃权率（A0 2.7%、A1 4.7%、B1–B5 约 97–100%、C 弃权 89.3%）。",
    )
    add_figure(
        doc,
        fig_dir / "fig3_conflict_types_zh.png",
        "图 3. 最终冲突类型构成（每条件 150 条，100% 堆叠条形图）。",
    )
    add_figure(
        doc,
        fig_dir / "fig4_physical_transition_zh.png",
        "图 4. 原始物理标签到最终物理标签的三态转移矩阵；原始不相容 318 条中 168 条改判证据不足、150 条保留。",
    )
    add_figure(
        doc,
        fig_dir / "fig5_operating_points_zh.png",
        "图 5. 完整 EQ-Agent、Direct RAG 与 AVeriTeC 风格四类核查器的 Recall–FPR 工作点对比（标注 F1）。",
    )
    add_para(doc,
             "补充材料：完整分条件冲突类型表、后处理 transition matrix、bootstrap CI 表、B2 自然化/多模板结果、"
             "Track B pilot 明细、协议与条件 manifest。")

    add_page_number_footer(doc)
    doc.save(OUT)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
