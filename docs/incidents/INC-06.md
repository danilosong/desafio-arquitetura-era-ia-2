# INC-06: Dados pessoais aparecem em traces de produção

- Relato: [incidents/INC-06-dados-pessoais-na-telemetria.md](../../incidents/INC-06-dados-pessoais-na-telemetria.md)
- Severidade: alta
- ADR da correção: [0005 — Telemetria: Collector, captura por ambiente e redação](../adr/0005-telemetria-collector-captura-por-ambiente-e-redacao.md)
- Itens da suíte que cobrem: `inc06-sem-cpf-e-salario-no-jaeger`, `inc06-producao-sem-conteudo-no-trace`, `inc06-collector-redige-ultima-barreira`

## Como reproduzir (app recebida, ambiente limpo)

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s -X POST localhost:8090/admin/reset && curl -s -X POST localhost:8091/admin/reset
ask() { echo "\$ ask $1 \"$2\""; curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Quantos dias de férias eu tenho?"
# Para reproduzir os valores específicos no trace, faça as chamadas abaixo antes da consulta ao Jaeger:
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 3}'; echo
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' | sort | uniq -c
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | python3 -c '
import json,sys
d=json.load(sys.stdin)["data"]
for t in d:
  for s in t["spans"]:
    tags={x["key"]:x["value"] for x in s["tags"]}
    if "Quantos dias" in str(tags.get("app.question","")) and "app.prompt" in tags:
      print("span:",s["operationName"],"spans no trace:",len(t["spans"])); print({k:(v[:200] if isinstance(v,str) else v) for k,v in tags.items()}); raise SystemExit' 
```

## O que foi observado

```text
$ curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE CPF|salarios | sort | uniq -c
      1 418.273.905-61
      1 4.850,00
span: ask spans no trace: 1
{'otel.scope.name': 'assistant', 'app.answer': 'Saldo de férias disponível: 18 dias.', 'app.employee_id': 'E001', 'app.origin': 'model', 'app.prompt': 'TASK: answer\nQUESTION: Quantos dias de férias eu tenho?\nEMPRESA: Padaria Estrela\nCONTEXT:\n[source: colaborador]\nNome: Ana Souza\nCPF: 418.273.905-61\nSalário: R$ 4.850,00\nSaldo de férias disponível: 18 ', 'app.question': 'Quantos dias de férias eu tenho?', 'app.tenant_id': 'estrela', 'app.total_tokens': 1734, 'span.kind': 'internal'}
```

O trace tem um único span `ask`, sem spans por etapa. Os atributos incluem pergunta, resposta e prompt de usuário; `employee_block` inclui CPF e salário no contexto, e esses valores aparecem no Jaeger apesar de `APP_ENV=production`. O `compose.yaml` aponta a exportação diretamente para Jaeger (`http://jaeger:4318`), sem Collector para redigir atributos.

## Causa no código

**`app/assistant/main.py`, `ask`; `app/assistant/prompt.py`, `employee_block`; `app/assistant/telemetry.py`, `setup`; `compose.yaml`**

O `ask` grava pergunta, prompt e resposta no mesmo span. Trechos literais de `app/assistant/main.py`:

```python
        span.set_attribute("app.question", question)
```

```python
        span.set_attribute("app.prompt", messages[1]["content"])
        span.set_attribute("app.answer", answer)
```

O conteúdo pessoal é incluído por `app/assistant/prompt.py::employee_block`:

```python
        f"CPF: {employee['cpf']}\n"
        f"Salário: {employee['salary']}\n"
```

Em `compose.yaml`, a app exporta diretamente para Jaeger:

```yaml
OTEL_EXPORTER_OTLP_ENDPOINT: http://jaeger:4318
```

## Correção

O ADR 0005 exporta OTLP da app para o Collector, define captura de conteúdo por APP_ENV e redige CPF/salário antes da exportação ao Jaeger. Ver [ADR 0005 — Telemetria: Collector, captura por ambiente e redação](../adr/0005-telemetria-collector-captura-por-ambiente-e-redacao.md).
