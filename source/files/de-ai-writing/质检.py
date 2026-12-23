# -*- coding: utf-8 -*-
# Author : Charley
# Python : 3.13.17
# Date   : 2026/12/23
"""章节质量自检脚本：扫描 AI 味特征与发布格式问题。

用法：
    python 质检.py 1 10       # 检查第 1-10 章
    python 质检.py 1          # 只检查第 1 章
    python 质检.py            # 检查全部章节

输出每章的 AI 味风险分（0-100，越低越好）与具体告警行号。
"""
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CHAPTER_DIR = BASE_DIR

# AI 高频词/短语表：命中即计入风险
AI_WORDS = [
    "仿佛", "似乎", "一丝", "一抹", "不禁", "微微", "缓缓", "深邃",
    "意味深长", "某种", "莫名", "终究", "注定", "不由得", "情不自禁",
    "显而易见", "与此同时", "然而", "此外", "值得注意的是", "诠释",
    "彰显", "宛如", "犹如", "恍若", "空气仿佛", "这一刻", "某种意义",
    "仿佛在诉说", "无声地诉说", "不易察觉",
]

# 比喻引导词（统计密度用）
SIMILE_WORDS = ["仿佛", "好似", "如同", "宛如", "犹如", "恍若", "似的", "像"]

# 金句 / 说理收尾标记
APHORISM_MARKERS = [
    "道理", "说到底", "归根结底", "从来不是", "这才是", "注定",
    "才明白", "意义", "命运", "这就是", "终将", "才是真正",
]

# AI 模板句式（正则）：命中即计入风险
TEMPLATE_PATTERNS = [
    ("不是…而是", re.compile(r"不是[^，。！？\n]{1,12}[，,]?\s*而是")),
    ("否定排比", re.compile(r"没有[^，。！？\n]{1,10}[，,]\s*没有[^，。！？\n]{1,10}[，,]\s*(?:只有|只)")),
    ("音量反差", re.compile(r"声音不[大小高][，,]?\s*(?:却|但)")),
    ("辩证腔", re.compile(r"与其说|不如说|换言之|某种程度上|不可否认的是|这意味着|由此可见|综上所述|一方面[^。\n]{0,20}另一方面")),
    ("进行+动词", re.compile(r"进行[\u4e00-\u9fff]{2}(?:测试|调整|检查|分析|处理|优化|评估|讨论|研究|改造|排查)")),
    ("套话收尾", re.compile(r"总而言之|让我们拭目以待|未来可期|任重道远|期待更多")),
]

# 预告式结尾 / 宿命感标记
PREVIEW_MARKERS = [
    "没人知道", "才刚刚开始", "命运的齿轮", "这一夜", "无人入眠",
    "余生", "注定", "掀起的", "才刚刚拉开",
]

# 网文套词（生理标签 / 万能状语）
CLICHE_WORDS = [
    "深吸一口气", "眸色一暗", "眸光一暗", "空气发烫", "骨节分明", "喉结",
    "指节泛白", "耳尖泛红", "嘴角勾起", "眼中闪过", "闪过一丝",
    "不易察觉", "微不可察", "下意识", "话音刚落", "空气仿佛凝固",
]

# 连接词（密度过高说明文字太顺、像 AI；2026/12/23 实测：去平滑版 24.7/千字、扩写退步版 31.2/千字）
CONNECTIVE_PATTERN = re.compile(r"然后|后来|其实|不过|但是|因为|所以|已经|还是|就|也|都|又|把|结果|反正|毕竟")

# 发布质量红线：单段超过该字数提示拆分（手机阅读体验）
MAX_PARA_CHARS = 180
# 发布质量红线：单章正文低于该字数提示
MIN_CHAPTER_CHARS = 2000
# 风险分阈值
PASS_SCORE = 25
WARN_SCORE = 40


def extract_body(text: str) -> str:
    """从章节 md 中提取正文部分。

    Args:
        text (str): 章节 md 的完整内容。

    Returns:
        str: 正文文本（不含本章概要、章节备注）；找不到正文标记时返回全文。
    """
    m = re.search(r"^##\s*正文\s*$(.*?)(?=^##\s*章节备注|\Z)", text, re.S | re.M)
    body = m.group(1) if m else text
    body = re.sub(r"^<!--.*?-->$", "", body, flags=re.M)
    body = re.sub(r"^\s*---\s*$", "", body, flags=re.M)
    return body.strip()


def split_paragraphs(body: str) -> list[str]:
    """按空行切分段落。

    Args:
        body (str): 正文字符串。

    Returns:
        list[str]: 非空段落列表。
    """
    return [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]


def split_sentences(para: str) -> list[str]:
    """把一段文字切成句子。

    Args:
        para (str): 单个段落。

    Returns:
        list[str]: 非空句子列表。
    """
    parts = re.split(r"(?<=[。！？!?…])", para)
    return [s.strip() for s in parts if s.strip()]


def count_chinese(text: str) -> int:
    """统计中文字符数（不含标点与空白）。

    Args:
        text (str): 待统计文本。

    Returns:
        int: 中文字符数量。
    """
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def find_parallel_triads(paras: list[str]) -> list[tuple[int, str]]:
    """检测三连排比 / 对仗结构。

    判定规则：同一段内连续三个分句（以逗号、顿号、分号分隔），
    长度都在 2-12 字且最大最小长度差不超过 1 字，或三句有相同前缀。

    Args:
        paras (list[str]): 段落列表。

    Returns:
        list[tuple[int, str]]: (段落下标, 命中的三连片段) 列表。
    """
    hits: list[tuple[int, str]] = []
    for idx, para in enumerate(paras):
        clauses = [c.strip() for c in re.split(r"[，、；,;]", para) if c.strip()]
        for i in range(len(clauses) - 2):
            triple = clauses[i:i + 3]
            lens = [len(c) for c in triple]
            same_prefix = len({c[:2] for c in triple}) == 1 and len(triple[0]) >= 4
            if all(2 <= n <= 12 for n in lens) and max(lens) - min(lens) <= 1:
                hits.append((idx, "，".join(triple)))
            elif same_prefix:
                hits.append((idx, "，".join(triple)))
    return hits


def analyze(path: Path) -> dict:
    """分析单章并返回各项指标与告警。

    Args:
        path (Path): 章节 md 文件路径。

    Returns:
        dict: 包含 title、chars、score、alerts 等字段的分析结果。
    """
    text = path.read_text(encoding="utf-8")
    body = extract_body(text)
    paras = split_paragraphs(body)
    chars = count_chinese(body)

    sentences = [s for p in paras for s in split_sentences(p)]
    sent_lens = [count_chinese(s) for s in sentences]
    para_lens = [count_chinese(p) for p in paras]

    avg_sent = sum(sent_lens) / len(sent_lens) if sent_lens else 0
    short_ratio = sum(1 for n in sent_lens if n <= 8) / len(sent_lens) if sent_lens else 0
    avg_para = sum(para_lens) / len(para_lens) if para_lens else 0
    para_stdev = (
        (sum((n - avg_para) ** 2 for n in para_lens) / len(para_lens)) ** 0.5
        if para_lens else 0
    )
    uniformity = para_stdev / avg_para if avg_para else 0

    simile_count = sum(body.count(w) for w in SIMILE_WORDS)
    simile_density = simile_count / chars * 1000 if chars else 0
    dash_count = body.count("——")
    dash_density = dash_count / chars * 1000 if chars else 0

    ai_hits: list[tuple[int, str]] = []
    for w in AI_WORDS:
        for m in re.finditer(re.escape(w), body):
            line_no = body[:m.start()].count("\n") + 1
            ai_hits.append((line_no, w))

    aphorism_hits: list[tuple[int, str]] = []
    for idx, para in enumerate(paras):
        # 对话句里的“道理”“注定”不算旁白金句，跳过以引号开头的段落
        if para.startswith("“"):
            continue
        if any(m in para for m in APHORISM_MARKERS) and len(para) <= 80:
            aphorism_hits.append((idx, para))

    triads = find_parallel_triads(paras)

    # 模板句式（不是…而是 / 否定排比 / 音量反差 / 辩证腔 / 进行+动词 / 套话收尾）
    template_hits: list[tuple[int, str]] = []
    for name, pat in TEMPLATE_PATTERNS:
        for m in pat.finditer(body):
            line_no = body[:m.start()].count("\n") + 1
            template_hits.append((line_no, f"{name}：{m.group(0)[:16]}"))

    # 预告式结尾 / 宿命句（跳过引号开头的对话段）
    preview_hits = [
        p for p in paras
        if not p.startswith("“") and len(p) <= 80 and any(w in p for w in PREVIEW_MARKERS)
    ]

    # 套词密度
    cliche_hits = [(w, body.count(w)) for w in CLICHE_WORDS if body.count(w)]
    cliche_total = sum(n for _, n in cliche_hits)
    cliche_density = cliche_total / chars * 1000 if chars else 0

    # 连接词密度
    conn_count = len(CONNECTIVE_PATTERN.findall(body))
    conn_density = conn_count / chars * 1000 if chars else 0

    # 电报体：连续 4 段以上、每段 ≤12 字且不含对话
    telegram_runs: list[tuple[int, int]] = []
    run = 0
    for idx, p in enumerate(paras):
        if len(p) <= 12 and "“" not in p and "”" not in p:
            run += 1
        else:
            if run >= 4:
                telegram_runs.append((idx - run, run))
            run = 0
    if run >= 4:
        telegram_runs.append((len(paras) - run, run))

    format_alerts: list[str] = []
    if chars < MIN_CHAPTER_CHARS:
        format_alerts.append(f"正文字数 {chars} 低于 {MIN_CHAPTER_CHARS}")
    if re.search(r"[#*`]|^---$", body, re.M):
        format_alerts.append("正文残留 md 符号（#、*、--- 等）")
    if re.search(r"[\u4e00-\u9fff][ \t]+[A-Za-z0-9]|[A-Za-z0-9][ \t]+[\u4e00-\u9fff]", body):
        format_alerts.append("中文与字母数字之间有多余空格")
    if re.search(r'[",:;?!()]', body):
        format_alerts.append("正文存在半角标点")
    long_paras = [i for i, p in enumerate(paras) if count_chinese(p) > MAX_PARA_CHARS]
    if long_paras:
        format_alerts.append(f"超过 {MAX_PARA_CHARS} 字的长段落：第 {', '.join(str(i + 1) for i in long_paras)} 段")

    score = 0.0
    alerts: list[str] = []
    if simile_density > 6:
        score += 15
        alerts.append(f"比喻密度偏高：{simile_count} 处 / {chars} 字（每千字 {simile_density:.1f}）")
    elif simile_density > 3:
        score += 8
        alerts.append(f"比喻略多：每千字 {simile_density:.1f} 处")
    if dash_density > 3:
        score += 10
        alerts.append(f"破折号偏多：{dash_count} 处（每千字 {dash_density:.1f}）")
    if len(ai_hits) > 5:
        score += 15
        alerts.append(f"AI 高频词命中 {len(ai_hits)} 次")
    elif ai_hits:
        score += 5
        alerts.append(f"AI 高频词命中 {len(ai_hits)} 次")
    if aphorism_hits:
        score += min(15, len(aphorism_hits) * 5)
        alerts.append(f"疑似金句/说理收尾 {len(aphorism_hits)} 处")
    if triads:
        score += min(20, len(triads) * 5)
        alerts.append(f"疑似三连排比/对仗 {len(triads)} 处")
    if template_hits:
        score += min(15, len(template_hits) * 5)
        alerts.append(f"疑似 AI 模板句式 {len(template_hits)} 处")
    if preview_hits:
        score += min(15, len(preview_hits) * 5)
        alerts.append(f"疑似预告式结尾/宿命句 {len(preview_hits)} 处")
    if cliche_density > 3:
        score += 10
        alerts.append(f"套词密度偏高：{cliche_total} 处（每千字 {cliche_density:.1f}）")
    elif cliche_density > 1.5:
        score += 5
        alerts.append(f"套词略多：每千字 {cliche_density:.1f} 处")
    if conn_density > 32:
        score += 10
        alerts.append(f"连接词密度偏高：每千字 {conn_density:.1f}（文字太顺，建议删连接词、拆句）")
    elif conn_density > 28:
        score += 5
        alerts.append(f"连接词略多：每千字 {conn_density:.1f}")
    if telegram_runs:
        score += min(15, len(telegram_runs) * 5)
        alerts.append(f"疑似电报体（连续短段）：{len(telegram_runs)} 处")
    if uniformity < 0.45:
        score += 10
        alerts.append(f"段落长度过于均匀（离散系数 {uniformity:.2f}）")
    if short_ratio < 0.15:
        score += 10
        alerts.append(f"短句占比偏低（{short_ratio:.0%}，建议 15% 以上）")

    return {
        "title": path.name,
        "chars": chars,
        "paras": len(paras),
        "sentences": len(sentences),
        "avg_sent": avg_sent,
        "short_ratio": short_ratio,
        "simile_density": simile_density,
        "dash_density": dash_density,
        "uniformity": uniformity,
        "ai_hits": ai_hits,
        "aphorisms": aphorism_hits,
        "triads": triads,
        "template_hits": template_hits,
        "preview_hits": preview_hits,
        "cliche_hits": cliche_hits,
        "telegram_runs": telegram_runs,
        "conn_density": conn_density,
        "format_alerts": format_alerts,
        "score": round(min(100.0, score), 1),
        "alerts": alerts,
    }


def format_report(r: dict) -> str:
    """把单章分析结果格式化为可读文本。

    Args:
        r (dict): analyze 返回的结果字典。

    Returns:
        str: 报告文本。
    """
    level = "PASS" if r["score"] <= PASS_SCORE else ("WARN" if r["score"] <= WARN_SCORE else "FAIL")
    lines = [
        f"=== {r['title']} ===",
        f"风险分：{r['score']}（{level}） | 正文 {r['chars']} 字 / {r['paras']} 段 / {r['sentences']} 句",
        f"平均句长 {r['avg_sent']:.1f} 字 | 短句占比 {r['short_ratio']:.0%} | 段长离散系数 {r['uniformity']:.2f} | 比喻密度 {r['simile_density']:.1f}/千字 | 破折号 {r['dash_density']:.1f}/千字 | 连接词 {r.get('conn_density', 0):.1f}/千字",
    ]
    if r["alerts"]:
        lines.append("告警：")
        lines.extend(f"  - {a}" for a in r["alerts"])
    if r["format_alerts"]:
        lines.append("格式：")
        lines.extend(f"  - {a}" for a in r["format_alerts"])
    if r["aphorisms"]:
        lines.append("疑似金句行：")
        lines.extend(f"  - 第 {i + 1} 段：{p[:40]}" for i, p in r["aphorisms"])
    if r["triads"]:
        lines.append("疑似排比行：")
        lines.extend(f"  - 第 {i + 1} 段：{t[:40]}" for i, t in r["triads"])
    if r["ai_hits"]:
        words = sorted({w for _, w in r["ai_hits"]})
        lines.append(f"AI 高频词：{', '.join(words)}")
    if r.get("template_hits"):
        lines.append("疑似模板句式：")
        lines.extend(f"  - 第 {ln} 行：{txt}" for ln, txt in r["template_hits"])
    if r.get("preview_hits"):
        lines.append("疑似预告式结尾：")
        lines.extend(f"  - {p[:40]}" for p in r["preview_hits"])
    if r.get("cliche_hits"):
        lines.append("套词：" + "、".join(f"{w}×{n}" for w, n in r["cliche_hits"]))
    if r.get("telegram_runs"):
        lines.append("疑似电报体连续短段：")
        lines.extend(f"  - 第 {i + 1} 段起连续 {n} 段" for i, n in r["telegram_runs"])
    return "\n".join(lines)


def main() -> None:
    """命令行入口：按章号范围检查章节并打印报告。"""
    args = sys.argv[1:]
    files = sorted(CHAPTER_DIR.glob("第*章-*.md"))

    if len(args) == 1:
        lo = hi = int(args[0])
        files = [f for f in files if lo <= int(re.search(r"第(\d+)章", f.name).group(1)) <= hi]
    elif len(args) >= 2:
        lo, hi = int(args[0]), int(args[1])
        files = [f for f in files if lo <= int(re.search(r"第(\d+)章", f.name).group(1)) <= hi]

    if not files:
        print("没有找到符合条件的章节文件")
        return

    total = 0.0
    for f in files:
        r = analyze(f)
        total += r["score"]
        print(format_report(r))
        print()
    print(f"共检查 {len(files)} 章，平均风险分 {total / len(files):.1f}")


if __name__ == "__main__":
    main()
