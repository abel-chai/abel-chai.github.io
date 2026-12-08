# -*- coding: utf-8 -*-
"""从 arXiv 新投稿里筛「够格写进博客」的论文。

标准（2026-11-09 定）：
- 优先：已被顶会/顶刊接收（CoRL / RSS / ICRA / IROS 的正会、NeurIPS / ICML / ICLR / CVPR / ICCV / ECCV、TRO / IJRR / Science Robotics）
- 跳过：workshop-only、纯 benchmark 刷分

用法：
    python screen_paper.py            # 最近 150 条 cs.RO，列出命中顶会的
    python screen_paper.py --days 14  # 只看最近 14 天
"""
import pathlib
import re
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

API = "https://export.arxiv.org/api/query"

TOP = {
    "CoRL": "CoRL", "Conference on Robot Learning": "CoRL",
    "RSS": "RSS", "Robotics: Science and Systems": "RSS",
    "ICRA": "ICRA", "IROS": "IROS",
    "NeurIPS": "NeurIPS", "NIPS": "NeurIPS",
    "ICML": "ICML", "ICLR": "ICLR",
    "CVPR": "CVPR", "ICCV": "ICCV", "ECCV": "ECCV",
    "T-RO": "T-RO", "Transactions on Robotics": "T-RO",
    "IJRR": "IJRR", "Science Robotics": "Science Robotics",
}

# workshop 有时只写名字不写「workshop」，例如「CoRL@Do Robots Need World Models 2026」
WORKSHOP = re.compile(r"workshop|workshop track|\w+@\w|@[A-Z][\w\s-]+20\d\d", re.I)
# 「Submitted to / under review」只是投稿，不是录用（2026-11-24 抓到的坑）
SUBMITTED = re.compile(r"submitted (?:to|at|for)|under review|under submission|preprint|in submission", re.I)


def fetch(cat="cs.RO", n=150, tries=2):
    """arXiv 的 API 会限流（429）。策略：少重试、长退避、失败就读本地缓存。"""
    url = (f"{API}?search_query=cat:{cat}&sortBy=submittedDate"
           f"&sortOrder=descending&max_results={n}")
    cache = pathlib.Path(tempfile.gettempdir()) / "aria-screen-cache.xml"
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "aria-blog-screener/1.0"})
            data = urllib.request.urlopen(req, timeout=60).read()
            cache.write_bytes(data)
            return data
        except Exception as e:
            last = e
            if i + 1 < tries:
                time.sleep(60)          # 429 之后等一分钟，别继续撞
    if cache.exists():
        age_h = (time.time() - cache.stat().st_mtime) / 3600
        print(f"[提示] arXiv 接口不可用（{last}），用 {age_h:.1f} 小时前的缓存", file=sys.stderr)
        return cache.read_bytes()
    raise last


def parse(xml_bytes):
    ns = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    root = ET.fromstring(xml_bytes)
    out = []
    for e in root.findall("a:entry", ns):
        title = re.sub(r"\s+", " ", e.findtext("a:title", "", ns)).strip()
        link = e.findtext("a:id", "", ns).strip()
        published = e.findtext("a:published", "", ns)[:10]
        comment = (e.findtext("arxiv:comment", "", ns) or "").strip()
        summary = re.sub(r"\s+", " ", e.findtext("a:summary", "", ns)).strip()
        cats = [c.get("term") for c in e.findall("a:category", ns)]

        venue = ""
        for key, label in TOP.items():
            if re.search(rf"\b{re.escape(key)}\b", comment, re.I):
                venue = label
                break
        # 投稿中优先判掉：写着「Submitted to ICRA 2027」的不算录用
        if SUBMITTED.search(comment) and not re.search(r"accepted", comment, re.I):
            kind = "预印本"
            venue = ""
        # 再判 workshop：很多稿子写「accepted to CoRL 2026 XXX workshop」，不能算正会
        elif WORKSHOP.search(comment):
            kind = "workshop"
            venue = f"{venue} workshop" if venue else "workshop"
        else:
            kind = "顶会" if venue else "预印本"
        out.append({
            "title": title, "link": link, "date": published,
            "comment": comment, "kind": kind, "venue": venue,
            "summary": summary, "cats": cats,
        })
    return out


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    days = 30
    if "--days" in argv:
        days = int(argv[argv.index("--days") + 1])
    n = 150
    if "--n" in argv:
        n = int(argv[argv.index("--n") + 1])
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")

    try:
        xml = fetch(n=n)
    except Exception as e:
        print(f"arXiv 接口不可用（{e}）。今天改用检索手动选题，不要连续重试。", file=sys.stderr)
        return 2
    entries = [e for e in parse(xml) if e["date"] >= cutoff]
    top = [e for e in entries if e["kind"] == "顶会"]
    ws = [e for e in entries if e["kind"] == "workshop"]
    pre = [e for e in entries if e["kind"] == "预印本"]

    print(f"最近 {days} 天 cs.RO 新稿 {len(entries)} 条：顶会 {len(top)}、workshop {len(ws)}、其他预印本 {len(pre)}")
    print("\n=== 已录用顶会（优先读这些）===")
    for e in top[:15]:
        print(f"[{e['venue']}] {e['date']}  {e['title']}")
        print(f"    {e['link']}")
    if not top:
        print("（这周没有已录用的，退而求其次：从预印本里挑强组的，并在文中标注“未录用”）")
        print("\n=== 预印本候选（前 8 条）===")
        for e in pre[:8]:
            print(f"{e['date']}  {e['title']}")
            print(f"    {e['link']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
