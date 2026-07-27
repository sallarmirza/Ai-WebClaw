# 🌐 Vector-less AI WebCrawler

An AI-powered website crawler and conversational assistant that allows users to chat with an entire website **without using embeddings or a vector database**.

Instead of generating embeddings for every page, the application crawls a website, extracts and cleans its content, caches it in Redis, and leverages Google's Gemini large-context models to answer questions directly from the cached data.

This architecture eliminates the overhead of embedding generation and vector indexing while providing grounded answers for small-to-medium sized websites.

---

## ✨ Features

- 🚀 **Vector-less Retrieval**
  - No embeddings
  - No vector database
  - No semantic indexing
  - Uses Gemini's large context window for grounded responses

- 🌍 **Multi-page Website Crawling**
  - Breadth-First Search (BFS)
  - Same-domain crawling only
  - Configurable crawl depth and page limits

- ⚡ **Concurrent Crawling**
  - Fetches pages asynchronously using HTTPX
  - Configurable concurrency limits
  - Significantly faster than sequential crawling

- 🧹 **Content Cleaning**
  - Removes:
    - JavaScript
    - CSS
    - Navigation
    - Headers
    - Footers
    - SVGs
    - Markdown artifacts
    - Email signatures

- 💾 **Redis Caching**
  - Crawl once
  - Ask unlimited questions
  - No repeated crawling
  - Configurable cache expiration

- 🤖 **AI Question Answering**
  - LangChain Agent
  - Google Gemini
  - Context-aware responses grounded in website content

- 📄 **JSON Endpoint Support**
  - Automatically detects JSON APIs
  - Cleans and formats JSON responses
  - Uses them directly as context

---

# 🏗️ Architecture

```
                   User
                     │
                     ▼
             Streamlit Interface
                     │
         ┌───────────┴────────────┐
         │                        │
         ▼                        ▼
  Crawl Website             Ask Question
         │                        │
         ▼                        ▼
 Concurrent Web Crawler      LangChain Agent
         │                        │
         ▼                        ▼
 BeautifulSoup           Cached Website Content
         │                        ▲
         ▼                        │
  Clean Extracted Text ───────────┘
         │
         ▼
       Redis Cache
         │
         ▼
       Gemini LLM
         │
         ▼
       AI Response
```

---

# 🔄 Workflow

### Step 1 — Crawl

The user enters a website URL.

The crawler:

- Downloads the page
- Extracts same-domain links
- Crawls pages concurrently
- Cleans extracted HTML
- Combines all website content
- Stores it in Redis

This happens only once.

---

### Step 2 — Chat

Every question:

```
Question
      │
      ▼
Redis Cache
      │
      ▼
LangChain Agent
      │
      ▼
Gemini
      │
      ▼
Answer
```

No additional crawling occurs unless the user explicitly clears the cache.

---

# 🚀 Why Vector-less?

Traditional Retrieval-Augmented Generation (RAG) systems typically follow this pipeline:

```
Website
    │
Chunk
    │
Embeddings
    │
Vector Database
    │
Similarity Search
    │
LLM
```

While powerful, this introduces additional complexity:

- Embedding generation
- Chunking strategies
- Vector indexing
- Vector database maintenance
- Re-indexing when content changes

This project explores a different approach.

Instead of embeddings, it:

```
Website
     │
Crawler
     │
Clean Text
     │
Redis
     │
Gemini
```

For small-to-medium websites, modern LLMs with large context windows can often answer questions directly from cached website content, making the architecture significantly simpler while still producing grounded responses.

---

# 🛠️ Technologies

| Technology | Purpose |
|------------|---------|
| Python | Core language |
| Streamlit | User Interface |
| LangChain | AI Agent |
| Google Gemini | Large Language Model |
| BeautifulSoup | HTML Parsing |
| HTTPX | Concurrent HTTP Requests |
| Redis | Website Cache |
| AsyncIO | Concurrent Crawling |
| dotenv | Environment Variables |

---

# 📂 Project Structure

```
.
├── app.py
├── crawler_agent.py
├── .env
├── requirements.txt
└── README.md
```

---

# ⚙️ Installation

## Clone Repository

```bash
git clone <repository-url>

cd ai-webcrawler
```

---

## Install Dependencies

```bash
pip install -r requirements.txt
```

or

```bash
pip install streamlit \
langchain \
langchain-google-genai \
langchain-core \
beautifulsoup4 \
httpx \
python-dotenv \
redis
```

---

## Start Redis

```bash
redis-server
```

---

## Create Environment Variables

Create a `.env` file.

```env
GEMINI_KEY=YOUR_API_KEY

REDIS_HOST=localhost

REDIS_PORT=6379

REDIS_TTL_SECONDS=86400
```

---

## Run

```bash
streamlit run app.py
```

---

# ⚙️ Configuration

Inside `crawler_agent.py`

| Variable | Default | Description |
|----------|---------|-------------|
| MAX_CRAWL_DEPTH | 2 | Maximum crawl depth |
| MAX_CRAWL_PAGES | 20 | Maximum pages to crawl |
| MAX_CONCURRENT_REQUESTS | 6 | Parallel page fetches |
| PAGE_TIMEOUT_SECONDS | 12 | Timeout per page |
| CRAWL_TIME_BUDGET_SECONDS | 90 | Overall crawl time budget |

---

# 💡 Example

1. Crawl

```
https://example.com
```

↓

Website cached.

---

2. Ask

```
What services does this company provide?
```

↓

Gemini answers using the cached website.

---

3. Ask again

```
Who founded the company?
```

↓

No crawling.

↓

No network requests.

↓

Answer generated instantly from cached content.

---

# 📈 Future Improvements

- Source citations
- Streaming responses
- Incremental crawling
- robots.txt support
- Sitemap crawling
- Docker deployment
- FastAPI backend
- Optional embedding-based retrieval mode
- Multi-user authentication
- Conversation history

---

# 🎯 Motivation

Most website chat applications rely on embeddings and vector databases.

This project explores an alternative architecture by leveraging modern LLM context windows together with intelligent crawling and caching.

The goal was to build a lightweight, maintainable system capable of answering questions about websites **without the overhead of embedding generation or vector search**.

---

## 📜 License

MIT License