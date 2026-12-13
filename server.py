#!/usr/bin/env python3
"""
Navigateur personnalisé avec proxy cache.

- /                      -> interface du navigateur (static/index.html)
- /b/<url complète>      -> la page <url> chargée À TRAVERS le cache (mode navigateur)
- /__api/...             -> API JSON (journal des requêtes, contenu du cache, stats,
                            client HTTP /__api/send, référentiel des codes)
- /__test/...            -> serveur de test local : mini API REST + un point d'accès
                            par code d'état, pour démontrer toutes les méthodes
                            (GET, HEAD, POST, PUT, PATCH, DELETE, OPTIONS, TRACE)
                            et toutes les réponses possibles (2xx, 3xx, 4xx, 5xx)
- Proxy classique        -> configurez n'importe quel navigateur avec le proxy
                            127.0.0.1:<port> : les requêtes http:// passent par le
                            cache, les https:// sont tunnelisées (CONNECT, non cachables).

Uniquement la bibliothèque standard Python (3.8+).
"""
import argparse
import base64
import email.utils
import gzip
import hashlib
import html
import json
import os
import re
import select
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zlib
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import http_ref

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_FILE = os.path.join(BASE_DIR, "projet.json")
STATIC_DIR = os.path.join(BASE_DIR, "static")
PREFIX = "/b/"
# Compte de démonstration pour l'authentification HTTP Basic (/__test/auth, /__test/status/401)
DEMO_USER = "admin"
DEMO_PASS = "admin123"

HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade",
    "content-length",
}
# En mode navigateur on retire ce qui empêche l'affichage dans l'iframe
BROWSE_DROP = {
    "x-frame-options", "content-security-policy", "content-security-policy-report-only",
    "strict-transport-security", "set-cookie", "cross-origin-opener-policy",
    "cross-origin-embedder-policy", "cross-origin-resource-policy",
}
CACHEABLE_STATUS = {200, 203, 204, 300, 301, 404, 410}


# --------------------------------------------------------------------------- cache
class CacheEntry:
    __slots__ = ("url", "status", "reason", "headers", "body", "stored_at",
                 "expires_at", "etag", "last_modified", "hits", "revalidations")

    def __init__(self, url, status, reason, headers, body, ttl):
        now = time.time()
        self.url = url
        self.status = status
        self.reason = reason
        self.headers = headers  # liste de (nom, valeur)
        self.body = body
        self.stored_at = now
        self.expires_at = now + ttl
        self.etag = header_get(headers, "etag")
        self.last_modified = header_get(headers, "last-modified")
        self.hits = 0
        self.revalidations = 0

    def info(self, full=False):
        now = time.time()
        d = {
            "url": self.url,
            "status": self.status,
            "size": len(self.body),
            "type": short_type(header_get(self.headers, "content-type")),
            "age": round(now - self.stored_at, 1),
            "ttl_left": round(self.expires_at - now, 1),
            "fresh": self.expires_at > now,
            "hits": self.hits,
            "revalidations": self.revalidations,
            "etag": self.etag,
            "last_modified": self.last_modified,
        }
        if full:
            d["headers"] = self.headers
            d["stored_at"] = self.stored_at
            d["expires_at"] = self.expires_at
        return d


class Cache:
    def __init__(self, max_bytes, default_ttl):
        self.max_bytes = max_bytes
        self.default_ttl = default_ttl
        self.entries = OrderedDict()
        self.size = 0
        self.evictions = 0
        self.lock = threading.Lock()

    def get(self, url):
        with self.lock:
            e = self.entries.get(url)
            if e is not None:
                self.entries.move_to_end(url)  # LRU
            return e

    def put(self, entry):
        with self.lock:
            old = self.entries.pop(entry.url, None)
            if old is not None:
                self.size -= len(old.body)
            if len(entry.body) > self.max_bytes:
                return
            self.entries[entry.url] = entry
            self.size += len(entry.body)
            while self.size > self.max_bytes and self.entries:
                _, ev = self.entries.popitem(last=False)
                self.size -= len(ev.body)
                self.evictions += 1

    def delete(self, url):
        with self.lock:
            e = self.entries.pop(url, None)
            if e is not None:
                self.size -= len(e.body)
            return e is not None

    def clear(self):
        with self.lock:
            self.entries.clear()
            self.size = 0

    def snapshot(self):
        with self.lock:
            return [e.info() for e in reversed(self.entries.values())]


class RequestLog:
    def __init__(self, maxlen=3000):
        self.maxlen = maxlen
        self.items = []
        self.next_id = 1
        self.lock = threading.Lock()
        self.stats = {}
        self.reset_stats()

    def reset_stats(self):
        self.stats = {"HIT": 0, "MISS": 0, "EXPIRED": 0, "REVALIDATED": 0,
                      "BYPASS": 0, "STALE": 0, "TUNNEL": 0, "ERROR": 0,
                      "bytes_cache": 0, "bytes_network": 0}
        self.methods = {}   # nombre de requêtes par méthode HTTP
        self.codes = {}     # nombre de réponses par code d'état

    def add(self, **entry):
        with self.lock:
            entry["id"] = self.next_id
            entry["ts"] = time.time()
            self.next_id += 1
            self.items.append(entry)
            if len(self.items) > self.maxlen:
                del self.items[: len(self.items) - self.maxlen]
            st = entry.get("cache", "ERROR")
            self.stats[st] = self.stats.get(st, 0) + 1
            m = entry.get("method", "?")
            self.methods[m] = self.methods.get(m, 0) + 1
            code = str(entry.get("status", 0))
            self.codes[code] = self.codes.get(code, 0) + 1
            if st in ("HIT", "REVALIDATED", "STALE"):
                self.stats["bytes_cache"] += entry.get("size", 0)
            else:
                self.stats["bytes_network"] += entry.get("size", 0)
            return entry["id"]

    def since(self, last_id):
        with self.lock:
            return [e for e in self.items if e["id"] > last_id]

    def clear(self):
        with self.lock:
            self.items.clear()
            self.reset_stats()


CACHE: Cache = None
LOG = RequestLog()


# --------------------------------------------------------------------------- utilitaires
def header_get(headers, name):
    name = name.lower()
    for k, v in headers:
        if k.lower() == name:
            return v
    return None


def short_type(ct):
    if not ct:
        return ""
    return ct.split(";")[0].strip()


def parse_cache_control(value):
    out = {}
    for part in (value or "").split(","):
        part = part.strip().lower()
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip().strip('"')
        else:
            out[part] = True
    return out


def freshness(status, headers, default_ttl):
    """Retourne (ttl_en_secondes, stockable) selon les règles HTTP de cache."""
    if status not in CACHEABLE_STATUS:
        return 0, False
    cc = parse_cache_control(header_get(headers, "cache-control"))
    if "no-store" in cc or "private" in cc:
        return 0, False
    if "no-cache" in cc:
        return 0, True  # stocké mais doit être revalidé à chaque fois
    for key in ("s-maxage", "max-age"):
        if key in cc:
            try:
                return max(0, int(cc[key])), True
            except ValueError:
                pass
    expires = header_get(headers, "expires")
    if expires:
        try:
            exp = email.utils.parsedate_to_datetime(expires).timestamp()
            date_h = header_get(headers, "date")
            ref = email.utils.parsedate_to_datetime(date_h).timestamp() if date_h else time.time()
            return max(0, int(exp - ref)), True
        except Exception:
            return 0, True
    lm = header_get(headers, "last-modified")
    if lm:  # heuristique : 10 % de l'âge du document
        try:
            age = time.time() - email.utils.parsedate_to_datetime(lm).timestamp()
            return int(max(0, min(age * 0.1, default_ttl))), True
        except Exception:
            pass
    return default_ttl, True


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(_NoRedirect)
# Pour 127.0.0.1 / localhost : jamais de proxy système
LOCAL_OPENER = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def upstream(url, method="GET", headers=None, body=None, timeout=20):
    req = urllib.request.Request(url, data=body, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    opener = LOCAL_OPENER if urllib.parse.urlsplit(url).hostname in LOCAL_HOSTS else OPENER
    try:
        resp = opener.open(req, timeout=timeout)
        status, reason, hdrs, data = resp.status, resp.reason, resp.headers, resp.read()
    except urllib.error.HTTPError as e:
        status, reason, hdrs = e.code, e.reason, e.headers
        try:
            data = e.read()
        except Exception:
            data = b""
    return status, str(reason), list(hdrs.items()), data


def decode_body(headers, body):
    """Décompresse gzip/deflate pour pouvoir réécrire le contenu."""
    enc = (header_get(headers, "content-encoding") or "").lower().strip()
    if enc in ("", "identity"):
        return headers, body, True
    try:
        if enc == "gzip":
            body = gzip.decompress(body)
        elif enc == "deflate":
            try:
                body = zlib.decompress(body)
            except zlib.error:
                body = zlib.decompress(body, -zlib.MAX_WBITS)
        else:
            return headers, body, False  # br, zstd... : laissé tel quel
    except Exception:
        return headers, body, False
    headers = [(k, v) for k, v in headers if k.lower() != "content-encoding"]
    return headers, body, True


def fetch_through_cache(url, client_headers, force_refresh=False):
    """Coeur du cache. Retourne (status, reason, headers, body, statut_cache)."""
    now = time.time()
    entry = None if force_refresh else CACHE.get(url)
    if entry is not None and entry.expires_at > now:
        entry.hits += 1
        return entry.status, entry.reason, entry.headers, entry.body, "HIT"

    req_headers = {
        "User-Agent": client_headers.get("User-Agent", "Mozilla/5.0 CacheBrowser"),
        "Accept": client_headers.get("Accept", "*/*"),
        "Accept-Language": client_headers.get("Accept-Language", "fr,en;q=0.8"),
        "Accept-Encoding": "gzip, deflate",
    }
    if entry is not None:  # entrée expirée -> requête conditionnelle
        if entry.etag:
            req_headers["If-None-Match"] = entry.etag
        if entry.last_modified:
            req_headers["If-Modified-Since"] = entry.last_modified

    try:
        status, reason, headers, body = upstream(url, headers=req_headers)
    except Exception:
        if entry is not None:  # serveur injoignable : on sert la version périmée
            entry.hits += 1
            return entry.status, entry.reason, entry.headers, entry.body, "STALE"
        raise

    if status == 304 and entry is not None:
        ttl, _ = freshness(entry.status, headers + entry.headers, CACHE.default_ttl)
        entry.expires_at = time.time() + ttl
        entry.revalidations += 1
        entry.hits += 1
        return entry.status, entry.reason, entry.headers, entry.body, "REVALIDATED"

    headers, body, _ = decode_body(headers, body)
    ttl, storable = freshness(status, headers, CACHE.default_ttl)
    if storable:
        CACHE.put(CacheEntry(url, status, reason, headers, body, ttl))
        cache_status = "EXPIRED" if entry is not None else "MISS"
    else:
        cache_status = "BYPASS"
    return status, reason, headers, body, cache_status


# --------------------------------------------------------------------------- réécriture HTML/CSS
ATTR_RE = re.compile(r"""(\s(?:href|src|action|poster|data-src)\s*=\s*)(["'])(.*?)\2""", re.I | re.S)
SRCSET_RE = re.compile(r"""(\ssrcset\s*=\s*)(["'])(.*?)\2""", re.I | re.S)
CSS_URL_RE = re.compile(r"""url\(\s*(["']?)([^"')]+?)\1\s*\)""", re.I)
CSS_IMPORT_RE = re.compile(r"""@import\s+(["'])(.+?)\1""", re.I)
INTEGRITY_RE = re.compile(r"""\s(?:integrity|nonce)\s*=\s*(["']).*?\1""", re.I | re.S)
BASE_RE = re.compile(r"""<base\s[^>]*href\s*=\s*(["'])(.*?)\1""", re.I | re.S)
HEAD_RE = re.compile(r"<head[^>]*>", re.I)

SKIP_SCHEMES = ("#", "javascript:", "data:", "mailto:", "tel:", "about:", "blob:")


def proxify(u, base):
    raw = html.unescape(u.strip())
    if not raw or raw.lower().startswith(SKIP_SCHEMES) or raw.startswith(PREFIX):
        return None
    absolute = urllib.parse.urljoin(base, raw)
    if not absolute.startswith(("http://", "https://")):
        return None
    return PREFIX + absolute


def rewrite_css(text, base):
    def css_url(m):
        p = proxify(m.group(2), base)
        return f"url({m.group(1)}{p}{m.group(1)})" if p else m.group(0)

    def css_imp(m):
        p = proxify(m.group(2), base)
        return f"@import {m.group(1)}{p}{m.group(1)}" if p else m.group(0)

    return CSS_IMPORT_RE.sub(css_imp, CSS_URL_RE.sub(css_url, text))


INJECT_JS = """<script>(function(){var P=%s,B=%s;
function rw(u){try{u=String(u);if(u.indexOf(P)===0||u.indexOf(location.origin+P)===0)return u;
var a=new URL(u,B);if(a.protocol==='http:'||a.protocol==='https:')return P+a.href;}catch(e){}return u}
var f=window.fetch;if(f)window.fetch=function(i,o){if(typeof i==='string'||i instanceof URL)i=rw(i);
else if(i&&i.url)i=new Request(rw(i.url),i);return f.call(this,i,o)};
var x=XMLHttpRequest.prototype.open;XMLHttpRequest.prototype.open=function(m,u){arguments[1]=rw(u);return x.apply(this,arguments)};
window.open=(function(o){return function(u){if(u)arguments[0]=rw(u);return o.apply(window,arguments)}})(window.open);
})();</script>"""


def rewrite_html(text, page_url):
    m = BASE_RE.search(text)
    base = urllib.parse.urljoin(page_url, html.unescape(m.group(2))) if m else page_url

    def attr(m):
        p = proxify(m.group(3), base)
        return f"{m.group(1)}{m.group(2)}{html.escape(p, quote=True)}{m.group(2)}" if p else m.group(0)

    def srcset(m):
        parts = []
        for item in m.group(3).split(","):
            bits = item.strip().split(None, 1)
            if not bits:
                continue
            p = proxify(bits[0], base) or bits[0]
            parts.append(" ".join([p] + bits[1:]))
        return f"{m.group(1)}{m.group(2)}{', '.join(parts)}{m.group(2)}"

    text = INTEGRITY_RE.sub("", text)
    text = ATTR_RE.sub(attr, text)
    text = SRCSET_RE.sub(srcset, text)
    text = rewrite_css(text, base)  # styles inline et <style>
    script = INJECT_JS % (json.dumps(PREFIX), json.dumps(base))
    h = HEAD_RE.search(text)
    if h:
        text = text[: h.end()] + script + text[h.end():]
    else:
        text = script + text
    return text


def get_charset(ct):
    m = re.search(r"charset=([\w-]+)", ct or "", re.I)
    return m.group(1) if m else "utf-8"


# --------------------------------------------------------------------------- serveur HTTP
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CacheBrowser/1.0"

    def log_message(self, fmt, *args):  # console plus discrète
        pass

    # ---- routage
    def do_GET(self):
        self.route("GET")

    def do_HEAD(self):
        self.route("HEAD")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def do_PATCH(self):
        self.route("PATCH")

    def do_DELETE(self):
        self.route("DELETE")

    def do_OPTIONS(self):
        self.route("OPTIONS")

    def do_TRACE(self):
        self.route("TRACE")

    def read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length > 0 else b""

    def route(self, method):
        p = self.path
        try:
            if p.startswith(("http://", "https://")):
                return self.forward_proxy(method)
            if p.startswith(PREFIX):
                return self.browse(method, p[len(PREFIX):])
            if p.startswith("/__test"):
                return self.test_server(method, p)
            if p.startswith("/__api/"):
                return self.api(method, p)
            if p.startswith("/__ui/"):
                return self.static(p[len("/__ui/"):])
            # Chemin inconnu : sûrement une URL relative à la racine d'un site proxifié
            target = self.from_referer(p)
            if target:
                return self.redirect(PREFIX + target)
            if p in ("/", "/index.html"):
                return self.static("index.html")
            self.send_simple(404, "Introuvable")
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def from_referer(self, path):
        ref = self.headers.get("Referer", "")
        i = ref.find(PREFIX + "http")
        if i < 0:
            return None
        origin_url = urllib.parse.urlsplit(ref[i + len(PREFIX):])
        if not origin_url.netloc:
            return None
        return f"{origin_url.scheme}://{origin_url.netloc}{path}"

    # ---- réponses utilitaires
    def send_bytes(self, status, body, headers=(), reason=None, head_only=False):
        self.send_response(status, reason or http_ref.REASONS.get(status))
        for k, v in headers:
            self.send_header(k, v)
        if status != 204 and not 100 <= status < 200:  # 1xx/204 : pas de Content-Length
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head_only and body:
            self.wfile.write(body)

    def send_simple(self, status, text):
        self.send_bytes(status, text.encode("utf-8"), [("Content-Type", "text/plain; charset=utf-8")])

    def send_json(self, obj, status=200):
        self.send_bytes(status, json.dumps(obj).encode("utf-8"),
                        [("Content-Type", "application/json"), ("Cache-Control", "no-store")])

    def redirect(self, location):
        self.send_bytes(302, b"", [("Location", location)])

    # ---- fichiers de l'interface
    def static(self, rel):
        rel = urllib.parse.urlsplit(rel).path or "index.html"
        full = os.path.normpath(os.path.join(STATIC_DIR, rel))
        if not full.startswith(STATIC_DIR) or not os.path.isfile(full):
            return self.send_simple(404, "Introuvable")
        types = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
        with open(full, "rb") as f:
            data = f.read()
        self.send_bytes(200, data, [("Content-Type", types.get(os.path.splitext(full)[1], "application/octet-stream")),
                                    ("Cache-Control", "no-store")])

    def forward_headers(self):
        """En-têtes de bout en bout du navigateur, transmis tels quels au serveur cible."""
        skip = HOP_BY_HOP | {"host", "accept-encoding", "referer", "origin", "cookie", "x-cache-bypass"}
        return {k: v for k, v in self.headers.items()
                if k.lower() not in skip and not k.lower().startswith("sec-")}

    def is_local_test(self, url):
        u = urllib.parse.urlsplit(url)
        return (u.hostname in LOCAL_HOSTS and u.port == self.server.server_port
                and u.path.startswith("/__test") and not u.path.startswith("/__test/cache"))

    # ---- mode navigateur : /b/<url>
    def browse(self, method, raw_url):
        url = re.sub(r"^(https?):/(?!/)", r"\1://", raw_url)  # "https:/x" -> "https://x"
        if not url.startswith(("http://", "https://")):
            url = "http://" + url
        start = time.time()
        # Transmission directe (sans cache, avec tous les en-têtes) pour :
        #  - POST, PUT, PATCH, DELETE, OPTIONS... (jamais cachés)
        #  - les requêtes authentifiées (réponse privée)
        #  - le serveur de test local, pour voir exactement la requête envoyée
        direct = (method not in ("GET", "HEAD") or self.headers.get("Authorization")
                  or self.is_local_test(url))
        try:
            if direct:
                data = self.read_body() or None
                status, reason, headers, body = upstream(url, method, self.forward_headers(), data)
                headers, body, _ = decode_body(headers, body)
                cache_status = "BYPASS"
            else:
                force = self.headers.get("X-Cache-Bypass") == "1"
                status, reason, headers, body, cache_status = fetch_through_cache(url, self.headers, force)
        except Exception as e:
            return self.fail(method, url, e, start, "browse")

        ctype = header_get(headers, "content-type") or ""
        out_headers = [(k, v) for k, v in headers
                       if k.lower() not in HOP_BY_HOP and k.lower() not in BROWSE_DROP]
        loc = header_get(out_headers, "location")
        if loc:
            out_headers = [(k, v) for k, v in out_headers if k.lower() != "location"]
            out_headers.append(("Location", PREFIX + urllib.parse.urljoin(url, loc)))

        encoded = header_get(out_headers, "content-encoding")
        if not encoded and ("html" in ctype or "css" in ctype):
            cs = get_charset(ctype)
            try:
                text = body.decode(cs, errors="replace")
            except LookupError:
                cs, text = "utf-8", body.decode("utf-8", errors="replace")
            text = rewrite_html(text, url) if "html" in ctype else rewrite_css(text, url)
            body = text.encode(cs, errors="replace")

        out_headers.append(("X-Cache", cache_status))
        self.record(method, url, status, cache_status, len(body), start, ctype, "browse")
        self.send_bytes(status, body, out_headers, reason, head_only=(method == "HEAD"))

    # ---- mode proxy classique (navigateur externe configuré en proxy)
    def forward_proxy(self, method):
        url = self.path
        start = time.time()
        try:
            if method == "GET":
                status, reason, headers, body, cache_status = fetch_through_cache(url, self.headers)
            else:
                data = self.read_body() or None
                hdrs = {k: v for k, v in self.headers.items() if k.lower() not in HOP_BY_HOP and k.lower() != "host"}
                status, reason, headers, body = upstream(url, method, hdrs, data)
                headers, body, _ = decode_body(headers, body)
                cache_status = "BYPASS"
        except Exception as e:
            return self.fail(method, url, e, start, "proxy")
        out = [(k, v) for k, v in headers if k.lower() not in HOP_BY_HOP]
        out.append(("X-Cache", cache_status))
        self.record(method, url, status, cache_status, len(body), start,
                    header_get(headers, "content-type"), "proxy")
        self.send_bytes(status, body, out, reason, head_only=(method == "HEAD"))

    def do_CONNECT(self):
        """HTTPS via proxy : tunnel chiffré, impossible à mettre en cache."""
        start = time.time()
        host, _, port = self.path.partition(":")
        try:
            remote = socket.create_connection((host, int(port or 443)), timeout=15)
        except Exception as e:
            return self.fail("CONNECT", self.path, e, start, "tunnel")
        self.send_response(200, "Connection Established")
        self.end_headers()
        self.record("CONNECT", "https://" + self.path, 200, "TUNNEL", 0, start, "", "tunnel")
        conns = [self.connection, remote]
        try:
            while True:
                r, _, x = select.select(conns, [], conns, 60)
                if x or not r:
                    break
                for s in r:
                    data = s.recv(65536)
                    if not data:
                        raise ConnectionResetError
                    (remote if s is self.connection else self.connection).sendall(data)
        except Exception:
            pass
        finally:
            remote.close()
            self.close_connection = True

    # ---- journal
    def record(self, method, url, status, cache_status, size, start, ctype, mode, reason=None):
        LOG.add(method=method, url=url, status=status, cache=cache_status, size=size,
                ms=round((time.time() - start) * 1000, 1), type=short_type(ctype), mode=mode,
                reason=reason or http_ref.REASONS.get(status, ""))

    def fail(self, method, url, err, start, mode):
        LOG.add(method=method, url=url, status=502, cache="ERROR", size=0,
                ms=round((time.time() - start) * 1000, 1), type="", mode=mode, error=str(err))
        body = (f"<html><body style='font-family:sans-serif;padding:2em'><h2>Erreur proxy</h2>"
                f"<p>{html.escape(url)}</p><pre>{html.escape(str(err))}</pre></body></html>").encode()
        self.send_bytes(502, body, [("Content-Type", "text/html; charset=utf-8")])

    # ---- API JSON
    def api(self, method, path):
        parts = urllib.parse.urlsplit(path)
        q = urllib.parse.parse_qs(parts.query)
        route = parts.path[len("/__api/"):]
        body = self.read_body()
        if method == "POST" and route == "send":
            return self.client_send(body)
        if route == "http-ref":
            return self.send_json(http_ref.as_json())
        if route == "projet":
            try:
                with open(PROJECT_FILE, encoding="utf-8") as f:
                    return self.send_json(json.load(f))
            except (OSError, ValueError) as e:
                return self.send_json({"error": f"projet.json illisible : {e}"})
        if route == "log":
            since = int(q.get("since", ["0"])[0])
            items = LOG.since(since)
            return self.send_json({"entries": items, "last": items[-1]["id"] if items else since})
        if route == "stats":
            with LOG.lock:
                s = dict(LOG.stats, methods=dict(LOG.methods), codes=dict(LOG.codes))
            with CACHE.lock:
                s.update(cache_entries=len(CACHE.entries), cache_size=CACHE.size,
                         cache_max=CACHE.max_bytes, evictions=CACHE.evictions,
                         default_ttl=CACHE.default_ttl)
            return self.send_json(s)
        if route == "cache":
            return self.send_json({"entries": CACHE.snapshot()})
        if route == "cache/entry":
            e = CACHE.get(q.get("url", [""])[0])
            return self.send_json(e.info(full=True) if e else None)
        if method == "POST" and route == "cache/clear":
            CACHE.clear()
            return self.send_json({"ok": True})
        if method == "POST" and route == "cache/delete":
            return self.send_json({"ok": CACHE.delete(q.get("url", [""])[0])})
        if method == "POST" and route == "log/clear":
            LOG.clear()
            return self.send_json({"ok": True})
        if method == "POST" and route == "config":
            if "ttl" in q:
                CACHE.default_ttl = max(0, int(q["ttl"][0]))
            if "max_mb" in q:
                CACHE.max_bytes = max(1, int(float(q["max_mb"][0]) * 1024 * 1024))
            return self.send_json({"ok": True})
        self.send_json({"error": "route inconnue"}, 404)

    # ---- client HTTP intégré : envoie n'importe quelle requête et renvoie la réponse complète
    def client_send(self, raw):
        try:
            req = json.loads(raw or b"{}")
        except ValueError:
            return self.send_json({"error": "JSON invalide"}, 400)
        method = str(req.get("method") or "GET").upper()
        url = str(req.get("url") or "").strip()
        if not url:
            return self.send_json({"error": "URL manquante"}, 400)
        if url.startswith("/"):  # chemin local -> notre propre serveur (ex. /__test/items)
            url = f"http://127.0.0.1:{self.server.server_port}{url}"
        elif not url.startswith(("http://", "https://")):
            url = "http://" + url
        headers = {str(k): str(v) for k, v in (req.get("headers") or {}).items() if str(k).strip()}
        data = req.get("body")
        data = data.encode("utf-8") if data else None
        if data and not any(k.lower() == "content-type" for k in headers):
            headers["Content-Type"] = "text/plain; charset=utf-8"
        start = time.time()
        try:
            if req.get("use_cache") and method in ("GET", "HEAD"):
                status, reason, rh, body, cache_status = fetch_through_cache(url, headers)
                if method == "HEAD":
                    body = b""
            else:
                status, reason, rh, body = upstream(url, method, headers, data)
                rh, body, _ = decode_body(rh, body)
                cache_status = "BYPASS"
        except Exception as e:
            ms = round((time.time() - start) * 1000, 1)
            LOG.add(method=method, url=url, status=0, cache="ERROR", size=0, ms=ms,
                    type="", mode="client", reason="", error=str(e))
            return self.send_json({"error": str(e), "url": url, "method": method, "ms": ms})
        ms = round((time.time() - start) * 1000, 1)
        ctype = header_get(rh, "content-type") or ""
        is_text = (not ctype or any(t in ctype for t in ("text", "json", "xml", "javascript", "html", "css"))) \
            and not header_get(rh, "content-encoding")
        text = body[:300_000].decode(get_charset(ctype), errors="replace") if is_text else ""
        self.record(method, url, status, cache_status, len(body), start, ctype, "client", reason)
        self.send_json({
            "method": method, "url": url, "status": status,
            "reason": reason or http_ref.REASONS.get(status, ""),
            "headers": rh, "body": text, "binary": not is_text and len(body) > 0,
            "truncated": is_text and len(body) > 300_000,
            "size": len(body), "ms": ms, "cache": cache_status,
        })

    # ---- serveur de test : toutes les méthodes et tous les codes de réponse
    def test_reply(self, method, status, obj=None, headers=()):
        hdrs = list(headers)
        if not any(k.lower() == "cache-control" for k, _ in hdrs):
            hdrs.append(("Cache-Control", "no-store"))
        body = b""
        if obj is not None and status not in (204, 205, 304) and not 100 <= status < 200:
            body = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
            hdrs.append(("Content-Type", "application/json; charset=utf-8"))
        # Ouvert dans un navigateur (Accept: text/html) : page qui visualise la requête et la réponse
        if method == "GET" and "text/html" in (self.headers.get("Accept") or "") \
                and status not in (204, 205, 304):
            return self.send_viewer(status, hdrs, body)
        self.send_bytes(status, body, hdrs, head_only=(method == "HEAD"))

    def send_viewer(self, status, hdrs, json_body):
        """Page HTML montrant la requête reçue et la réponse du serveur de test."""
        auth = None
        a = self.headers.get("Authorization") or ""
        if a.lower().startswith("basic "):
            try:
                auth = base64.b64decode(a[6:].strip()).decode("utf-8", errors="replace")
            except Exception:
                auth = "(base64 invalide)"
        exchange = {
            "request": {
                "method": self.command, "url": self.path, "version": self.request_version,
                "headers": list(self.headers.items()),
                "body": getattr(self, "_test_body", b"").decode("utf-8", errors="replace"),
            },
            "response": {
                "status": status, "reason": http_ref.REASONS.get(status, ""), "version": "HTTP/1.1",
                "headers": [("Server", self.version_string()), ("Date", self.date_time_string())] + hdrs
                           + [("Content-Length", str(len(json_body)))],
                "body": json_body.decode("utf-8"),
            },
            "auth_decoded": auth,
            "demo": {"user": DEMO_USER, "pass": DEMO_PASS},
            "ref": http_ref.as_json(),
        }
        data = json.dumps(exchange, ensure_ascii=False).replace("<", "\\u003c")
        title = html.escape(f"{status} {http_ref.REASONS.get(status, '')} – {self.command} {self.path}")
        page = (f"<!DOCTYPE html><html lang=\"fr\"><head><meta charset=\"utf-8\"><title>{title}</title>"
                f"<link rel=\"stylesheet\" href=\"/__ui/testview.css\"></head><body>"
                f"<script type=\"application/json\" id=\"exchange\">{data}</script>"
                f"<div id=\"app\"></div><script src=\"/__ui/testview.js\"></script></body></html>")
        out = [(k, v) for k, v in hdrs if k.lower() != "content-type"]
        out.append(("Content-Type", "text/html; charset=utf-8"))
        self.send_bytes(status, page.encode("utf-8"), out)

    def test_server(self, method, path):
        parts = urllib.parse.urlsplit(path)
        q = urllib.parse.parse_qs(parts.query)
        route = parts.path[len("/__test"):].strip("/")
        body = self.read_body()
        self._test_body = body
        if len(body) > 1_000_000:
            return self.test_reply(method, 413, {"error": "corps > 1 Mo"})
        if route == "":
            return self.test_reply(method, 200, {
                "description": "Serveur de test du Navigateur Cache",
                "points_d_acces": {
                    "/__test/items": "mini API REST : GET, HEAD, POST, OPTIONS",
                    "/__test/items/<id>": "GET, HEAD, PUT, PATCH, DELETE, OPTIONS (If-Match -> 412)",
                    "/__test/status/<code>": "répond avec le code d'état demandé (200 à 599)",
                    "/__test/echo": "renvoie la requête reçue (toutes méthodes, dont TRACE)",
                    "/__test/cache?max-age=N": "réponse cachable avec ETag (démontre HIT / 304 REVALIDATED)",
                    "/__test/slow?s=N": "réponse retardée de N secondes (max 10)",
                    "/__test/reset": "POST : réinitialise les items (205 Reset Content)",
                    "/__test/auth": f"authentification Basic ({DEMO_USER} / {DEMO_PASS}) : 200 ou 401",
                },
            })
        if route == "auth":
            if self.basic_ok():
                return self.test_reply(method, 200, {"message": "authentification réussie",
                                                     "utilisateur": DEMO_USER})
            return self.test_reply(method, 401, {"error": "identifiants requis ou incorrects",
                                                 "indice": f"utilisateur {DEMO_USER}, mot de passe {DEMO_PASS}"},
                                   [("WWW-Authenticate", 'Basic realm="Navigateur Cache - demo", charset="UTF-8"')])
        if route == "echo" or method == "TRACE":
            return self.test_reply(method, 200, {
                "method": method, "path": parts.path, "query": q,
                "headers": dict(self.headers.items()),
                "body": body.decode("utf-8", errors="replace"),
            })
        if route.startswith("status/"):
            return self.test_status(method, route[len("status/"):])
        if route == "cache":
            max_age = int((q.get("max-age") or ["30"])[0])
            etag = '"v1-cache-demo"'
            if self.headers.get("If-None-Match") == etag:
                return self.test_reply(method, 304, None, [("ETag", etag), ("Cache-Control", f"max-age={max_age}")])
            return self.test_reply(method, 200, {"message": "réponse cachable", "max_age": max_age,
                                                 "generee_a": time.strftime("%H:%M:%S")},
                                   [("ETag", etag), ("Cache-Control", f"max-age={max_age}")])
        if route == "slow":
            s = min(10.0, max(0.0, float((q.get("s") or ["2"])[0])))
            time.sleep(s)
            return self.test_reply(method, 200, {"attente_s": s})
        if route == "reset":
            if method != "POST":
                return self.test_reply(method, 405, {"error": "utiliser POST"}, [("Allow", "POST")])
            ITEMS.reset()
            return self.test_reply(method, 205)
        if route == "items" or route.startswith("items/"):
            return self.test_items(method, route[len("items"):].strip("/"), body)
        return self.test_reply(method, 404, {"error": "point d'accès inconnu", "path": parts.path})

    def basic_ok(self):
        """Vérifie l'en-tête Authorization: Basic base64(utilisateur:mot_de_passe)."""
        auth = self.headers.get("Authorization") or ""
        if not auth.lower().startswith("basic "):
            return False
        try:
            user, _, pwd = base64.b64decode(auth[6:].strip()).decode("utf-8").partition(":")
        except Exception:
            return False
        return user == DEMO_USER and pwd == DEMO_PASS

    def test_status(self, method, code_txt):
        try:
            code = int(code_txt)
        except ValueError:
            return self.test_reply(method, 400, {"error": "code d'état non numérique"})
        if code == 401 and self.basic_ok():  # bons identifiants : accès accordé
            return self.test_reply(method, 200, {"message": "authentification réussie",
                                                 "utilisateur": DEMO_USER})
        if not 200 <= code <= 599:
            return self.test_reply(method, 400, {"error": "code entre 200 et 599 attendu (les 1xx sont "
                                                          "des réponses intermédiaires, non finales)"})
        extra = {
            201: [("Location", "/__test/items/1")],
            206: [("Content-Range", "bytes 0-99/1000")],
            401: [("WWW-Authenticate", 'Basic realm="Navigateur Cache - demo", charset="UTF-8"')],
            405: [("Allow", "GET, HEAD")],
            407: [("Proxy-Authenticate", 'Basic realm="proxy"')],
            416: [("Content-Range", "bytes */1000")],
            426: [("Upgrade", "HTTP/2")],
            429: [("Retry-After", "30")],
            503: [("Retry-After", "120")],
        }.get(code, [])
        if 300 <= code < 400 and code != 304:
            extra = [("Location", "/__test/echo")]
        info = next((s for s in http_ref.STATUSES if s[0] == code), (code, "", ""))
        self.test_reply(method, code, {"code": code, "phrase": info[1], "description": info[2],
                                       "methode_recue": method}, extra)

    def test_items(self, method, item_id, body):
        collection = item_id == ""
        allow = "GET, HEAD, POST, OPTIONS" if collection else "GET, HEAD, PUT, PATCH, DELETE, OPTIONS"
        if method == "OPTIONS":
            return self.test_reply(method, 204, None, [("Allow", allow),
                                                       ("Access-Control-Allow-Methods", allow)])
        if method not in allow.split(", "):
            return self.test_reply(method, 405, {"error": f"{method} non autorisée ici", "allow": allow},
                                   [("Allow", allow)])
        if not collection and not item_id.isdigit():
            return self.test_reply(method, 400, {"error": "identifiant numérique attendu"})

        def parse_json():
            if "json" not in (self.headers.get("Content-Type") or ""):
                return None, (415, {"error": "Content-Type: application/json attendu"})
            try:
                obj = json.loads(body.decode("utf-8"))
            except ValueError:
                return None, (400, {"error": "JSON invalide"})
            if not isinstance(obj, dict):
                return None, (422, {"error": "un objet JSON est attendu"})
            return obj, None

        with ITEMS.lock:
            if collection:
                if method == "POST":
                    obj, err = parse_json()
                    if err:
                        return self.test_reply(method, *err)
                    if not obj.get("nom"):
                        return self.test_reply(method, 422, {"error": "le champ 'nom' est obligatoire"})
                    if any(i["nom"] == obj["nom"] for i in ITEMS.data.values()):
                        return self.test_reply(method, 409, {"error": "un item porte déjà ce nom"})
                    new = ITEMS.create(obj)
                    return self.test_reply(method, 201, new, [("Location", f"/__test/items/{new['id']}"),
                                                              ("ETag", ITEMS.etag(new))])
                data = list(ITEMS.data.values())
                etag = ITEMS.etag(data)
                if self.headers.get("If-None-Match") == etag:
                    return self.test_reply(method, 304, None, [("ETag", etag)])
                return self.test_reply(method, 200, data, [("ETag", etag)])

            iid = int(item_id)
            item = ITEMS.data.get(iid)
            if_match = self.headers.get("If-Match")
            if item is not None and if_match and if_match not in ("*", ITEMS.etag(item)):
                return self.test_reply(method, 412, {"error": "If-Match ne correspond pas à l'ETag actuel",
                                                     "etag_actuel": ITEMS.etag(item)})
            if method in ("GET", "HEAD"):
                if item is None:
                    return self.test_reply(method, 404, {"error": f"item {iid} introuvable"})
                etag = ITEMS.etag(item)
                if self.headers.get("If-None-Match") == etag:
                    return self.test_reply(method, 304, None, [("ETag", etag)])
                return self.test_reply(method, 200, item, [("ETag", etag)])
            if method == "DELETE":
                if item is None:
                    return self.test_reply(method, 404, {"error": f"item {iid} introuvable"})
                del ITEMS.data[iid]
                return self.test_reply(method, 204)
            obj, err = parse_json()
            if err:
                return self.test_reply(method, *err)
            if method == "PUT":
                created = item is None
                obj = dict(obj, id=iid)
                if not obj.get("nom"):
                    return self.test_reply(method, 422, {"error": "le champ 'nom' est obligatoire"})
                ITEMS.data[iid] = obj
                ITEMS.next_id = max(ITEMS.next_id, iid + 1)
                return self.test_reply(method, 201 if created else 200, obj,
                                       [("ETag", ITEMS.etag(obj))] +
                                       ([("Location", f"/__test/items/{iid}")] if created else []))
            # PATCH
            if item is None:
                return self.test_reply(method, 404, {"error": f"item {iid} introuvable"})
            item.update({k: v for k, v in obj.items() if k != "id"})
            return self.test_reply(method, 200, item, [("ETag", ITEMS.etag(item))])


class ItemStore:
    """Petite « base de données » en mémoire pour le serveur de test REST."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.data = {1: {"id": 1, "nom": "Clavier", "prix": 25},
                     2: {"id": 2, "nom": "Souris", "prix": 12},
                     3: {"id": 3, "nom": "Écran", "prix": 149}}
        self.next_id = 4

    def create(self, obj):
        obj = dict(obj, id=self.next_id)
        self.data[self.next_id] = obj
        self.next_id += 1
        return obj

    @staticmethod
    def etag(obj):
        return '"' + hashlib.md5(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16] + '"'


ITEMS = ItemStore()


# --------------------------------------------------------------------------- lancement
def open_window(url):
    """Ouvre l'interface dans une fenêtre dédiée (mode application) si possible."""
    candidates = [
        shutil.which("msedge"), shutil.which("chrome"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=1500,900"])
                return
            except OSError:
                pass
    webbrowser.open(url)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Sous Windows, SO_REUSEADDR permet d'écouter sur un port DÉJÀ utilisé par un autre
    # programme (ex. Oracle sur 8080) : les requêtes partent alors au mauvais serveur.
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def port_busy(port):
    """Vrai si un programme répond déjà sur ce port (IPv4 ou IPv6)."""
    for host in ("127.0.0.1", "::1"):
        try:
            with socket.create_connection((host, port), timeout=0.3):
                return True
        except OSError:
            pass
    return False


def main():
    global CACHE
    ap = argparse.ArgumentParser(description="Navigateur personnalisé avec proxy cache")
    ap.add_argument("--port", type=int, default=8765, help="port d'écoute (le suivant libre si occupé)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--ttl", type=int, default=120, help="TTL par défaut (s) si le serveur n'en donne pas")
    ap.add_argument("--max-mb", type=float, default=100, help="taille max du cache en Mo")
    ap.add_argument("--no-open", action="store_true", help="ne pas ouvrir la fenêtre automatiquement")
    args = ap.parse_args()

    CACHE = Cache(int(args.max_mb * 1024 * 1024), args.ttl)
    srv = None
    for port in range(args.port, args.port + 30):
        if port_busy(port):
            print(f"Port {port} déjà utilisé par un autre programme, essai du suivant…")
            continue
        try:
            srv = Server((args.host, port), Handler)
            break
        except OSError:
            print(f"Port {port} indisponible, essai du suivant…")
    if srv is None:
        raise SystemExit("Aucun port libre trouvé : relancer avec --port <numéro>.")
    port = srv.server_port
    url = f"http://{args.host}:{port}/"
    print(f"Navigateur cache  : {url}")
    print(f"Pages de test     : {url}__test/   (connexion : {DEMO_USER} / {DEMO_PASS} sur {url}__test/auth)")
    print(f"Proxy HTTP        : {args.host}:{port} (à configurer dans un autre navigateur, optionnel)")
    print("Ctrl+C pour arrêter.")
    if not args.no_open:
        threading.Timer(0.5, open_window, [url]).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt.")


if __name__ == "__main__":
    main()
