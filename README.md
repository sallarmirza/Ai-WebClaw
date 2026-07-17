# AI Web Crawler Agent

An agentic web scraper and data extraction tool built with **Streamlit**, **LangChain**, and **Google Gemini**. It strips scripts, layout noise, and email signatures from a page before handing clean text to the agent for precise extraction.

---

## 🚀 Features

- **ReAct-style Agent**: Built with LangChain's `create_agent`, using a scrape tool and a read tool.
- **Sanitized Scraping**: Strips `<script>`, `<style>`, `<nav>`, `<footer>`, and other noise tags; removes excess whitespace and common email/message signatures.
- **Retry & Anti-Block Handling**: Rotates user agents and backs off on `403`/`429` responses.
- **Sidebar Controls**: Choose the Gemini model, temperature, and max retries at runtime.

---

## 📂 Project Structure

```text
├── app.py              # Streamlit UI
├── crawler_agent.py    # Agent logic, tools, and scraping/cleanup pipeline
└── requirements.txt    # Project dependencies
```

---

## 🛠️ Setup & Installation

### 1. Clone & set up a virtual environment

```bash
git clone <your-repo-url>
cd WebCrawler

python -m venv venv
# On Windows
venv\Scripts\activate
# On macOS/Linux
source venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Add environment variables

Create a `.env` file with your Gemini API key:

```bash
GEMINI_KEY="your-gemini-api-key"
```

---

## 🚀 Running the App

```bash
streamlit run app.py
```

1. Enter a **Target URL**.
2. Describe your **Extraction Goal** (e.g., *"Extract the pricing details and core features"*).
3. Click **Execute** to get the agent's extracted, structured answer.