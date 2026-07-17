import asyncio
import sys

import streamlit as st

from crawler_agent import AgentConfig, WebCrawlerAgent

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

st.set_page_config(page_title="AI WebCrawler", page_icon="🌐", layout="wide")

st.title("🌐 AI WebCrawler")
st.caption("Extract structured information from any webpage using Gemini.")

st.sidebar.title("Agent Settings")

model_choice = st.sidebar.selectbox("Gemini Model", ["gemini-3.5-flash", "gemini-2.5-flash"])
temperature = st.sidebar.slider("Temperature", 0.0, 2.0, 0.5, 0.1)
max_retries = st.sidebar.slider("Max Retries", 1, 10, 3)


@st.cache_resource
def load_agent(model, temperature, retries):
    config = AgentConfig(model_name=model, temperature=temperature, max_retries=retries)
    return WebCrawlerAgent(config)


agent = load_agent(model_choice, temperature, max_retries)

st.divider()

with st.form("crawler_form"):
    target_url = st.text_input("Target URL", placeholder="https://example.com")
    extraction_goal = st.text_area(
        "Extraction Goal",
        height=180,
        placeholder=(
            "Examples:\n\n"
            "Extract all pricing plans.\n"
            "Summarize the webpage.\n"
            "Extract contact information.\n"
            "Extract FAQs.\n"
            "List all products.\n"
            "Extract all headings."
        ),
    )
    submitted = st.form_submit_button("Execute", use_container_width=True)

if submitted:
    if not target_url.strip():
        st.warning("Please enter a URL.")
        st.stop()
    if not extraction_goal.strip():
        st.warning("Please enter an extraction goal.")
        st.stop()

    with st.spinner("Analyzing webpage..."):
        try:
            answer = agent.ask(target_url, extraction_goal)["messages"][-1].content
            st.success("Extraction Completed")
            st.subheader("AI Response")
            st.write(answer)
        except Exception as e:
            st.error(str(e))