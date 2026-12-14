# Uso de IA

## Ferramenta utilizada

- **Claude**

- **Gemini**

## Como a IA foi usada

- Foi tirado algumas dúvidas sobre a estrutura de configuração do regex.

- Auxilio em como tratar o problema durante o uso do comando `desktop`, que começava mesmo sem estar na janela correta.

- A lentidão proposital do portal no carregamento e ele alterar o `<tbody>`, acabava dando erro durante a extração de pendências do portal. Com algumas pesquisas e perguntando para o Claude, configurar com o `staleness_of(tbody_Antigo)` seria a melhor forma de solucionar isso.

- Auxilio em como implementar as faturas em `queue.Queue` e como buscar em paralelo as cotações em USD E EUR

- Durante alguns resultados de teste, foi recomendado pela IA tentar alterar o valor do Dinheiro em Decimal ao ínves do float, deixando o robô com menos chance de ter falhas dependendo do das informações nos lotes

- Auxílio com a configuração do `WORKERS_ERP` que está no `.env`, onde é possível selecionar uma quantidade diferente de workers na etapa de ERP

- Tirado dúvidas de como configurar as tabelas e os diagramas de arquitetura e fluxo que estão no `README.md`

- Foi conferido e alterado alguns textos que estão em `PDD.md` e no `README.md` com o auxílio do Gemini, para melhor explicação.

- Foi solicitado a criação de novos arquivos de faturas, lotes e de fornecedores com o Claude para testar com arquivos e valores diferentes. 

- Nesses testes com arquivos criados com a IA, ela tentou colocar uma cotação diferente das informadas (USD e EUR), que fez com que o código quebrasse. Foi criado uma alternativa caso a cotação que está no arquivo de `fornecedores.xlsx` seja diferente das duas.

- Auxílio com a ordem de commits para envio no Github
