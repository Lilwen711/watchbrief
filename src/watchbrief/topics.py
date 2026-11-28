"""Topic grouping for the brief: deterministic, keyword-based, no model.

An item is matched against the topic rules in order; the first match wins.
If no keyword matches, the item falls back to its source's home topic, and
finally to "General tech". The rules are deliberately boring — a reader can
predict where an item lands by reading this file. No fetched text is ever
sent anywhere; classification runs on the title + summary the agent already
holds.
"""
from __future__ import annotations

from .fetch import Item

# (topic, keywords). Checked in order; first match wins.
TOPIC_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Agents & LLM tooling", (
        "agent", "llm", "language model", "prompt", "chatbot", "copilot",
        "rag", "retrieval-augmented", "mcp", "langchain", "openai",
        "anthropic", "Muse", "tool use", "function call",
    )),
    ("AI research", (
        "arxiv", "paper", "preprint", "benchmark", "dataset", "training",
        "transformer", "neural", "fine-tun", "evaluation", "reasoning",
        "multimodal", "diffusion",
    )),
    ("Open-source releases", (
        "release", "version", "changelog", "v1.", "v2.", "v0.",
    )),
    ("Developer tools", (
        "cli", "sdk", "api", "framework", "library", "vscode", "docker",
        "kubernetes", "rust", "python", "typescript", "github", "git",
        "database", "compiler",
    )),
    ("Products & startups", (
        "launch", "startup", "funding", "saas", "product hunt", "y combinator",
    )),
)

# Home topic per source, used when no keyword matches.
SOURCE_HOME_TOPIC = {
    "arxiv_cs_ai": "AI research",
    "arxiv_cs_cl": "AI research",
    "github_releases_langchain": "Open-source releases",
    "github_releases_openai_python": "Open-source releases",
    "producthunt": "Products & startups",
    "hackernews": "General tech",
    "github_trending": "Developer tools",
}

FALLBACK_TOPIC = "General tech"


def classify(item: Item) -> str:
    """Return the topic for one item."""
    text = f"{item.title}\n{item.summary}".lower()
    for topic, keywords in TOPIC_RULES:
        if any(kw in text for kw in keywords):
            return topic
    return SOURCE_HOME_TOPIC.get(item.source, FALLBACK_TOPIC)


def group_by_topic(items: list[Item]) -> list[tuple[str, list[Item]]]:
    """Group items by topic, in first-seen order; topics keep item order."""
    order: list[str] = []
    groups: dict[str, list[Item]] = {}
    for item in items:
        topic = classify(item)
        if topic not in groups:
            groups[topic] = []
            order.append(topic)
        groups[topic].append(item)
    return [(topic, groups[topic]) for topic in order]
