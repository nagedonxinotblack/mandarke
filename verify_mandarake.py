"""Mandarake 列表页抓取验证（精简版）

只输出三项信息：商品名 / 价格 / 商品图片。
  price_jpy   默认取税込（到手价），可用 --price tax_excl 改为税抜本体价
  image_url   商品缩略图地址；加 --images 会把图片下载到 images/ 目录
"""

import argparse
import csv
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

BASE_URL = "https://order.mandarake.co.jp"
TARGET_URL = (
    f"{BASE_URL}/order/listPage/list"
    "?categoryCode=030103&dispCount=120&soldOut=1&lang=ja&deviceId=1"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
    "Referer": f"{BASE_URL}/order/",
}


def fetch_page(url: str, proxy: str | None = None) -> tuple[int, str, str]:
    with httpx.Client(
        headers=HEADERS,
        follow_redirects=True,
        timeout=20.0,
        proxy=proxy,
    ) as client:
        # 先访问一次首页建立基础会话 Cookie，降低直接跳入口页的概率
        client.get(f"{BASE_URL}/order/?lang=ja&deviceId=1")
        resp = client.get(url)
        return resp.status_code, str(resp.url), resp.text


def parse_items(html: str, limit: int = 50, price_mode: str = "tax_incl") -> list[dict]:
    soup = BeautifulSoup(html, "lxml")

    # 优先匹配常见商品卡片容器；若页面改版则降级为按 itemCode 链接反查父容器
    blocks = soup.select(".entry .block") or soup.select(".thumlarge .block")
    if not blocks:
        seen_parents = []
        for a in soup.select('a[href*="itemCode="]'):
            parent = a.find_parent(["div", "li"])
            if parent and parent not in seen_parents:
                seen_parents.append(parent)
        blocks = seen_parents

    items = []
    seen_codes = set()

    for block in blocks:
        link_el = block.select_one('a[href*="itemCode="]')
        if not link_el:
            continue

        detail_url = urljoin(BASE_URL, link_el.get("href", ""))
        item_code = parse_qs(urlparse(detail_url).query).get("itemCode", [""])[0]
        if not item_code or item_code in seen_codes:
            continue
        seen_codes.add(item_code)

        title_el = block.select_one(".title a") or block.select_one(".title") or link_el
        price_el = block.select_one(".price")
        img_el = block.select_one("img")

        # .price 文本形如 "5,000円 (税込 5,500円)"，含两段数字。
        # 注意：不能用 re.sub(r"[^\d]","")，会把两段拼成 50005500。
        price_raw = price_el.get_text(" ", strip=True) if price_el else ""
        price_nums = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", price_raw)]
        if price_mode == "tax_excl":
            price_jpy = price_nums[0] if price_nums else None
        else:  # tax_incl：税込到手价，缺第二段时退回第一段
            price_jpy = (
                price_nums[1]
                if len(price_nums) > 1
                else (price_nums[0] if price_nums else None)
            )

        image_url = ""
        if img_el:
            image_url = img_el.get("data-src") or img_el.get("src") or ""
            if image_url:
                image_url = urljoin(BASE_URL, image_url)

        items.append(
            {
                "title": title_el.get_text(" ", strip=True),
                "price_jpy": price_jpy,
                "image_url": image_url,
                "detail_url": detail_url,
                # 以下两项不进 CSV/JSON，仅用于去重与下载图片时命名
                "_item_code": item_code,
                "_rank": len(items) + 1,
            }
        )
        if len(items) >= limit:
            break

    return items


def download_images(items: list[dict], out_dir: Path, proxy: str | None = None) -> int:
    img_dir = out_dir / "images"
    img_dir.mkdir(exist_ok=True)
    ok = 0
    with httpx.Client(headers=HEADERS, timeout=30.0, proxy=proxy) as client:
        for item in items:
            url = item["image_url"]
            if not url:
                continue
            ext = Path(urlparse(url).path).suffix or ".jpg"
            name = f"{item['_rank']:02d}_{item['_item_code']}{ext}"
            try:
                resp = client.get(url)
                resp.raise_for_status()
                (img_dir / name).write_bytes(resp.content)
                ok += 1
            except Exception as exc:  # 单张失败不影响整体
                print(f"  图片下载失败 {name}: {exc}")
    return ok


def export_results(items: list[dict], out_dir: Path) -> tuple[Path, Path]:
    fields = ["title", "price_jpy", "image_url", "detail_url"]
    rows = [{k: x[k] for k in fields} for x in items]

    json_path = out_dir / "mandarake_items.json"
    csv_path = out_dir / "mandarake_items.csv"

    json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    if rows:
        # utf-8-sig 写入 BOM，Excel 打开日文不乱码
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    return json_path, csv_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Mandarake 列表页本地抓取验证")
    parser.add_argument("--limit", type=int, default=20, help="拉取条数，默认 20")
    parser.add_argument("--proxy", type=str, default=None, help="可选代理，如 http://127.0.0.1:7890")
    parser.add_argument("--save-html", action="store_true", help="强制保存原始 HTML 供调试")
    parser.add_argument(
        "--price",
        choices=["tax_incl", "tax_excl"],
        default="tax_incl",
        help="价格口径：tax_incl=税込到手价（默认），tax_excl=税抜本体价",
    )
    parser.add_argument("--images", action="store_true", help="把商品图片下载到 images/ 目录")
    args = parser.parse_args()

    out_dir = Path(".")
    print(f"请求目标: {TARGET_URL}")
    status, final_url, html = fetch_page(TARGET_URL, proxy=args.proxy)
    print(f"HTTP 状态: {status}")
    print(f"最终 URL : {final_url}")
    print(f"页面大小 : {len(html):,} 字符")

    items = parse_items(html, limit=args.limit, price_mode=args.price)
    print(f"解析条数 : {len(items)} / {args.limit}")

    if args.save_html or len(items) < args.limit:
        debug_path = out_dir / "debug_response.html"
        debug_path.write_text(html, encoding="utf-8")
        print(f"已保存调试页面: {debug_path}")

    if not items:
        print("\n[失败] 未解析到商品。请用浏览器打开 debug_response.html 检查是否命中入口页、年龄确认或反爬拦截。")
        return

    # 字段完整度体检
    n = len(items)
    with_title = sum(1 for x in items if x["title"])
    with_price = sum(1 for x in items if x["price_jpy"] is not None)
    with_img = sum(1 for x in items if x["image_url"])
    price_label = "税込价" if args.price == "tax_incl" else "税抜价"
    print(f"字段完整度: 商品名 {with_title}/{n} | {price_label} {with_price}/{n} | 图片 {with_img}/{n}")

    print("\n--- 前 5 条预览 ---")
    for item in items[:5]:
        print(f"#{item['_rank']:02d} {item['price_jpy']} JPY | {item['title'][:44]}")
        print(f"    {item['image_url']}")

    json_path, csv_path = export_results(items, out_dir)
    print(f"\n已导出:\n  - {json_path}\n  - {csv_path}")

    if args.images:
        got = download_images(items, out_dir, proxy=args.proxy)
        print(f"  - images/  已下载图片 {got}/{n}")


if __name__ == "__main__":
    main()
