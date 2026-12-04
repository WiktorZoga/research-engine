# Adapted from frenzymath/Pharos@745be0711209c779231a1895a0724b3f6db38634
# pharos/integrations/matlas.py. Copyright 2026 FrenzyMath. Apache-2.0.
"""Matlas theorem retrieval with the upstream result and failure envelopes."""

import http.client
import json

from .literature import fetch

_HOST = "leansearch.net"
_PATH = "/thm/search"
_URL = f"https://{_HOST}{_PATH}"
_TASK = (
    "Given a math statement, retrieve useful references, such as theorems, "
    "lemmas, and definitions, that are useful for solving the given problem."
)
RESULT_FIELDS = ("title", "theorem", "arxiv_id", "theorem_id")


def search(query, stop, num_results=5):
    q = query.strip()
    envelope = {"query": q, "count": 0, "results": [], "endpoint": _URL}
    if not q:
        return {**envelope, "error": "empty query"}
    n = min(max(num_results, 1), 10)
    payload = json.dumps({"query": q, "task": _TASK, "num_results": n}).encode()
    try:
        data = json.loads(fetch(_HOST, _PATH, 256_000, stop, payload=payload))
    except (OSError, ValueError, http.client.HTTPException) as error:
        return {**envelope, "error": f"{type(error).__name__}: {error}"}
    if not isinstance(data, list):
        return {**envelope, "error": f"theorem endpoint must return a JSON list, got {type(data).__name__}"}
    results = [{field: str(item.get(field, ""))[:4000] for field in RESULT_FIELDS}
               for item in data[:n] if isinstance(item, dict)]
    return {**envelope, "count": len(results), "results": results}
