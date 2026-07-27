"""
Streamlit UI for the AI WebCrawler.

Two-stage flow:
  1. User pastes a URL and clicks "Crawl Website" — the site is crawled
     once (via crawl_and_cache) and cached in Redis.
  2. Once crawled, a chat box appears — every question re-uses the cached
     content (through the agent's crawl_tool, which hits the same cache)
     instead of re-crawling, until "New URL" is clicked.
"""
import asyncio
import sys

import streamlit as st

from crawler_agent import AgentConfig, WebCrawlerAgent, crawl_and_cache, reset_cache

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

st.set_page_config(page_title="AI WebCrawler", page_icon="🌐", layout="wide")

st.title("🌐 AI WebClaw")
st.caption("Crawl a website once, then ask as many questions about it as you like.")

st.sidebar.title("Agent Settings")

model_choice = st.sidebar.selectbox("Gemini Model", ["gemini-3.5-flash", "gemini-2.5-flash"])
temperature = st.sidebar.slider("Temperature", 0.0, 2.0, 0.5, 0.1)
max_retries = st.sidebar.slider("Max Retries", 1, 10, 3)


@st.cache_resource
def load_agent(model, temperature, retries):
    config = AgentConfig(model_name=model, temperature=temperature, max_retries=retries)
    return WebCrawlerAgent(config)


agent = load_agent(model_choice, temperature, max_retries)

if "crawled_url" not in st.session_state:
    st.session_state.crawled_url = None
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

st.divider()

if not st.session_state.crawled_url:
    with st.form("crawl_form"):
        target_url = st.text_input("Target URL", placeholder="https://example.com")
        crawl_submitted = st.form_submit_button("Crawl Website", use_container_width=True)

    if crawl_submitted:
        if not target_url.strip():
            st.warning("Please enter a URL.")
            st.stop()

        clean_url = target_url.strip()
        with st.spinner("Crawling website (first run can take a moment)..."):
            try:
                result = crawl_and_cache(clean_url)
        
                if result.startswith(("Unable to fetch", "Scraping Error", "Failed after", "No URL supplied")):
                    st.error(result)
                else:
                    st.session_state.crawled_url = clean_url
                    st.session_state.chat_history = []
                    st.rerun()
            except Exception as e:
                st.error(str(e))


else:
    status_col, reset_col = st.columns([5, 1])
    with status_col:
        st.success(f"Crawled: {st.session_state.crawled_url}")
    with reset_col:
        if st.button(" New URL", use_container_width=True):
            reset_cache(st.session_state.crawled_url)
            st.session_state.crawled_url = None
            st.session_state.chat_history = []
            st.rerun()

    st.caption("Ask anything about the crawled site — answers are grounded in the cached content.")

    for turn in st.session_state.chat_history:
        with st.chat_message(turn["role"]):
            st.write(turn["content"])

    question = st.chat_input("Ask a question about this website...")
    if question:
        st.session_state.chat_history.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.write(question)

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    prompt_input = (
                        f"Target URL: {st.session_state.crawled_url}\n"
                        f"Question: {question}"
                    )
                    response = agent.graph.invoke({"messages": [("user", prompt_input)]})
                    answer = response["messages"][-1].content
                    st.write(answer)
                    st.session_state.chat_history.append({"role": "assistant", "content": answer})
                except Exception as e:
                    error_msg = f"Error: {e}"
                    st.error(error_msg)
                    st.session_state.chat_history.append({"role": "assistant", "content": error_msg})