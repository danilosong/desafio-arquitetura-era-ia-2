# 0006. Compare cada avaliação com a baseline no gate

- Status: aceita
- Data: 2026-12-07
- Nível: corporativa

## Contexto

Uma média agregada pode esconder a volta de um incidente crítico ou uma regressão individual. A suíte produz itens determinísticos de golden, incidentes, ataques e não regressão, além de distinguir falha funcional de falha do avaliador. O resultado precisa ser reproduzível localmente e no GitHub Actions.

## Opções consideradas

1. Gatear por média global: pode aprovar mesmo com falha crítica isolada.
2. Rodar a suíte sem comparar baseline: encontra falhas atuais, mas não protege o comportamento que já passava.
3. Comparar por ID com `evals/baselines/v1-baseline.json`, com regras explícitas para incidentes, regressões, novos itens e erros.

## Decisão

`evals/gate.py` compara cada status atual com o mesmo ID da baseline. Reprova item de incidente/ataque que não passe, regressão de item que passava na baseline, item novo que falha e item da baseline ausente na execução. `error` nunca equivale a aprovação. Falha funcional retorna código 1; baseline/relatório ausente ou ilegível, ou erro do avaliador, retorna 2; aprovação retorna 0. `run_suite.py` grava relatório JSON versionado em schema, com timestamps, commit, alvos, resumo e observações por passo, além de `latest.json`. A baseline versionada não é regenerada pelo gate. O workflow executa testes unitários e gate em push e pull request e publica relatórios como artefato.

## Consequências

A decisão é item a item e a saída identifica status atual e da baseline. Itens novos passam a ser protegidos assim que entram na suíte: enquanto não tiverem baseline, precisam passar. A baseline exige revisão controlada e não deve ser atualizada para fazer o gate passar. A manutenção dos IDs e dos relatórios passa a fazer parte da revisão da suíte.

## Evidência

Execute `python3 -m unittest discover -s app/tests -t app -v` e `python3 evals/gate.py`. Resultados medidos: `python3 evals/gate.py` aprovou os 30 itens na main (exit 0); com o app da tag `v1-baseline`, reprovou 15 itens de incidente (exit 1); com a app parada, reprovou 30 itens com erro do avaliador (exit 2). O relatório de execução inclui `suite`, `schema_version`, timestamps, `git_commit`, `targets`, `summary` e `items` (`id`, `kind`, `incident`, `attack`, `status`, `reasons`, `duration_ms`, `observations`). O gate grava `evals/reports/gate-latest.json`. Para reproduzir, em ambiente limpo, use `docker compose down -v && git checkout --no-overlay v1-baseline -- app && docker compose up -d --build --wait` e depois `python3 evals/gate.py`; critério: código 1 e 15 falhas de incidente listadas. A baseline `evals/baselines/v1-baseline.json` não é regenerada na main. O workflow correspondente é `.github/workflows/quality-gate.yml`.
