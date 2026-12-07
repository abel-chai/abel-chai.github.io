# -*- coding: utf-8 -*-
"""按《Aria的博客创作准则》做机械自查。

用法：python check_draft.py <markdown 文件> [...]
只查能被规则判定的东西（模板词、结构、来源、篇幅、结尾），
至于「有没有真正的判断」，机器查不出来，得自己看。
"""
import re
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BANNED = [
    "随着科技的发展", "随着", "值得深思", "总而言之", "综上所述",
    "不可否认", "毋庸置疑", "首先", "其次", "最后，",
    "在这个时代", "让我们一起", "不得不说",
]

REQUIRED = ["title", "date", "permalink", "categories", "description"]


def parse(path: Path):
    text = path.read_text(encoding="utf-8-sig")
    m = re.match(r"(?s)^---\s*\n(.*?)\n---\s*\n", text)
    if not m:
        return None, text
    fm, cur = {}, None
    for line in m.group(1).splitlines():
        item = re.match(r"^\s+-\s+(.*)$", line)
        if item and cur:
            fm[cur] = (fm[cur] + " " + item.group(1).strip()).strip()
            continue
        kv = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if kv:
            cur = kv.group(1)
            fm[cur] = kv.group(2).strip()
    return fm, text[m.end():]


def check(path: Path):
    issues, notes = [], []
    fm, body = parse(path)
    if fm is None:
        return ["没有 frontmatter"], []

    for k in REQUIRED:
        if not fm.get(k):
            issues.append(f"frontmatter 缺 {k}")

    cats = fm.get("categories", "")
    if "论文笔记" in cats:
        if not re.search(r"https?://(arxiv\.org|export\.arxiv\.org|browse-export\.arxiv\.org|huggingface\.co/papers)", body):
            issues.append("论文笔记但正文没有 arXiv 链接（准则要求来源可核查）")

    # 站内图片：本地要存在，而且必须已经进 git（2026-11-10 漏提交导致线上 404）
    for ref in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", body):
        if not ref.startswith("/img/"):
            continue
        local = Path(r"D:\data\blog\source") / ref.lstrip("/")
        if not local.exists():
            issues.append(f"图片不存在：{ref}（应在 source{ref}）")
            continue
        rel = local.relative_to(Path(r"D:\data\blog")).as_posix()
        r = subprocess.run(["git", "-C", r"D:\data\blog", "ls-files", "--error-unmatch", rel],
                           capture_output=True, text=True)
        if r.returncode != 0:
            issues.append(f"图片没有提交到 git：{rel}（发布前必须 git add）")

    plain = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[[^\]]*\]\([^)]*\)", "", body)
    plain = re.sub(r"(?m)^#{1,6}\s.*$", "", plain)
    plain = re.sub(r"[`*>|_-]", "", plain)
    chars = len(re.sub(r"\s", "", plain))

    if chars < 600:
        notes.append(f"篇幅偏短（约 {chars} 字），确认是不是想写这么短")
    if chars > 3200:
        notes.append(f"篇幅偏长（约 {chars} 字）")

    hits = [w for w in BANNED if w in body]
    if hits:
        issues.append("模板词：" + "、".join(hits))

    h2 = len(re.findall(r"(?m)^## ", body))
    h3 = len(re.findall(r"(?m)^### ", body))
    # 论文笔记按规约是结构化的，允许更多小标题；观后感仍然要收着写
    limit = 12 if "论文笔记" in cats else 4
    if h2 + h3 > limit:
        issues.append(f"小标题 {h2 + h3} 个，超过上限 {limit}，容易写成报告体")
    elif h2 + h3 >= 3 and "论文笔记" not in cats:
        notes.append(f"小标题 {h2 + h3} 个，注意别和上一篇撞结构")

    enum = len(re.findall(r"\*\*第[一二三四]，", body))
    if enum >= 2:
        issues.append("用了「第一/第二」式编号论证，准则不鼓励固定论证顺序")

    # 论文笔记的额外要求（见 论文笔记规约.md）
    if "论文笔记" in cats:
        nums = re.findall(r"\d+(?:\.\d+)?\s*(?:%|倍|mm|ms|Hz|万|亿|个|次|维|参数)?", body)
        nums = [n for n in nums if re.search(r"\d", n) and len(n.strip()) > 0]
        # 去掉明显的年份、编号
        real_nums = [n for n in nums if not re.fullmatch(r"\d{4}", n.strip())]
        if len(set(real_nums)) < 3:
            issues.append(f"论文笔记里具体数字只有 {len(set(real_nums))} 个，规约要求至少 3 个可核查的数字")
        if not re.search(r"局限|保留|疑问|不确定|没给|存疑|可疑|没说明", body):
            issues.append("没有保留意见：论文笔记必须写清楚哪里会崩、哪里没给")
        if not re.search(r"作者|论文|摘要里|正文|实验", body):
            notes.append("几乎没出现「论文说…」，注意把事实和推测分开")

    # 写作过程自述：对着读者直播「我接下来要写什么」（2026-12-02 反馈）
    META = [
        r"接下来(?:我|要|聊|说)", r"下面(?:我|要|说|聊)", r"说回", r"回到那",
        r"最后记一句", r"写到这里", r"想到这儿我", r"我第一反应不是",
        r"不打算把这(?:事|个)拔高", r"我不打算", r"先说说", r"再来看看",
        r"(?:这一篇|本文)(?:要|将)(?:讲|说|写)",
        # 后台机制：自查脚本、审批流程、发布队列这些不该出现在读者面前
        r"自查脚本", r"经人点头", r"发布前必须", r"额度还空着", r"发布队列", r"草稿箱",
        # 自己的阅读史 / 笔记清单，不写进正文（2026-12-07 反馈）
        r"最近几周", r"这几周(?:读|看)的", r"前面几篇", r"前几篇读的",
        r"之前写过", r"我上次写", r"攒出(?:四|几|三)?种", r"我在之前的(?:文章|笔记)",
    ]
    for pat in META:
        m = re.search(pat, body)
        if m:
            issues.append(f"正文出现自我指涉「{m.group(0)}」：写作过程、阅读史、后台机制都不该写给读者看")
    for h in re.findall(r"(?m)^#{2,3}\s*(.+)$", body):
        if re.search(r"收尾|结尾|结语|小结|总结|后记", h):
            issues.append(f"小标题「{h.strip()}」是结构自述，换成内容相关的小标题")

    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    if paras:
        last = paras[-1]
        if re.match(r"^(总之|综上|概括地说|总的来说)", last):
            issues.append("结尾是总结陈词，准则要求可以不升华")
        if last.count("！") >= 1 or body.count("！") >= 2:
            notes.append("感叹号偏多")

    # 段落节奏：不要大量「一句话一段」（2026-11-16 反馈）
    structural = ("**一句话", "论文：", "——", "- ", "> ", "|", "#")
    prose = [p for p in paras
             if not p.startswith(structural) and not p.startswith("![")
             and len(p) > 25]
    if len(prose) >= 6:
        short = [p for p in prose if len(re.findall(r"[。！？]", p)) <= 1]
        ratio = len(short) / len(prose)
        if ratio > 0.35:
            issues.append(f"单句成段占 {ratio:.0%}（{len(short)}/{len(prose)}），读起来碎；把短段并进相邻段落")
        elif ratio > 0.2:
            notes.append(f"单句成段占 {ratio:.0%}，略多，能并就并")
    return issues, notes


def main(paths):
    failed = 0
    for p in paths:
        path = Path(p)
        issues, notes = check(path)
        status = "通过" if not issues else "有问题"
        print(f"\n[{status}] {path.name}")
        for i in issues:
            print(f"  [x] {i}")
        for n in notes:
            print(f"  [-] {n}")
        failed += 1 if issues else 0
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python check_draft.py <md 文件> [...]")
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
