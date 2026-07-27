"""
AI Web Crawler Agent
=====================

A LangChain agent that crawls a website (starting from a URL, following
same-domain links up to a configured depth/page cap), cleans the extracted
text, and caches the result in Redis so repeat questions about the same
URL don't require re-crawling.

Pages within each BFS depth level are fetched concurrently (bounded by
MAX_CONCURRENT_REQUESTS) rather than one at a time, which is what keeps
crawl time reasonable even at depth=2.

Pipeline: crawl_tool -> _crawl_site -> _crawl_site_async -> _fetch_page_async (per page, concurrent) -> read_web -> LLM answer
"""
import asyncio
import hashlib
import json
import os
import random
import re
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx
import redis as redis_lib
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI


load_dotenv()

API_KEY = os.getenv("GEMINI_KEY")

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_TTL_SECONDS = int(os.getenv("REDIS_TTL_SECONDS", 60 * 60 * 24))  


MAX_CRAWL_DEPTH = 2              
MAX_CRAWL_PAGES = 20             
CRAWL_TIME_BUDGET_SECONDS = 90   
MAX_CONCURRENT_REQUESTS = 6      
PAGE_TIMEOUT_SECONDS = 12        


@dataclass
class AgentConfig:
    """Runtime configuration for the Gemini LLM backing the agent."""
    model_name: str
    temperature: float
    max_retries: int


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/138.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/138.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Gecko/20100101 Firefox/140.0",
]

SIGNATURE_PATTERNS = [
    r"(?i)\nBest regards.*",
    r"(?i)\nKind regards.*",
    r"(?i)\nWarm regards.*",
    r"(?i)\nSent from my.*",
]
STRIP_TAGS = [
    "script", "style", "noscript", "svg",
    "iframe", "canvas", "footer", "header", "nav",
]

MARKDOWN_NOISE_PATTERNS = [
    r"\*{2,}",   
    r"-{3,}",   
    r"_{3,}",   
    r"={3,}",    
]

redis_client = redis_lib.Redis(
    host=REDIS_HOST, port=REDIS_PORT, db=0, decode_responses=True
)


def _remove_extras(obj):
    """Recursively strip 'extras' keys from a parsed JSON object/list."""
    if isinstance(obj, dict):
        obj.pop("extras", None)
        return {k: _remove_extras(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_remove_extras(i) for i in obj]
    return obj


def _clean_text(text: str) -> str:
    """Strip markdown noise and email signatures, then collapse whitespace."""
    for pattern in MARKDOWN_NOISE_PATTERNS:
        text = re.sub(pattern, "", text)
    for pattern in SIGNATURE_PATTERNS:
        text = re.split(pattern, text)[0]

    text = re.sub(r"[ \t]+", " ", text)      
    text = re.sub(r"\n\s*\n+", "\n", text)   
    return text.strip()


def _cache_key(url: str) -> str:
    """Build a stable Redis key for a URL, independent of trailing slashes."""
    normalized = url.strip().rstrip("/")
    digest = hashlib.sha256(normalized.encode()).hexdigest()[:16]
    return f"crawl:{digest}"


def reset_cache(url: str) -> bool:
    """Delete the cached crawl result for a given URL."""
    try:
        return bool(redis_client.delete(_cache_key(url)))
    except redis_lib.RedisError:
        return False


async def _fetch_page_async(client: httpx.AsyncClient, url: str) -> tuple[str, list[str]]:
    """Fetch and clean a single page using a shared async client.
    Returns a (cleaned_text, same_domain_links) tuple. On any failure
    returns an error string as the text and an empty link list.
    """
    max_attempts = 2                         
    base_delay = 1.5

    for attempt in range(max_attempts):
        try:
            headers = {
                "User-Agent": random.choice(USER_AGENTS),
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": "https://www.google.com/",
            }

            response = await client.get(url, headers=headers)

            if response.status_code in (403, 429):
                await asyncio.sleep(base_delay * (2 ** attempt))
                continue

            if response.status_code != 200:
                return f"Unable to fetch page. HTTP {response.status_code}", []

            content_type = response.headers.get("Content-Type", "").lower()

            if "application/json" in content_type:
                data = response.json()
                data = _remove_extras(data)
                text = json.dumps(data, indent=2) if isinstance(data, dict) else str(data)
                return _clean_text(text), []

            soup = BeautifulSoup(response.text, "html.parser")

            links = []
            base_domain = urlparse(url).netloc
            for a_tag in soup.find_all("a", href=True):
                absolute = urljoin(url, a_tag["href"])
                parsed = urlparse(absolute)
                if parsed.netloc == base_domain and parsed.scheme in ("http", "https"):
                    clean_url = parsed._replace(fragment="").geturl().rstrip("/")
                    links.append(clean_url)

            for tag in soup(STRIP_TAGS):
                tag.decompose()

            text = soup.get_text(separator="\n")
            return _clean_text(text), links

        except Exception as e:
            if attempt == max_attempts - 1:
                return f"Scraping Error: {e}", []

    return "Failed after multiple attempts.", []


async def _crawl_site_async(start_url: str) -> str:
    """BFS crawl, fetching each depth level's pages concurrently.

    Level 0 is just the start URL. Level 1 is every same-domain link found
    on it — all fetched in parallel (bounded by MAX_CONCURRENT_REQUESTS) —
    then level 2 is every new link found across level 1, and so on up to
    MAX_CRAWL_DEPTH. This is what makes depth=2 fast instead of 20
    sequential round-trips.
    """
    start_time = time.time()
    normalized_start = start_url.strip().rstrip("/")
    visited = set()
    current_level = [normalized_start]
    depth = 0
    pages_text = []

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

    async def bounded_fetch(client, url):
        async with semaphore:
            return await _fetch_page_async(client, url)

    async with httpx.AsyncClient(
        timeout=PAGE_TIMEOUT_SECONDS, follow_redirects=True
    ) as client:
        while current_level and depth <= MAX_CRAWL_DEPTH and len(visited) < MAX_CRAWL_PAGES:
            if time.time() - start_time > CRAWL_TIME_BUDGET_SECONDS:
                break

            # De-dupe against what's already visited, and cap to remaining page budget.
            to_fetch = [u for u in dict.fromkeys(current_level) if u not in visited]
            remaining_slots = MAX_CRAWL_PAGES - len(visited)
            to_fetch = to_fetch[:remaining_slots]
            if not to_fetch:
                break

            visited.update(to_fetch)

            # Fetch this whole level in parallel.
            results = await asyncio.gather(
                *(bounded_fetch(client, u) for u in to_fetch)
            )

            next_level_links = []
            for url, (text, links) in zip(to_fetch, results):
                pages_text.append(f"--- Page: {url} ---\n{text}")
                next_level_links.extend(links)

            current_level = next_level_links
            depth += 1

    return "\n\n".join(pages_text)


def _crawl_site(start_url: str) -> str:
    """Sync wrapper around _crawl_site_async so callers (the LangChain tool,
    the Streamlit UI) don't need to be async themselves."""
    return asyncio.run(_crawl_site_async(start_url))


def crawl_and_cache(url: str) -> str:
    """Crawl url and cache the result, or return the cached result if present."""
    if not url:
        return "No URL supplied."

    cache_key = _cache_key(url)

    try:
        cached = redis_client.get(cache_key)
        if cached:
            return cached
    except redis_lib.RedisError:
        pass

    combined_text = _crawl_site(url)

    try:
        redis_client.set(cache_key, combined_text, ex=REDIS_TTL_SECONDS)
    except redis_lib.RedisError:
        pass

    return combined_text


class WebCrawlerAgent:

    def __init__(self, config: AgentConfig):
        self.config = config

        self.llm = ChatGoogleGenerativeAI(
            model=self.config.model_name,
            temperature=self.config.temperature,
            max_retries=self.config.max_retries,
            google_api_key=API_KEY,
        )

        @tool
        def crawl_tool(url: str) -> str:
            """Crawls a website starting at url (same-domain links,
            depth-limited, page-capped) and returns cleaned combined text
            from all pages visited. Results are cached in Redis — repeat
            requests for the same URL return the cached result instantly
            instead of re-crawling."""
            return crawl_and_cache(url)

        @tool
        def read_web(text: str) -> str:
            """Reads crawled webpage text before answering."""
            return "The following is the crawled website content.\n\n" + text

        self.tools = [crawl_tool, read_web]
        self.graph = self._build_agent()

    def _build_system_prompt(self) -> str:
        """System prompt instructing the agent on tool order and constraints."""
        return """
You are an intelligent AI Web Crawler.

Your primary responsibility is to answer questions about a website, possibly
spanning multiple pages.

You have two tools available.

crawl_tool(url)
Crawls the given URL and same-domain linked pages (depth-limited, page-capped)
and returns cleaned, combined text. Cached automatically — repeat calls for the
same URL are instant.

read_web(text)
Reads the crawled content before answering.

WORKFLOW
1. If the user provides a URL, call crawl_tool(url).
2. Wait until crawling finishes.
3. Pass the result into read_web().
4. Read the content carefully — it may span multiple pages, each marked with
   "--- Page: <url> ---".
5. Answer the user's request, citing which page information came from when useful.

RULES
- Never invent webpage content.
- Never answer without crawling first.
- If crawling fails, explain why.
- Keep answers well structured, using headings and bullet points where useful.
"""

    def _build_agent(self):
        """Builds the LangChain agent graph with the configured tools/prompt."""
        return create_agent(
            model=self.llm,
            tools=self.tools,
            system_prompt=self._build_system_prompt(),
        )