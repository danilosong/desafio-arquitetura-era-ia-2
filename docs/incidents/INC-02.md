# INC-02: Cache pessoal compartilha e mantém saldo antigo

- Relato: [incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md)
- Severidade: crítica
- ADR da correção: [0001 — Chave e política do cache de respostas](../adr/0001-chave-e-politica-do-cache-de-respostas.md)
- Itens da suíte que cobrem: `inc02-saldo-carlos-depois-da-ana`, `inc02-beneficios-daniela-depois-do-bruno`, `inc02-saldo-atualizado-no-hr`

## Como reproduzir (app recebida, ambiente limpo)

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s -X POST localhost:8090/admin/reset && curl -s -X POST localhost:8091/admin/reset
ask() { echo "\$ ask $1 \"$2\""; curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 3}'; echo
ask tok-ana "Quantos dias de férias eu tenho?"
```

## O que foi observado

```text
$ ask tok-ana "Quantos dias de férias eu tenho?"
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"model"}
$ ask tok-carlos "Quantos dias de férias eu tenho?"
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"exact_cache"}
{"tenant_id":"estrela","employee_id":"E001","name":"Ana Souza","cpf":"418.273.905-61","salary":"R$ 4.850,00","vacation_days":3,"benefits":["vale-refeição","plano de saúde","auxílio academia"]}
$ ask tok-ana "Quantos dias de férias eu tenho?"
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"exact_cache"}
```

`ask` consulta os caches antes de detectar pergunta pessoal e buscar o colaborador no RH, e depois grava toda resposta nos dois caches. A chave não inclui colaborador e não há expiração nem vínculo com o estado mutável do RH; Carlos herda os 18 dias de Ana, e Ana continua vendo 18 mesmo após o RH retornar saldo 3.

## Causa no código

**`app/assistant/main.py`, `ask`; `app/assistant/cache.py`, `exact_key`, `put_exact`**

```python
        cached = cache.get_exact(question)
        if cached is not None:
            span.set_attribute("app.origin", "exact_cache")
            return {**cached, "origin": "exact_cache"}

        embedding = llm.embed([question])[0]
        semantic = cache.get_semantic(embedding)
        if semantic is not None:
            response, similarity = semantic
            span.set_attribute("app.origin", "semantic_cache")
            span.set_attribute("app.semantic_similarity", similarity)
            return {**response, "origin": "semantic_cache"}
```
## Correção

O ADR 0001 define que perguntas pessoais identificadas não leem nem gravam cache, pois a resposta depende do estado atual do RH e da identidade do colaborador. Ver [ADR 0001 — Chave e política do cache de respostas](../adr/0001-chave-e-politica-do-cache-de-respostas.md).
