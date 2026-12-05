"""Find and read the documents the user added."""
from __future__ import annotations

import json

from ..store import search_words
from .base import READS, Tool, ToolError, schema


def _search(args, ctx):
    query = (args.get("query") or "").strip()
    documents = ctx.store.list_documents()
    if not documents:
        return "No documents on file."
    if not query:
        return json.dumps([{"document_id": d["id"], "name": d["name"]} for d in documents])
    hits = ctx.store.search_documents(query)
    if not hits:
        return "No passage has any of those words. Try other words, or an empty query to list documents."
    found, asked = hits[0]["words_found"], len(search_words(query))
    note = "" if found == asked else "No passage has all of those words. These have the most of them, %d of %d:\n" % (found, asked)
    return note + json.dumps(hits, indent=1)


def _read(args, ctx):
    document = ctx.store.get_document(args.get("document_id") or "")
    if document is None:
        raise ToolError("No document with that id.")
    return document["name"] + "\n\n" + document["content"]


SEARCH_DOCUMENTS = Tool(
    name="search_documents",
    description="Find the passages in the user's added documents that have the most of the query's words. An empty query lists the documents.",
    parameters=schema({"query": {"type": "string"}}, ["query"]),
    kind=READS,
    run=_search,
    source=lambda args, ctx: "documents, for: " + args["query"] if args["query"].strip() else "the list of documents",
)

READ_DOCUMENT = Tool(
    name="read_document",
    description="Read one added document in full, by the document_id from search_documents.",
    parameters=schema({"document_id": {"type": "string"}}, ["document_id"]),
    kind=READS,
    run=_read,
    source=lambda args, ctx: ctx.store.get_document(args["document_id"])["name"],
)
