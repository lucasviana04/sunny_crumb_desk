"""BLOCK 4: RAG over the bakery documents (data/docs/*.md).

Tiny TF-IDF retrieval with no dependencies. Each '## Heading' section is one chunk, and its
source label (for example 'policies.md#refunds') is what the agent must cite.
"""
import math
import re
from collections import Counter
from pathlib import Path

from . import config

STOP = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "do", "does", "we", "you",
    "it", "at", "by", "be", "can", "how", "what", "when", "our", "my", "with", "this", "that", "if",
}


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def tokenize(text: str) -> list:
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


def _slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")


class DocIndex:
    def __init__(self, docs_dir=None):
        self.chunks = []
        for path in sorted(Path(docs_dir or config.DOCS_DIR).glob("*.md")):
            self._load_file(path)
        self.df = Counter()
        for chunk in self.chunks:
            self.df.update(set(chunk["tokens"]))

    def _load_file(self, path: Path) -> None:
        heading, lines = "top", []

        def flush():
            body = " ".join(lines).strip()
            if body:
                text = f"{heading}: {body}" if heading != "top" else body
                self.chunks.append({
                    "source": f"{path.name}#{_slug(heading)}",
                    "text": text,
                    "tokens": tokenize(text),
                })

        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                flush()
                heading, lines = line[3:].strip(), []
            elif line.startswith("# "):
                continue  # the document title is not a chunk
            elif line.strip():
                lines.append(line.strip())
        flush()

    def search(self, query: str, k: int = None) -> list:
        k = k or config.RAG_TOP_K
        q_tokens = set(tokenize(query))
        n = max(len(self.chunks), 1)
        scored = []
        for chunk in self.chunks:
            tf = Counter(chunk["tokens"])
            score = sum(tf[t] * math.log(1 + n / self.df[t]) for t in q_tokens if t in tf)
            if score > 0:
                scored.append((score / math.sqrt(len(chunk["tokens"]) or 1), chunk))
        scored.sort(key=lambda s: s[0], reverse=True)
        return [
            {"source": c["source"], "text": c["text"][:600], "score": round(s, 3)}
            for s, c in scored[:k]
        ]
