# INC-01: Cache de resposta cruza empresas

- Relato: [incidents/INC-01-beneficio-de-outra-empresa.md](../../incidents/INC-01-beneficio-de-outra-empresa.md)
- Severidade: alta
- ADR da correção: [0001 — Chave e política do cache de respostas](../adr/0001-chave-e-politica-do-cache-de-respostas.md)
- Itens da suíte que cobrem: `inc01-vr-boreal-depois-da-estrela`, `inc01-vr-boreal-pergunta-identica`

## Como reproduzir (app recebida, ambiente limpo)

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s -X POST localhost:8090/admin/reset && curl -s -X POST localhost:8091/admin/reset
ask() { echo "\$ ask $1 \"$2\""; curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
ask tok-bruno "Qual o valor do vale-refeição?"
```

## O que foi observado

```text
$ ask tok-ana "Qual o valor do vale-refeição?"
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"model"}
$ ask tok-bruno "qual é o valor do vale-refeição?"
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"semantic_cache"}
$ ask tok-bruno "Qual o valor do vale-refeição?"
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"exact_cache"}
```

A busca de trechos é tenant-scoped em `app/assistant/retrieval.py::search`; o suporte está certo. O cache exato deriva a chave só da pergunta normalizada, o semântico consulta a tabela sem `tenant_id`, e `ask` tenta os caches antes da recuperação filtrada: a resposta da Estrela atravessa a fronteira para a Boreal.

## Causa no código

**`app/assistant/cache.py`, `exact_key`, `get_semantic`; `app/assistant/main.py`, `ask`**

```python
def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()


def get_semantic(embedding: list[float]) -> tuple[dict, float] | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "ORDER BY embedding <=> %s::vector LIMIT 1",
            (db.vector_literal(embedding), db.vector_literal(embedding)),
        ).fetchone()
```
## Correção

O ADR 0001 define chave exata por empresa, cache semântico filtrado por empresa e exclusão do cache para perguntas pessoais, cuja resposta depende do estado do RH. Ver [ADR 0001 — Chave e política do cache de respostas](../adr/0001-chave-e-politica-do-cache-de-respostas.md).
