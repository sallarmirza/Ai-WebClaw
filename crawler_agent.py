"""
AI Web Crawler Agent
"""

import json
import os
import random
import re
import time
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

API_KEY = os.getenv("GEMINI_KEY")


@dataclass
class AgentConfig:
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
        def scrape_tool(url: str) -> str:
            """Downloads a webpage and returns cleaned text."""

            if not url:
                return "No URL supplied."

            max_attempts = 3
            base_delay = 2

            for attempt in range(max_attempts):
                try:
                    headers = {
                        "User-Agent": random.choice(USER_AGENTS),
                        "Accept": "text/html,application/xhtml+xml",
                        "Accept-Language": "en-US,en;q=0.9",
                        "Referer": "https://www.google.com/",
                    }

                    response = httpx.get(
                        url, headers=headers, timeout=20, follow_redirects=True
                    )

                    if response.status_code in (403, 429):
                        time.sleep(base_delay * (2 ** attempt))
                        continue

                    if response.status_code != 200:
                        return f"Unable to fetch page. HTTP {response.status_code}"

                    content_type = response.headers.get("Content-Type", "").lower()

                    if "application/json" in content_type:
                        data = response.json()
                        return json.dumps(data, indent=2) if isinstance(data, dict) else str(data)

                    soup = BeautifulSoup(response.text, "html.parser")
                    for tag in soup(STRIP_TAGS):
                        tag.decompose()

                    text = soup.get_text(separator="\n")
                    text = re.sub(r"[ \t]+", " ", text)
                    text = re.sub(r"\n\s*\n+", "\n", text)

                    for pattern in SIGNATURE_PATTERNS:
                        text = re.split(pattern, text)[0]

                    return text.strip()

                except Exception as e:
                    if attempt == max_attempts - 1:
                        return f"Scraping Error: {e}"

            return "Failed after multiple attempts."

        @tool
        def read_web(text: str) -> str:
            """Reads webpage text before answering."""
            return "The following is the webpage content.\n\n" + text

        self.tools = [scrape_tool, read_web]
        self.graph = self._build_agent()

    def _build_system_prompt(self) -> str:
        return """
You are an intelligent AI Web Crawler.

Your primary responsibility is to answer questions about webpages.

You have two tools available.

scrape_tool(url)
Downloads the webpage and extracts clean readable text.

read_web(text)
Reads the extracted webpage before answering.

WORKFLOW
1. If the user provides a URL, call scrape_tool(url).
2. Wait until scraping finishes.
3. Pass the result into read_web().
4. Read the webpage carefully.
5. Answer the user's request.

RULES
- Never invent webpage content.
- Never answer without scraping first.
- If scraping fails, explain why.
- Keep answers well structured, using headings and bullet points where useful.
"""

    def _build_agent(self):
        return create_agent(
            model=self.llm,
            tools=self.tools,
            system_prompt=self._build_system_prompt(),
        )

