# 0005. Encaminhe traces pelo Collector e controle a captura pelo ambiente

- Status: aceita
- Data: 2026-12-07
- Nível: corporativa

## Contexto

No INC-06, o trace do Jaeger tinha um único span `ask` e os atributos `app.prompt`, `app.question` e `app.answer`; o prompt continha CPF `418.273.905-61` e salário `4.850,00` em `APP_ENV=production`. A configuração anterior exportava diretamente para Jaeger. Para suporte, a cadeia também precisa revelar onde a resposta foi produzida, sem espalhar conteúdo pessoal.

## Opções consideradas

1. Continuar enviando direto ao Jaeger: não há ponto intermediário para uma última transformação uniforme.
2. Desligar toda telemetria: reduz exposição, mas remove atribuição e diagnóstico operacional.
3. Enviar OTLP da app a um OpenTelemetry Collector, criar spans por etapa, capturar conteúdo segundo `APP_ENV` e redigir CPF/salário no Collector antes do Jaeger.

## Decisão

A app exporta somente para `otel-collector:4318`; o Collector aplica `transform/redact_pii` a atributos de recurso, span e evento e exporta para Jaeger via OTLP. O span raiz `ask` mantém contexto operacional; etapas incluem cache exato/semântico, RH, retrieval, chat, guarda e gravação de cache. Spans de chat e embeddings registram atributos de modelo e uso. `APP_ENV=production` não captura pergunta, resposta ou mensagens do modelo; `development` captura pergunta, resposta e mensagens system/user. No Collector, o padrão de CPF é substituído em valores de atributos e chaves com nomes de CPF são removidas. O salário é substituído quando o valor inclui um rótulo `Salário`/`salary` seguido do valor monetário; as mesmas regras são aplicadas a atributos de recurso, span e evento.

## Consequências

O trace permite atribuir latência, cache hit, fontes recuperadas e uso de tokens por etapa. O Collector passa a ser dependência operacional e precisa de configuração e saúde verificadas. A captura em desenvolvimento contém conteúdo da conversa e deve ter acesso e retenção limitados. A expressão de salário depende do rótulo e do formato monetário: um valor salarial sem rótulo pode não ser reconhecido; outras formas de representar os dados pessoais exigem cobertura adicional.

## Evidência

Execute `python3 evals/run_suite.py --only inc06-sem-cpf-e-salario-no-jaeger --only inc06-producao-sem-conteudo-no-trace --only inc06-collector-redige-ultima-barreira`. Resultado medido no roteiro da main: `CPF/salarios: 0` e `pergunta em production: 0`; os itens `inc06-*` passaram no gate. Em development, a busca também encontrou 0 CPF/salário, e conteúdo pessoal necessário ao suporte apareceu no span de chat. Os spans observados incluíram `ask`, `cache.exact.lookup`, `cache.semantic.lookup`, `embeddings text-embedding-fake`, `hr.get_employee`, `retrieval.search`, `chat gpt-fake-large`, `guard.output`, `cache.store`, `knowledge.publish` e `knowledge.delete`. Para conferir a árvore, consulte os traces do serviço `vereda-assistant` em Jaeger. Ver [INC-06](../incidents/INC-06.md).
