# Robô de Contas a Pagar

## 1. Matriz de viabilidade

Escala de 1 (ruim para RPA) a 5 (ótimo para RPA).

| Etapa | Regras claras | Dados estruturados | Volume | Repetição | Estabilidade do sistema | Decisão |
|---|:-:|:-:|:-:|:-:|:-:|---|
| Validação e classificação dos lotes recebidos | 5 | 3 (Exemplos de como deve ser colocado as informações pode estar claro mas ainda terá erros.) | 3 | 5 | 5 (Arquivos) | **Automatizar.** As regras nessa etapas são bem definidas, sua única variedade são como as informações são recebidas em cada arquivo |
| Digitar os lotes aprovados no ERP desktop | 5 | 5 | 3 | 5 | 3 (UI legada e sem API, mas o principal problema seria a dependencia de focar na janela do sistema) | **Automatização com PyAutoGUI**. Nessa etapa os procedimentos são bem repetitivos e demandam digitar manualmente as informações coletadas anteriormente, como se trata de um sistema em UI, o PyAutoGUI seria a única opção. |
| Extração de pendências do portal | 5 | 4 (Tabela HTML paginada via JS) | 3 | 5 | 4 (Depende do desempenho do PC) | **Automatização com Selenium.** Como se trata de informações em HTML o Selenium falicita a automatização desse processo |
| Aprovar faturas no portal (≤ alçada) | 5 | 5 | 2 | 5 | 4 (Depende do desempenho do PC) | **Automatizado, com limitação.** Por mais que seja uma etapa também repetitiva, em alguns casos as faturas ultrapassam o limite de alçada, onde não é aprovado de forma automatizada, necessitando decisão humana. |
| Raspar catálogo de preços de referência | 5 | 4 (HTML estático) | 3 | 4 | 4 (Pode depender do desempenho do PC e da internet) | **Automatização com requests e BeautifulSoup**. Se trata de coleta de informações em catálogo, o robo raspa as informações automaticamente, como é utilizado o BeautifulSoup, o robo sempre respeita os locais onde não é permitido sua utilização |
| Ler PDFs de faturas | 4 | 2 (Texto livre(Sem padrão determinado) e 3 leiautes diferentes) | 4 | 5 | 4 | **Automatização com Regex.** Lê automaticamente as informações em cada pdf, conseguindo buscar informações em forma de texto, mas caso o pdf seja escaneado ou corrompido é solicitado uma verificação humana. |
| Converter moeda (cotação) | 5 | 5 (API JSON) | 2 | 5 | 4 | **Automatizar.** Essa etapa ser automatizada diminui a possibilidades de erro durante o calculo de conversão, onde as informações de cotação são extraídas diretamente de API |
| Lançar faturas no ERP via API | 5 | 5 | 4 | 5 | 3 (A API apresenta bastante instabilidade: Erro 503) | **Automatização com retry e backoff.** Durante as verificações foi identificado uma grande quantidade de instabilidades durante o lançamento de faturas, principalmente pela instabilidade do ERP, com isso foi estruturado de modo que seja realizado diferentes tentativas de envio. |
| Avisar o gestor | 5 | 5 | 1 | 5 | 5 | **Automatizar (SMTP).** O envio de e-mail para o gestor sempre tem a mesma estrutura, com isso é totalmente automatizável, apenas alterando o arquivo anexado e as informações de envio |
| Tratar exceções e pendências | 2 | 2 | 1 | 2 | — | **Não automatizar.** São casos que apresentaram exceções, principalmente nas regras de Marketing e de limitação da alçada, o robo não pode tomar essas decisões de forma automatizada, por isso, é necessário a ação humana nesses casos |

---

## 2. AS-IS (processo humano atual)

1. O analista abre cada arquivo `lote_XX.csv` no Excel e corrige à mão valores e datas que estão fora do padrão.
2. Confere o CNPJ ou não e verifica se o valor ultrapassa o limite da alçada.
3. Para cada pagamento liberado, abre o ERP legado e digita ID, CNPJ, valor e vencimento diretamente no teclado.
4. Abre cada PDF de fatura, copia número, CNPJ/NIF, datas, valor e e-mail para uma planilha.
5. Consulta a cotação do dólar/euro num site e converte os valores na planilha.
6. Lança cada fatura no ERP.
7. Entra no Portal de Fornecedores e percorre as páginas de pendências.
8. Para cada fatura, escolhe o centro de custo, escreve a observação, aprova e anota o protocolo.
9. Consulta o catálogo de preços de referência quando precisa comparar valores.
10. Escreve um e-mail ao gestor com o resumo e anexa a planilha.

Problemas que podem ocorrer durante essas etapas: Erros de digitação, CNPJ inválido passando, faturas lançadas mais de uma vezes, nenhuma trilha de
auditoria e muito processo manual que demora muito tempo.

## 3. TO-BE (processo com o robô)

`python main.py tudo` executa, em ordem:

1. **lote**: Lê os arquivos CSVs, normaliza (espaços, `R$`, milhar/decimal, datas, máscara de CNPJ), valida
   o CNPJ pelos dígitos verificadores e aplica as regras de alçada e Marketing. Gera `saida/lote_resultado.csv`.
2. **catalogo**: Lê o `robots.txt`, respeita o `Crawl-delay` e a área proibida, percorre as páginas
   pelo botão "Próxima" e gera `saida/catalogo.csv`.
3. **faturas**: Busca USD e EUR em paralelo (asyncio), lê cada PDF com Regex, cruza com
   `fornecedores.xlsx`, converte para BRL e gera `saida/relatorio_faturas.xlsx` (faturas,
   pendências, resumo por fornecedor e anomalias).
4. **erp**: Fila produtor-consumidor com 3 workers envia as faturas para a API do ERP. Repete só em
   503 e em erro de rede, com backoff exponencial. Gera `saida/lancamentos_erp.csv`.
5. **portal**: Faz login com as credênciais fornecidas, extrai todas as pendências e aprova as que estão dentro da alçada (Select,
   iframe, confirm, comprovante em nova aba). Gera `portal_pendencias.csv` e `portal_aprovacoes.csv`.
6. **email**: Envia ao gestor o resumo do que foi feito por status, com o Excel em anexo.

Separadamente, com o ERP aberto: `python main.py desktop` digita os pagamentos `APROVADO` no ERP
legado e tira uma captura de tela antes e outra depois.

O humano passa a cuidar só das **exceções** listadas abaixo.

---

## 4. Regras de negócio e exceções

### 4.1 Lote: o que o robo está decidindo de forma automatizada

| # | Condição | Status | Efeito |
|---|---|---|---|
| 1 | Valor vazio, não numérico ou ≤ 0 | `ERRO_CRITICO` | **Interrompe o lote** (`break`); as linhas seguintes viram `NAO_PROCESSADO` |
| 2 | CNPJ com DV inválido ou sem 14 dígitos | `REJEITADO_CADASTRO` | Segue para a próxima linha (`continue`) |
| 3 | Valor > `LIMITE_ALCADA` (padrão 10.000,00) | `AUDITORIA` | Manda o lote para auditoria e segue para próxima linha (`continue`) |
| 4 | Fornecedor de categoria Marketing e valor > `LIMITE_MARKETING` (padrão 5.000,00) | `AUDITORIA` | Manda o lote para auditoria e segue para próxima linha (`continue`) |
| 5 | Demais | `APROVADO` | Segue para o ERP desktop |

### 4.2 O que volta para um humano

| Situação | Onde aparece | Quem trata |
|---|---|---|
| `AUDITORIA` | `lote_resultado.csv` | Analista sênior / Gestor com alçada |
| `REJEITADO_CADASTRO` | `lote_resultado.csv` | Cadastro de fornecedores |
| `ERRO_CRITICO` / `NAO_PROCESSADO` | `lote_resultado.csv` | Quem gerou o lote: corrigir o arquivo em lote e reenviar o arquivo |
| `AGUARDANDO_HUMANO` (Fatura do portal acima da alçada) | `portal_aprovacoes.csv` | Gestor com alçada aprova no portal |
| `ARQUIVO_ILEGIVEL`, `CAMPO_AUSENTE:<campo>`, `FORNECEDOR_NAO_CADASTRADO` | aba `pendencias` | Analista: digitação manual ou pedir nova via ao fornecedor / Cadastrar fornecedor |
| `NUMERO_DUPLICADO`, `VENCIMENTO_ANTES_EMISSAO`, `VALOR_ACIMA_ALCADA` | aba `anomalias` | Analista confere antes do pagamento (as faturas foram lançadas) |
| `FALHA` no ERP (400/401 ou 503 após `MAX_RETRIES` tentativas) | `lancamentos_erp.csv` | TI (Token/Sistema fora). Reexecutar o comando `erp` reenvia só as que falharam |

---

## 5. Sistemas, credenciais e entradas/saídas

| Etapa | Sistema | Credencial (variável no `.env`) | Entrada | Saída |
|---|---|---|---|---|
| lote | arquivos | — | `dados/lotes/*.csv`, `dados/fornecedores.xlsx` | `saida/lote_resultado.csv` |
| desktop | ERP legado (Tkinter) | — | `saida/lote_resultado.csv` | Registros no ERP + `saida/evidencias/*.png` |
| catalogo | `http://localhost:8000/catalogo/` | — (User-Agent com RA) | Páginas HTML | `saida/catalogo.csv` |
| faturas | API de cotação + arquivos | — | `dados/faturas/*.pdf`, `fornecedores.xlsx` | `saida/relatorio_faturas.xlsx` |
| erp | API REST do ERP | `ERP_TOKEN` (Bearer) | aba `faturas` | `saida/lancamentos_erp.csv` |
| portal | Portal de Fornecedores | `PORTAL_USUARIO`, `PORTAL_SENHA`, `RA` | Portal | `portal_pendencias.csv`, `portal_aprovacoes.csv` |
| email | SMTP | `SMTP_HOST/PORTA/TLS/USUARIO/SENHA` | arquivos de `saida/` | E-mail com anexo |

Todas as credenciais vêm de variáveis de ambiente ou do arquivo `.env`, que não é versionado. O `.env.example`
traz só os nomes e como deve ser configurado o arquivo `.env` . O comando `config` e os logs mascaram segredos/senhas (`****`) e e-mails (`f***@dominio`).

---

## 6. Controles e riscos

### 6.1 Limite de alçada

- `LIMITE_ALCADA` e `LIMITE_MARKETING` são parâmetros configuráveis (`.env`), não estão no código.
- **Quem define:** A diretoria financeira do cliente, por política formal de alçadas. Alterar o valor
  é uma mudança de controle: deve passar por pedido registrado, aprovação de quem tem alçada e
  versionamento do `.env` de produção num cofre de segredos/senhas, com auditoria de quem mudou e quando.
- O portal também tem o seu limite (R$ 10.000,00) do lado do servidor. Se o robô for configurado com
  um limite maior, o portal recusa e o robô registra `AGUARDANDO_HUMANO`. Mesmo com a configuração
  errada, o controle do sistema prevalece.

### 6.2 Segregação de funções

**O robô que lança também aprova?** Nesse momento, sim: o mesmo robô e a mesma conta
técnica (`robo.contas`) lançam faturas na API do ERP e aprovam faturas no portal. **Risco:** Existe apenas uma
única identidade que consegue criar e liberar um pagamento. Uma fatura fraudulenta que passasse pela
leitura de PDF poderia ser lançada e aprovada sem nenhum olho humano, e um erro de regra seria
replicado em escala.

**Recomendações:**

1. Usar contas de serviço **diferentes** para lançar (ERP) e para aprovar (portal), com
   permissões mínimas e definidas para cada uma.
2. Manter a aprovação automática só para valores baixos e recorrentes, com dupla aprovação
   humana acima da alçada (Onde já está implementado com o `AGUARDANDO_HUMANO`).
3. Fazer revisões humanas diáriamente por amostragem das aprovações do robô (`portal_aprovacoes.csv`
   + logs) e conciliar com os lançamentos do ERP.
4. Não deixar o robô alterar o cadastro de fornecedores (ele só lê o `fornecedores.xlsx`)

### 6.3 Duplicidade entre execuções

- O robô guarda em `robo/estado/estado.json` cada item **concluído**, gravado no momento em que é
  concluído.
- **erp:** Fatura presente no estado não gera POST: Sai como `JA_LANCADO` com `tentativas=0`. Se o
  estado se perder, o próprio ERP devolve `409`, que também vira `JA_LANCADO` sem novo envio.
- **portal:** Fatura já aprovada não é aprovada de novo. O robô repete o `centro_custo` e o
  `protocolo` que já estão gravados.
- **desktop:** Pagamento já digitado não é digitado novamente. O ERP legado também recusa ID repetido.
- **lote, faturas e catalogo:** Só leem e geram arquivos, então rodar de novo não tem efeito colateral.
- **e-mail:** Cada execução envia um resumo novo.

### 6.4 Interrupção no meio do processo (Ctrl+C, queda de rede, falta de energia)

- Como o estado é gravado item a item, ao reiniciar o robô **continua de onde parou**: Os itens que já estão
  concluídos são pulados e os pendentes são processados. Isso foi testado interrompendo o `erp` no
  meio: na retomada, nenhuma fatura recebeu um segundo `201`.
- **Janela de risco no portal:** Entre aceitar o `confirm` e gravar o estado existe um intervalo de
  milissegundos. Para reduzi-lo, o robô grava o estado **assim que o link do comprovante aparece**,
  antes de abrir a nova aba. Se cair depois disso, a retomada só abre o comprovante salvo para ler o
  protocolo e não aprova de novo.
- **Janela de risco no desktop:** O estado é gravado logo depois do ENTER. Se a queda acontecer
  entre o ENTER e a gravação, a retomada redigita aquele ID e o ERP mostra "Pagamento já lançado"
  (nada é gravado em dobro). Esse caso precisa de ação humana para fechar o aviso.

### 6.5 Estado e sistema divergentes

| Divergência | O que acontece | Como tratar |
|---|---|---|
| Estado diz "lançado", mas o ERP **não** tem o registro (ex.: ERP restaurado de backup, ambiente resetado) | O robô **não reenvia** (confia no estado) e a fatura sai como `JA_LANCADO`, o que é um **falso positivo** | Conciliação diária ERP × `lancamentos_erp.csv`. Ao detectar a divergência, rodar `python main.py erp --limpar-estado`: como o ERP responde `409` para o que já existe, reenviar tudo é seguro |
| ERP tem o registro, mas o estado não (ex.: estado apagado, outra máquina) | O robô envia o POST, o ERP responde `409` e o robô registra `JA_LANCADO` sem duplicar | Nenhuma ação |
| Estado diz "aprovada", mas o portal não registrou | Não reaprova | Conferência por amostragem. Para reaprovar, apagar a entrada da fatura (ou `--limpar-estado`). O portal gera o mesmo protocolo para a mesma fatura e centro de custo |
| `estado.json` corrompido | O robô registra `ERROR` e começa com estado vazio. As proteções do próprio sistema (409, "já lançado") evitam duplicidade no ERP, mas **não** no portal | Restaurar o arquivo ou conferir o portal antes de reexecutar |

Regra geral: **o sistema de destino é a fonte da verdade**. O estado é só um otimizador e um
mecanismo de retomada, e não deve ser usado como comprovante de lançamento.
