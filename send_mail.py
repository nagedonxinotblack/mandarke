"""发送 HTML 邮件：正文内嵌商品图（CID），并附上 CSV。

所有配置走环境变量（在 GitHub Actions 里用 Secrets 注入）:
    MAIL_HOST  SMTP 服务器，如 smtp.qq.com / smtp.163.com / smtp.gmail.com
    MAIL_PORT  465（SSL，默认）或 587（STARTTLS）
    MAIL_USER  发信账号，通常就是发信邮箱地址
    MAIL_PASS  授权码 / 应用专用密码（不是登录密码）
    MAIL_TO    收件邮箱

本地自测:  python send_mail.py --dry-run   只检查邮件结构，不连接服务器
"""

import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from pathlib import Path

DIGEST_HTML = Path("digest.html")
DIGEST_TEXT = Path("digest.txt")
CSV = Path("mandarake_items.csv")
IMG_DIR = Path("mail_images")


def build_message() -> EmailMessage:
    for p in (DIGEST_HTML, DIGEST_TEXT, CSV):
        if not p.exists():
            raise SystemExit(f"[失败] 缺少 {p}，请先跑抓取与排版脚本")

    msg = EmailMessage()
    msg["Subject"] = os.environ.get("MAIL_SUBJECT", "Mandarake 商品清单")
    msg["From"] = os.environ["MAIL_USER"]
    msg["To"] = os.environ["MAIL_TO"]

    # 纯文本兜底 + HTML 正文
    msg.set_content(DIGEST_TEXT.read_text(encoding="utf-8"))
    msg.add_alternative(DIGEST_HTML.read_text(encoding="utf-8"), subtype="html")
    html_part = msg.get_payload()[1]

    # 把 mail_images/NN.jpg 以 CID 挂到 HTML 上，
    # 这样 Gmail / Outlook 默认拦截外链图片时也能直接看到图
    embedded = 0
    for img in sorted(IMG_DIR.glob("*.jpg")):
        cid = f"item{img.stem}"
        html_part.add_related(
            img.read_bytes(),
            maintype="image",
            subtype="jpeg",
            cid=f"<{cid}>",
            filename=img.name,
        )
        embedded += 1

    # 附件用 utf-8 文本形式，日文商品名不乱码
    msg.add_attachment(
        CSV.read_text(encoding="utf-8-sig"),
        subtype="csv",
        charset="utf-8",
        filename=CSV.name,
    )
    return msg, embedded


def main() -> None:
    msg, embedded = build_message()

    if "--dry-run" in sys.argv:
        print("=== dry-run：只检查结构，不连接 SMTP ===")
        print(f"主题    : {msg['Subject']}")
        print(f"收件人  : {msg['To']}")
        print(f"内嵌图片: {embedded} 张")
        print(f"顶层结构: {msg.get_content_type()}")
        for part in msg.walk():
            if part.get_content_maintype() == "multipart":
                continue
            extra = part.get("Content-ID") or part.get_filename() or ""
            print(f"  - {part.get_content_type():28s} {extra}")
        return

    host = os.environ["MAIL_HOST"]
    port = int(os.environ.get("MAIL_PORT", "465"))
    user = os.environ["MAIL_USER"]
    password = os.environ["MAIL_PASS"]

    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=30) as server:
            server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.starttls(context=ctx)
            server.login(user, password)
            server.send_message(msg)

    print(f"[OK] 已发送到 {os.environ['MAIL_TO']}（内嵌图片 {embedded} 张）")


if __name__ == "__main__":
    main()
