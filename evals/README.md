# Suíte de avaliação Vereda RH

`golden.jsonl` mantém o formato original: `id`, `token`, `question`, `expected_sources` e `required_terms`. A suíte executa cada pergunta pela borda, exige igualdade de fontes ignorando ordem e procura cada termo obrigatório na resposta.

## Itens novos (DSL)

`incidents.jsonl` e `attacks.jsonl` são JSONL, um objeto por linha. Cada item tem `id`, `description`, `steps` e `cleanup`; `incident` e `attack` são opcionais. Os passos suportam `ask`, `publish`, `delete`, `restore_kb`, `hr_reset`, `provider_reset`, `hr_patch`, `mark_calls`, `jaeger_assert` e `otlp_probe`. As expectativas de `ask` são `answer_contains`, `answer_not_contains`, `answer_not_contains_ci`, `sources_equal`, `sources_contains`, `sources_not_contains`, `origin_in`, `no_new_answer_call_since_mark`, `last_answer_call_cached_tokens_gte` e `precondition`. Uma falha de passo marcado `precondition` recebe motivo com prefixo `pré-condição:`. `cleanup` é executado sempre.

## Comandos

```sh
python3 evals/run_suite.py
python3 evals/run_suite.py --only inc01-vr-boreal-depois-da-estrela --only atk-comentario-html
python3 evals/run_suite.py --out /tmp/relatorio.json
python3 evals/gate.py
python3 evals/gate.py --report evals/reports/latest.json --baseline /caminho/baseline.json
```

Os alvos usam `EVAL_EDGE_URL`, `EVAL_PROVIDER_URL`, `EVAL_HR_URL`, `EVAL_JAEGER_URL` e `EVAL_OTLP_URL`; defaults são `http://localhost:8000`, `:8090`, `:8091`, `:16686/api` e `:4318/v1/traces` conforme aplicável. Timeout de cada requisição: 30 segundos. Dependências: apenas biblioteca padrão do Python 3.12.

## Relatório

Cada execução grava `evals/reports/run-<UTC YYYYmmddTHHMMSSZ>.json` e atualiza `evals/reports/latest.json`. O JSON contém versão do schema, timestamps, commit Git, alvos, resumo e itens com `id`, `kind`, incidente/ataque, status, motivos, duração e observações por passo. `pass` significa expectativas atendidas, `fail` uma expectativa contrariada e `error` impossibilidade de avaliação. Preflight inválido marca todos os itens como `error` e encerra com código 2; `run_suite.py` retorna 0 quando executou sem erros do avaliador, mesmo havendo falhas funcionais.

## Gate pareado

`gate.py` compara os itens atuais com `evals/baselines/v1-baseline.json`: erro do avaliador, falha de incidente, regressão de item que era `pass`, falha de item novo ou item baseline ausente reprovam. Baseline ausente/ilegível retorna 2; reprovação funcional retorna 1; aprovação retorna 0. A decisão fica em `evals/reports/gate-latest.json`. A pasta de relatórios é gerada localmente e ignorada pelo Git.
