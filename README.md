# 浪潮之巅（深讲）· 阅读站

把《浪潮之巅（深讲）》的 16 章笔记（原本是 Obsidian 库）转成的一个静态阅读站。

- 笔记原文来自 Obsidian 库，`build.py` 负责把 wiki 链接、callout、Dataview 表格、canvas 时间轴
  翻译成 Hugo 能吃的 Markdown，输出到 `content/`
- 站点用 Hugo 生成，纯 CSS，无外部依赖，支持深色模式、全文搜索、阅读进度条
- 由 GitHub Actions 构建并发布到 GitHub Pages

## 本地构建

```bash
python3 build.py      # 从 Obsidian 库重新生成 content/
hugo server -D        # 本地预览 http://localhost:1313
hugo --minify         # 生成 public/
```

`build.py` 顶部的 `SRC` 是 Obsidian 笔记目录，改路径即可换成别的笔记库。
