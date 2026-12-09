#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build.py — 把 Obsidian 笔记库《浪潮之巅（深讲）》转成 Hugo content/

做的事：
  1. 读 D 盘原始 md（一行不改原文件）
  2. 解析 YAML front matter
  3. 转换 Obsidian 专属语法：
       > [!abstract] 标题  →  {{< callout type="abstract" title="标题" >}}
       [[文件|文字]]       →  [文字](/chNN/)
       ==高亮==            →  <mark>高亮</mark>
       ```dataview```      →  预先算好的静态表格
       全角缩进　　...      →  去掉（交给 CSS text-indent）
       文末 `- [ ] 本章已读完` + wiki 导航行 → 去掉（Hugo 用原生上下篇）
  4. 写进 content/

用法： python3 build.py
"""
import os
import re
import sys
import json
import shutil

import yaml

SRC = "/mnt/d/Leo konwledge database/Leo的知识库/浪潮之巅（深讲）"
SITE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(SITE, "content")

# 前言里要保留并转发的字段
KEEP = ("book", "author", "chapter", "title", "hook", "tags", "wordcount")


def slug_of(stem: str) -> str:
    """文件名 → URL slug。00 阅读指南 → 首页；01 xxx → ch01"""
    m = re.match(r"^(\d{2})\s", stem)
    if not m:
        return re.sub(r"\s+", "-", stem.lower())
    n = int(m.group(1))
    return "" if n == 0 else "ch%02d" % n


def parse(path: str):
    raw = open(path, encoding="utf-8").read()
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", raw, re.S)
    if not m:
        return {}, raw
    fm = yaml.safe_load(m.group(1)) or {}
    return fm, raw[m.end():]


def conv_marks(s: str) -> str:
    """==高亮== → <mark>高亮</mark>（避开代码块内容由调用方保证）"""
    return re.sub(r"==([^=\n]+?)==", r"<mark>\1</mark>", s)


def conv_wikilinks(s: str, namemap: dict) -> str:
    def rep(mo):
        target = mo.group(1).strip()
        label = (mo.group(2) or target).strip()
        url = namemap.get(target)
        if url is None:
            return label
        return "[%s](%s)" % (label, url)

    return re.sub(r"\[\[([^\]\|]+)(?:\|([^\]]+))?\]\]", rep, s)


def conv_callouts(text: str) -> str:
    """把 Obsidian callout 块转成 {{< callout >}} shortcode 块。"""
    lines = text.split("\n")
    out, i = [], 0
    pat = re.compile(r"^>\s*\[!(\w+)\]\s*(.*)$")
    while i < len(lines):
        m = pat.match(lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        ctype, ctitle = m.group(1).lower(), m.group(2).strip()
        i += 1
        body = []
        while i < len(lines) and re.match(r"^>\s?", lines[i]):
            body.append(re.sub(r"^>\s?", "", lines[i]))
            i += 1
        # 去掉首尾空行
        while body and not body[0].strip():
            body.pop(0)
        while body and not body[-1].strip():
            body.pop()
        inner = "\n".join(body)
        tattr = ' title="%s"' % ctitle.replace('"', "&quot;") if ctitle else ""
        out.append('{{< callout type="%s"%s >}}' % (ctype, tattr))
        out.append(inner)
        out.append("{{< /callout >}}")
    return "\n".join(out)


def footer_strip(body: str) -> str:
    """删掉文末 `---` + 复选框 + wiki 导航行（Hugo 用原生上下篇代替）"""
    body = re.sub(
        r"\n---\s*\n+\s*-\s*\[[ x]\]\s*本章已读完\s*\n+.*?→\s*$", "\n", body, flags=re.S
    )
    # 兜底：只剩复选框没有导航行的情况
    body = re.sub(r"\n+- \[[ x]\] 本章已读完\s*$", "\n", body)
    return body


def strip_title_h1(body: str, title: str) -> str:
    """去掉和 front matter title 重复的那个 # 一级标题"""
    m = re.match(r"^\s*#\s+(.+?)\s*\n", body)
    if m and title and m.group(1).strip() in (title.strip(), title.strip().strip("《》")):
        return body[m.end():]
    if m:
        return body[m.end():]
    return body


def conv_tasks(body: str) -> str:
    return re.sub(r"^(\s*)-\s*\[ \]\s*", r"\1- ☐ ", body, flags=re.M)


def conv_indent(body: str) -> str:
    """去掉中文段首的全角缩进，交给 CSS text-indent"""
    return re.sub(r"^(　　)+", "", body, flags=re.M)


SHORT_SEP = re.compile(r"[：:？?·]")


def short_title(title: str, limit: int = 14) -> str:
    """侧栏/卡片用的短标题：在第一个冒号/问号处截断，过长再加省略号"""
    t = SHORT_SEP.split(title)[0].strip()
    if len(t) > limit:
        t = t[:limit].rstrip("，、 ") + "…"
    return t or title


# 把只有 Obsidian 才成立的说法，改写成静态站里的说法
GUIDE_FIXES = [
    ("读完一章就把文末的复选框勾上，下面这三行会自动往前挪，不用回来改目录。",
     "下面按顺序列出接下来该读的三章；读完一章，点页面底部的「下一章」接着走。"),
    ("从 `01` 开始，用命令面板里的「下一个文件 / 上一个文件」翻页，每章文末都有链接。",
     "从第 01 章开始，用每页底部的「上一章 / 下一章」一路读下去。"),
    ("下面这张表由 Dataview 读取每章的 frontmatter 生成，改章节标题、看点或字数都会自动同步。",
     "下面这张表由构建脚本从每章的 front matter 生成；改标题、看点或字数后重跑一次脚本就会同步。"),
    ("2. **按公司查** — 想单独看某家公司的覆灭史，直接在下面目录里跳。",
     "2. **按公司查** — 打开 [按公司查](/companies/)，30 多家公司按「在哪一章讲得最多」归好类，"
     "再放回六波浪潮里；只想直读某一章就点章节名。"),
]


def dataview_tables(chapters):
    """按 dataview 的原义，预先算出四张静态表"""
    chs = sorted([c for c in chapters if c["fm"].get("chapter")], key=lambda c: c["fm"]["chapter"])

    # 1) 接着往下读：未读的前 3 章
    todo = [c for c in chs if c["fm"]["chapter"] >= 1][:3]
    t_next = "\n".join(
        "%d. [%s](%s) —— %s" % (i + 1, c["fm"]["title"], c["url"], c["fm"].get("hook", ""))
        for i, c in enumerate(todo)
    )

    # 2) 目录 TABLE
    rows = ["| 章节 | 汉字 | 看点 |", "| --- | ---: | --- |"]
    for c in chs:
        rows.append(
            "| [%s](%s) | %s | %s |"
            % (
                c["fm"]["title"],
                c["url"],
                c["fm"].get("wordcount", ""),
                str(c["fm"].get("hook", "")).replace("|", "\\|"),
            )
        )
    t_toc = "\n".join(rows)

    # 3) GROUP BY 状态
    t_group = "| 状态 | 章数 |\n| --- | ---: |\n| 未读 | %d |" % len(chs)

    # 4) LIST 未读
    t_list = "\n".join("- [%s](%s)" % (c["fm"]["title"], c["url"]) for c in chs)

    return [t_next, t_toc, t_group, t_list]


def make_timeline(chapters, canvas_path):
    """把 Obsidian 的 .canvas 画布解析成一张时间轴页面。"""
    if not os.path.isfile(canvas_path):
        return None
    data = json.load(open(canvas_path, encoding="utf-8"))
    by_stem = {c["stem"]: c for c in chapters}

    groups, cards = [], []
    for n in data.get("nodes", []):
        if n.get("type") == "file":
            stem = os.path.basename(n.get("file", ""))[:-3]
            if stem in by_stem:
                cards.append((n.get("x", 0), by_stem[stem]))
        elif n.get("type") == "text":
            txt = (n.get("text") or "").strip()
            if txt.startswith("###"):
                line = txt.split("\n", 1)
                name = line[0].lstrip("# ").strip()
                desc = line[1].strip() if len(line) > 1 else ""
                years = ""
                m = re.match(r"^([\d—\-–~ ]+)\s+", desc)
                if m:
                    years = m.group(1).strip()
                    desc = desc[m.end():].strip()
                groups.append({"x": n.get("x", 0), "name": name, "years": years, "desc": desc})

    if not groups:
        return None
    groups.sort(key=lambda g: g["x"])

    out = ["{{< callout type=\"tip\" title=\"关于这张时间轴\" >}}",
           "这是从笔记库里的 `.canvas` 画布搬过来的：16 章按年代分成 %d 组，"
           "横向排开能一眼看出谁在哪一波浪潮里起落。" % len(groups),
           "{{< /callout >}}", ""]
    for g in groups:
        mine = sorted([c for x, c in cards if _owner(groups, x)["name"] == g["name"]],
                      key=lambda c: c["fm"].get("chapter", 0))
        out.append("## %s" % g["name"])
        if g["years"]:
            out.append('\n<p class="era">%s</p>' % g["years"])
        if g["desc"]:
            out.append("\n%s" % g["desc"])
        out.append("")
        for c in mine:
            out.append(
                "- [%s](/ch%02d/) —— %s"
                % (c["fm"]["title"], int(c["fm"]["chapter"]), c["fm"].get("hook", ""))
            )
        out.append("")
    return "\n".join(out)


def _owner(groups, x):
    cur = groups[0]
    for g in groups:
        if g["x"] <= x:
            cur = g
    return cur



# ---------------------------------------------------------------- 按公司查
# (中文名, 英文名, 检索别名, 一句话定位)
COMPANIES = [
    ("AT&T", "AT&T", ["AT&T"], "被反垄断拆成三块的电信垄断者"),
    ("贝尔实验室", "Bell Labs", ["贝尔实验室"], "晶体管、C 语言与信息论的诞生地"),
    ("IBM", "IBM", ["IBM"], "蓝色巨人，两次错过时代转向"),
    ("苹果", "Apple", ["苹果", "Apple"], "被自己赶走的创始人救回来的公司"),
    ("DEC", "Digital Equipment", ["DEC", "数字设备"], "小型机时代的王者，错过个人电脑"),
    ("迪士尼", "Disney", ["迪士尼"], "乔布斯第二段创业的落点"),
    ("英特尔", "Intel", ["英特尔"], "把摩尔定律变成公司节奏"),
    ("微软", "Microsoft", ["微软"], "靠授权与生态赢下 PC"),
    ("AMD", "AMD", ["AMD"], "永远的第二名，却让第一名不敢停"),
    ("仙童半导体", "Fairchild", ["仙童"], "硅谷真正的种子公司"),
    ("高通", "Qualcomm", ["高通"], "把专利做成收费公路"),
    ("施乐", "Xerox", ["施乐"], "图形界面在别人的实验室里发光", 6),
    ("思科", "Cisco", ["思科"], "路由器帝国与它的瓶颈"),
    ("雅虎", "Yahoo", ["雅虎"], "门户教父，流量神话的起点"),
    ("谷歌", "Google", ["谷歌"], "把搜索结果变成广告位"),
    ("惠普", "Hewlett-Packard", ["惠普"], "硅谷的起点，也是硅谷的分岔"),
    ("摩托罗拉", "Motorola", ["摩托罗拉"], "从车载电台到铱星，一路错判"),
    ("康柏", "Compaq", ["康柏"], "便携机起家，倒在价格战"),
    ("戴尔", "Dell", ["戴尔"], "直销模式把库存变成现金"),
    ("太阳微系统", "Sun Microsystems", ["太阳微系统", "Sun"], "工作站、Java 与「网络就是计算机」"),
    ("Novell", "Novell", ["Novell"], "网络操作系统的过客"),
    ("网景", "Netscape", ["网景"], "浏览器之战的输家，却点燃了互联网"),
    ("甲骨文", "Oracle", ["甲骨文"], "数据库与并购机器", 10),
    ("索尼", "Sony", ["索尼"], "消费电子的日本样本", 8),
    ("三星", "Samsung", ["三星"], "逆周期押注存储器的赢家", 9),
    ("特斯拉", "Tesla", ["特斯拉"], "用硅谷方式造车"),
    ("红杉资本", "Sequoia", ["红杉"], "风投教父与它的概率游戏"),
    ("斯坦福", "Stanford", ["斯坦福"], "把校园变成产业链的起点"),
    ("高盛", "Goldman Sachs", ["高盛"], "把公司当交易品种的投行"),
    ("雷曼兄弟", "Lehman Brothers", ["雷曼"], "被猎杀的百年投行"),
    ("摩根", "J.P. Morgan", ["摩根"], "金融资本如何塑造产业"),
    ("诺基亚", "Nokia", ["诺基亚"], "手机王座的崩塌样本"),
    ("亚马逊", "Amazon", ["亚马逊"], "从卖书到卖算力"),
    ("Facebook", "Facebook", ["Facebook"], "社交网络的后来者"),
]

# 六波浪潮：(组名, 年份, 起章, 止章)
WAVES = [
    ("电信垄断与蓝色巨人", "1876—1993", 1, 3),
    ("PC、芯片与互联网", "1976—2000", 4, 7),
    ("硬件盛世与它的崩塌", "1939—2013", 8, 10),
    ("风投与资本的游戏", "1972—2016", 11, 13),
    ("转型与华尔街", "1907—2008", 14, 15),
    ("长盛不衰的解法", "1902—2020", 16, 16),
]


def make_companies(chapters):
    """按公司查：统计每家公司在各章的提及次数，归到提及最多的那一章，再按六波浪潮分组。"""
    chs = [c for c in chapters if c["stem"][:2].isdigit() and c["stem"][:2] != "00"]
    rows = []
    for item in COMPANIES:
        zh, en, aliases, blurb = item[:4]
        pin = item[4] if len(item) > 4 else None
        counts = {}
        for c in chs:
            n = max(c["body"].count(a) for a in aliases)
            if n:
                counts[int(c["stem"][:2])] = n
        if not counts:
            continue
        if pin and pin in counts:
            main_ch = pin
        else:
            main_ch = max(counts, key=lambda k: (counts[k], k))
        rows.append({
            "zh": zh, "en": en, "blurb": blurb, "total": sum(counts.values()),
            "main": main_ch, "counts": counts,
        })

    # 用 Hugo 的 relref 短代码，让构建期自动补上 baseURL 的子路径前缀
    by_url = {int(c["stem"][:2]): '{{< relref "%s.md" >}}' % slug_of(c["stem"]) for c in chs}
    by_title = {int(c["stem"][:2]): (c["fm"].get("title") or c["stem"]) for c in chs}
    by_short = {int(c["stem"][:2]): short_title(by_title[int(c["stem"][:2])]) for c in chs}

    out = []
    out.append('<p class="lead-note">这一页把笔记里出现过的公司挑出来，按「在哪一章讲得最多」归档，'
               '再放回六波浪潮里。点章节名直接跳到那一章；提及次数是全文出现次数，'
               '用来判断这家公司在那章的分量。</p>\n')

    for name, years, a, b in WAVES:
        group = sorted(
            [r for r in rows if a <= r["main"] <= b],
            key=lambda r: (-r["total"], r["main"]),
        )
        if not group:
            continue
        out.append('## %s\n' % name)
        out.append('<p class="era">%s</p>\n' % years)
        out.append('<div class="co-scroll"><table class="co-table"><thead><tr>'
                   '<th>公司</th><th>英文</th><th>一句话</th><th>主要出处</th>'
                   '<th class="num">提及</th></tr></thead><tbody>')
        for r in group:
            mc = r["main"]
            others = sorted(
                (k for k in r["counts"] if k != mc), key=lambda k: -r["counts"][k]
            )[:2]
            also = "".join(
                '<a class="co-mini" href="%s">%02d</a>' % (by_url[k], k) for k in others
            )
            out.append(
                '<tr><td><b>%s</b></td><td class="co-en">%s</td><td>%s</td>'
                '<td><a href="%s">第 %02d 章 · %s</a>%s</td>'
                '<td class="num">%d</td></tr>'
                % (r["zh"], r["en"], r["blurb"], by_url[mc], mc, by_short[mc],
                   ('<span class="co-also">另见 ' + also + '</span>') if also else "",
                   r["total"])
            )
        out.append("</tbody></table></div>\n")

    out.append('<p class="co-foot">共 %d 家公司。表中「提及」为该公司名在对应章节正文中的出现次数，'
               '仅用于排序，不代表重要性评分。</p>' % len(rows))
    return "\n".join(out)


def main():
    if not os.path.isdir(SRC):
        sys.exit("源目录不存在: %s" % SRC)

    files = sorted(
        f for f in os.listdir(SRC) if f.endswith(".md") and os.path.isfile(os.path.join(SRC, f))
    )
    if not files:
        sys.exit("源目录里没有 md")

    # 先扫一遍建立 文件名 → URL 映射
    namemap, chapters = {}, []
    for f in files:
        stem = f[:-3]
        fm, body = parse(os.path.join(SRC, f))
        url = "/" if slug_of(stem) == "" else "/%s/" % slug_of(stem)
        namemap[stem] = url
        chapters.append({"stem": stem, "file": f, "fm": fm, "body": body, "url": url})

    # canvas 画布 → 时间轴页面
    canvas = os.path.join(SRC, "浪潮之巅·时间轴.canvas")
    namemap["浪潮之巅·时间轴.canvas"] = "/timeline/"
    namemap["时间轴"] = "/timeline/"

    tables = dataview_tables(chapters)

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    stats = []
    for c in chapters:
        fm, body = c["fm"], c["body"]
        slug = slug_of(c["stem"])
        title = fm.get("title") or c["stem"]

        if slug == "":
            for a, b in GUIDE_FIXES:
                body = body.replace(a, b)
            body = re.sub(
                r"## 关于进度.*$",
                "## 关于进度\n\n"
                "原始笔记在 Obsidian 里每章文末有一个 `- [ ] 本章已读完` 的复选框，"
                "再靠 Dataview 统计进度。静态站不跑 Dataview，所以这一节改成了下面这份静态清单。\n\n"
                + tables[2] + "\n\n还没读的：\n\n" + tables[3] + "\n",
                body, flags=re.S)

        body = footer_strip(body)
        body = strip_title_h1(body, title)
        body = conv_callouts(body)
        body = conv_wikilinks(body, namemap)
        body = conv_marks(body)
        body = conv_tasks(body)
        body = conv_indent(body)

        # dataview 代码块 → 静态表
        def dv(mo):
            idx = dv.i
            dv.i += 1
            return tables[idx] if idx < len(tables) else "> （进度统计仅 Obsidian 内可用）"

        dv.i = 0
        body = re.sub(r"```dataview\n.*?\n```", dv, body, flags=re.S)

        # 组装新的 front matter
        new = {"title": ("浪潮之巅（深讲）" if slug == "" else title)}
        if slug:
            new["short"] = short_title(title)
        if slug:
            new["slug"] = slug
        if fm.get("chapter"):
            new["weight"] = int(fm["chapter"])
        for k in ("book", "author", "chapter", "hook", "wordcount", "tags"):
            if fm.get(k) not in (None, ""):
                new[k] = fm[k]
        new["summary"] = fm.get("hook", "")

        head = "---\n" + yaml.safe_dump(new, allow_unicode=True, sort_keys=False) + "---\n"
        name = "_index.md" if slug == "" else slug + ".md"
        open(os.path.join(OUT, name), "w", encoding="utf-8").write(head + "\n" + body.strip() + "\n")
        stats.append((name, len(body)))

    # 时间轴页面
    co = make_companies(chapters)
    if co:
        head = ("---\ntitle: 按公司查\nslug: companies\nweight: 98\n"
                "summary: 30 多家公司各自出现在哪一章，按六波浪潮分组。\n---\n\n")
        open(os.path.join(OUT, "companies.md"), "w", encoding="utf-8").write(head + co + "\n")
        stats.append(("companies.md", len(co)))

    tl = make_timeline(chapters, canvas)
    if tl:
        head = "---\ntitle: 时间轴\nslug: timeline\nweight: 99\n---\n\n"
        open(os.path.join(OUT, "timeline.md"), "w", encoding="utf-8").write(head + tl + "\n")
        stats.append(("timeline.md", len(tl)))

    print("生成 %d 个页面 → %s" % (len(stats), OUT))
    for n, ln in stats:
        print("  %-14s %6d 字符" % (n, ln))


if __name__ == "__main__":
    main()
