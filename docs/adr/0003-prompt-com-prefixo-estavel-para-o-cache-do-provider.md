# 0003. Mantenha o conteúdo estável no prefixo do prompt

- Status: aceita
- Data: 2026-12-07
- Nível: software

## Contexto

Na reprodução do INC-04 na app recebida, as duas chamadas `answer` tiveram `cached_tokens: 0`, 1.643/1.645 tokens de entrada e custos de US$ 0,0045175/US$ 0,0044625. Na main, a segunda chamada reutilizou 1.408 tokens e custou US$ 0,0013495. O relatório do incidente mostrava custo diário médio de US$ 1,59 antes e US$ 5,43 após 12/08 (~3,4×). A alteração de 12/08 colocou a data/hora com segundos no início do system prompt; essa parte muda entre chamadas e antecede o MANUAL estático de 5.759 caracteres (~1.440 tokens), que seria suficiente para o cache por prefixo a partir de 1.024 tokens.

## Opções consideradas

1. Remover a data/hora: recupera estabilidade, mas perde a informação atual pedida pelo produto.
2. Deixar o prompt como estava e aceitar custo cheio: mantém simplicidade, sem corrigir a causa do aumento.
3. Manter o MANUAL estático primeiro e colocar a data/hora no final do system prompt, antes do conteúdo variável subsequente.

## Decisão

`system_prompt()` emite primeiro o MANUAL e acrescenta a data/hora atual ao final. Assim, com pelo menos 1.408 tokens estáveis (11 blocos de 128 dentro dos ~1.440 tokens do MANUAL), a parte repetida é tarifada a US$ 0,25/1M em vez de US$ 2,50/1M. A chamada da main com 1.643 tokens de entrada, 1.408 cached e 41 tokens de saída custa `235 × US$ 2,50/1M + 1.408 × US$ 0,25/1M + 41 × US$ 10/1M = US$ 0,0013495`. A referência recebida com 1.645 tokens de entrada, nenhum cached e 35 de saída custa `1.645 × US$ 2,50/1M + 35 × US$ 10/1M = US$ 0,0044625`. Economia observada nessa comparação: US$ 0,003113 por chamada (cerca de 69,8%). O preço é US$ 2,50/1M tokens de entrada, US$ 0,25/1M cached e US$ 10/1M de saída.

## Consequências

A informação temporal continua disponível e chamadas próximas podem reaproveitar o prefixo. Mudanças no começo do MANUAL ou alterações de tokenização podem reduzir o trecho comum; acompanhar `cached_tokens` em chamadas `answer` detecta a regressão. Em `development`, as mensagens do modelo são capturadas no span para confirmar que a data/hora permanece ao final do system prompt.

## Evidência

Execute `python3 evals/run_suite.py --only inc04-prefixo-reaproveitado-no-provider`. Resultado medido na main: item aprovado; segunda chamada `answer` teve `cached_tokens: 1408` e custo de US$ 0,0013495, contra `cached_tokens: 0` e US$ 0,0044625 na referência recebida. Para conferir que a data/hora atual segue no prompt: a execução `development` do roteiro encontrou no span `chat gpt-fake-large` o atributo `gen_ai.input.messages` com `Data e hora atual: 2026-12-07T22:44:47.203007-03:0` (prefixo impresso pela coleta). O item `inc04-prefixo-reaproveitado-no-provider` passou no gate. Ver também `python3 -m unittest discover -s app/tests -t app -v`. Ver [INC-04](../incidents/INC-04.md).
