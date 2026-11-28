"""Evidence-first public procurement/project opportunity discovery.

This module only reads public pages, stays on the configured host, records evidence,
 and never bids, registers, logs in, or contacts a publisher.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.request import Request, build_opener
from urllib.error import URLError, HTTPError
import hashlib, json, socket, time, uuid
from sara.core.safe_http import validate_public_http_url, PublicRedirectHandler

@dataclass(frozen=True)
class Opportunity:
    opportunity_id: str
    monitor_id: str
    title: str
    url: str
    snippet: str
    score: int
    matched_terms: tuple[str, ...]
    fingerprint: str
    first_seen: str
    status: str = "needs_review"

class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.links=[]; self._skip=0
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if tag in {"script","style","noscript","svg"}: self._skip+=1
        if tag=="a" and attrs.get("href"): self.links.append((attrs["href"], attrs.get("title", "")))
    def handle_endtag(self, tag):
        if tag in {"script","style","noscript","svg"} and self._skip: self._skip-=1
    def handle_data(self, data):
        if not self._skip and data.strip(): self.parts.append(data.strip())

def _public_http_url(url: str) -> str:
    """Compatibility wrapper around the shared outbound network policy."""
    return validate_public_http_url(url)

def _host(url): return (urlparse(url).hostname or "").lower()


class _SameHostPublicRedirectHandler(PublicRedirectHandler):
    """Backward-compatible alias for the shared bounded redirect policy."""
    def __init__(self, allowed_host: str, max_redirects: int = 5):
        super().__init__(f"https://{allowed_host}/", same_host=True, max_redirects=max_redirects)


class OpportunityHunter:
    def __init__(self, store, timeout=12.0, max_pages=12, fetcher=None):
        self.store=store; self.timeout=max(2.0,min(float(timeout),20.0)); self.max_pages=max(1,min(int(max_pages),30)); self.fetcher=fetcher or self._fetch
        with store._lock:
            store.db.executescript("""
            CREATE TABLE IF NOT EXISTS opportunity_monitors(monitor_id TEXT PRIMARY KEY, name TEXT NOT NULL, start_url TEXT NOT NULL, terms_json TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, last_scan TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS opportunities(opportunity_id TEXT PRIMARY KEY, monitor_id TEXT NOT NULL, title TEXT NOT NULL, url TEXT NOT NULL, snippet TEXT NOT NULL, score INTEGER NOT NULL, matched_terms_json TEXT NOT NULL, fingerprint TEXT NOT NULL UNIQUE, first_seen TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'needs_review');
            CREATE INDEX IF NOT EXISTS idx_opportunities_monitor ON opportunities(monitor_id, first_seen);
            """); store.db.commit()

    @staticmethod
    def _now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def add_monitor(self, name: str, start_url: str, terms: list[str]) -> str:
        if not name.strip() or not terms or any(not isinstance(t,str) or len(t.strip())<2 for t in terms): raise ValueError("نام پایش و حداقل یک کلیدواژه معتبر الزامی است")
        _public_http_url(start_url)
        terms=list(dict.fromkeys(t.strip().casefold() for t in terms))
        mid=uuid.uuid4().hex
        with self.store._lock:
            self.store.db.execute("INSERT INTO opportunity_monitors VALUES(?,?,?,?,1,?, '')",(mid,name.strip(),start_url,json.dumps(terms,ensure_ascii=False),self._now())); self.store.db.commit()
        return mid

    def list_monitors(self):
        with self.store._lock: rows=self.store.db.execute("SELECT monitor_id,name,start_url,terms_json,enabled,last_scan FROM opportunity_monitors ORDER BY created_at DESC").fetchall()
        return [{"monitor_id":r[0],"name":r[1],"start_url":r[2],"terms":json.loads(r[3]),"enabled":bool(r[4]),"last_scan":r[5]} for r in rows]

    def _fetch(self,url):
        _public_http_url(url)
        req=Request(url,headers={"User-Agent":"SARA-OpportunityHunter/0.1 (public-page discovery)"})
        opener = build_opener(_SameHostPublicRedirectHandler(_host(url)))
        try:
            with opener.open(req,timeout=self.timeout) as resp:
                ctype=resp.headers.get("Content-Type","").lower()
                if "text/html" not in ctype and "application/xhtml" not in ctype: return "", resp.geturl()
                raw=resp.read(1_500_000)
                return raw.decode(resp.headers.get_content_charset() or "utf-8",errors="replace"),resp.geturl()
        except (HTTPError,URLError,TimeoutError,OSError) as exc:
            raise RuntimeError(f"دریافت صفحه ناموفق بود: {type(exc).__name__}: {exc}") from exc

    def scan(self, monitor_id: str):
        with self.store._lock: row=self.store.db.execute("SELECT name,start_url,terms_json,enabled FROM opportunity_monitors WHERE monitor_id=?",(monitor_id,)).fetchone()
        if not row: raise KeyError(monitor_id)
        if not row[3]: raise ValueError("این پایشگر غیرفعال است")
        name,start,terms_json,_=row; terms=json.loads(terms_json); root_host=_host(start)
        queue=[start]; seen=set(); found=[]; pages=0
        while queue and pages<self.max_pages:
            url=urldefrag(queue.pop(0))[0]
            if url in seen or _host(url)!=root_host: continue
            seen.add(url); pages+=1
            html,final_url=self.fetcher(url)
            if _host(final_url)!=root_host: continue
            parser=_PageParser(); parser.feed(html)
            text=" ".join(parser.parts); folded=text.casefold()
            title=(parser.parts[0][:180] if parser.parts else final_url)
            matched=tuple(t for t in terms if t in folded)
            score=min(100,round(100*len(matched)/max(1,min(len(terms),5))))
            # Avoid classifying generic home pages as leads; at least two distinct terms or a long page match.
            if matched and (len(matched)>=2 or (len(text)>700 and score>=20)):
                snippet=" ".join(text.split())[:500]
                fp=hashlib.sha256((final_url+"\n"+" ".join(sorted(matched))).encode()).hexdigest()
                found.append((title,final_url,snippet,score,matched,fp))
            for href,_ in parser.links:
                candidate=urldefrag(urljoin(final_url,href))[0]
                p=urlparse(candidate)
                if p.scheme in {"http","https"} and _host(candidate)==root_host and candidate not in seen and candidate not in queue and len(queue)<self.max_pages*3:
                    queue.append(candidate)
        now=self._now(); new_ids=[]
        with self.store._lock:
            for title,url,snippet,score,matched,fp in found:
                oid=uuid.uuid4().hex
                cur=self.store.db.execute("INSERT OR IGNORE INTO opportunities VALUES(?,?,?,?,?,?,?,?,?,'needs_review')",(oid,monitor_id,title,url,snippet,score,json.dumps(matched,ensure_ascii=False),fp,now))
                if cur.rowcount: new_ids.append(oid)
            self.store.db.execute("UPDATE opportunity_monitors SET last_scan=? WHERE monitor_id=?",(now,monitor_id)); self.store.db.commit()
        return {"monitor":name,"pages_scanned":pages,"matches_found":len(found),"new_opportunities":len(new_ids),"new_ids":new_ids,"scan_at":now}

    def list_opportunities(self, monitor_id: str | None=None, status: str | None=None, limit=100):
        sql="SELECT opportunity_id,monitor_id,title,url,snippet,score,matched_terms_json,fingerprint,first_seen,status FROM opportunities"; clauses=[]; args=[]
        if monitor_id: clauses.append("monitor_id=?"); args.append(monitor_id)
        if status: clauses.append("status=?"); args.append(status)
        if clauses: sql+=" WHERE "+" AND ".join(clauses)
        sql+=" ORDER BY score DESC, first_seen DESC LIMIT ?"; args.append(max(1,min(int(limit),500)))
        with self.store._lock: rows=self.store.db.execute(sql,args).fetchall()
        return [Opportunity(*r[:6],tuple(json.loads(r[6])),*r[7:]) for r in rows]

    def review(self, opportunity_id: str, decision: str):
        if decision not in {"relevant","irrelevant","follow_up"}: raise ValueError("تصمیم بازبینی نامعتبر است")
        with self.store._lock:
            cur=self.store.db.execute("UPDATE opportunities SET status=? WHERE opportunity_id=? AND status='needs_review'",(decision,opportunity_id)); self.store.db.commit()
            return cur.rowcount==1
