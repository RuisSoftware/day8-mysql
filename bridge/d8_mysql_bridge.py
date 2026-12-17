#!/usr/bin/env python3
"""
d8-mysql-bridge: lightweight local HTTP/JSON -> MariaDB prepared-statement bridge for Day8's d8-mysql resource.
Binds to 127.0.0.1 by default, requires a Bearer token, uses parameterized prepared statements only,
and returns plain JSON results so Day8Core stays 100% database-agnostic.

Environment variables:
  D8_MYSQL_HOST       (default: 127.0.0.1)
  D8_MYSQL_PORT       (default: 3306)
  D8_MYSQL_USER       (required)
  D8_MYSQL_PASSWORD   (required)
  D8_MYSQL_DATABASE   (required)
  D8_BRIDGE_BIND      (default: 127.0.0.1)
  D8_BRIDGE_PORT      (default: 3307)
  D8_BRIDGE_TOKEN     (optional Bearer token; recommended)
"""
import datetime
import decimal
import hmac
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import pymysql
    import pymysql.cursors
except ImportError:
    raise SystemExit("Install pymysql: pip install pymysql")

DB_CFG = dict(
    host=os.environ.get("D8_MYSQL_HOST", "127.0.0.1"),
    port=int(os.environ.get("D8_MYSQL_PORT", "3306")),
    user=os.environ["D8_MYSQL_USER"],
    password=os.environ["D8_MYSQL_PASSWORD"],
    database=os.environ["D8_MYSQL_DATABASE"],
    charset="utf8mb4",
    cursorclass=pymysql.cursors.DictCursor,
    autocommit=True,
    connect_timeout=10,
    read_timeout=15,
    write_timeout=15,
)
BRIDGE_BIND = os.environ.get("D8_BRIDGE_BIND", "127.0.0.1")
BRIDGE_PORT = int(os.environ.get("D8_BRIDGE_PORT", "3307"))
BRIDGE_TOKEN = os.environ.get("D8_BRIDGE_TOKEN", "")


def json_default(v):
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat(sep=" ")
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (bytes, bytearray)):
        return v.decode("utf-8", errors="replace")
    return str(v)


def prepare_sql(sql, params):
    """Converts ? positional or @name named placeholders to pymysql %s / %(name)s safely."""
    if params is None:
        return sql, None
    if isinstance(params, list):
        return sql.replace("?", "%s"), params
    if isinstance(params, dict):
        converted = re.sub(r"@([A-Za-z_][A-Za-z0-9_]*)", r"%(\1)s", sql)
        return converted, params
    raise ValueError("params must be an array, object or null")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # quiet unless error

    def _auth_ok(self):
        if not BRIDGE_TOKEN:
            return True
        got = self.headers.get("Authorization", "")
        expected = "Bearer " + BRIDGE_TOKEN
        return hmac.compare_digest(got, expected)

    def _send(self, code, payload):
        raw = json.dumps(payload, default=json_default, separators=(",", ":")).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self._auth_ok():
            return self._send(401, {"ok": False, "error": "unauthorized"})
        if self.path == "/health":
            try:
                conn = pymysql.connect(**DB_CFG)
                conn.close()
                return self._send(200, {"ok": True})
            except Exception as e:
                return self._send(503, {"ok": False, "error": str(e)})
        return self._send(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        if not self._auth_ok():
            return self._send(401, {"ok": False, "error": "unauthorized"})
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 256 * 1024:
            return self._send(400, {"ok": False, "error": "invalid body size"})
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return self._send(400, {"ok": False, "error": "invalid JSON"})

        t0 = time.monotonic()
        if self.path == "/query":
            mode = req.get("mode", "query")
            sql = req.get("sql", "")
            params = req.get("params")
            try:
                q, p = prepare_sql(sql, params)
                conn = pymysql.connect(**DB_CFG)
                try:
                    with conn.cursor() as cur:
                        affected = cur.execute(q, p)
                        ms = round((time.monotonic() - t0) * 1000.0, 2)
                        if mode == "query":
                            return self._send(200, {"ok": True, "rows": cur.fetchall(), "ms": ms})
                        if mode == "single":
                            return self._send(200, {"ok": True, "row": cur.fetchone(), "ms": ms})
                        if mode == "scalar":
                            row = cur.fetchone()
                            val = next(iter(row.values())) if row else None
                            return self._send(200, {"ok": True, "value": val, "ms": ms})
                        return self._send(200, {"ok": True, "affectedRows": affected, "insertId": cur.lastrowid or 0, "ms": ms})
                finally:
                    conn.close()
            except Exception as e:
                return self._send(400, {"ok": False, "error": str(e)})

        if self.path == "/transaction":
            queries = req.get("queries") or []
            try:
                conn = pymysql.connect(**{**DB_CFG, "autocommit": False})
                try:
                    with conn.cursor() as cur:
                        for item in queries:
                            q, p = prepare_sql(item.get("query", ""), item.get("values"))
                            cur.execute(q, p)
                    conn.commit()
                    ms = round((time.monotonic() - t0) * 1000.0, 2)
                    return self._send(200, {"ok": True, "ms": ms})
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    conn.close()
            except Exception as e:
                return self._send(400, {"ok": False, "error": str(e)})

        return self._send(404, {"ok": False, "error": "not found"})


if __name__ == "__main__":
    srv = ThreadingHTTPServer((BRIDGE_BIND, BRIDGE_PORT), Handler)
    print(f"[d8-mysql-bridge] listening on http://{BRIDGE_BIND}:{BRIDGE_PORT}", flush=True)
    srv.serve_forever()
