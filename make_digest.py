"""把 mandarake_items.csv 整理成邮件正文纯文本。

用法:
    python make_digest.py                # 默认取前 20 条
    python make_digest.py --top 50       # 全部
输出: 打印到屏幕，并写入 digest.txt
"""

import argparse
import csv
from datetime import datetime
from pathlib import Path

CSV_PATH = Path("mandarake_items.csv")
OUT_PATH = Path("digest.txt")


def build_digest(top: int) -> str:
    rows = list(csv.DictReader(CSV_PATH.open(encoding="utf-8-sig")))
    rows = rows[:top]

    lines = [
        "Mandarake 商品清单",
        f"抓取时间: {datetime.now():%Y-%m-%d %H:%M}",
        f"共 {len(rows)} 件",
        "=" * 60,
    ]
    for i, r in enumerate(rows, 1):
        lines.append(f"{i:02d}. {r['title']}")
        lines.append(f"    价格: {r['price_jpy']} JPY")
        lines.append(f"    图片: {r['image_url']}")
        lines.append("")
    lines.append("=" * 60)
    lines.append("完整清单见附件 mandarake_items.csv")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="生成邮件正文")
    parser.add_argument("--top", type=int, default=20, help="正文展示条数，默认 20")
    args = parser.parse_args()

    if not CSV_PATH.exists():
        print(f"[失败] 找不到 {CSV_PATH}，请先运行 verify_mandarake.py")
        raise SystemExit(1)

    text = build_digest(args.top)
    OUT_PATH.write_text(text, encoding="utf-8")
    print(text)
    print(f"\n已写入: {OUT_PATH.resolve()}")


if __name__ == "__main__":
    main()
