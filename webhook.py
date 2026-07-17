"""
Facebook Messenger Webhook

Responsibilities:
1. Verify Facebook webhook
2. Receive incoming Messenger messages
3. Ignore echo/delivery events
4. Send user message to AI
5. Send AI response back to Messenger
"""

import json
import os

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse

from crawler_agent import AgentConfig, WebCrawlerAgent

load_dotenv()

VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
GRAPH_API = "https://graph.facebook.com/v23.0"
TOKEN_FILE = "pages.json"
MAX_LENGTH = 1900  # Messenger's practical text limit

app = FastAPI(title="Messenger Webhook", version="1.0")


agent = WebCrawlerAgent(
    AgentConfig(model_name="gemini-2.5-flash", temperature=0.4, max_retries=3)
)


def load_pages() -> dict:
    if not os.path.exists(TOKEN_FILE):
        return {}
    with open(TOKEN_FILE, "r") as f:
        return json.load(f)


def get_page_token(page_id: str) -> str | None:
    pages = load_pages()
    entry = pages.get(page_id)
    return entry["page_token"] if entry else None



def send_message(page_token: str, recipient_id: str, text: str) -> dict:
    url = f"{GRAPH_API}/me/messages"
    payload = {
        "recipient": {"id": recipient_id},
        "messaging_type": "RESPONSE",
        "message": {"text": text},
    }

    response = httpx.post(url, params={"access_token": page_token}, json=payload, timeout=30)

    if response.status_code != 200:
        print("Send failed:", response.text)

    return response.json()


def send_reply(page_token: str, recipient_id: str, reply: str) -> None:
    """Splits long replies into Messenger-safe chunks."""
    if len(reply) <= MAX_LENGTH:
        send_message(page_token, recipient_id, reply)
        return

    for i in range(0, len(reply), MAX_LENGTH):
        send_message(page_token, recipient_id, reply[i:i + MAX_LENGTH])


def get_ai_reply(user_message: str) -> str:
    try:
        response = agent.graph.invoke(
            {"messages": [{"role": "user", "content": user_message}]}
        )
        return response["messages"][-1].content
    except Exception as e:
        return f"Sorry, something went wrong while processing your request.\n\n{e}"



@app.get("/webhook")
async def verify_webhook(request: Request):
    mode = request.query_params.get("hub.mode")
    verify_token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode == "subscribe" and verify_token == VERIFY_TOKEN:
        return PlainTextResponse(challenge)

    return PlainTextResponse("Verification Failed", status_code=403)



@app.post("/webhook")
async def messenger_webhook(request: Request):
    body = await request.json()

    print("=" * 60)
    print("Incoming Event")
    print(json.dumps(body, indent=4))
    print("=" * 60)

    if body.get("object") != "page":
        return {"status": "ignored"}

    for entry in body.get("entry", []):
        page_id = entry["id"]
        page_token = get_page_token(page_id)

        if page_token is None:
            print(f"No Page Token found for {page_id}")
            continue

        for messaging in entry.get("messaging", []):
            sender_id = messaging["sender"]["id"]

            if "message" not in messaging:
                continue  # delivery/read events, no message payload

            message = messaging["message"]

            if message.get("is_echo"):
                continue  # our own sent messages, ignore to avoid loops

            user_message = message.get("text", "").strip()

            print()
            print("Page ID :", page_id)
            print("Sender  :", sender_id)
            print("Message :", user_message)

            if not user_message:
                continue

            ai_reply = get_ai_reply(user_message)
            send_reply(page_token, sender_id, ai_reply)

    return {"status": "ok"}


@app.get("/")
async def home():
    return {"status": "running", "service": "Facebook Messenger Bot"}


@app.get("/health")
async def health():
    return {"healthy": True}