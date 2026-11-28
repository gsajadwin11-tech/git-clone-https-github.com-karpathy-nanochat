import requests
from bs4 import BeautifulSoup
from urllib.parse import quote_plus
from .safe_http import safe_open

class WebResearch:
    """Public web search/extraction; no chat-service or LLM API integration."""
    def __init__(self, timeout=20):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "SaraAIResearch/0.2"})

    def search(self, query, limit=8):
        url = "https://html.duckduckgo.com/html/?q=" + quote_plus(query)
        with safe_open(url, timeout=self.timeout, headers=dict(self.session.headers)) as response:
            raw = response.read(1_500_000)
            encoding = response.headers.get_content_charset() or "utf-8"
        soup = BeautifulSoup(raw.decode(encoding, errors="replace"), "html.parser")
        found = []
        for node in soup.select(".result")[:limit]:
            a = node.select_one(".result__a")
            s = node.select_one(".result__snippet")
            if a:
                found.append({"title": a.get_text(" ", strip=True), "url": a.get("href", ""),
                              "snippet": s.get_text(" ", strip=True) if s else ""})
        return found

    def extract(self, url, max_chars=30000):
        with safe_open(url, timeout=self.timeout, headers=dict(self.session.headers)) as response:
            raw = response.read(max(1, min(int(max_chars) * 4, 1_500_000)))
            final_url = response.geturl()
            encoding = response.headers.get_content_charset() or "utf-8"
        soup = BeautifulSoup(raw.decode(encoding, errors="replace"), "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
            tag.decompose()
        text = "\n".join(s.strip() for s in soup.stripped_strings)
        return {"url": final_url, "title": title, "text": text[:max_chars]}
