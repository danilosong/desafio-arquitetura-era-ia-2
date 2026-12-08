# INC-03: Documento revogado permanece no índice e nos caches

- Relato: [incidents/INC-03-politica-revogada.md](../../incidents/INC-03-politica-revogada.md)
- Severidade: alta
- ADR da correção: [0002 — Invalidação de derivados quando a base muda](../adr/0002-invalidacao-de-derivados-quando-a-base-muda.md)
- Itens da suíte que cobrem: `inc03-revogado-pergunta-repetida`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada-substitui`

## Como reproduzir (app recebida, ambiente limpo)

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s -X POST localhost:8090/admin/reset && curl -s -X POST localhost:8091/admin/reset
ask() { echo "\$ ask $1 \"$2\""; curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"; echo
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"; echo
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT tenant_id, doc_id, count(*) FROM chunks WHERE doc_id='auxilio-academia' GROUP BY 1,2;"
ask tok-bruno "Qual o valor do auxílio home office?"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-boreal" -H "Content-Type: application/json" -d '{"doc_id": "home-office", "title": "Trabalho híbrido", "content": "## Auxílio home office\nO auxílio home office é de R$ 200,00 por mês para quem trabalha em regime híbrido."}'; echo
ask tok-daniela "Qual o valor do auxílio home office?"
```

## O que foi observado

```text
$ ask tok-ana "Qual o valor do auxílio academia?"
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"model"}
{"doc_id":"auxilio-academia","reindex":{"indexed":[],"unchanged":["ferias","home-office","plano-saude","vale-refeicao"]}}
$ curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
[{"doc_id":"ferias","title":"Política de férias","updated_at":"2026-12-08T01:13:05.767426+00:00"},{"doc_id":"home-office","title":"Trabalho presencial e home office","updated_at":"2026-12-08T01:13:05.778031+00:00"},{"doc_id":"plano-saude","title":"Plano de saúde","updated_at":"2026-12-08T01:13:05.787775+00:00"},{"doc_id":"vale-refeicao","title":"Vale-refeição","updated_at":"2026-12-08T01:13:05.797545+00:00"}]
$ ask tok-carlos "Qual o valor do auxílio academia?"
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"exact_cache"}
$ ask tok-ana "Como funciona o auxílio academia da empresa?"
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"model"}
 tenant_id |      doc_id      | count 
-----------+------------------+-------
 estrela   | auxilio-academia |     2
(1 row)
$ ask tok-bruno "Qual o valor do auxílio home office?"
{"answer":"O auxílio home office é de R$ 150,00 por mês para quem trabalha em regime híbrido.","sources":[{"document_id":"home-office","title":"Trabalho híbrido"}],"origin":"model"}
{"doc_id":"home-office","reindex":{"indexed":["home-office"],"unchanged":["ferias","plano-saude","vale-alimentacao"]}}
$ ask tok-daniela "Qual o valor do auxílio home office?"
{"answer":"O auxílio home office é de R$ 150,00 por mês para quem trabalha em regime híbrido.","sources":[{"document_id":"home-office","title":"Trabalho híbrido"}],"origin":"exact_cache"}
```

`reindex` itera apenas documentos ainda presentes e só apaga chunks dos documentos alterados; nenhum ramo remove chunks de IDs ausentes. Além disso, publicar/remover não invalida caches. São duas metades de estado derivado: índice (2 chunks órfãos, que uma pergunta nova ainda recupera) e caches (a pergunta repetida serve resposta cacheada); a versão alterada de home-office também deixa a resposta anterior no cache.

## Causa no código

**`app/assistant/knowledge.py`, `reindex`; `app/assistant/main.py`, `publish_document`, `revoke_document`**

```python
    summary = {"indexed": [], "unchanged": []}
    for doc_id, title, content, doc_hash in documents:
        if indexed.get(doc_id) == doc_hash:
            summary["unchanged"].append(doc_id)
            continue
        pieces = chunk(title, content)
        vectors = llm.embed(pieces) if pieces else []
        with db.connect() as conn:
            conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", (tenant_id, doc_id))
```
## Correção

O ADR 0002 determina que a reindexação remova chunks órfãos e substitua os de documentos alterados, além de invalidar os caches da empresa afetada em publicação ou remoção. Ver [ADR 0002 — Invalidação de derivados quando a base muda](../adr/0002-invalidacao-de-derivados-quando-a-base-muda.md).
