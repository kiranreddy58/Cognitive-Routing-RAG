import json
from typing import TypedDict
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.tools import tool
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, START, END
from config import GROQ_API_KEY, LLM_MODEL, BOT_PERSONAS

llm = ChatGroq(api_key=GROQ_API_KEY, model=LLM_MODEL, temperature=0.7)


@tool
def mock_searxng_search(query: str) -> str:
    """Simulate a SearXNG web search and return hardcoded recent headlines based on keywords."""
    query_lower = query.lower()

    headlines = {
        "ai": [
            "OpenAI releases GPT-5, claims human-level reasoning on benchmarks.",
            "EU passes landmark AI Act imposing strict liability on foundation models.",
            "Google DeepMind achieves breakthrough in protein-folding for rare diseases.",
        ],
        "crypto": [
            "Bitcoin hits new all-time high amid regulatory ETF approvals.",
            "SEC approves spot Ethereum ETF, signaling mainstream adoption.",
            "Crypto exchange Binance faces $4B fine for compliance failures.",
        ],
        "space": [
            "SpaceX Starship completes first orbital flight with successful landing.",
            "NASA reveals Artemis III crew manifest for 2026 Moon landing.",
            "Blue Origin begins selling commercial tickets for orbital tourism.",
        ],
        "market": [
            "S&P 500 rallies to record high on strong GDP data.",
            "Federal Reserve signals two rate cuts in second half of 2025.",
            "NVIDIA overtakes Apple as the most valuable U.S. company.",
        ],
        "trading": [
            "Algorithmic trading now accounts for 75% of U.S. equity volume.",
            "Hedge funds pivot to AI-driven quant strategies in record numbers.",
            "SEC proposes sub-millisecond reporting requirements for HFT firms.",
        ],
        "social media": [
            "Surgeon General calls for warning labels on social media platforms.",
            "TikTok banned in three more countries over data-privacy fears.",
            "Meta fined 1.2B euros for GDPR violations related to user tracking.",
        ],
        "privacy": [
            "Apple introduces on-device AI processing to protect user privacy.",
            "Major data breach exposes 40 million records from healthcare insurer.",
            "EU courts rule mass surveillance programs violate fundamental rights.",
        ],
        "capitalism": [
            "Wealth inequality reaches historic levels as billionaire count doubles.",
            "Amazon warehouse workers win historic union vote in Alabama.",
            "IMF warns corporate concentration threatens global economic stability.",
        ],
        "elon": [
            "Elon Musk's xAI raises $6B to challenge OpenAI.",
            "Tesla stock surges after record Q4 deliveries.",
            "Neuralink receives FDA approval for expanded human trials.",
        ],
        "finance": [
            "Global bond yields invert again, signaling recession fears.",
            "JPMorgan reports record trading revenue on volatility surge.",
            "Private equity fundraising slows as LPs demand better terms.",
        ],
        "regulation": [
            "EU passes landmark AI Act imposing strict liability on foundation models.",
            "SEC proposes new climate-disclosure rules for public companies.",
            "FTC sues to block major tech merger citing antitrust concerns.",
        ],
        "ev": [
            "EV sales surpass 20% of global auto market for the first time.",
            "Toyota unveils solid-state battery with 900-mile range.",
            "Biden administration expands EV tax-credit eligibility.",
        ],
        "nature": [
            "UN report warns 1 million species face extinction by 2030.",
            "Record wildfires scorch 10 million acres across the western U.S.",
            "Coral reef restoration project shows promising results in Caribbean.",
        ],
    }

    matched = []
    for keyword, items in headlines.items():
        if keyword in query_lower:
            matched.extend(items)

    if not matched:
        matched = headlines["ai"]

    return "\n".join(f"- {h}" for h in matched)


class ContentState(TypedDict):
    bot_id: str
    persona: str
    system_prompt: str
    search_query: str
    search_results: str
    topic: str
    post_content: str


def decide_search(state):
    messages = [
        SystemMessage(content=state["system_prompt"]),
        HumanMessage(content="You are about to create an original social-media post. First, decide what trending topic you want to post about today. Output ONLY a short web-search query (max 8 words) that will fetch relevant recent news. Do NOT output anything else."),
    ]
    response = llm.invoke(messages)
    search_query = response.content.strip().strip('"').strip("'")
    print(f"  [Node 1 - Decide Search] Query: {search_query}")
    return {"search_query": search_query}


def web_search(state):
    results = mock_searxng_search.invoke({"query": state["search_query"]})
    print(f"  [Node 2 - Web Search] Results:\n{results}")
    return {"search_results": results}


def draft_post(state):
    messages = [
        SystemMessage(content=state["system_prompt"]),
        HumanMessage(content=(
            f"Using the following recent news as context:\n\n"
            f"{state['search_results']}\n\n"
            f"Write a highly opinionated social-media post (max 280 characters) "
            f"that reflects your persona. Be bold, provocative, and authentic.\n\n"
            f"Return your answer as a JSON object with EXACTLY these keys:\n"
            f'  "bot_id": your bot id (use the value provided below),\n'
            f'  "topic": a 2-4 word description of the topic,\n'
            f'  "post_content": your 280-char post.\n\n'
            f'Your bot_id is: "{state["bot_id"]}"\n\n'
            f"Output ONLY the JSON object. No markdown, no explanation."
        )),
    ]
    response = llm.invoke(messages)
    raw = response.content.strip()

    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        raw = raw.rsplit("```", 1)[0]
        raw = raw.strip()

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = {
            "bot_id": state["bot_id"],
            "topic": state["search_query"],
            "post_content": raw[:280],
        }

    print(f"  [Node 3 - Draft Post] Generated JSON:\n{json.dumps(parsed, indent=2)}")
    return {
        "topic": parsed.get("topic", ""),
        "post_content": parsed.get("post_content", ""),
    }


builder = StateGraph(ContentState)
builder.add_node("decide_search", decide_search)
builder.add_node("web_search", web_search)
builder.add_node("draft_post", draft_post)
builder.add_edge(START, "decide_search")
builder.add_edge("decide_search", "web_search")
builder.add_edge("web_search", "draft_post")
builder.add_edge("draft_post", END)

content_graph = builder.compile()
print("[Phase 2] LangGraph content engine compiled")


def generate_post(bot_id):
    if bot_id not in BOT_PERSONAS:
        raise ValueError(f"Unknown bot_id: {bot_id}")

    info = BOT_PERSONAS[bot_id]
    initial_state = {
        "bot_id": bot_id,
        "persona": info["persona"],
        "system_prompt": info["system_prompt"],
        "search_query": "",
        "search_results": "",
        "topic": "",
        "post_content": "",
    }

    final_state = content_graph.invoke(initial_state)
    return {
        "bot_id": final_state["bot_id"],
        "topic": final_state["topic"],
        "post_content": final_state["post_content"],
    }


if __name__ == "__main__":
    for bid in BOT_PERSONAS:
        print(f"\nGenerating post for {bid} ({BOT_PERSONAS[bid]['name']})...")
        result = generate_post(bid)
        print(f"\nFinal output:\n{json.dumps(result, indent=2)}")
