"""Gemini embedding client (gemini-embedding-001, 768-dim) via stdlib HTTP.

text-embedding-004 was shut down on Jan 14, 2026; gemini-embedding-001 is its
stable drop-in replacement supporting outputDimensionality=768.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Sequence

from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIM = 768
API_BASE = "https://generativelanguage.googleapis.com/v1beta"


class EmbeddingError(RuntimeError):
    """Raised on missing key, network timeout, quota (429), or API failure."""


def _api_key() -> str:
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        raise EmbeddingError("GEMINI_API_KEY is not configured")
    return key


def embed_text(
    text: str,
    *,
    task_type: str = "RETRIEVAL_QUERY",
    dimensions: int = EMBEDDING_DIM,
    model: str = EMBEDDING_MODEL,
    timeout: float = 8.0,
) -> list[float]:
    """Embed a single text string into a normalized float vector."""
    key = _api_key()
    url = f"{API_BASE}/models/{model}:embedContent?key={key}"
    payload = {
        "model": f"models/{model}",
        "content": {"parts": [{"text": text}]},
        "taskType": task_type,
        "outputDimensionality": dimensions,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        values = data["embedding"]["values"]
        if len(values) != dimensions:
            raise EmbeddingError(f"Expected {dimensions}-dim embedding, got {len(values)}")
        return [float(x) for x in values]
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")[:300]
        raise EmbeddingError(f"Gemini embed HTTP {exc.code}: {body}") from exc
    except EmbeddingError:
        raise
    except Exception as exc:
        raise EmbeddingError(f"Gemini embed failed: {exc}") from exc


def embed_batch(
    texts: Sequence[str],
    *,
    task_type: str = "RETRIEVAL_DOCUMENT",
    dimensions: int = EMBEDDING_DIM,
    model: str = EMBEDDING_MODEL,
    batch_size: int = 50,
    timeout: float = 20.0,
) -> list[list[float]]:
    """Embed multiple texts in batches via Gemini batchEmbedContents."""
    if not texts:
        return []
    key = _api_key()
    url = f"{API_BASE}/models/{model}:batchEmbedContents?key={key}"
    out: list[list[float]] = []

    for start in range(0, len(texts), batch_size):
        chunk = texts[start : start + batch_size]
        payload = {
            "requests": [
                {
                    "model": f"models/{model}",
                    "content": {"parts": [{"text": t}]},
                    "taskType": task_type,
                    "outputDimensionality": dimensions,
                }
                for t in chunk
            ]
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            embeddings = data.get("embeddings") or []
            if len(embeddings) != len(chunk):
                raise EmbeddingError(f"Expected {len(chunk)} embeddings, got {len(embeddings)}")
            for emb in embeddings:
                vals = emb["values"]
                if len(vals) != dimensions:
                    raise EmbeddingError(f"Expected {dimensions}-dim embedding, got {len(vals)}")
                out.append([float(x) for x in vals])
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")[:300]
            raise EmbeddingError(f"Gemini batchEmbed HTTP {exc.code}: {body}") from exc
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError(f"Gemini batchEmbed failed: {exc}") from exc

    return out
