"""把 digest.txt 作为正文、mandarake_items.csv 作为附件发出去。

所有配置走环境变量（在 GitHub Actions 里用 Secrets 注入）:
    MAIL_HOST  SMTP 服务器，如 smtp.qq.com / smtp.163.com / smtp.gmail.com
    MAIL_PORT  465（SSL，默认）或 587（STARTTLS）
    MAIL_USER  发信账号，通常就是发信邮箱地址
    MAIL_PASS  授权码 / 应用专用密码（不是登录密码）
    MAIL_TO    收件邮箱

本地自测:  python send_mail.py --dry-run   只打印邮件内容，不连接服务器
"""

import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from pathlib import Path

DIGEST = Path("digest.txt")
CSV = Path("mandarake_items.csv")


def build_message() -> EmailMessage:
    if not DIGEST.exists() or not CSV.exists():
        raise SystemExit("[失败] 缺少 digest.txt 或 mandarake_items.csv，先跑抓取脚本")

    msg = EmailMessage()
    msg["Subject"] = os.environ.get("MAIL_SUBJECT", "Mandarake 商品清单")
    msg["From"] = os.environ["MAIL_USER"]
    msg["To"] = os.environ["MAIL_TO"]
    msg.set_content(DIGEST.read_text(encoding="utf-8"))

    # 附件用 utf-8 文本形式，日文商品名不乱码
    msg.add_attachment(
        CSV.read_text(encoding="utf-8-sig"),
        subtype="csv",
        charset="utf-8",
        filename=CSV.name,
    )
    return msg


def main() -> None:
    msg = build_message()

    if "--dry-run" in sys.argv:
        print("=== dry-run：以下为将要发送的邮件，不实际连接 SMTP ===")
        print(msg.as_string()[:1500])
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

    print(f"[OK] 已发送到 {os.environ['MAIL_TO']}")


if __name__ == "__main__":
    main()
