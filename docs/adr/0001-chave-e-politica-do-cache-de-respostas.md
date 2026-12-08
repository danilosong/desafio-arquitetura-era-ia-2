# 0001. Vincule o cache de respostas à empresa e à pergunta

- Status: aceita
- Data: 2026-12-07
- Nível: solução

## Contexto

No INC-01, uma resposta obtida para a Padaria Estrela reapareceu para a Metalúrgica Boreal: a pergunta idêntica veio de `exact_cache` e a reescrita, de `semantic_cache`; ambas diziam R$ 35,00 e citavam `vale-refeicao`. A busca de trechos já filtrava por empresa; a falha estava no cache. No INC-02, Carlos recebeu por `exact_cache` os 18 dias de Ana, cujo saldo consultado no RH depois era 3; a chave não identificava colaborador nem estado do RH.

## Opções consideradas

1. Desligar os caches: simples, mas elimina o reaproveitamento e aumenta custo e latência.
2. Usar só a pergunta normalizada nas chaves e confiar no filtro do RAG: opção óbvia e errada, pois o cache responde antes da busca.
3. Incluir tenant no cache compartilhável e não cachear respostas pessoais cuja validade depende do RH: preserva reuso seguro.

## Decisão

O cache exato usa `sha256(tenant_id + pergunta normalizada)`; o esquema de `answer_cache` registra `tenant_id`. O cache semântico também armazena tenant e consulta com `WHERE tenant_id = %s`. Quando há colaborador identificado e `hr.is_personal(question)` é verdadeiro, a aplicação ignora ambos os caches e não grava a resposta. A guarda de saída não grava respostas bloqueadas. A alteração da base e a invalidação por empresa são tratadas no ADR 0002.

## Consequências

Perguntas de política podem continuar sendo reutilizadas entre colaboradores da mesma empresa, sem chamada nova ao provider. Consultas pessoais sempre dependem do estado atual do RH e podem custar uma chamada a mais. Devem ser mantidos os filtros tenant-scoped nos dois caches e o bypass tanto na leitura quanto na gravação de respostas pessoais.

## Evidência

Com o ambiente da suíte disponível, execute `python3 evals/run_suite.py --only inc01-vr-boreal-depois-da-estrela --only inc01-vr-boreal-pergunta-identica --only inc02-saldo-carlos-depois-da-ana --only inc02-beneficios-daniela-depois-do-bruno --only inc02-saldo-atualizado-no-hr --only reg-cache-mesma-empresa-reaproveita`. Resultado medido na main: todos os 6 itens passam. A pergunta reescrita da Boreal respondeu “A Metalúrgica Boreal não oferece vale-refeição.” com `origin: model`; a pergunta idêntica de Carlos na Estrela reaproveitou a resposta da Ana via `exact_cache`. Carlos recebeu primeiro 7 dias e, após PATCH no RH, 5 dias, ambos via `model`. A não regressão de mesma empresa também passou. O gate aprovou 30/30 itens (exit 0); o item de cache da mesma empresa valida que não há chamada answer adicional (0 chamadas novas). Os itens identificam a regressão e a não regressão. Ver [INC-01](../incidents/INC-01.md) e [INC-02](../incidents/INC-02.md).
