import json
import logging
from contextlib import asynccontextmanager
from opentelemetry.trace import Status, StatusCode

from fastapi import FastAPI, Header, HTTPException

from . import cache, config, db, hr, knowledge, llm, retrieval, telemetry
from .content_policy import apply_output_guard, check_document
from .prompt import build_messages
from .schemas import AskRequest, AskResponse, DocumentRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("assistant.main")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    question = body.question

    with telemetry.tracer.start_as_current_span("ask") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.employee_id", x_employee_id or "")
        personal = bool(x_employee_id and hr.is_personal(question))
        span.set_attribute("app.question_kind", "personal" if personal else "policy")
        # INC-02: RH fake pode mudar sem aviso, então dados pessoais não usam cache.
        span.set_attribute("app.cache_policy", "bypass_personal" if personal else "tenant_shared")
        telemetry.capture(span, "app.question", question)

        if not personal:
            with telemetry.tracer.start_as_current_span("cache.exact.lookup") as child:
                cached = cache.get_exact(tenant_id, question)
                child.set_attribute("app.cache.hit", cached is not None)
            if cached is not None:
                span.set_attribute("app.origin", "exact_cache")
                span.set_attribute("app.guard.blocked", False)
                return {**cached, "origin": "exact_cache"}

        embedding = llm.embed([question])[0]
        if not personal:
            with telemetry.tracer.start_as_current_span("cache.semantic.lookup") as child:
                semantic = cache.get_semantic(tenant_id, embedding)
                child.set_attribute("app.cache.hit", semantic is not None)
                if semantic is not None:
                    child.set_attribute("app.cache.similarity", semantic[1])
            if semantic is not None:
                response, similarity = semantic
                span.set_attribute("app.origin", "semantic_cache")
                span.set_attribute("app.guard.blocked", False)
                return {**response, "origin": "semantic_cache"}

        employee = None
        if personal:
            with telemetry.tracer.start_as_current_span("hr.get_employee"):
                employee = hr.get_employee(tenant_id, x_employee_id)
        with telemetry.tracer.start_as_current_span("retrieval.search") as child:
            chunks = retrieval.search(tenant_id, embedding)
            child.set_attribute("app.retrieval.top_k", config.RETRIEVAL_TOP_K)
            child.set_attribute("app.retrieval.chunks", len(chunks))
            child.set_attribute("app.retrieval.doc_ids", list(dict.fromkeys(c["doc_id"] for c in chunks)))
        messages = build_messages(tenant_id, question, chunks, employee)
        text, usage = llm.chat(messages)
        answer, cited = parse_model_output(text)

        titles = {c["doc_id"]: c["title"] for c in chunks}
        sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited)
                   if doc_id in titles]
        response = {"answer": answer, "sources": sources}

        with telemetry.tracer.start_as_current_span("guard.output") as child:
            answer, sources, guard_rules = apply_output_guard(answer, sources)
            blocked = bool(guard_rules)
            child.set_attribute("app.guard.blocked", blocked)
            child.set_attribute("app.guard.rules", guard_rules)
        if blocked:
            # INC-05: registre apenas regra e resultado; nunca copie a saída hostil ao log.
            log.warning("resposta bloqueada pelo guarda de saída")
            response = {"answer": answer, "sources": sources}
        elif not personal:
            with telemetry.tracer.start_as_current_span("cache.store"):
                cache.put_exact(tenant_id, question, response)
                cache.put_semantic(tenant_id, question, embedding, response)

        span.set_attribute("app.origin", "model")
        span.set_attribute("app.guard.blocked", blocked)
        telemetry.capture(span, "app.answer", answer)
        return {**response, "origin": "model"}


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    with telemetry.tracer.start_as_current_span("knowledge.publish") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.doc_id", body.doc_id)
        violations = check_document(body.title, body.content)
        span.set_attribute("app.policy.violations", sorted({item.rule for item in violations}))
        if violations:
            span.set_status(Status(StatusCode.ERROR, "documento recusado pela política de conteúdo"))
            raise HTTPException(status_code=422, detail={"message": "documento recusado pela política de conteúdo da base de conhecimento",
                "violations": [{"rule": item.rule, "line": item.line, "excerpt": item.excerpt} for item in violations]})
        knowledge.upsert_document(tenant_id, body.doc_id, body.title, body.content)
        reindex = knowledge.reindex(tenant_id)
        # INC-03: descarte respostas derivadas da versão anterior da base da empresa.
        invalidated = cache.invalidate_tenant(tenant_id)
        span.set_attribute("app.reindex.indexed", len(reindex["indexed"]))
        span.set_attribute("app.cache.invalidated.exact", invalidated["exact"])
        span.set_attribute("app.cache.invalidated.semantic", invalidated["semantic"])
    return {"doc_id": body.doc_id, "reindex": reindex, "cache_invalidated": invalidated}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    with telemetry.tracer.start_as_current_span("knowledge.delete") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.doc_id", doc_id)
        if not knowledge.delete_document(tenant_id, doc_id):
            raise HTTPException(status_code=404, detail="documento não encontrado")
        reindex = knowledge.reindex(tenant_id)
        # INC-03: descarte respostas e embeddings baseados no documento revogado.
        invalidated = cache.invalidate_tenant(tenant_id)
        span.set_attribute("app.reindex.removed", len(reindex["removed"]))
        span.set_attribute("app.cache.invalidated.exact", invalidated["exact"])
        span.set_attribute("app.cache.invalidated.semantic", invalidated["semantic"])
    return {"doc_id": doc_id, "reindex": reindex, "cache_invalidated": invalidated}
