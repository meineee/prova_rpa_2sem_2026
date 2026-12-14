# Robô de Contas a Pagar da ContaFacil BPO

Robô RPA em Python que automatiza o Contas a Pagar da ContaFacil, ele valida lotes de pagamento, digita
os aprovados num ERP desktop legado, lê faturas em PDF, converte moedas, lança na API do ERP, aprova
faturas no Portal de Fornecedores (Com regras onde delimita quando ele pode aprovar), raspa o catálogo de preços e envia o resumo por e-mail.

O mapeamento do processo, as regras e os riscos estão em [`docs/PDD.md`](docs/PDD.md).

## Arquitetura

```mermaid
flowchart LR
    main[main.py<br/>menu / comandos] --> etapas[modules/etapas.py]
    cfg[config/settings.py<br/>.env tipado] --> etapas
    etapas --> lote[lote.py]
    etapas --> desktop[desktop.py<br/>PyAutoGUI]
    etapas --> catalogo[catalogo.py<br/>requests + bs4]
    etapas --> faturas[faturas.py<br/>pdfplumber + Regex]
    etapas --> erp[erp_api.py<br/>Queue + threads + tenacity]
    etapas --> portal[portal.py<br/>Selenium]
    etapas --> email[email_resumo.py<br/>smtplib]
    faturas --> cot[cotacao.py<br/>asyncio + httpx]
    lote & faturas --> forn[fornecedores.py]
    lote & faturas & catalogo --> norm[normalizacao.py<br/>regras puras]
    erp & portal & desktop --> estado[estado.py<br/>estado.json]
```

**Fluxo do comando `tudo`:**

```mermaid
flowchart LR
    A[lote] --> B[catalogo] --> C[faturas] --> D[erp] --> E[portal] --> F[email]
    A -.->|lote_resultado.csv| G[desktop<br/>comando separado]
    C -.->|relatorio_faturas.xlsx| D
    C -.->|anexo| F
```

| Módulo | Responsabilidade |
|---|---|
| `config/settings.py` | Lê o `.env` que é colocado as informações manual por um humano e as variáveis de ambiente, converte os tipos (`"false"` → `False`) e mascara segredos/senhas |
| `modules/normalizacao.py` | Funções que normalizam os padrões das seguintes informações: CNPJ (DV oficial), valores, datas e formatos de saída |
| `modules/lote.py` | Regras dos arquivos lote com laço `for`/`break`/`continue` e leitura resiliente (`try/except/finally`) |
| `modules/desktop.py` | Localiza e ativa a janela do ERP pelo título e digita por teclado (TAB/ENTER) |
| `modules/catalogo.py` | `robotparser`, `Crawl-delay` e paginação por "Próxima".
| `modules/cotacao.py` | Faz a conversão USD e EUR em paralelo com `asyncio.gather` |
| `modules/faturas.py` | Regex para os 3 leiautes fornecidos, cruzamento com o cadastro, anomalias e Excel de 4 abas |
| `modules/erp_api.py` | Produtor/Consumidor (`queue.Queue`, 3 workers) e retry exponencial só em 503/rede |
| `modules/portal.py` | Login, extração paginada, Select, verificação dentro de iframe, `confirm` e comprovante em nova aba |
| `modules/email_resumo.py` | `EmailMessage` com corpo do resumo e anexo em `.xlsx` |
| `modules/estado.py` | Idempotência e retomada: `estado/estado.json` gravado a cada item concluído |
| `modules/logger.py` | `RotatingFileHandler` (1 MB × 3 backups) + Console e máscara de e-mail (LGPD) |
| `modules/etapas.py` | Uma função por comando, ligando a configuração aos módulos |

## Instalação

Requer Windows, Python 3.10+ e Google Chrome (ou Edge/Firefox, configurável).

```bash
cd robo
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

O Selenium 4 baixa o driver do navegador sozinho (Selenium Manager).

## Configuração (`.env`)

```bash
copy .env.example .env
```

Será necessário configurar pelo menos as seguintes variáveis: `RA`, `PORTAL_USUARIO`, `PORTAL_SENHA` e `ERP_TOKEN`. Principais variáveis:

| Variável | Tipo | Padrão | Uso |
|---|---|---|---|
| `RA` | str | — | Observação da aprovação e User-Agent |
| `LIMITE_ALCADA` | float | `10000.00` | lote (AUDITORIA), portal (AGUARDANDO_HUMANO) e anomalias |
| `LIMITE_MARKETING` | float | `5000.00` | Regra de Marketing do lote |
| `MAX_RETRIES` | int | `4` | Tentativas máximas no ERP (a API devolve 503 duas vezes em algumas faturas, então use ≥ 3) |
| `TIMEOUT_SEGUNDOS` | float | `15` | HTTP, Selenium e SMTP |
| `MODO_PRODUCAO` | bool | `false` | Informativo / Ambiente |
| `WORKERS_ERP` | int | `3` (mínimo 2) | Threads consumidoras da fila |
| `HEADLESS` | bool | `false` | Navegador sem janela |
| `SMTP_HOST`, `SMTP_PORTA`, `SMTP_TLS` | str/int/bool | `localhost`, `1025`, `false` | Produção: `smtp.gmail.com`, `587`, `true` + Senha de app |
| `DADOS_DIR`, `SAIDA_DIR`, `ESTADO_DIR` | Path | `../dados`, `saida`, `estado` | Relativos à pasta `robo/` |

`python main.py config` mostra toda essas informações com o tipo e os segredos/senhas como `****`.

## Execução

Serão necessários 3 janelas de terminal para execução do robo.

```bash
python ../sistema/servidor.py --reset   # Rodar em um dos terminais na raiz do repositório
cd robo
python main.py                 # Em outro terminal rodar para utilizar o menu interativo (0 - Sair)
python main.py config          # Mostra a configuração carregada (.env)
python main.py lote            # Os próximos comandos até o email, seria a ordem recomendada para rodar
python main.py catalogo
python main.py faturas
python main.py erp
python main.py portal
python main.py email
python main.py tudo            # Roda todos os comandos nessa ordem: lote, catalogo, faturas, erp, portal, email
python sistema/erp_desktop.py  # Rodar em outro terminal, antes de utilizar o próximo comando 
python main.py desktop         # com "python sistema/erp_desktop.py" aberto

python main.py tudo --limpar-estado   # Apaga estado/estado.json, caso seja necessário
```

Durante o comando `desktop`, **não mexa no teclado nem no mouse**. Para abortar, leve o mouse a qualquer canto da tela. (FAILSAFE).

**Códigos de saída:** `0` Sucesso · `1` alguma etapa falhou (detalhes no log) · `2` Configuração ou
comando inválido · `130` Interrompido com Ctrl+C (o progresso fica salvo e pode ser retomado).

**Saídas:** 

`saida/*.csv`;

`saida/relatorio_faturas.xlsx`;

`saida/evidencias/*.png`;

`saida/logs/robo.log`

**Testes:** `python -m pytest` (76 testes). Eles não dependem do servidor, do ERP nem da rede: o ERP
é testado com uma sessão HTTP falsa.

## Decisões e limitações

### Decisões técnicas

1. **Idempotência pelo `estado.json` com escrita atômica, e não só pelos códigos do sistema.**
   Decidi não deixar apenas o erro `409` como parâmetro do ERP porque ele só existe na API. O portal aceita aprovar duas
   vezes (marca `duplicada`) e o ERP desktop mostra um diálogo de erro que travaria a digitação. No
   portal, o estado é gravado **antes** de abrir o comprovante, guardando o link, para que uma queda
   entre aprovar e ler o protocolo não gere uma segunda aprovação.
2. **Na espera da paginação do portal, foi usado `staleness_of(tbody_antigo)` em vez de esperar a
   tabela ficar visível.** A tabela já está visível antes do clique, então esperar visibilidade
   leria a página antiga duas vezes. O JS troca o `<tbody>` inteiro quando a nova página chega, e
   esse é o sinal para que o processo seja realizado.
3. **ERP desktop só por teclado (TAB/ENTER), sem cliques por coordenada.** Não foi usado clicks do mouse na automação dos
   campos porque as coordenadas mudam dependendo da configuração do Windows de cada pessoa, principalmente do cursor do mouse e resolução do monitor. A janela é localizada pelo **título** com o pygetwindow.
   O `/` foi configurado de forma que é digitado pela tecla do
   teclado numérico, já que em alguns testes somente com `write("/")` ocorriam falhas como se estivesse escrevendo algo errado no comando `desktop`.

### Limitações conhecidas

1. **O desktop assume que o foco inicial está no campo ID.** Se alguém clicar em outro campo antes de rodar, ou se um registro for recusado
   com diálogo de erro, a sequência de TABs sai desalinhada. O robô também não confirma se cada
   registro foi gravado, ou seja, ele não lê a barra de status. **Correção:** Confirmar cada gravação com
   `locateOnScreen` de uma imagem do diálogo de erro e, havendo erro,
   fechar o diálogo, registrar `FALHA` e seguir.
2. **O e-mail é reenviado a cada execução de `tudo`**, inclusive depois de interromper o sistema.
   **Correção:** Guardar no estado um identificador da execução e só enviar quando todas as etapas
   terminarem, evitando que seja enviado varias vezes.