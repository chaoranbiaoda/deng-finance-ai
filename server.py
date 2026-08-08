#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
邓老师理财工作台 —— 妙想 AI 轻后端代理（Render 部署版）
=================================================
作用：
  1) serve 工作台单文件 HTML（同目录 index.html）
  2) 提供 /api/chat?q=... 代理「东方财富妙想市场搜索」，返回 JSON
  3) 提供 /api/health 供前端探测后端是否在线

安全约束：
  - 妙想授权密钥 EM_API_KEY 只存在于后端环境变量，绝不进入前端 HTML。
  - 前端通过同源 /api/chat 调用，无需在浏览器暴露任何密钥。

部署（Render）：
  - 本文件与 index.html、mx_backend/、requirements.txt、Procfile 同目录
  - Render 控制台设置环境变量 EM_API_KEY = 你的妙想 key
  - startCommand: python server.py  （PORT 由 Render 注入）
"""
import os
import sys
import json
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = int(os.environ.get("PORT", "8787"))

HERE = os.path.dirname(os.path.abspath(__file__))
HTML_PATH = os.path.join(HERE, "index.html")
MX_BACKEND = os.path.join(HERE, "mx_backend")
if MX_BACKEND not in sys.path:
    sys.path.insert(0, MX_BACKEND)

from get_data import query_financial_news  # noqa: E402


def call_mx(q: str):
    """调用妙想检索，返回结构化结果。失败返回 ok=False。"""
    try:
        r = asyncio.run(query_financial_news(query=q, save_to_file=False))
        if r.get("need_auth"):
            return {"ok": False, "error": "妙想授权失效，请在部署平台环境变量配置 EM_API_KEY"}
        raw = r.get("raw") or {}
        data = raw.get("data") or {}
        arr = (data.get("llmSearchResponse") or {}).get("data") or []
        items = []
        for d in arr[:8]:
            items.append({
                "title": d.get("title") or d.get("summary") or "（无标题）",
                "content": d.get("summary") or d.get("content") or "",
                "source": d.get("source") or "",
                "date": d.get("datetime") or d.get("date") or "",
                "url": d.get("url") or d.get("link") or "",
            })
        return {"ok": True, "query": q, "items": items}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}


class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _static(self):
        try:
            with open(HTML_PATH, "rb") as f:
                body = f.read()
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception:  # noqa: BLE001
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/health":
            self._json(200, {"ok": True})
            return
        if u.path == "/api/chat":
            q = (parse_qs(u.query).get("q") or [""])[0].strip()
            if not q:
                self._json(400, {"ok": False, "error": "缺少 q 参数"})
                return
            self._json(200, call_mx(q))
            return
        self._static()

    def log_message(self, *args):  # 静默日志
        pass


if __name__ == "__main__":
    print(f"邓老师理财 AI 后端已启动 → http://0.0.0.0:{PORT}")
    print(f"  静态页: {HTML_PATH}")
    try:
        ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
