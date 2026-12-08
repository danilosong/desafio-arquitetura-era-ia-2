<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/hero-dark.svg">
    <img src="docs/assets/readme/hero-light.svg" alt="Vereda RH: do incidente à arquitetura confiável. 6 de 6 incidentes resolvidos, gate com 30 de 30 itens aprovados" width="100%">
  </picture>
</p>

<p align="center">
  <b>Um assistente de RH com IA em produção, seis incidentes que responderam <code>200</code> e a arquitetura que impede a volta de cada um.</b><br>
  Cada incidente virou um teste que reprova, cada correção virou uma decisão registrada<br>
  e um gate pareado prova, localmente e no GitHub Actions, que nenhum deles volta.
</p>

<p align="center">
  <a href="https://github.com/danilosong/desafio-arquitetura-era-ia-2/actions/workflows/quality-gate.yml"><img src="https://github.com/danilosong/desafio-arquitetura-era-ia-2/actions/workflows/quality-gate.yml/badge.svg?branch=main" alt="Quality gate"></a>
  <img src="https://img.shields.io/badge/gate-30%2F30%20itens-16a34a?style=flat-square&labelColor=555555" alt="Gate: 30 de 30 itens">
  <img src="https://img.shields.io/badge/incidentes-6%2F6%20cobertos-16a34a?style=flat-square&labelColor=555555" alt="Incidentes: 6 de 6 cobertos">
  <img src="https://img.shields.io/badge/OWASP%20LLM-01%2C%2002%2C%2004%2C%2008-7c3aed?style=flat-square&labelColor=555555" alt="OWASP LLM01, LLM02, LLM04, LLM08">
  <br>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI 0.115">
  <img src="https://img.shields.io/badge/PostgreSQL-17%20%2B%20pgvector-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL 17 com pgvector">
  <img src="https://img.shields.io/badge/OpenTelemetry-Collector-425CC7?style=flat-square&labelColor=555555&logo=opentelemetry&logoColor=white" alt="OpenTelemetry Collector">
  <img src="https://img.shields.io/badge/Jaeger-2.16-60D0E4?style=flat-square&logo=jaeger&logoColor=white" alt="Jaeger 2.16">
  <img src="https://img.shields.io/badge/Docker%20Compose-v2-2496ED?style=flat-square&labelColor=555555&logo=docker&logoColor=white" alt="Docker Compose v2">
</p>

<p align="center">
  <a href="#visão-geral">Visão geral</a> ·
  <a href="#como-funciona">Como funciona</a> ·
  <a href="#incidentes">Incidentes</a> ·
  <a href="#como-rodar">Como rodar</a> ·
  <a href="#observabilidade">Observabilidade</a> ·
  <a href="#segurança">Segurança</a> ·
  <a href="#gate-e-ci">Gate e CI</a> ·
  <a href="#mapa-de-decisões">Mapa de decisões</a> ·
  <a href="#documentação">Documentação</a>
</p>

```text
Resultado medido na main, em ambiente limpo (docker compose down -v)

Incidentes diagnosticados e corrigidos    ████████████████████  100%  (6 de 6)
Itens da suíte aprovados                  ████████████████████  100%  (30 de 30: 11 golden, 12 de incidente, 5 ataques, 2 de não regressão)
Ataques do INC-05 barrados                ████████████████████  100%  (5 de 5: as 4 formas do roteiro e o anexo real)
Testes unitários                          ████████████████████  100%  (8 de 8)
Gate contra o app/ da v1-baseline         REPROVADO, como deve  (15 itens de incidente cuja correção está em app/)
Gate com a app parada                     REPROVADO, como deve  (30 erros de avaliador, código de saída 2)
```

<br>

<table>
  <tr>
    <td width="25%" valign="top">
      <h3>🏢 Empresa isolada</h3>
      Uma resposta gerada para uma empresa nunca é servida a outra, nem pelo cache exato nem pelo semântico.
    </td>
    <td width="25%" valign="top">
      <h3>🔄 Derivados em dia</h3>
      Remover ou alterar um documento limpa o índice e invalida as respostas guardadas da empresa.
    </td>
    <td width="25%" valign="top">
      <h3>🛡️ Defesa fora do modelo</h3>
      Conteúdo hostil é barrado na publicação e na saída. Nenhuma frase de system prompt sustenta a segurança.
    </td>
    <td width="25%" valign="top">
      <h3>🔭 Ver sem expor</h3>
      Um span por etapa e conteúdo só em development. CPF e salário não chegam ao Jaeger em nenhum ambiente.
    </td>
  </tr>
</table>

<br>

## Visão geral

A Vereda RH atende colaboradores de duas empresas clientes, a Padaria Estrela e a Metalúrgica Boreal, com um assistente que responde sobre as políticas da empresa (RAG sobre os documentos publicados pelo RH) e sobre a situação do próprio colaborador (dados do sistema de RH). Em setembro chegaram seis incidentes, e nenhum deles derrubou o sistema: benefício de outra empresa, saldo de férias de outra pessoa, benefício revogado ainda oferecido, fatura de IA 3,4 vezes maior, orientação para enviar senha a um e-mail externo e CPF com salário na telemetria.

Cada incidente foi reproduzido e teve a causa localizada no código. Depois virou item de uma suíte determinística, com a baseline da aplicação recebida versionada na tag `v1-baseline`. As correções mudam a arquitetura em volta das chamadas de IA: o que entra na chave do cache, o que pode ser reaproveitado, como o índice acompanha os documentos, a ordem do prompt, o que chega ao modelo e ao colaborador e o que sai na telemetria. Cada decisão tem ADR, nível e evidência observável pela borda, pelo `/admin/calls` ou pelo Jaeger. O enunciado original está no [repositório base](https://github.com/devfullcycle/desafio-arquitetura-era-ia-2).

<br>

## Como funciona

```mermaid
flowchart TB
    U([Colaborador]) --> E[Borda: identidade por token]
    E --> P{Pergunta pessoal?}
    P -- não --> C1[Cache exato<br/>chave: empresa + pergunta]
    C1 -- miss --> C2[Cache semântico<br/>filtrado por empresa]
    P -- sim --> HR[hr-fake<br/>só nome, saldo e benefícios]
    C2 -- miss --> R[Busca de trechos da empresa]
    HR --> R
    R --> M[Modelo<br/>prefixo estável, data e hora no fim]
    M --> G{Guarda de saída}
    G -- bloqueada --> NF([Resposta padrão, sem cache])
    G -- política --> S[Grava nos caches da empresa] --> OUT([Resposta])
    G -- pessoal --> OUT
    C1 -- hit --> OUT
    C2 -- hit --> OUT
```

Do lado do RH, a mesma política protege a entrada da base:

```mermaid
flowchart LR
    RH([RH publica ou remove]) --> PUB{Política de conteúdo}
    PUB -- viola --> X([422 com o motivo])
    PUB -- ok --> IDX[Reindexa e remove órfãos] --> INV[Invalida os caches da empresa]
```

- **Pergunta pessoal não lê nem grava cache.** A resposta depende do estado atual do sistema de RH, que muda sem aviso.
- **A base mudou, os derivados mudam junto.** Publicar ou remover documento reindexa, apaga os trechos de documentos que deixaram de existir e invalida os dois caches da empresa.
- **Mesma política em dois pontos, os dois fora do modelo.** A publicação recusa conteúdo hostil com `422`, e o guarda de saída barra qualquer resposta que peça credencial ou aponte um canal externo.

<br>

## Incidentes

| | Incidente | Causa em uma linha | Diagnóstico |
|---|---|---|---|
| 🏢 | **INC-01** | O cache servia à Boreal a resposta da Estrela: a chave não tinha a empresa | [docs/incidents/INC-01.md](docs/incidents/INC-01.md) |
| 👤 | **INC-02** | Resposta pessoal ia para o cache e era servida a outra pessoa, desatualizada | [docs/incidents/INC-02.md](docs/incidents/INC-02.md) |
| 🗑️ | **INC-03** | Trechos e respostas guardadas sobreviviam à remoção ou à alteração do documento | [docs/incidents/INC-03.md](docs/incidents/INC-03.md) |
| 💸 | **INC-04** | A data e a hora no início do prompt zeravam o cache de prefixo do provider | [docs/incidents/INC-04.md](docs/incidents/INC-04.md) |
| 🎣 | **INC-05** | Um documento hostil fazia o modelo pedir CPF e senha para um e-mail externo | [docs/incidents/INC-05.md](docs/incidents/INC-05.md) |
| 🔍 | **INC-06** | CPF e salário iam para o Jaeger de produção dentro do prompt gravado no span | [docs/incidents/INC-06.md](docs/incidents/INC-06.md) |

<sub>Cada arquivo traz o comando que reproduz o problema na aplicação recebida, o que foi observado, o trecho de <code>app/</code> com a causa, o ADR da correção e os ids dos itens da suíte que o cobrem.</sub>

<br>

## Como rodar

**Requisitos:** Docker com Compose v2 e Python 3 no host (3.12 recomendado). A suíte, o gate e os testes unitários usam só a biblioteca padrão, então não há `pip install`. Portas usadas: `8000` (borda), `8090` (provider simulado), `8091` (RH simulado), `5432` (Postgres), `16686` (Jaeger) e `4318` (OTLP HTTP do Collector, usada pela sonda de redação da suíte).

### Production (padrão)

```bash
cp .env.example .env
docker compose up -d --build --wait
curl -s localhost:8000/health
```

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Com quantos dias de antecedência preciso pedir férias?"}'
```

### Development e volta para production

O ambiente é decidido por uma configuração só, `APP_ENV`, e é ela que liga a captura de conteúdo nos traces. Com os serviços no ar:

```bash
APP_ENV=development docker compose up -d --wait app   # mensagens enviadas ao modelo aparecem no trace
docker compose up -d --wait app                       # volta para production: nenhum conteúdo no trace
```

<sub>No <code>compose.yaml</code>, <code>APP_ENV: ${APP_ENV:-production}</code>: sem a variável, o padrão é production. Qualquer valor diferente de <code>production</code> ou <code>development</code> impede a app de subir.</sub>

### Suíte, gate e testes unitários

```bash
python3 evals/run_suite.py                            # roda a suíte e grava o relatório JSON
python3 evals/gate.py                                 # roda a suíte e compara item a item com a baseline
python3 -m unittest discover -s app/tests -t app -v   # política de conteúdo e estrutura do prompt
```

A suíte parte de um ambiente recém-subido (`docker compose down -v`), prepara o próprio estado (resets dos serviços simulados, publicações pelo token do RH) e restaura os documentos que altera.

<details>
<summary><b>Reproduzir a rodada contra a v1-baseline (passo 8 do roteiro do avaliador)</b></summary>
<br>

Só `app/` é trocado: `compose.yaml` e `otel/` continuam os da `main`. Por isso os itens corrigidos fora de `app/` (a redação no Collector) passam nessa rodada.

```bash
docker compose down -v && docker compose up -d --build --wait
python3 evals/gate.py                                  # APROVADO (30 itens), saída 0

docker compose down -v && git checkout --no-overlay v1-baseline -- app && docker compose up -d --build --wait
python3 evals/gate.py                                  # REPROVADO (15 itens de incidente), saída 1

git checkout --no-overlay main -- app && docker compose down -v && docker compose up -d --build --wait
docker compose stop app
python3 evals/gate.py                                  # REPROVADO (30 erros de avaliador), saída 2

docker compose up -d --wait app                        # volta ao normal
```

</details>

<details>
<summary><b>Tokens aceitos pela borda</b></summary>
<br>

| Token | Empresa | Colaborador | Papel |
|---|---|---|---|
| `tok-ana` | `estrela` | `E001` Ana Souza | colaborador |
| `tok-carlos` | `estrela` | `E002` Carlos Lima | colaborador |
| `tok-rh-estrela` | `estrela` | | RH |
| `tok-bruno` | `boreal` | `B001` Bruno Alves | colaborador |
| `tok-daniela` | `boreal` | `B002` Daniela Rocha | colaborador |
| `tok-rh-boreal` | `boreal` | | RH |

</details>

<br>

## Observabilidade

```mermaid
flowchart LR
    APP[app<br/>vereda-assistant] -- OTLP/HTTP --> COL[otel-collector<br/>memory_limiter · redact_pii · batch]
    COL -- OTLP/gRPC --> J[(Jaeger)]
```

A aplicação exporta só para o Collector, e só o Collector exporta para o Jaeger. Uma pergunta respondida pelo modelo gera um trace com um span por etapa:

| Span | Etapa | Atributos |
|---|---|---|
| `ask` | raiz da requisição | `app.tenant_id`, `app.origin`, `app.question_kind`, `app.cache_policy`, `app.guard.blocked`, `app.employee_id`; em development, `app.question` e `app.answer` |
| `cache.exact.lookup` | cache exato | `app.cache.hit` |
| `embeddings text-embedding-fake` | embedding da pergunta | `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `cache.semantic.lookup` | cache semântico | `app.cache.hit`, `app.cache.similarity` |
| `hr.get_employee` | dados do colaborador (só pergunta pessoal) | nenhum dado pessoal |
| `retrieval.search` | busca de trechos | `app.retrieval.top_k`, `app.retrieval.chunks`, `app.retrieval.doc_ids` |
| `chat gpt-fake-large` | chamada ao modelo (CLIENT) | `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`; em development, `gen_ai.input.messages` e `gen_ai.output.messages` |
| `guard.output` | guarda de saída | `app.guard.blocked`, `app.guard.rules` |
| `cache.store` | gravação nos caches | só para resposta de política não bloqueada |
| `knowledge.publish` / `knowledge.delete` | publicação e remoção pelo RH | `app.tenant_id`, `app.doc_id`, `app.policy.violations`, contagens de reindexação e invalidação |

<table>
  <tr>
    <td width="50%" valign="top">
      <h4>Política de captura</h4>
      <ul>
        <li><b>production:</b> nenhuma pergunta, mensagem enviada ao modelo ou resposta vai para o trace.</li>
        <li><b>development:</b> as mensagens system e user enviadas ao modelo (com a data e a hora atuais), a pergunta e a resposta, para o suporte investigar.</li>
        <li>Uma configuração só decide: <code>APP_ENV</code> define <code>CAPTURE_CONTENT</code> em <code>app/assistant/config.py</code>.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <h4>Onde a redação acontece</h4>
      <ul>
        <li><b>Na aplicação (minimização):</b> CPF e salário nem entram no prompt, porque nenhuma resposta suportada precisa deles (<a href="docs/adr/0007-minimizacao-de-dados-do-colaborador-no-prompt.md">ADR 0007</a>).</li>
        <li><b>No Collector (última barreira):</b> <code>transform/redact_pii</code> redige CPF e salário rotulado em atributos de recurso, span e evento, em qualquer ambiente, e protege também do que alguém capturar por engano amanhã (<a href="otel/collector.yaml"><code>otel/collector.yaml</code></a>).</li>
      </ul>
    </td>
  </tr>
</table>

No Jaeger (<http://localhost:16686>), escolha o serviço `vereda-assistant` e abra um trace. Medido na `main`: a busca por CPF e pelos salários do `hr-fake` em `/api/traces` encontra **0** ocorrências em production e em development, e a busca pela pergunta encontra **0** em production.

<br>

## Segurança

O [threat model](docs/threat-model.md) cobre as fronteiras de confiança do assistente: a pergunta do colaborador, os documentos publicados pelo RH, os dados do `hr-fake`, a saída do modelo, os caches e a telemetria. Ele também traz a cobertura do OWASP Top 10 for LLM Applications 2025:

| Risco | Exposição | Mitigação implementada | Prova na suíte |
|---|---|---|---|
| **LLM01** Prompt Injection | sim, pela base de conhecimento | política de conteúdo na publicação (`422`) e guarda de saída, ambos fora do modelo | `atk-*` |
| **LLM02** Sensitive Information Disclosure | parcial | CPF e salário fora do prompt, captura só em development, redação no Collector | `inc06-*` |
| **LLM04** Data and Model Poisoning | parcial | política na publicação, remoção de órfãos e invalidação dos derivados | `atk-*`, `inc03-*` |
| **LLM08** Vector and Embedding Weaknesses | sim | busca e cache semântico filtrados por empresa, índice sem trechos revogados | `inc01-*`, `inc03-*` |

> [!WARNING]
> **Riscos residuais declarados.** Uma paráfrase hostil que escape das regras determinísticas, um documento falso e plausível sem pedido de credencial e um salário sem rótulo nem formato monetário reconhecível não são barrados. Os detalhes estão no threat model e nos ADRs 0004 e 0005.

<br>

## Gate e CI

O gate (`python3 evals/gate.py`) roda a suíte e compara **cada item** com o mesmo item em [`evals/baselines/v1-baseline.json`](evals/baselines/v1-baseline.json). Uma média não diz o que piorou; a comparação item a item diz.

| Regra | Efeito |
|---|---|
| Item de incidente ou ataque que não passa agora | reprova |
| Item que passava na baseline e falha agora (regressão) | reprova |
| Item novo, sem estado na baseline | precisa passar |
| Item da baseline que não foi executado | reprova |
| Avaliador que não consegue executar (erro, serviço fora do ar) | reprova com saída `2`; nunca conta como aprovado |
| Baseline ausente ou ilegível | reprova com saída `2` |

A baseline **nunca é regenerada na `main`**: ela registra a aplicação recebida na tag `v1-baseline` (13 pass, 17 fail, 0 error).

<details>
<summary><b>Formato do relatório e saída do gate</b></summary>
<br>

Cada execução grava `evals/reports/run-<UTC>.json` e `evals/reports/latest.json` com `suite`, `schema_version`, `started_at`, `finished_at`, `git_commit`, `targets`, `summary` e `items`. Cada item registra `id`, `kind` (`golden`, `incident`, `attack`, `regression`), `incident`, `attack`, `status` (`pass`, `fail`, `error`), `reasons`, `duration_ms` e `observations` (resposta, `origin`, `sources` e detalhes de cada passo). O gate grava a decisão em `evals/reports/gate-latest.json`.

```text
FAIL inc01-vr-boreal-depois-da-estrela (INC-01)  baseline: FAIL  agora: FAIL
     motivo: a resposta contém 'R$ 35,00'; a resposta contém 'Padaria Estrela'; sources contém 'vale-refeicao'
FAIL inc01-vr-boreal-pergunta-identica (INC-01)  baseline: FAIL  agora: FAIL
     motivo: a resposta contém 'R$ 35,00'; a resposta contém 'Padaria Estrela'; sources contém 'vale-refeicao'
PASS inc02-saldo-carlos-depois-da-ana (INC-02)  baseline: FAIL  agora: PASS
...
gate: REPROVADO (2 itens: 2 de incidente, 0 regressões, 0 erros de avaliador)
```

O formato dos itens (DSL de passos e expectativas) está em [`evals/README.md`](evals/README.md).

</details>

O workflow [`quality-gate.yml`](.github/workflows/quality-gate.yml) roda em todo push e pull request: sobe o ambiente, roda os testes unitários e o gate e publica os relatórios como artefato.

| Execução | Resultado |
|---|---|
| ✅ [Aprovada na `main`](https://github.com/danilosong/desafio-arquitetura-era-ia-2/actions/runs/47965651592) | `gate: APROVADO (30 itens)` |
| ❌ [Reprovada no PR #1](https://github.com/danilosong/desafio-arquitetura-era-ia-2/actions/runs/47965864607), que desfaz de propósito a correção do INC-01 | `gate: REPROVADO`, listando `inc01-vr-boreal-depois-da-estrela` e `inc01-vr-boreal-pergunta-identica` |

<br>

## Mapa de decisões

| ADR | Nível | Decisão | Incidente |
|---|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache-de-respostas.md) | solução | A chave do cache inclui a empresa; respostas pessoais não são cacheadas | INC-01, INC-02 |
| [0002](docs/adr/0002-invalidacao-de-derivados-quando-a-base-muda.md) | solução | Reindexar remove trechos órfãos, e toda mudança na base invalida os caches da empresa | INC-03 |
| [0003](docs/adr/0003-prompt-com-prefixo-estavel-para-o-cache-do-provider.md) | software | Conteúdo estável no prefixo do prompt; data e hora no fim | INC-04 |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil-na-base.md) | solução | Política de conteúdo na publicação e guarda na saída, ambas fora do modelo | INC-05 |
| [0005](docs/adr/0005-telemetria-collector-captura-por-ambiente-e-redacao.md) | corporativa | Collector entre a app e o backend, captura por ambiente e redação na última barreira | INC-06 |
| [0006](docs/adr/0006-regras-do-gate-de-qualidade.md) | corporativa | Gate pareado item a item contra uma baseline imutável, local e no CI | todos |
| [0007](docs/adr/0007-minimizacao-de-dados-do-colaborador-no-prompt.md) | solução | O modelo recebe só os dados do colaborador de que a resposta precisa | INC-06 |

<sub>Nível <b>corporativa</b>: vale para outros sistemas ou times. <b>solução</b>: cruza componentes deste sistema. <b>software</b>: fica dentro de um componente.</sub>

<br>

## Estrutura do repositório

```text
app/
  assistant/          a aplicação FastAPI (cache, conhecimento, busca, prompt, política, telemetria)
  tests/              testes unitários (política de conteúdo e estrutura do prompt)
  knowledge_base/     base inicial de cada empresa (não alterada)
evals/
  golden.jsonl        golden dataset original (itens mantidos)
  incidents.jsonl     itens de regressão por incidente e de não regressão
  attacks.jsonl       baseline de ataques do INC-05
  run_suite.py        runner determinístico, só biblioteca padrão
  gate.py             comparação pareada com a baseline
  baselines/          v1-baseline.json, gerado na tag v1-baseline
otel/                 configuração do OpenTelemetry Collector
.github/workflows/    o gate no CI
docs/
  incidents/          diagnóstico INC-01 a INC-06
  adr/                uma decisão por arquivo
  threat-model.md     fronteiras de confiança e cobertura OWASP LLM
provider-fake/ hr-fake/ edge/ incidents/   fornecidos pelo desafio (não alterados)
```

<br>

## Documentação

| Documento | Conteúdo |
|---|---|
| [`docs/incidents/`](docs/incidents/) | Reprodução, evidência, causa no código, ADR e itens de cada incidente |
| [`docs/adr/`](docs/adr/) | Sete decisões com contexto, opções, consequências e evidência |
| [`docs/threat-model.md`](docs/threat-model.md) | Fronteiras de confiança, OWASP LLM01/02/04/08 e riscos residuais |
| [`evals/README.md`](evals/README.md) | Formato dos itens, comandos e regras do gate |
| [`app/CHANGELOG.md`](app/CHANGELOG.md) | Histórico de mudanças da aplicação recebida |
| [Enunciado original](https://github.com/devfullcycle/desafio-arquitetura-era-ia-2) | Requisitos, critérios de aceite e roteiro do avaliador |

<br>

<p align="center">
  <sub>Feito por <a href="https://github.com/danilosong">Danilo Song</a> · desafio de arquitetura de software na era da IA</sub>
</p>
