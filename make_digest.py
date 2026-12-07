"""把 mandarake_items.csv 做成 HTML 邮件正文，图片下载后以 CID 内嵌。

产物:
    digest.html         HTML 正文，图片用 <img src="cid:itemNN">
    digest.txt          纯文本兜底（客户端不支持 HTML 时显示）
    mail_images/NN.jpg  已下载的缩略图，send_mail.py 按序号内嵌

用法:
    python make_digest.py              # 默认前 20 条
    python make_digest.py --top 10
"""

import argparse
import csv
import html
from datetime import datetime
from pathlib import Path

import httpx

CSV_PATH = Path("mandarake_items.csv")
HTML_PATH = Path("digest.html")
TEXT_PATH = Path("digest.txt")
IMG_DIR = Path("mail_images")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://order.mandarake.co.jp/order/",
}


def fetch_images(rows: list[dict], proxy: str | None = None) -> int:
    """按序号下载缩略图到 mail_images/NN.jpg，返回成功张数。"""
    IMG_DIR.mkdir(exist_ok=True)
    for old in IMG_DIR.glob("*.jpg"):
        old.unlink()

    ok = 0
    with httpx.Client(headers=HEADERS, timeout=30.0, proxy=proxy) as client:
        for i, row in enumerate(rows, 1):
            url = row.get("image_url", "")
            if not url:
                continue
            try:
                resp = client.get(url)
                resp.raise_for_status()
                (IMG_DIR / f"{i:02d}.jpg").write_bytes(resp.content)
                ok += 1
            except Exception as exc:  # 单张失败不影响整体
                print(f"  图片下载失败 #{i:02d}: {exc}")
    return ok


def fmt_price(value: str) -> str:
    try:
        return f"¥{int(value):,}"
    except (TypeError, ValueError):
        return "价格见页面"


def build_card(row: dict, idx: int) -> str:
    title = html.escape(row.get("title", "").strip())
    detail = html.escape(row.get("detail_url", ""))
    price = html.escape(fmt_price(row.get("price_jpy", "")))
    has_img = (IMG_DIR / f"{idx:02d}.jpg").exists()

    if has_img:
        img_html = (
            f'<img src="cid:item{idx:02d}" width="190" alt="" '
            f'style="display:block;width:190px;max-width:100%;height:auto;border:0;">'
        )
    else:
        img_html = (
            '<div style="width:190px;height:250px;background-color:#f1f3f5;'
            'border-radius:8px;"></div>'
        )

    return f"""<td width="50%" valign="top" style="padding:10px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
    <tr><td align="center" style="padding:0 0 10px 0;">
      <a href="{detail}" style="text-decoration:none;">{img_html}</a>
    </td></tr>
    <tr><td style="padding:0 4px;">
      <a href="{detail}" style="font-size:13px;line-height:1.5;color:#1f2328;text-decoration:none;display:block;">{title}</a>
    </td></tr>
    <tr><td style="padding:6px 4px 0 4px;">
      <span style="font-size:17px;font-weight:bold;color:#d92d20;">{price}</span>
      <span style="font-size:11px;color:#8b949e;">&nbsp;税込</span>
    </td></tr>
    <tr><td style="padding:6px 4px 0 4px;">
      <a href="{detail}" style="font-size:12px;color:#2f6feb;text-decoration:none;">查看商品 &rarr;</a>
    </td></tr>
  </table>
</td>"""


def build_html(rows: list[dict], stamp: str) -> str:
    cards = [build_card(r, i) for i, r in enumerate(rows, 1)]
    if len(cards) % 2:  # 奇数件补一个空单元格，保持两列对齐
        cards.append('<td width="50%" style="padding:10px;"></td>')

    grid = "\n".join(
        f"<tr>{cards[i]}{cards[i + 1]}</tr>" for i in range(0, len(cards), 2)
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mandarake 商品清单</title>
</head>
<body style="margin:0;padding:0;background-color:#f6f8fa;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;background-color:#f6f8fa;">
<tr><td align="center" style="padding:20px 10px;">
  <table role="presentation" width="640" cellpadding="0" cellspacing="0" style="width:640px;max-width:100%;border-collapse:collapse;background-color:#ffffff;border-radius:12px;overflow:hidden;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','Hiragino Sans','Yu Gothic','Microsoft YaHei',sans-serif;">
    <tr><td style="background-color:#24292f;padding:18px 22px;">
      <div style="font-size:19px;font-weight:bold;color:#ffffff;">Mandarake 商品清单</div>
      <div style="font-size:12px;color:#c9d1d9;margin-top:6px;">抓取时间 {stamp} &nbsp;·&nbsp; 共 {len(rows)} 件 &nbsp;·&nbsp; 价格为税込到手价</div>
    </td></tr>
    <tr><td style="padding:8px 6px 14px 6px;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
{grid}
      </table>
    </td></tr>
    <tr><td style="background-color:#f6f8fa;padding:14px 22px;font-size:12px;color:#656d76;line-height:1.6;">
      图片直接内嵌在邮件里，点击图片或「查看商品」可打开商品页。<br>
      完整清单见附件 mandarake_items.csv。
    </td></tr>
  </table>
</td></tr>
</table>
</body>
</html>"""


def build_text(rows: list[dict], stamp: str) -> str:
    lines = [
        "Mandarake 商品清单",
        f"抓取时间: {stamp}（价格为税込到手价）",
        f"共 {len(rows)} 件",
        "=" * 60,
    ]
    for i, r in enumerate(rows, 1):
        lines.append(f"{i:02d}. {r.get('title', '').strip()}")
        lines.append(f"    价格: {fmt_price(r.get('price_jpy', ''))}")
        lines.append(f"    链接: {r.get('detail_url', '')}")
        lines.append("")
    lines.append("=" * 60)
    lines.append("完整清单见附件 mandarake_items.csv")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 HTML 邮件正文")
    parser.add_argument("--top", type=int, default=20, help="展示条数，默认 20")
    parser.add_argument("--proxy", type=str, default=None, help="可选代理")
    args = parser.parse_args()

    if not CSV_PATH.exists():
        raise SystemExit(f"[失败] 找不到 {CSV_PATH}，请先运行 verify_mandarake.py")

    rows = list(csv.DictReader(CSV_PATH.open(encoding="utf-8-sig")))[: args.top]
    stamp = f"{datetime.now():%Y-%m-%d %H:%M}"

    got = fetch_images(rows, proxy=args.proxy)
    print(f"图片下载: {got}/{len(rows)}")

    HTML_PATH.write_text(build_html(rows, stamp), encoding="utf-8")
    TEXT_PATH.write_text(build_text(rows, stamp), encoding="utf-8")

    print(f"已生成: {HTML_PATH.resolve()}")
    print(f"已生成: {TEXT_PATH.resolve()}")


if __name__ == "__main__":
    main()
