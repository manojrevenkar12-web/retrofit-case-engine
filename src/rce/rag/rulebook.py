"""Answers about rules only from the rule book, with the passage cited, or says it cannot answer.

Retrieval is BM25 over the passages in config/rulebook (English, with a small German-to-English
glossary so German questions find the same passages). The answer is the passage itself: nothing is
generated that the passage does not say.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import cache
from typing import Any

from rce.core.rng import rng
from rce.core.settings import CONFIG, load_yaml

GLOSSARY = {
    "heizung": "heating",
    "heizungen": "heating",
    "regel": "rule",
    "prozent": "percent",
    "neue": "new",
    "gasheizungen": "gas heating",
    "gasheizung": "gas heating",
    "anteil": "share",
    "bio": "climate-neutral fuel",
    "modernisierungskosten": "modernisation costs",
    "jahresmiete": "annual rent",
    "umlegen": "rent increase",
    "miete": "rent",
    "co2-preis": "co2 price",
    "pro": "per",
    "quadratmeter": "square metre",
    "zahlt": "pays",
    "förderfähige": "eligible",
    "kosten": "costs",
    "dämmung": "insulation",
    "wohneinheit": "flat",
    "erste": "first",
    "gemeinden": "municipalities",
    "wärmeplan": "heat plan",
    "kleinere": "smaller",
    "vorlegen": "publish",
    "gebäuden": "buildings",
    "über": "more than",
    "grundsteuer": "property tax",
}
STOP = set(
    [
        "a",
        "an",
        "the",
        "of",
        "for",
        "to",
        "in",
        "is",
        "are",
        "and",
        "or",
        "do",
        "does",
        "i",
        "my",
        "me",
        "what",
        "which",
        "how",
        "by",
        "with",
        "on",
        "from",
        "at",
        "be",
        "can",
        "still",
        "it",
        "its",
        "this",
        "that",
        "has",
        "have",
        "there",
        "when",
        "who",
        "much",
        "many",
        "get",
        "any",
        "if",
        "will",
        "must",
        "need",
        "wie",
        "hoch",
        "ist",
        "der",
        "die",
        "das",
        "für",
        "ab",
        "noch",
        "bis",
        "wann",
        "müssen",
        "darf",
        "ich",
        "auf",
        "von",
        "mit",
        "bei",
        "zu",
        "wer",
        "viel",
        "gilt",
        "welche",
    ]
)


def stem(w: str) -> str:
    for suf, rep in (("ies", "y"), ("ised", "is"), ("ized", "is"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)] + rep
    return w


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-zäöüß0-9]+", text.lower())
    out: list[str] = []
    for w in words:
        out += GLOSSARY.get(w, w).split()
    return [stem(w) for w in out if w not in STOP]


@dataclass
class Passage:
    id: str
    text: str
    source: str


@cache
def passages() -> list[Passage]:
    raw = (CONFIG / "rulebook" / "rules.md").read_text()
    out = []
    for block in raw.split("\n## ")[1:]:
        head, *body = block.strip().split("\n")
        text = " ".join(line for line in body if not line.startswith("Source:")).strip()
        src = next((line[len("Source: ") :] for line in body if line.startswith("Source:")), "")
        out.append(Passage(head.strip(), text, src))
    return out


class Index:
    def __init__(self, k1: float = 1.4, b: float = 0.75) -> None:
        self.ps = passages()
        self.docs = [tokens(p.id.replace("-", " ") + " " + p.text) for p in self.ps]
        self.avg = sum(len(d) for d in self.docs) / len(self.docs)
        self.df = Counter(w for d in self.docs for w in set(d))
        self.k1, self.b = k1, b

    def search(self, q: str, k: int = 3) -> list[tuple[Passage, float]]:
        return [(p, s) for p, s, _ in self.search_cov(q, k)]

    def search_cov(self, q: str, k: int = 3) -> list[tuple[Passage, float, float]]:
        """Passages with their BM25 score and the share of the question's words they contain."""
        qt = tokens(q)
        qset = set(qt)
        n = len(self.docs)
        scores = []
        for p, d in zip(self.ps, self.docs, strict=True):
            tf = Counter(d)
            s = 0.0
            for w in qt:
                if w not in tf:
                    continue
                idf = math.log(1 + (n - self.df[w] + 0.5) / (self.df[w] + 0.5))
                s += idf * tf[w] * (self.k1 + 1) / (tf[w] + self.k1 * (1 - self.b + self.b * len(d) / self.avg))
            cov = len(qset & set(d)) / max(len(qset), 1)
            scores.append((p, s, cov))
        return sorted(scores, key=lambda x: -x[1])[:k]


def answer(index: Index, q: str, threshold: float, min_coverage: float = 0.0) -> dict[str, Any]:
    top, score, cov = index.search_cov(q)[0]
    if score < threshold or cov < min_coverage:
        return {"answer": None, "cited": None, "score": score, "text": "The rule book does not cover this. Ask the planning team."}
    return {"answer": top.text, "cited": top.id, "score": score, "source": top.source, "text": f"{top.text} [{top.id}]"}


def evaluate(seed: int, split: str = "questions") -> dict[str, dict[str, int]]:
    cfg = load_yaml("rag_questions.yaml")
    idx = Index()
    changed = set(cfg["changed"])
    out = {
        d: {"right": 0, "wrong": 0, "refused_right": 0, "refused_wrong": 0} for d in ("model_memory", "rule_book", "rule_book_no_threshold")
    }
    for i, item in enumerate(cfg[split]):
        exp = item["a"]
        g = rng(seed, "memory", split, i)
        # a model answering from memory: knows stable rules, misses the 2026 changes, answers everything
        if exp == "none":
            out["model_memory"]["wrong" if g.random() < 0.9 else "refused_right"] += 1
        else:
            ok = g.random() < (0.15 if exp in changed else 0.9)
            out["model_memory"]["right" if ok else "wrong"] += 1
        for name, th, cov in (("rule_book", float(cfg["threshold"]), float(cfg["min_coverage"])), ("rule_book_no_threshold", -1.0, 0.0)):
            a = answer(idx, item["q"], th, cov)
            if a["cited"] is None:
                out[name]["refused_right" if exp == "none" else "refused_wrong"] += 1
            else:
                out[name]["right" if a["cited"] == exp else "wrong"] += 1
    return out
