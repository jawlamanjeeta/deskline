"""Manage and retrieve published business knowledge."""

import re
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import text

from apps.backend.accounts import Account, engine_for
from apps.backend.appointment_api import Tenant
from apps.backend.appointments import business_for_account
from apps.backend.voice_scope import HEADER

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])
MAX_FILE_BYTES = 128 * 1024


class FAQ(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1400)]


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=180)]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_FILE_BYTES)]


async def workspace_business(conn, account):
    business = await business_for_account(conn, account.id)
    if business is None:
        raise HTTPException(403, "Set up your business first.")
    return business.id


def document_chunks(content: str):
    content = re.sub(r"\s+", " ", content).strip()
    start = 0
    while start < len(content):
        end = min(start + 1100, len(content))
        if end < len(content):
            boundary = content.rfind(" ", start + 850, end)
            if boundary != -1:
                end = boundary
        yield content[start:end].strip()
        if end == len(content):
            break
        start = end - 120
        boundary = content.find(" ", start, end)
        if boundary != -1:
            start = boundary + 1


async def index_chunks(conn, business_id, source_id, title, chunks):
    await conn.execute(text("""
        INSERT INTO knowledge_chunks (source_id, business_id, position, content, terms)
        VALUES (:source, :business, :position, :content,
            setweight(to_tsvector('english', :title), 'A') || setweight(to_tsvector('english', :content), 'B'))
    """), [{"source": source_id, "business": business_id, "position": index, "title": title, "content": chunk}
           for index, chunk in enumerate(chunks)])


async def create_source(conn, business_id, kind, title, chunks):
    source_id = uuid4()
    await conn.execute(text("""
        INSERT INTO knowledge_sources (id, business_id, kind, title) VALUES (:id, :business, :kind, :title)
    """), {"id": source_id, "business": business_id, "kind": kind, "title": title})
    await index_chunks(conn, business_id, source_id, title, chunks)
    return {"id": source_id}


@router.get("")
async def list_sources(request: Request, response: Response, account: Account):
    response.headers["Cache-Control"] = "no-store"
    async with engine_for(request).connect() as conn:
        business_id = await workspace_business(conn, account)
        rows = await conn.execute(text("""
            SELECT s.id, s.kind, s.title, s.updated_at, c.content AS answer
            FROM knowledge_sources s LEFT JOIN knowledge_chunks c
              ON c.source_id=s.id AND c.position=0 AND s.kind='faq'
            WHERE s.business_id=:business ORDER BY s.updated_at DESC, s.id DESC
        """), {"business": business_id})
        return {"sources": [dict(row) for row in rows.mappings()]}


@router.post("/faqs", status_code=201)
async def create_faq(faq: FAQ, request: Request, account: Account):
    if "\0" in faq.question or "\0" in faq.answer:
        raise HTTPException(422, "Enter a text question and answer.")
    async with engine_for(request).begin() as conn:
        return await create_source(conn, await workspace_business(conn, account), "faq", faq.question, [faq.answer])


@router.put("/faqs/{source_id}", status_code=204)
async def update_faq(source_id: UUID, faq: FAQ, request: Request, account: Account):
    if "\0" in faq.question or "\0" in faq.answer:
        raise HTTPException(422, "Enter a text question and answer.")
    async with engine_for(request).begin() as conn:
        business_id = await workspace_business(conn, account)
        updated = await conn.execute(text("""
            UPDATE knowledge_sources SET title=:title, updated_at=now()
            WHERE id=:id AND business_id=:business AND kind='faq' RETURNING id
        """), {"title": faq.question, "id": source_id, "business": business_id})
        if updated.scalar_one_or_none() is None:
            raise HTTPException(404, "FAQ was not found.")
        await conn.execute(text("DELETE FROM knowledge_chunks WHERE source_id=:id"), {"id": source_id})
        await index_chunks(conn, business_id, source_id, faq.question, [faq.answer])


@router.post("/documents", status_code=201)
async def upload_document(document: Document, request: Request, account: Account):
    if not re.fullmatch(r"[^/\\\x00-\x1f]+\.(?:txt|md)", document.filename, re.IGNORECASE):
        raise HTTPException(422, "Upload a UTF-8 .txt or .md file.")
    if "\0" in document.content or len(document.content.encode("utf-8")) > MAX_FILE_BYTES:
        raise HTTPException(422, "Upload a text document up to 128 KB.")
    async with engine_for(request).begin() as conn:
        return await create_source(conn, await workspace_business(conn, account), "document", document.filename,
                                   document_chunks(document.content))


@router.delete("/sources/{source_id}", status_code=204)
async def delete_source(source_id: UUID, request: Request, account: Account):
    async with engine_for(request).begin() as conn:
        result = await conn.execute(text("""
            DELETE FROM knowledge_sources WHERE id=:id AND business_id=:business RETURNING id
        """), {"id": source_id, "business": await workspace_business(conn, account)})
        if result.scalar_one_or_none() is None:
            raise HTTPException(404, "Knowledge source was not found.")


@router.get("/search")
async def search_knowledge(request: Request, response: Response, tenant: Tenant,
                           q: Annotated[str, Query(min_length=1, max_length=180)]):
    if HEADER not in request.headers:
        raise HTTPException(401, "Workspace voice scope is required.")
    if "\0" in q:
        raise HTTPException(422, "Use text search keywords.")
    response.headers["Cache-Control"] = "no-store"
    conn, business = tenant
    rows = await conn.execute(text("""
        WITH query AS (
            SELECT CAST(string_agg(quote_literal(term), ' | ') AS tsquery) AS terms
            FROM unnest(tsvector_to_array(to_tsvector('english', :query))) AS term
        )
        SELECT s.kind, s.title, c.content
        FROM knowledge_chunks c JOIN knowledge_sources s ON s.id=c.source_id
        CROSS JOIN query
        WHERE c.business_id=:business AND c.terms @@ query.terms
        ORDER BY ts_rank(c.terms, query.terms, 32) DESC, s.id, c.position LIMIT 4
    """), {"query": q, "business": business.id})
    return {"matches": [dict(row) for row in rows.mappings()]}
