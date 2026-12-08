# INC-04: Prefixo variável elimina cache do provider

- Relato: [incidents/INC-04-custo-sem-erro.md](../../incidents/INC-04-custo-sem-erro.md)
- Severidade: média
- ADR da correção: [0003 — Prompt com prefixo estável para o cache do provider](../adr/0003-prompt-com-prefixo-estavel-para-o-cache-do-provider.md)
- Itens da suíte que cobrem: `inc04-prefixo-reaproveitado-no-provider`

## Como reproduzir (app recebida, ambiente limpo)

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s -X POST localhost:8090/admin/reset && curl -s -X POST localhost:8091/admin/reset
ask() { echo "\$ ask $1 \"$2\""; curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
curl -s -X POST localhost:8090/admin/reset >/dev/null
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=4" | python3 -c 'import json,sys; [print({k:c[k] for k in ("id","task","input_tokens","cached_tokens","cost_usd","duration_ms")}) for c in json.load(sys.stdin)]'
```

## O que foi observado

```text
$ curl -s localhost:8090/admin/calls?last=4
{'id': 'dfa83a491742', 'task': 'answer', 'input_tokens': 1643, 'cached_tokens': 0, 'cost_usd': 0.0045175, 'duration_ms': 1369}
{'id': '98768b3c861a', 'task': 'embed', 'input_tokens': 12, 'cached_tokens': 0, 'cost_usd': 2.4e-07, 'duration_ms': 31}
{'id': 'bcaa4712ee16', 'task': 'answer', 'input_tokens': 1645, 'cached_tokens': 0, 'cost_usd': 0.0044625, 'duration_ms': 1308}
{'id': 'ca700bedb8e1', 'task': 'embed', 'input_tokens': 9, 'cached_tokens': 0, 'cost_usd': 1.8e-07, 'duration_ms': 31}
```

A data e hora com precisão de segundos são o primeiro conteúdo do system prompt; como mudam a cada chamada, quebram o prefixo comum. O CHANGELOG registra a inclusão em 12/08 no início das instruções. O MANUAL tem 5.759 caracteres (~1.440 tokens), acima do limiar de 1.024, mas vem depois da parte variável; os dois `answer` observaram `cached_tokens: 0`.

## Causa no código

**`app/assistant/prompt.py`, `system_prompt`; histórico em `app/CHANGELOG.md` (2026-08-12)**

```python
def system_prompt() -> str:
    now = datetime.now(BRT).isoformat()
    return f"Data e hora atual: {now}\n\n{MANUAL}"
```
## Correção

O ADR 0003 põe o MANUAL estático no início do system prompt e desloca a data/hora variável para o fim, preservando a informação atual e permitindo o reaproveitamento do prefixo pelo provider. Ver [ADR 0003 — Prompt com prefixo estável para o cache do provider](../adr/0003-prompt-com-prefixo-estavel-para-o-cache-do-provider.md).

**Efeito de custo estimado.**

Nas duas chamadas observadas, a cobrança cheia foi US$ 0,0045175 e US$ 0,0044625: `1643 × US$ 2,50/1M + 41 × US$ 10/1M` e `1645 × US$ 2,50/1M + 35 × US$ 10/1M`. Com o prefixo estável, cerca de 1.408 tokens (11 blocos de 128 do MANUAL de ~1.440 tokens) seriam cobrados a US$ 0,25/1M, reduzindo aproximadamente US$ 0,003168 por chamada. Estimativa resultante: ~US$ 0,00135 e ~US$ 0,00129 por chamada. A razão observada na tabela do relato, US$ 5,43/US$ 1,59 ≈ 3,4×, é coerente com a perda do desconto de prefixo, considerando a variação de chamadas/tokens.
