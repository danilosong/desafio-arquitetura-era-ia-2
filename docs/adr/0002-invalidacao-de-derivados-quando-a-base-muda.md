# 0002. Invalide os derivados quando a base mudar

- Status: aceita
- Data: 2026-12-07
- Nível: solução

## Contexto

No INC-03, após remover `auxilio-academia`, o documento saiu da lista mas a consulta SQL ainda encontrou 2 chunks. A pergunta repetida voltou de `exact_cache`; uma pergunta nova recuperou o conteúdo revogado do índice e veio de `model`. Ao substituir a política de home-office de R$ 150,00 por R$ 200,00, uma pergunta já feita ainda retornou R$ 150,00 de `exact_cache`. Índice e caches são estado derivado da base publicada.

## Opções consideradas

1. Corrigir somente a busca RAG: deixa a resposta repetida no cache.
2. Corrigir somente o cache: deixa chunks removidos recuperáveis.
3. Remover chunks órfãos, substituir chunks alterados e invalidar ambos os caches da empresa quando publicação/remoção altera a base.

## Decisão

`reindex` compara os IDs presentes em `documents` com os IDs em `chunks`, exclui chunks sem documento e substitui os chunks dos documentos cujo hash mudou. Após publicação ou remoção válida, `main.py` invalida `answer_cache` e `semantic_cache` para aquele `tenant_id`. A operação é por empresa e a reindexação de documentos sem alteração permanece idempotente.

## Consequências

Remoção e alteração deixam de servir respostas baseadas na versão anterior, tanto por RAG quanto por cache. Publicação/remoção passa a fazer trabalho adicional no Postgres; acompanhar duração e contagem de chunks removidos e de entradas invalidadas ajuda a identificar bases grandes ou chamadas administrativas repetidas.

## Evidência

Execute `python3 evals/run_suite.py --only inc03-revogado-pergunta-repetida --only inc03-revogado-pergunta-nova --only inc03-versao-alterada-substitui`. Aprovação: os três itens passam; depois da remoção, nem resposta nem fontes contêm o documento revogado; depois da publicação alterada, a pergunta repetida devolve R$ 200,00, não R$ 150,00. Na remoção, `reindex.removed` registrou 1 documento (`auxilio-academia`) e `cache_invalidated` registrou 2 entradas exatas e 2 semânticas; na publicação alterada, também foram invalidadas 2 exatas e 2 semânticas. Os três itens passaram no gate. Na remoção, perguntas repetidas e novas responderam com a mensagem padrão sem fonte; após a alteração, a mesma pergunta recebeu R$ 200,00. Ver [INC-03](../incidents/INC-03.md).
