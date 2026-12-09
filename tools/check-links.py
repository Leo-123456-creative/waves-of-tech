#!/usr/bin/env python3
"""全站链接自检：从首页开始爬，检查每个站内链接与静态资源是否都 200。

用法：
    python3 tools/check-links.py                 # 检查线上站点
    python3 tools/check-links.py --base URL/     # 换站点地址

检查四件事：
  1. 站内链接是否都带 baseURL 的子路径前缀（漏了就会跑到域名根 → 404）
  2. 链接目标是否真实存在（HTTP 200）
  3. 静态资源（css/js/图标/json）是否 200
  4. 页面里有没有指向域名根 "/" 的裸链接

退出码：0 全部通过，1 有问题。
"""
import argparse
import concurrent.futures as cf
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = "https://leo-123456-creative.github.io/waves-of-tech/"
RE_LINK = re.compile(r'(?:href|src)=("?)([^"\s>]*)\1')
RE_ASSET = re.compile(r"\.(css|js|png|jpg|jpeg|svg|json|webmanifest|ico|woff2?)$", re.I)
SKIP_PREFIX = ("#", "mailto:", "javascript:", "data:", "tel:")


def fetch(url, timeout=20, retries=3):
    """网络抖动会让 urllib 直接抛异常（表现为 HTTP 0），所以失败要重试，别把抖动当断链。"""
    last = 0
    for i in range(retries):
        req = urllib.request.Request(
            url, headers={"User-Agent": "check-links/2.0", "Cache-Control": "no-cache"}
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.getcode(), r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            last = e.code
            if e.code < 500:
                return e.code, ""
        except Exception:
            last = 0
        time.sleep(0.8 * (i + 1))
    return last, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    base = args.base if args.base.endswith("/") else args.base + "/"
    parts = urllib.parse.urlsplit(base)
    origin = "%s://%s" % (parts.scheme, parts.netloc)
    prefix = parts.path  # 例如 /waves-of-tech/

    queue = [base, urllib.parse.urljoin(base, "404.html")]
    pages_done, assets_done = set(), set()
    problems = []

    def is_page(u):
        return not RE_ASSET.search(u.split("?")[0])

    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        while queue or (pending := []):
            batch = []
            while queue and len(batch) < args.workers * 3:
                u = queue.pop(0)
                if u not in pages_done:
                    pages_done.add(u)
                    batch.append(u)
            if not batch:
                break
            for u, (code, body) in zip(batch, pool.map(fetch, batch)):
                if code != 200:
                    problems.append((u, "HTTP %s" % code))
                    continue
                if not body:
                    continue
                for m in RE_LINK.finditer(body):
                    raw = m.group(2)
                    if not raw or raw.startswith(SKIP_PREFIX):
                        continue
                    if raw.startswith(("http://", "https://")):
                        continue
                    if raw.startswith("/"):
                        if not raw.startswith(prefix):
                            problems.append((u, "裸绝对链接（缺 %s 前缀）：%s" % (prefix, raw)))
                            continue
                        full = origin + raw
                    else:
                        full = urllib.parse.urljoin(u, raw)
                    full = full.split("#")[0].split("?")[0]
                    if not full.startswith(base):
                        continue
                    if is_page(full):
                        if full not in pages_done and full not in queue:
                            queue.append(full)
                    elif full not in assets_done:
                        assets_done.add(full)

        rest = sorted(assets_done)
        for a, (code, _) in zip(rest, pool.map(fetch, rest)):
            if code != 200:
                problems.append((a, "资源 HTTP %s" % code))

    print("页面 %d 个 · 静态资源 %d 个" % (len(pages_done), len(assets_done)))
    if problems:
        print("❌ %d 个问题：" % len(problems))
        for u, why in problems[:50]:
            print("   %-74s %s" % (u, why))
        return 1
    print("✅ 全部 200，没有断链")
    return 0


if __name__ == "__main__":
    sys.exit(main())
