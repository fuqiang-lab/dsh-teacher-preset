#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""超星 cookie 统一存取与自检（全工作流共用）。

目的：把「问用户要一次 cookie → 存进当前项目 → 后续脚本自动读」固化下来，
避免每次都手工粘贴、也避免把凭据写进仓库。

标准位置（按优先级解析，先命中先用）：
  1. 环境变量 CX_COOKIE             —— 直接给 cookie 字符串
  2. <cwd>/_secrets/cx_cookie.txt   —— 推荐；随附 .gitignore 规则
  3. <cwd>/.cx/cx_cookie.txt
  4. <cwd>/cx_cookie.txt            —— 旧位置，兼容

用法：
  python cx_cookie.py save "<cookie 字符串>"      # 保存并校验
  python cx_cookie.py save --stdin                # 从 stdin 读（粘贴用）
  python cx_cookie.py save --file <路径>
  python cx_cookie.py check                       # 校验是否有效 + 到期时间
  python cx_cookie.py path                        # 只打印当前解析到的路径
  python cx_cookie.py export                      # 打印 cookie（谨慎，勿重定向到共享目录）

约定：
- save 成功后自动确保 .gitignore 含 `_secrets/`，并写 _secrets/README.md 记有效期。
- 脚本内其它模块请调用 resolve()/load() 取 cookie，不要各自硬编码路径。
"""
from __future__ import annotations

import argparse
import base64
import datetime
import io
import json
import os
import sys

import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CANDIDATES = ("_secrets/cx_cookie.txt", ".cx/cx_cookie.txt", "cx_cookie.txt")
CHECK_URL = "https://zz.chaoxing.com/"
MARK = "var isLogin = true;"


def resolve(cwd: str | None = None) -> str | None:
    """返回当前可用的 cookie 文件路径；环境变量优先。"""
    if os.environ.get("CX_COOKIE"):
        return "__ENV__"
    cwd = cwd or os.getcwd()
    for rel in CANDIDATES:
        p = os.path.join(cwd, rel)
        if os.path.exists(p):
            return p
    return None


def load(cwd: str | None = None) -> str:
    """读取 cookie 字符串；找不到就抛错并给出取法提示。"""
    p = resolve(cwd)
    if p == "__ENV__":
        return os.environ["CX_COOKIE"].strip()
    if not p:
        raise SystemExit(
            "未找到 cookie。先执行：\n"
            "  python cx_cookie.py save \"<从 DevTools 复制的 Cookie>\"\n"
            "位置：./_secrets/cx_cookie.txt（自动加 .gitignore）")
    return open(p, encoding="utf-8").read().strip()


def parse_exp(cookie: str) -> str:
    """从 p_auth_token 里解出到期时间（秒级 exp）。"""
    for part in cookie.split(";"):
        part = part.strip()
        if part.startswith("p_auth_token="):
            tok = part.split("=", 1)[1]
            try:
                payload = tok.split(".")[1]
                payload += "=" * (-len(payload) % 4)
                d = json.loads(base64.urlsafe_b64decode(payload))
                exp = d.get("exp")
                if exp:
                    if exp > 10 ** 11:      # 毫秒
                        exp /= 1000
                    tz = datetime.timezone(datetime.timedelta(hours=8))
                    return datetime.datetime.fromtimestamp(exp, tz).strftime(
                        "%Y-%m-%d %H:%M (Asia/Shanghai)")
            except Exception:
                pass
    return "未知"


def validate(cookie: str) -> bool:
    s = requests.Session()
    s.headers.update({"Cookie": cookie, "User-Agent": UA,
                      "Referer": "https://i.chaoxing.com/"})
    try:
        r = s.get(CHECK_URL, timeout=25)
    except Exception as e:
        print(f"校验失败（网络/代理）：{e}")
        return False
    ok = MARK in r.text
    print("登录态有效" if ok else "登录态无效或已过期（页面未含 isLogin = true）")
    if not ok:
        print("  取法：浏览器已登录 → F12 → Network → F5 → 任一请求 → Cookie 头整行复制")
    return ok


def ensure_gitignore(cwd: str) -> None:
    p = os.path.join(cwd, ".gitignore")
    need = ["_secrets/", "**/_secrets/"]
    cur = ""
    if os.path.exists(p):
        cur = open(p, encoding="utf-8").read()
    add = [n for n in need if n not in cur]
    if not add:
        return
    with open(p, "a", encoding="utf-8") as f:
        if cur and not cur.endswith("\n"):
            f.write("\n")
        for n in add:
            f.write(n + "\n")
    print(f"[gitignore] 已补充: {', '.join(add)}")


def write_readme(dirpath: str, exp: str) -> None:
    p = os.path.join(dirpath, "README.md")
    if os.path.exists(p):
        return
    open(p, "w", encoding="utf-8").write(
        "# _secrets 说明\n\n"
        "本目录存放本机敏感凭据，已被 `.gitignore` 排除（`_secrets/`），不会进版本库。\n\n"
        "## cx_cookie.txt\n\n"
        "- 内容：超星学习通 Cookie 请求头原文（单行）\n"
        f"- 有效期至：{exp}\n"
        "- 取法：学习通已登录 → F12 → Network → F5 → 任一请求 → `Cookie:` 整行冒号后的值\n"
        "- 校验：`python scripts/cx_cookie.py check`\n\n"
        "## 提醒\n\n"
        "- 该 Cookie 等同账号登录态，可读写你的课程。不要同步到网盘、发群或提交到 Git。\n"
        "- 若要作废：在学习通里「退出登录」即可。\n")


def cmd_save(a) -> int:
    if a.file:
        ck = open(a.file, encoding="utf-8").read().strip()
    elif a.stdin:
        ck = sys.stdin.read().strip()
    else:
        ck = (a.cookie or "").strip()
    if not ck:
        print("缺少 cookie 字符串。用法：cx_cookie.py save \"<cookie>\" | --stdin | --file <f>")
        return 2
    if "=" not in ck:
        print("看起来不像 Cookie 头（没有 key=value）。请复制 DevTools 里 Cookie: 之后整行。")
        return 2

    cwd = os.getcwd()
    target = os.path.join(cwd, CANDIDATES[0])
    os.makedirs(os.path.dirname(target), exist_ok=True)
    # 单行、去换行，避免 Header 注入
    ck = " ".join(ck.split())
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(ck)
    print(f"[saved] {target}  ({len(ck)} 字符)")
    ensure_gitignore(cwd)
    exp = parse_exp(ck)
    print(f"[expire] {exp}")
    write_readme(os.path.dirname(target), exp)
    return 0 if validate(ck) else 1


def cmd_check(a) -> int:
    p = resolve()
    if not p:
        print("未找到 cookie 文件（_secrets/cx_cookie.txt）")
        return 2
    print("路径:", "环境变量 CX_COOKIE" if p == "__ENV__" else p)
    ck = load()
    print("到期:", parse_exp(ck))
    return 0 if validate(ck) else 1


def cmd_path(a) -> int:
    p = resolve()
    print(p or "(未找到)")
    return 0 if p else 2


def main() -> int:
    ap = argparse.ArgumentParser(description="超星 cookie 存取与自检")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("save", help="保存并校验 cookie")
    sp.add_argument("cookie", nargs="?", help="cookie 字符串")
    sp.add_argument("--stdin", action="store_true")
    sp.add_argument("--file")
    sp.set_defaults(func=cmd_save)

    sub.add_parser("check", help="校验当前 cookie").set_defaults(func=cmd_check)
    sub.add_parser("path", help="打印解析到的路径").set_defaults(func=cmd_path)
    sub.add_parser("export", help="打印 cookie 原文").set_defaults(
        func=lambda a: (print(load()), 0)[1])

    a = ap.parse_args()
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
