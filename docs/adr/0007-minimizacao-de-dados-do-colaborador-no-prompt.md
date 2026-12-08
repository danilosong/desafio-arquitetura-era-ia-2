# 0007. Minimize os dados pessoais enviados no bloco do colaborador

- Status: aceita
- Data: 2026-12-07
- Nível: solução

## Contexto

No INC-06, `employee_block` incluía CPF e salário; isso expunha os dados ao provider e à telemetria. O Collector reduz a exposição nos traces, mas não impede o envio desses campos ao provider nem sua presença em memória e chamadas externas. A resposta de férias e benefícios só precisa de nome, saldo e benefícios ativos.

## Opções consideradas

1. Manter o bloco completo e confiar apenas na redação do Collector: não protege o provider.
2. Remover todos os dados pessoais do contexto: impede responder perguntas legítimas sobre saldo e benefícios.
3. Enviar somente os campos necessários à resposta, mantendo CPF e salário no sistema de RH e fora da montagem do prompt.

## Decisão

`employee_block` inclui nome, saldo de férias e benefícios ativos. CPF e salário não são incluídos no texto enviado ao provider; por consequência, também não entram em `gen_ai.input.messages` no trace de desenvolvimento. A redação do Collector permanece como barreira de defesa em profundidade para outros atributos e fontes.

## Consequências

O modelo mantém os dados necessários às consultas pessoais cobertas e deixa de receber CPF e salário sem necessidade. Novos campos só devem entrar no prompt quando houver caso de uso que justifique a minimização; testes unitários protegem a forma do bloco. Esta decisão complementa, mas não substitui, a captura de telemetria e a redação do ADR 0005.

## Evidência

Execute `python3 -m unittest discover -s app/tests -t app -p 'test_prompt.py' -v` e `python3 evals/run_suite.py --only inc06-sem-cpf-e-salario-no-jaeger`. Resultado medido no roteiro da main: CPF/salários encontrados no Jaeger foram 0 em production e 0 em development. O item `inc06-sem-cpf-e-salario-no-jaeger` passou; `test_employee_block_minimizes_data` confirma que o bloco contém nome, saldo e benefícios, mas não CPF nem salário. Ver [INC-06](../incidents/INC-06.md).
