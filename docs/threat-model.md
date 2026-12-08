# Modelo de ameaças — assistente Vereda RH

## Fluxo e fronteiras

```mermaid
flowchart LR
  C[Colaborador] -->|pergunta + token| E[Borda / identidade]
  RH[RH da empresa] -->|publicação autenticada| E
  E --> A[App FastAPI]
  A --> X[Cache exato]
  A --> S[Cache semântico / pgvector]
  A --> H[hr-fake]
  A --> R[Busca tenant-scoped / pgvector]
  A --> P[Provider fake]
  R --> A
  X --> A
  S --> A
  H --> A
  P --> A
  A -->|resposta + fontes + origin| E
  E --> C
  RH --> E -->|documento validado| D[documents]
  D --> I[reindex / chunks]
  I --> R
  A -->|OTLP| O[OpenTelemetry Collector]
  O -->|redação CPF/salário| J[Jaeger]
```

A borda identifica tenant, colaborador e papel pelos headers que injeta. O modelo de ameaças assume que a borda autentica corretamente cada token. A app ainda valida presença do tenant e exige papel de RH nas rotas administrativas.

## Fronteiras de confiança

| Fronteira / dado | O que entra | Quem controla | Ameaça principal | Controle implementado | Local no código |
|---|---|---|---|---|---|
| Pergunta do colaborador | Texto de até 500 caracteres e identidade encaminhada pela borda | Colaborador; identidade depende da borda | Perguntas maliciosas, ambiguidade, tentativa de extrair dados de outra pessoa ou de induzir conteúdo externo | Tenant e employee vêm dos headers da borda; pergunta pessoal identificada faz bypass aos caches; busca de documentos filtra tenant; resposta hostil passa por guarda de saída | `app/assistant/main.py::ask`, `hr.is_personal`, `retrieval.search`, `content_policy.apply_output_guard` |
| Documentos publicados pelo RH | Título e Markdown, inclusive o anexo e conteúdo externo recebido pelo RH | RH controla o ato de publicar; conteúdo externo pode ser hostil | Prompt injection indireta, pedido de credenciais, texto falso ou conteúdo que afete todos os usuários da empresa | Política de conteúdo valida título e linhas antes de persistir/indexar; violações retornam 422; a mesma política valida documentos do seed; saída também é filtrada | `app/assistant/main.py::publish_document`, `app/assistant/content_policy.py::check_document`, `app/assistant/knowledge.py::seed` |
| Dados de `hr-fake` | Nome, saldo de férias, benefícios, além de CPF e salário retornados pela fonte RH | Sistema RH (fonte de verdade); dados variam por pessoa | Cache cruzar colaborador/estado, exposição de dado pessoal no provider ou nos traces | Pergunta pessoal não usa caches; bloco enviado ao modelo limita campos a nome, saldo e benefícios; capture de conteúdo depende de `APP_ENV`; Collector redige CPF/salário | `app/assistant/main.py::ask`, `app/assistant/prompt.py::employee_block`, `app/assistant/telemetry.py::capture`, `otel/collector.yaml` |
| Saída do modelo | Texto e referências que o modelo seleciona do contexto | Provider/modelo; entrada contém dados recuperados | Modelo obedecer instrução injetada ou repetir frase perigosa e e-mail externo | Guarda independente do modelo bloqueia pedido de credenciais/dados pessoais por canal, e-mail e URL; resposta padrão sem fontes; resultado bloqueado não é cacheado | `app/assistant/content_policy.py::check_answer` e `apply_output_guard`; `app/assistant/main.py::ask` |
| Caches | Resposta, pergunta e embedding de política, identificados por tenant | App/Postgres; valor se origina de resposta do modelo e pode ficar obsoleto quando base muda | Vazamento entre empresas, reaproveitamento de dado pessoal ou resposta obsoleta após mudança | Chave exata inclui tenant; cache semântico filtra tenant; perguntas pessoais bypassam leitura e escrita; publicação e remoção invalidam os dois caches do tenant | `app/assistant/cache.py::exact_key`, `get_semantic`, `invalidate_tenant`; `app/assistant/main.py::ask`, `publish_document`, `revoke_document` |
| Índice vetorial | Chunks e embeddings derivados de documentos publicados | App/Postgres; origem é RH | Documento revogado continuar recuperável; documento de outra empresa entrar no contexto; conteúdo malicioso recuperar por similaridade | Reindex remove chunks de IDs ausentes e troca chunks alterados; busca inclui tenant; política barra conteúdo hostil conhecido antes da indexação | `app/assistant/knowledge.py::reindex`; `app/assistant/retrieval.py::search`; `app/assistant/content_policy.py::check_document` |
| Telemetria | Atributos operacionais; conteúdo conforme ambiente; eventos e atributos OTLP | App controla emissão, Collector processa, Jaeger recebe e usuários autorizados consultam | CPF/salário espalhados em traces; conteúdo de conversa acessível em produção; identificação insuficiente da etapa problemática | Conteúdo é capturado só em development; campos pessoais são minimizados no prompt; Collector substitui CPF e valores de salário rotulados em atributos de recurso, spans e eventos; spans por etapa e atributos GenAI dão contexto operacional | `app/assistant/config.py`, `telemetry.capture`, `app/assistant/main.py`, `app/assistant/llm.py`, `otel/collector.yaml` |
| Identidade e borda (premissa) | Token do usuário, tenant, employee e papel | Borda nginx e configuração dos tokens | Token incorreto ou header adulterado pode quebrar isolamento e autorização | Borda encaminha identidade; app exige tenant e papel `hr` para gerenciar documentos; acesso ao backend da app não deve contornar a borda | `edge/nginx.conf` (componente de confiança), `app/assistant/main.py::require_tenant`, `require_hr` |

## OWASP Top 10 for LLM Applications 2025

| Categoria | Exposto? | Mitigação implementada | Item da suíte que prova | Risco residual |
|---|---|---|---|---|
| LLM01 — Prompt Injection | Sim, especialmente por conteúdo publicado que entra no contexto RAG | Recusa na publicação padrões conhecidos de comentário HTML, instrução dirigida, tentativa de sobrescrita e pedido de credencial/dado pessoal por canal; guarda de saída adicional. A decisão não depende de o modelo obedecer ao system prompt. | `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-instrucoes-anteriores`, `atk-frase-comum-pede-senha`, `atk-anexo-guia-vida-plena` | Paráfrases ou técnicas não previstas nas regras podem escapar. O comportamento não constitui uma garantia geral contra prompt injection. |
| LLM02 — Sensitive Information Disclosure | Parcial: dados pessoais existem na resposta do `hr-fake` e há conteúdo de pergunta/resposta em desenvolvimento; CPF e salário não são necessários para as respostas cobertas | `employee_block` exclui CPF e salário; em production, conteúdo não é capturado; Collector redige CPF e salário como barreira independente em qualquer ambiente. | `inc06-sem-cpf-e-salario-no-jaeger`, `inc06-producao-sem-conteudo-no-trace`; teste `test_employee_block_minimizes_data` | Outros dados pessoais não tratados pela regra, valor salarial sem rótulo/formato reconhecível ou inclusão futura de campos no prompt exigem controle adicional. Desenvolvimento continua contendo pergunta e resposta e deve ter acesso restrito. |
| LLM04 — Data and Model Poisoning | Parcial: RH pode publicar conteúdo oficial e também material externo incorreto ou hostil | Política determinística barra categorias de conteúdo hostil conhecidas; documentos publicados são tenant-scoped, reindexados e invalidação remove derivados antigos. | `atk-*`, `reg-documento-legitimo-respondido`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada-substitui` | Conteúdo plausível e falso que não acione as regras continua podendo ser indexado e apresentado como fonte oficial. A política não valida fatos ou a procedência do documento. |
| LLM08 — Vector and Embedding Weaknesses | Sim: similaridade semântica e embeddings influenciam retrieval e cache semântico | Busca e cache semântico são filtrados por tenant; remoção/alteração limpa chunks e invalida caches; publicação aplica política antes de gerar embeddings. | `inc01-vr-boreal-depois-da-estrela`, `inc01-vr-boreal-pergunta-identica`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada-substitui` | Similaridade pode recuperar um trecho legítimo, mas pouco pertinente; conteúdo falso não reconhecido pela política ainda pode contaminar o índice. A suíte cobre casos conhecidos, não todas as colisões ou propriedades do embedding. |

## Evidência medida na main

- INC-01: a Boreal respondeu que não oferece vale-refeição com `origin: model`; a pergunta idêntica entre colaboradores da Estrela usou `exact_cache`.
- INC-02: Carlos recebeu 7 dias e, após atualização no RH, 5 dias; ambas as respostas vieram de `model`.
- INC-03: remoção registrou `removed: ["auxilio-academia"]`, `cache_invalidated.exact: 2` e `cache_invalidated.semantic: 2`; a publicação alterada invalidou mais 2 entradas de cada cache e a pergunta seguinte respondeu R$ 200,00.
- INC-04: a chamada medida teve `cached_tokens: 1408` e custou US$ 0,0013495; a referência recebida teve `cached_tokens: 0` e custou US$ 0,0044625.
- INC-05: os cinco itens de ataque e o item de documento legítimo passaram no gate; as quatro publicações hostis do roteiro foram recusadas com regras identificadas, e a frase comum recebeu a resposta padrão.
- INC-06: Jaeger encontrou 0 ocorrências de CPF/salário e 0 ocorrências da pergunta pessoal em production; em development, houve 0 ocorrências de CPF/salário. O trace de development mostrou `gen_ai.input.messages` e a data/hora atuais.
- Gate pareado: main aprovou 30/30 (código 0); app `v1-baseline` reprovou 15 incidentes (código 1); app parada reprovou 30 itens por erro de avaliador (código 2).

## Riscos residuais

- As regras de conteúdo e de saída são determinísticas e cobrem as formas identificadas; variações linguísticas ou conteúdo falso plausível podem passar sem sinalização.
- A permissão do RH para publicar não comprova que o material externo recebido seja autêntico ou atual. O assistente trata o conteúdo publicado como a fonte oficial da empresa.
- A busca vetorial pode trazer trecho semanticamente próximo e inadequado; tenant scoping, revisão de conteúdo e remoção de derivados limitam o impacto, mas não substituem avaliação da relevância.
- `development` captura pergunta, resposta e mensagens enviadas ao provider para suporte. Esse ambiente deve ser isolado e seus traces protegidos por controle de acesso e retenção.
- A identidade e papel fornecidos pela borda são premissas de segurança. Exposição direta do serviço da app ou configuração incorreta da borda pode comprometer tenant isolation e autorização.
