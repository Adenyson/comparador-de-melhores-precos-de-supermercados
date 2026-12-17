<div align="center">

# 🛒 Comparador de Melhores Preços de Supermercados

**Onde a compra sai mais barata hoje — sem abrir folheto por folheto.**

Todo dia o programa lê os folhetos e as ofertas das lojas escolhidas,
compara o preço no aplicativo de cada produto e mostra, numa página
simples no celular e no computador, onde está mais barato.

[![Versão](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FAdenyson%2Fcomparador-de-melhores-precos-de-supermercados%2Fmain%2Fsite%2Fversao.json&query=%24.versao&label=vers%C3%A3o&color=1565c0)](#-versão-automática)
[![Varredura diária](https://img.shields.io/badge/varredura-di%C3%A1ria%2009h35-2e7d32)](#-como-funciona)
[![Histórico](https://img.shields.io/badge/hist%C3%B3rico-PostgreSQL-336791)](#-hist%C3%B3rico-de-pre%C3%A7os)
[![Preço inventado](https://img.shields.io/badge/pre%C3%A7o%20inventado-nunca-c62828)](#-regras-da-casa)

</div>

---

## ✨ O que o programa faz

- 📄 **Lê os folhetos do dia** das lojas ativas e extrai produto, preço
  no app, unidade e validade.
- 📸 **Lê ofertas do Instagram** das lojas que só postam lá (foto,
  carrossel e vídeo), extraindo produto e preço da legenda e do texto
  da imagem.
- 🏆 **Compara loja por loja** e destaca o menor preço de cada produto.
- 🧾 **Monta a lista de compras** e mostra quanto a lista inteira sai em
  cada mercado, item por item, com a foto do produto ao lado.
- 📈 **Guarda o histórico de preços** no banco, com gráfico de linha por
  produto: dá para ver se o preço de hoje é barato ou caro de verdade.
- 🔎 **Busca fora dos folhetos** quando o produto não aparece, e deixa
  acompanhar o produto dia após dia.
- 📱 **Funciona no celular e no computador**, com aplicativo Android.

> **Regra de ouro:** só o **preço no app** conta como preço pago. Item
> sem preço no app aparece como “sem preço no app” — preço normal ou de
> cartão da loja nunca entra na comparação, e **nenhum preço é
> inventado**: o que a leitura não confirma, fica de fora.

---

## ⚙️ Como funciona

```text
Folhetos (PDF/imagem) ─┐
Instagram das lojas ───┼─► varredura ─► PostgreSQL ─► página / app
Catálogo online ───────┘   (OCR +        (histórico)   (comparação,
                            extração)                   lista, gráfico)
```

1. **Varredura diária às 09:35** (America/Sao_Paulo) no servidor, e a
   qualquer momento pelo botão **Forçar atualização** da página.
2. **Folhetos do dia**: a varredura comum lê **apenas os folhetos
   válidos do dia atual** — sem período e sem folheto vencido. Baixa as
   páginas, lê com OCR de IA leve (RapidOCR, só processador; Tesseract
   como reserva), extrai produtos e preços no app, classifica e busca a
   foto oficial do produto ou recorta a do próprio folheto.
   A fonte de cada loja é **dinâmica**: página de ofertas e identificador
   da loja na rede vêm do cadastro no banco (`fontes_lojas.py` descobre e
   salva ao adicionar a loja), então um Assaí ou Atacadão novo já varre
   sem editar código.
3. **Instagram** (`instagram_ofertas.py`): lê os posts recentes do
   perfil de ofertas da loja, extrai produto e preço da legenda e do
   texto da imagem (OCR/visão) e grava com a fonte identificada —
   `Instagram @perfil · post de DD/MM/AAAA` — e o link do post. Post sem
   preço legível não gera item.
4. **Velocidade sem reler folheto**: lojas coletadas em paralelo
   controlado (3 por vez), leitura de página guardada no banco pelo
   resumo do conteúdo (`cache_ocr_pagina` — folheto de vários dias ou
   mesmo folheto em várias lojas é lido uma vez só), download
   reaproveitado, foto buscada só para produto sem foto e gravação no
   banco em lote, numa transação só. O tempo de cada etapa fica no
   registro da varredura.
5. **Histórico em aba própria** na página e no app: dias anteriores,
   gráfico de linhas (Y = preço em R$, X = dia, uma linha por loja) e
   veredito promoção x marketing pela mediana dos dias anteriores no
   mesmo mercado — preço antigo nunca é chamado de “hoje”, e sem 3 dias
   anteriores o programa diz que ainda está juntando histórico. Logado,
   o histórico mostra só as lojas selecionadas.
6. **Carga histórica única** (`carga_historica.py`, fora da varredura
   comum): folhetos dos últimos 2 meses só para popular o banco, com
   pré-filtro barato pelo rodapé e decisão guardada — rodar de novo não
   duplica nem relê o que já foi conferido.
7. **Trava de qualidade**: se a extração vier fraca, a varredura é
   gravada no banco mas **não é publicada** — a página mantém os
   últimos dados conferidos.

### 🏪 Lojas

Lojas ativas de início, em Taboão da Serra/SP:

| Loja | Endereço |
|---|---|
| Assaí Taboão Centro | Rua João Batista de Oliveira, 47, Loja 0280 |
| Atacadão Tesouro | Rua do Tesouro, 680 |
| Atacadão Régis | Rodovia Régis Bittencourt, 759 |

Além delas, o catálogo (`catalogo_lojas.json`) traz lojas das regiões
da família — **Taboão da Serra/SP**, **Penedo/AL**,
**Jardim São Francisco, São Paulo/SP** e **Online** — prontas para
incluir com um toque em **Lojas da sua região**.

> ⚠️ **Regra do catálogo:** loja nova só entra se tiver **folheto ou
> outra fonte de preços que a varredura consiga buscar** (página de
> folhetos, catálogo online ou Instagram de ofertas). Sem fonte
> buscável, não cadastrar: loja sem o que buscar não faz sentido no
> aplicativo.

Como cada rede é lida:

| Rede | Leitura |
|---|---|
| Assaí | Adaptador próprio — folhetos oficiais da loja |
| Atacadão | Adaptador próprio — folhetos pela API da loja |
| West Boi, Mercado Santos | Instagram de ofertas (`@westboi_oficial`, `@mercadosantosolv`) |
| Mercado Livre, Amazon | Busca online, preço rotulado e frete a conferir |
| Outra rede | Genérico — procura PDF/imagem de folheto na página cadastrada |

Os folhetos são estaduais/regionais e valem para as lojas quando elas
não estão nas exceções do rodapé. Os dois Atacadão de Taboão costumam
ter os mesmos folhetos e preços (empate).

---

## 📈 Histórico de preços

Banco `comparador` no PostgreSQL do servidor — o banco é a fonte da
verdade e o `dados.json` da página é gerado dele.

| Tabela | O que guarda |
|---|---|
| `lojas` | Cadastro das lojas (nome, rede, cidade, região, fonte, ativa) |
| `produtos` | Cada produto já visto, com área, categoria e foto |
| `varreduras` | Cada execução: quando, origem, status, publicada ou não |
| `ofertas` | O histórico: produto × loja × dia, preço, unidade, validade, fonte |

Os preços dos dias anteriores aparecem na área **Histórico** da página,
com gráfico de linha (eixo Y = preço em R$, eixo X = dia, uma linha por
mercado) e a data de cada preço guardado. A separação é sempre
**produto → marca → loja → preço por dia**: as marcas ficam dentro do
produto, cada marca tem o preço dela por loja, e o histórico casa
dentro da mesma marca do mesmo tipo de produto, por loja, dia a dia —
sem misturar marcas nem lojas na mesma série. A tabela do histórico
segue a mesma separação: produto, marca, loja, data e preço no app.

O nome lido do folheto muda de um dia para outro (palavra grudada pelo
leitor, erro de uma letra, descrição a mais ou a menos). Quem casa os
dias é `identidade_produto.py`: o nome vira tipo, marca e medida, e
dois nomes só casam sendo o mesmo tipo, da mesma marca e da mesma
medida. Filé de peito nunca casa com peito, linguiça só casa dentro da
mesma marca, e nome ambíguo (sem marca, casando com duas marcas) não
casa com nenhuma — melhor juntar histórico do que misturar produto. Em 16/12/2026 o banco foi
populado uma única vez, por fora da varredura comum, com os folhetos
arquivados dos dois meses anteriores que provaram no rodapé valer para
as lojas cadastradas — é carga de dados, não funcionalidade do programa:
a varredura do dia a dia continua lendo só os folhetos do dia.

**Promoção ou só marketing?** Cada produto com histórico mostra o
veredito comparando o preço no app de hoje com os dias anteriores do
mesmo produto no mesmo mercado: promoção de verdade é pelo menos 5%
abaixo do preço de costume (mediana dos dias anteriores); perto do
costume é preço normal; como oferta mas sem estar abaixo do costume é
só marketing. Sem pelo menos 3 dias anteriores, a página diz que ainda
está juntando histórico, sem inventar veredito.

Views prontas para análise (inclusive no Power BI):
`vw_historico_precos`, `vw_menor_preco`, `vw_variacao_precos` e
`vw_precos_atuais`.

```sql
-- Preço de um produto ao longo dos dias
SELECT data, loja, preco_app FROM vw_historico_precos
WHERE produto ILIKE '%linguiça toscana aurora%'
ORDER BY data, loja;
```

---

## 🧾 Lista de compras

Monte a lista uma vez e o programa mostra **quanto ela sai em cada
mercado**, item por item, com foto do produto, preço em cada loja e o
selo de compra mais barata quando a lista está completa naquela loja.
Preço que a loja não tem no app não é chutado: o item aparece marcado
como faltante naquela loja.

---

## 🚀 Como rodar

No servidor, com Docker:

```bash
cd ~/servidor/comparador-precos
docker compose up -d comparador-precos          # sobe só o comparador
docker exec comparador-precos python3 /app/varredura.py            # varredura completa
docker exec comparador-precos python3 /app/varredura.py --catalogo # importa o catálogo de lojas
docker exec comparador-precos python3 /app/varredura.py --imagens  # completa imagens
docker compose build comparador-precos          # rebuild após mudar o código
```

Varredura automática diária às **09:35** via cron do usuário. Logs em
`logs/varredura.log`; páginas dos folhetos em `folhetos/`.

Publicado em **https://servidor.tail99836a.ts.net** (Tailscale Funnel →
`127.0.0.1:8899`). Ver a página é público; alterar cadastro exige a
senha de administrador guardada só no servidor, fora do GitHub.

---

## 🗂️ Estrutura do projeto

```text
comparador-de-melhores-precos-de-supermercados/
├── varredura.py          # coleta folhetos, OCR, extração e publicação
├── instagram_ofertas.py  # adaptador de ofertas do Instagram
├── online.py             # busca em lojas online (Mercado Livre, Amazon)
├── banco.py              # PostgreSQL: esquema, histórico e dados da página
├── identidade_produto.py # casa o histórico entre dias por tipo, marca e medida
├── servidor.py           # página, API e botão Forçar atualização
├── catalogo_lojas.json   # lojas das regiões da família
├── site/                 # página, dados.json gerado e fotos dos produtos
├── android/              # aplicativo Android (APK)
└── docs/agente-cx-ux.md  # princípios de experiência do usuário
```

Todo o código é comentado em português, para estudo.

---

## 📏 Regras da casa

- **Só o preço no app conta.** Sem preço no app, o item é marcado —
  nunca estimado.
- **Nada é inventado.** Item que a extração não lê com confiança fica
  fora; loja sem fonte buscável não entra no catálogo.
- **Linguiça: somente toscana Aurora.** Nenhuma outra marca entra na
  busca, na comparação ou na imagem.
- **Limpeza** tem referências fixas (Omo líquido 5L, água sanitária 5L,
  Pinho Sol 3L/1,75L), sempre pelo menor preço por litro.
- Áreas da página: **Misturas/Carnes** no topo, **Limpeza** e
  **Mercado** com todo o resto — sem abas novas.
- **Frete nunca é somado por chute** em preço online: sem confirmação,
  aparece “frete a conferir”.

## 🔢 Versão automática

A versão é **fase.commits** e ninguém edita número na mão:

- **Fase** (antes do ponto): fica em `versao-fase.txt` e só muda quando o
  programa entra numa fase grande nova.
- **Commits** (depois do ponto): total de commits do repositório,
  calculado sozinho por `versao.py` — `git rev-list --count HEAD` num
  clone, ou a API pública do GitHub onde não há `.git` (servidor).

A página lê `/versao.json` do servidor, o APK (`android/gerar-apk.sh`)
usa `versionCode = commits` e `versionName = fase.commits`, e o selo
acima lê `site/versao.json`, gravado por
`python3 versao.py --gravar --proximo-commit` antes de commitar
(contando o commit que vai entrar). Página, servidor e APK calculam
ao vivo e não dependem desse arquivo.

## ⚠️ Limitações conhecidas

- A extração é OCR: nomes podem vir abreviados e nem todo item do
  folheto é capturado. A trava de qualidade impede publicar extração
  fraca por cima de dados bons.
- Oferta de Instagram só entra quando o preço está legível na legenda
  ou na imagem do post; vídeo sem texto legível não gera preço.
- Plataformas online podem recusar a leitura automática; nesse caso a
  loja fica marcada como não lida, sem contornar bloqueio.
- Imagem errada é pior que nenhuma: sem casamento confiável, fica o
  espaço reservado com o nome do produto.

---

<div align="center">

### App criado por Adenyson

📧 [adenyson@outlook.com](mailto:adenyson@outlook.com)

</div>
