"""Retrieval over evidence the viewer has already reached.

Callers filter to the viewer's cutoff first; nothing here ever sees later play.
"""
import logging
import math
import os
import re

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

LOG = logging.getLogger("matchthread.rag")
EMBED_MODEL = "gemini-embedding-001"
_VECTORS = {}


def tokens(text):
    return [x for x in re.findall(r"[a-z0-9]+", text.lower()) if x not in ENGLISH_STOP_WORDS]


def rank(query, records, method="tfidf", limit=3):
    """Statistical (TF-IDF cosine) or keyword-overlap ranking, with a minimum score."""
    if not records or not tokens(query):
        return []
    texts = [r.get("search", r["text"]) for r in records]
    if method == "keyword":
        words = set(tokens(query))
        scores = [len(words.intersection(tokens(t))) / len(words) for t in texts]
    else:
        vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
        matrix = vectorizer.fit_transform(texts)
        scores = linear_kernel(vectorizer.transform([query]), matrix)[0]
    order = sorted(range(len(records)), key=lambda i: -scores[i])
    return [records[i] for i in order if scores[i] >= 0.075][:limit]


def _embed(texts, task):
    """Embed texts, caching each one on its own so no record influences another."""
    missing = list(dict.fromkeys(t for t in texts if (task, t) not in _VECTORS))
    if missing:
        from google import genai
        from google.genai import types
        client = genai.Client(http_options=types.HttpOptions(
            timeout=10000, retry_options=types.HttpRetryOptions(attempts=1)))
        for start in range(0, len(missing), 100):
            batch = missing[start:start + 100]
            reply = client.models.embed_content(
                model=EMBED_MODEL, contents=batch,
                config=types.EmbedContentConfig(task_type=task, output_dimensionality=768))
            for text, item in zip(batch, reply.embeddings):
                norm = math.sqrt(sum(v * v for v in item.values)) or 1.0
                if len(_VECTORS) > 5000:
                    _VECTORS.clear()
                _VECTORS[(task, text)] = [v / norm for v in item.values]
    return [_VECTORS[(task, t)] for t in texts]


def semantic(query, records, limit=3):
    docs = _embed([r.get("search", r["text"]) for r in records], "RETRIEVAL_DOCUMENT")
    wanted = _embed([query], "RETRIEVAL_QUERY")[0]
    scores = [sum(a * b for a, b in zip(wanted, doc)) for doc in docs]
    return [records[i] for i in sorted(range(len(records)), key=lambda i: -scores[i])][:limit]


def hybrid(query, records, limit=4):
    """Reciprocal-rank fusion of embeddings and TF-IDF. Returns (records, method used)."""
    if not records:
        return [], "none"
    lexical = rank(query, records, limit=8)
    if not os.environ.get("GEMINI_API_KEY"):
        return lexical[:limit], "TF-IDF"
    try:
        meaning = semantic(query, records, limit=8)
    except Exception as exc:
        LOG.warning("embedding_fallback reason=%s", type(exc).__name__)
        return lexical[:limit], "TF-IDF"
    scores, found = {}, {}
    for results in (meaning, lexical):
        for place, record in enumerate(results):
            scores[record["id"]] = scores.get(record["id"], 0) + 1 / (10 + place)
            found[record["id"]] = record
    return [found[i] for i in sorted(scores, key=lambda i: -scores[i])][:limit], "embeddings + TF-IDF"
