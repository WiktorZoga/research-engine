"""Validated literature gateway for the interactive team."""
from xml.etree.ElementTree import ParseError

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from . import literature, matlas, openalex
from .store import encode


def fields(properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def text(limit):
    return {"type": "string", "minLength": 1, "maxLength": limit}


KEY = {"type": "string", "pattern": "^[a-f0-9]{64}$"}
OFFSET = {"type": "integer", "minimum": 0}
SCHEMAS = {
    "literature": fields({"query": text(500)}),
    "article": fields({"id": text(35), "offset": OFFSET}),
    "article_pdf": fields({"id": text(35), "offset": OFFSET}),
    "theorem_search": fields({"query": text(2000)}),
    "citations": fields({"id": text(240), "relation": {"enum": ["references", "citing", "related"]}}),
}
SWITCH = {"literature": "literature", "article": "literature", "article_pdf": "literature",
          "theorem_search": "matlas", "citations": "openalex"}


def public_query(name, query, policy):
    return bool((name == "literature" and literature.ARXIV_ID.fullmatch(query.removeprefix("id:")))
                or policy.get("public_research") or query in policy.get("public_queries", []))


def page(value, offset):
    payload = encode(value).decode()
    end = offset + 8000
    return {"text": payload[offset:end], "next": end if end < len(payload) else None}


def cached_article(state, identifier, format):
    return next((item["article"] for item in reversed(state.memory)
                 if item.get("article", {}).get("id") == identifier
                 and item["article"].get("format", "html") == format), None)


def execute(state, policy, name, args, stop):
    effects = []
    if not policy.get(SWITCH[name], False):
        return {"error": "Action is not authorized"}, effects
    try:
        Draft202012Validator(SCHEMAS[name]).validate(args)
        if name in {"literature", "theorem_search"} and not public_query(name, args["query"], policy):
            return {"error": "Query is outside the project's approved public search scope"}, []
        if name == "literature":
            records = literature.search(args["query"], stop)
            effects = [{"kind": "memory", "goal": "", "category": "literature",
                        "text": record["title"], "source": record} for record in records]
            return {"citations": records}, effects
        if name == "theorem_search":
            result = matlas.search(args["query"], stop)
            effects = [{"kind": "memory", "goal": "", "category": "literature_lead",
                        "text": hit.get("title") or hit["arxiv_id"], "lead": hit}
                       for hit in result.get("results", []) if literature.ARXIV_ID.fullmatch(hit.get("arxiv_id", ""))]
            return result, effects
        if name == "citations":
            result = openalex.citations(args["id"], args["relation"], stop)
            effects = [{"kind": "memory", "goal": "", "category": "literature",
                        "text": record["title"] or record["id"], "source": record}
                       for record in [result["work"], *result["citations"]]]
            effects.append({"kind": "memory", "goal": "", "category": "literature",
                            "text": f"{result['relation']} for {result['work']['title']}",
                            "citation_graph": result})
            return result, effects
        if name in {"article", "article_pdf"}:
            wanted_format = "pdf" if name == "article_pdf" else "html"
            material = cached_article(state, args["id"], wanted_format)
            if material is None:
                fetch_article = literature.article_pdf if name == "article_pdf" else literature.article
                material = fetch_article(args["id"], stop)
                effects = [{"kind": "memory", "goal": "", "category": "article",
                            "text": material["id"], "article": material}]
            source = {key: material[key] for key in ("id", "url", "source_sha256", "format", "truncated")
                      if key in material}
            return {**page(material, args["offset"]), "source": source}, effects
    except literature.Unavailable as error:
        return {"error": str(error), "status": "unavailable"}, []
    except (ValueError, KeyError, TypeError, StopIteration, ValidationError, OSError, RuntimeError, ParseError):
        return {"error": "Invalid input or tool unavailable"}, []
