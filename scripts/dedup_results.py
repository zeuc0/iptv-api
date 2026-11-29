#!/usr/bin/env python3
"""按分类给每个频道去重：央视/卫视只留最快 1 条，其他分类（广东地方台等）留 2 条。

在工作流里生成结果之后、发布之前运行，直接改写 output/ 下的结果文件。
只用标准库。单条解析失败时跳过该文件、不阻断整轮发布。
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"

# group / 分类名里含这些字 -> 只留 1 条；其余分类留 2 条
ONE_LIMIT_KEYWORDS = ("央视", "卫视")
OTHER_LIMIT = 2

TARGETS = [
    OUTPUT / "user_result.txt",
    OUTPUT / "user_result.m3u",
    OUTPUT / "ipv4" / "result.txt",
    OUTPUT / "ipv4" / "result.m3u",
    OUTPUT / "ipv6" / "result.txt",
    OUTPUT / "ipv6" / "result.m3u",
]


def limit_for(group: str) -> int:
    if any(k in group for k in ONE_LIMIT_KEYWORDS):
        return 1
    return OTHER_LIMIT


def dedup_m3u(text: str) -> tuple[str, int, int]:
    lines = text.splitlines()
    out: list[str] = []
    kept: dict[tuple[str, str], int] = {}
    total = 0
    dropped = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("#EXTINF"):
            m_group = re.search(r'group-title="([^"]*)"', line)
            group = m_group.group(1) if m_group else ""
            name = line.rsplit(",", 1)[-1].strip()
            # 下一行非 # 开头的即为该条 URL
            url = ""
            j = i + 1
            while j < len(lines) and lines[j].startswith("#"):
                j += 1
            if j < len(lines):
                url = lines[j].strip()
            if not url:
                out.append(line)
                i += 1
                continue
            total += 1
            key = (group, name)
            if kept.get(key, 0) < limit_for(group):
                kept[key] = kept.get(key, 0) + 1
                out.append(line)
                # 把 EXTINF 和 URL 之间可能夹杂的 # 行也原样保留
                out.extend(lines[i + 1 : j])
                out.append(lines[j])
            else:
                dropped += 1
            i = j + 1
        else:
            out.append(line)
            i += 1
    return "\n".join(out) + "\n", total, dropped


def dedup_txt(text: str) -> tuple[str, int, int]:
    lines = text.splitlines()
    out: list[str] = []
    kept: dict[tuple[str, str], int] = {}
    total = 0
    dropped = 0
    group = ""
    for line in lines:
        s = line.strip()
        if s.endswith(",#genre#") or ",#genre#" in s:
            group = s.split(",")[0]
            out.append(line)
            continue
        if "," not in s or not s:
            out.append(line)
            continue
        name, _url = s.split(",", 1)
        name = name.strip()
        if not name:
            out.append(line)
            continue
        total += 1
        key = (group, name)
        if kept.get(key, 0) < limit_for(group):
            kept[key] = kept.get(key, 0) + 1
            out.append(line)
        else:
            dropped += 1
    return "\n".join(out) + "\n", total, dropped


def main() -> int:
    processed = 0
    for path in TARGETS:
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8")
            if path.suffix.lower() == ".m3u":
                new_text, total, dropped = dedup_m3u(text)
            else:
                new_text, total, dropped = dedup_txt(text)
            path.write_text(new_text, encoding="utf-8")
            processed += 1
            print(f"dedup: {path.relative_to(ROOT)}: {total} -> {total - dropped} entries")
        except Exception as exc:  # noqa: BLE001 - 单文件失败不阻断发布
            print(f"dedup: skip {path}: {exc}", file=sys.stderr)
    if processed == 0:
        print("dedup: no result files found, nothing to do", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
