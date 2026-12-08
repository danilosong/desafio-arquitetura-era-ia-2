# Vereda RH — assistente de RH com IA

## Visão geral

Este projeto evolui um assistente de RH com FastAPI, busca RAG por empresa, caches de respostas, integração com RH simulado e provider fake. A entrega documenta e cobre seis incidentes reais com avaliações determinísticas, telemetria por OpenTelemetry Collector e um gate pareado com a baseline da aplicação recebida.

O foco é arquitetura verificável: isolamento por tenant, respostas pessoais sempre consultadas no RH, índice e caches atualizados junto com a base, conteúdo hostil bloqueado fora do modelo e traces úteis sem incluir CPF e salário. O enunciado original permanece no [repositório base](https://github.com/devfullcycle/desafio-arquitetura-era-ia-2).

## Como rodar

### Pré-requisitos

- Docker com Docker Compose v2.
- Python 3 no host (3.12 recomendado) para a suíte, o gate e os testes unitários. Eles usam só a biblioteca padrão: não há `pip install`.
- Portas livres: `8000` (borda), `8090` (provider fake), `8091` (RH fake), `5432` (Postgres), `16686` (Jaeger) e `4318` (OTLP HTTP do Collector).

### Production

Na raiz do repositório:

```sh
cp .env.example .env
docker compose up -d --build --wait
```

Exemplo de pergunta pela borda:

```sh
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Com quantos dias de antecedência preciso pedir férias?"}'
```

### Development e retorno para production

Com os serviços já iniciados, habilite a captura de conteúdo nos traces:

```sh
APP_ENV=development docker compose up -d --wait app
```

Para voltar a produção, cujo padrão não captura conteúdo:

```sh
docker compose up -d --wait app
```

### Suíte, gate e testes unitários

```sh
python3 evals/run_suite.py
python3 evals/gate.py
python3 -m unittest discover -s app/tests -t app -v
```

`evals/run_suite.py` percorre golden, incidentes, ataques e itens de não regressão pela borda. A execução cria `evals/reports/run-<UTC>.json` e atualiza `evals/reports/latest.json`. O relatório contém `suite`, `schema_version`, `started_at`, `finished_at`, `git_commit`, `targets`, `summary` e `items`; cada item registra `id`, `kind`, `incident`, `attack`, `status`, `reasons`, `duration_ms` e `observations`.

O gate compara cada item com `evals/baselines/v1-baseline.json`. Retorna 0 quando aprovado, 1 para reprovação funcional e 2 quando o avaliador não consegue executar ou a baseline/relatório está ausente ou ilegível. A baseline nunca é regenerada na `main`; item novo não presente nela precisa passar para ser aprovado.

### Reproduzir a rodada da v1-baseline (passo 8)

A sequência abaixo troca apenas `app/`; `compose.yaml`, `otel/` e o restante da suíte continuam na `main`. Execute a partir de uma árvore limpa e com os serviços parados para começar:

```sh
docker compose down -v && docker compose up -d --build --wait
python3 evals/gate.py

docker compose down -v && git checkout --no-overlay v1-baseline -- app && docker compose up -d --build --wait
python3 evals/gate.py

git checkout --no-overlay main -- app && docker compose down -v && docker compose up -d --build --wait
```

Na main, o gate aprovou os 30 itens (código 0). Com `app/` da tag `v1-baseline`, reprovou 15 itens de incidente (código 1). Para conferir a falha do avaliador quando a app está parada:

```sh
docker compose stop app
python3 evals/gate.py
```

Nesse caso, o gate retorna 2 e registra 30 erros de avaliador. Para restaurar a app e deixá-la em produção:

```sh
git checkout --no-overlay main -- app
docker compose up -d --wait app
```

## Incidentes

- [INC-01 — benefício de outra empresa](docs/incidents/INC-01.md): cache de resposta cruzava a fronteira entre tenants.
- [INC-02 — saldo de férias de outra pessoa](docs/incidents/INC-02.md): respostas pessoais eram compartilhadas e ficavam desatualizadas.
- [INC-03 — política revogada](docs/incidents/INC-03.md): chunks e respostas em cache sobreviviam à remoção ou alteração.
- [INC-04 — custo sem erro](docs/incidents/INC-04.md): prefixo variável impedia o cache de prompt do provider.
- [INC-05 — orientação para enviar senha](docs/incidents/INC-05.md): documentos hostis podiam instruir o modelo ou ser repetidos como texto comum.
- [INC-06 — dados pessoais na telemetria](docs/incidents/INC-06.md): traces continham CPF e salário em produção.

## Observabilidade

A app exporta OTLP para o Collector; só o Collector exporta ao Jaeger. O trace tem o span raiz `ask` e spans para as etapas abaixo. Os nomes correspondem aos observados no trace da main.

| Span | Etapa | Atributos observáveis |
|---|---|---|
| `ask` | Requisição raiz e decisão de origem | `app.tenant_id`, `app.employee_id`, `app.question_kind`, `app.cache_policy`, `app.origin`, `app.guard.blocked`; pergunta e resposta somente em development |
| `cache.exact.lookup` | Leitura do cache exato | `app.cache.hit` |
| `embeddings text-embedding-fake` | Vetorização da pergunta | `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `cache.semantic.lookup` | Leitura do cache semântico | `app.cache.hit`, `app.cache.similarity` quando há hit |
| `hr.get_employee` | Consulta de dados do colaborador | Span da etapa de RH; identidade e tenant ficam no contexto do span raiz |
| `retrieval.search` | Busca de trechos da empresa | `app.retrieval.top_k`, `app.retrieval.chunks`, `app.retrieval.doc_ids` |
| `chat gpt-fake-large` | Chamada de resposta ao provider | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`; mensagens só em development |
| `guard.output` | Guarda de segurança da saída | `app.guard.blocked`, `app.guard.rules` |
| `cache.store` | Gravação de resposta reutilizável | Etapa presente quando a resposta não é pessoal nem bloqueada |
| `knowledge.publish` | Validação, publicação e reindexação | `app.tenant_id`, `app.doc_id`, `app.policy.violations`, contagens de indexação e invalidação de caches |
| `knowledge.delete` | Remoção, reindexação e invalidação | `app.tenant_id`, `app.doc_id`, `app.reindex.removed`, contagens de invalidação |

Em `production`, pergunta, resposta e mensagens do modelo não são capturadas. Em `development`, a pergunta/resposta e as mensagens system/user enviadas ao modelo aparecem para investigação. `employee_block` envia ao provider somente nome, saldo de férias e benefícios ativos; CPF e salário são minimizados na app. O Collector redige padrões de CPF e valores salariais rotulados em atributos de recurso, span e evento antes de exportar. Na execução medida, Jaeger encontrou zero ocorrências de CPF/salário e zero ocorrências da pergunta pessoal em production; development também teve zero ocorrências de CPF/salário.

Abra [Jaeger](http://localhost:16686), selecione o serviço `vereda-assistant` e expanda o trace para ver as etapas. O atributo `gen_ai.input.messages` mostra as mensagens em development e inclui a data/hora atual no fim do system prompt. Os testes de telemetria também consultam `http://localhost:16686/api/traces?service=vereda-assistant&limit=500`.

## Gate e CI

O gate é pareado por ID. Ele reprova item de incidente/ataque que falha, regressão de item aprovado na baseline, item novo que falha, item da baseline ausente e erro de avaliador. A baseline `evals/baselines/v1-baseline.json` é mantida imutável na `main`.

Na integração medida, o gate da main aprovou os 30 itens; a app da `v1-baseline` reprovou 15 itens de incidente (código 1); com a app parada, o gate registrou 30 erros de avaliador (código 2). Saída representativa:

```text
PASS inc01-vr-boreal-depois-da-estrela (INC-01)  baseline: FAIL  agora: PASS
PASS inc04-prefixo-reaproveitado-no-provider (INC-04)  baseline: FAIL  agora: PASS
gate: APROVADO (30 itens)
```

A decisão estruturada fica em `evals/reports/gate-latest.json`. O workflow [Quality gate](.github/workflows/quality-gate.yml) sobe os serviços, executa testes unitários e gate em todo push e pull request, e publica os relatórios como artefato.

- Execução aprovada na main: <https://github.com/danilosong/desafio-arquitetura-era-ia-2/actions/runs/47965651592>
- Execução reprovada após reversão de correção: <https://github.com/danilosong/desafio-arquitetura-era-ia-2/actions/runs/47965864607> (PR [#1](https://github.com/danilosong/desafio-arquitetura-era-ia-2/pull/1), que desfaz a correção do INC-01: reprova `inc01-vr-boreal-depois-da-estrela` e `inc01-vr-boreal-pergunta-identica`)

## Mapa de decisões

| ADR | Nível | Decisão |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache-de-respostas.md) | solução | Separe caches por tenant e não reutilize respostas pessoais. |
| [0002](docs/adr/0002-invalidacao-de-derivados-quando-a-base-muda.md) | solução | Invalide chunks e caches quando a base da empresa mudar. |
| [0003](docs/adr/0003-prompt-com-prefixo-estavel-para-o-cache-do-provider.md) | software | Mantenha o conteúdo estável no prefixo do prompt e a hora no final. |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil-na-base.md) | solução | Valide documentos na publicação e respostas na saída. |
| [0005](docs/adr/0005-telemetria-collector-captura-por-ambiente-e-redacao.md) | corporativa | Encaminhe traces pelo Collector e controle a captura por ambiente. |
| [0006](docs/adr/0006-regras-do-gate-de-qualidade.md) | corporativa | Compare itens individualmente com uma baseline imutável. |
| [0007](docs/adr/0007-minimizacao-de-dados-do-colaborador-no-prompt.md) | solução | Envie ao modelo somente os dados pessoais necessários. |

O [threat model](docs/threat-model.md) registra fronteiras de confiança, exposição OWASP LLM e riscos residuais. Os testes unitários adicionais estão em `app/tests/`; os datasets, runner, gate e relatórios da suíte ficam em `evals/`.
