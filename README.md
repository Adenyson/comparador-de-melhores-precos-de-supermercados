# Comparador de preços de supermercados

## Para apresentar para a família

Sabe quando a gente quer saber onde a compra sai mais barata sem ficar
abrindo folheto por folheto? Este programa faz isso sozinho: todo dia de
manhã ele lê os folhetos das lojas que a família escolher, compara o
preço no aplicativo de cada produto e mostra, numa página simples no
celular, onde está mais barato — destacado em verde. Dá para escolher
quantas lojas quiser, de qualquer cidade: as de Taboão da Serra, as de
Penedo e as do Jardim São Francisco já vêm cadastradas para adicionar
com um toque. E ele guarda o preço de cada dia, então dá para ver se o
produto subiu ou desceu ao longo do tempo. É para ajudar a família a
economizar sem esforço.

Comparador de preços no app dos folhetos válidos das lojas cadastradas,
com varredura automática dos folhetos, histórico de preços dia após dia
em banco PostgreSQL e página pública pelo Tailscale Funnel.

## Regra do código comentado

Todo código do programa deve estar comentado em português claro,
explicando o que cada parte faz e por quê. O Adenyson vai estudar o
código depois para aprender o que foi feito, então comentário não é
enfeite: é parte da entrega. Código novo ou alterado já nasce
comentado, pensando em quem está aprendendo.

## Lojas

Não há limite de lojas nem de região. O cadastro fica na tabela `lojas`
do banco (nome, rede, cidade/UF, bairro, região, endereço, URL dos
folhetos, ativa/inativa) e a comparação mostra todas as lojas ativas,
com o menor preço destacado entre todas.

Lojas ativas de início:

- **Assaí Taboão Centro** — Rua João Batista de Oliveira, 47, Loja 0280
- **Atacadão Tesouro** — Rua do Tesouro, 680
- **Atacadão Régis** — Rodovia Régis Bittencourt, 759

Além delas, o catálogo já traz mercadinhos verificáveis das regiões da
família — **Taboão da Serra/SP**, **Penedo/AL** e **Jardim São
Francisco, São Paulo/SP** — cadastrados inativos, prontos para incluir
com um toque em **Lojas da sua região** na página. "Todos" aqui é o
catálogo verificável encontrado em fontes públicas (nome/endereço
confirmados); mercadinho sem presença online confirmável não entra
inventado, mas pode ser adicionado manualmente a qualquer momento.
Loja nova só entra no catálogo se tiver folheto ou outra fonte de
preços que a varredura consiga buscar (página de folhetos, catálogo
online ou Instagram de ofertas lido pelo adaptador). Sem fonte
buscável, não cadastrar: loja sem o que buscar não faz sentido no
aplicativo, e nenhum preço é inventado para ela.

### Adicionar uma loja de outra cidade ou rede

Na página, em **Lojas da sua região → Adicionar uma loja**, o passo a
passo pede só rede, cidade e nome da loja. Exemplo: rede "Assaí",
cidade "Penedo", UF "AL", nome "Assaí Penedo" — a URL dos folhetos é
montada a partir da rede quando dá, sem exigir link técnico. Nas opções
avançadas dá para informar o identificador da loja na rede ou a URL
direta da página de folhetos. Alterar o cadastro exige a senha de
administrador guardada só no servidor (`admin-token.txt`, permissão
restrita, fora do GitHub); ver a página continua público.

Como cada rede é lida na varredura:

- **Assaí**: adaptador próprio — folhetos da loja pelo cadastro oficial
  de ofertas (identificador da loja ou URL da página de ofertas).
- **Atacadão**: adaptador próprio — folhetos pela API da loja
  (identificador `storeName`).
- **Outra rede**: caminho genérico — baixa a página de folhetos
  cadastrada, procura PDF/imagens de folheto e extrai produtos e
  preços com o mesmo leitor. Se não achar folheto legível, a loja fica
  marcada e nenhum preço é inventado; redes com folheto só em aplicativo
  ou rede social podem precisar de adaptador próprio.

Os folhetos são estaduais/regionais e valem para as lojas quando elas
não estão nas exceções do rodapé. Os dois Atacadão de Taboão costumam
ter os mesmos folhetos e preços (empate).

## Regras

- **Só o preço no app conta** como preço pago. Item no folheto sem preço
  no app aparece como "sem preço no app"; preço normal ou de cartão da
  loja nunca é usado na comparação.
- **Linguiça: somente toscana Aurora.** Nenhuma outra marca entra na
  busca, comparação ou imagem.
- **Limpeza** tem referências fixas: Omo líquido Lavagem Perfeita 5L,
  água sanitária 5L e Pinho Sol limão ou lavanda 3L ou 1,75L, sempre
  pelo menor preço por litro, sem substituição quando ausentes.
- Áreas da página: **Misturas/Carnes** no topo, **Limpeza** e
  **Mercado** com todo o resto dentro (sem abas novas).
- Nada é inventado: item que a extração não lê com confiança fica fora.
  Se a varredura automática vier fraca, ela é gravada no banco mas
  **não é publicada** — a página mantém os últimos dados conferidos.

## Como funciona

- `varredura.py` baixa os folhetos válidos do dia, lê as páginas com OCR
  (Tesseract em português), extrai produtos e preços no app, classifica,
  busca imagem oficial do produto (catálogo do Atacadão) ou recorta a
  foto do próprio folheto, e grava tudo no banco.
- `banco.py` é a camada do PostgreSQL: esquema, gravação do histórico e
  montagem dos dados da página a partir da varredura publicada.
- `servidor.py` serve a página em `127.0.0.1:8899` (publicada pelo
  Tailscale Funnel), o endpoint do botão **Forçar atualização**, o
  histórico por produto, o CSV e a ponte local para o PostgreSQL.
- `site/` tem a página (`index.html`), o `dados.json` gerado a partir do
  banco, o `historico.csv` e as imagens em `site/img/`.

### Botão "Forçar atualização"

Dispara a varredura completa de verdade (`POST /atualizar`), com trava
de uma por vez e limite de uma a cada 10 minutos. O endpoint é público,
mas não aceita parâmetro nenhum: só roda a varredura fixa. A página
acompanha pelo `GET /atualizar/status` e mostra o resultado.

### Agendamento

Varredura diária automática no servidor às **09:35** (America/Sao_Paulo),
via cron do usuário:

```cron
35 9 * * * /usr/bin/docker exec comparador-precos python3 /app/varredura.py --origem agendada >> /home/adenyson/servidor/comparador-precos/logs/agendada.log 2>&1
```

### Rodar manualmente

```bash
cd ~/servidor/comparador-precos
docker compose up -d comparador-precos          # sobe só o comparador
docker exec comparador-precos python3 /app/varredura.py            # varredura completa
docker exec comparador-precos python3 /app/varredura.py --imagens  # completa imagens
docker exec comparador-precos python3 /app/varredura.py --migrar   # importa site/dados.json
docker compose build comparador-precos          # rebuild após mudar o código
```

Logs em `logs/varredura.log`; páginas dos folhetos baixadas em
`folhetos/`; backups do `dados.json` anterior em `backup-antes/`.

## Banco de dados (PostgreSQL)

Banco `comparador` no PostgreSQL que já existe no servidor (container
`immich_postgres`, o mesmo do Immich, em banco separado — os outros
bancos e serviços não são alterados). O banco é a fonte da verdade; o
`dados.json` é gerado dele.

Tabelas, em linguagem simples:

- `lojas` — as 3 lojas.
- `produtos` — cada produto já visto, com área, categoria, imagem e
  primeira/última data em que apareceu.
- `varreduras` — cada execução da varredura (quando, origem, status, se
  foi publicada, total de produtos e detalhes em JSON).
- `ofertas` — o histórico em si: uma linha por produto × loja ×
  varredura, com data, preço no app, unidade, validade e nota. Item que
  some do folheto continua no histórico com a última data vista.

Views prontas para análise:

- `vw_historico_precos` — data, produto, área, categoria, loja, preço
  no app (só varreduras publicadas).
- `vw_menor_preco` — menor preço já visto por produto e loja.
- `vw_variacao_precos` — preço do dia, preço anterior e variação.
- `vw_precos_atuais` — preços da data mais recente.

Exemplos de consulta:

```sql
-- Preço de um produto ao longo dos dias
SELECT data, loja, preco_app FROM vw_historico_precos
WHERE produto ILIKE '%linguiça toscana aurora%'
ORDER BY data, loja;

-- Menor preço já visto
SELECT * FROM vw_menor_preco WHERE produto ILIKE '%costela%';

-- Maiores quedas recentes
SELECT * FROM vw_variacao_precos
WHERE variacao < 0 ORDER BY data DESC, variacao LIMIT 20;
```

## Power BI

O Power BI conecta nativamente em PostgreSQL. O banco **não** é exposto
no Funnel nem na rede local: o acesso é por túnel SSH pelo Tailscale.

1. No computador do Power BI, abra o túnel (deixe rodando):

   ```bash
   ssh -L 5433:127.0.0.1:5433 adenyson@100.77.149.7
   ```

2. No Power BI: **Obter dados → Banco de dados PostgreSQL** e informe:
   - Servidor: `localhost:5433`
   - Banco de dados: `comparador`
   - Usuário: `comparador_leitura` (somente leitura)
   - Senha: a que está guardada **só no servidor**, em
     `~/servidor/comparador-precos/senha-leitura-powerbi.txt`
     (permissão restrita; nunca versionar nem compartilhar).
3. Importe as views `vw_historico_precos`, `vw_menor_preco`,
   `vw_variacao_precos` e `vw_precos_atuais` — já vêm prontas para
   gráfico de preço dia após dia por produto e loja.

Na página do comparador também dá para ver o histórico clicando em
**Ver histórico de preço** em cada item, e baixar tudo em
**historico.csv** (link no topo da página). SQL livre não é exposto no
link público.

## Cadastro e login

A página inicial apresenta o programa com botões grandes **Criar
cadastro** e **Entrar**, pensados para a família no celular. O cadastro
pede nome, e-mail e senha; a senha é guardada só com hash forte
(scrypt), a sessão usa cookie HttpOnly e o login tem limite de
tentativas. Mensagem de erro nunca revela se o e-mail existe.

Cada usuário tem **suas próprias lojas**: ao entrar, ele vê o catálogo
por região (Taboão da Serra/SP, Penedo/AL, Jardim São Francisco/SP e
cadastro manual de qualquer região/rede), adiciona ou tira as lojas
dele com um toque, e a comparação mostra só as lojas dele. A varredura
e o histórico continuam compartilhados por loja no banco — não se
duplica varredura por usuário — e alimentam também o Power BI.

A conta do Adenyson (`adenyson9@gmail.com`) é a administradora inicial,
com as 3 lojas atuais já vinculadas. A senha temporária fica só no
servidor, em `senha-admin-temporaria.txt` (permissão restrita, fora do
GitHub); para trocar, gere uma nova e rode
`SENHA_ADMIN=<nova> docker exec -e SENHA_ADMIN comparador-precos python3 /app/criar_admin.py`
ou altere o hash direto no banco. Cadastro público é aberto, mas
alterar o catálogo global de lojas continua restrito ao administrador
(sessão admin ou `admin-token.txt`); usuário comum só escolhe as lojas
dele.

### Esqueci minha senha

No login há o link **Esqueci minha senha**: a pessoa informa o e-mail
cadastrado e o programa gera um link de redefinição com validade de
**1 hora, uso único**, guardado no banco só como hash, e envia
automaticamente para o e-mail de contato da plataforma. A resposta é
sempre genérica ("Se o e-mail estiver cadastrado, enviamos o link"),
sem revelar se a conta existe. Ao trocar, a nova senha é guardada com
hash forte (scrypt) e as sessões antigas são invalidadas.

O envio usa SMTP configurável em `smtp.json` no servidor (arquivo
restrito, fora do GitHub), com `host`, `porta`, `usuario`, `senha` e
`remetente`. **Enquanto não houver SMTP configurado**, o mecanismo
fica pronto e o link é registrado só em `logs/redefinicoes.log`
(permissão restrita) para o administrador repassar manualmente. Para
o envio automático sair, basta criar o `smtp.json` com as credenciais
de um servidor de e-mail real e reiniciar o container do comparador.

## Aplicativo Android (APK)

O APK abre o programa do servidor em tela cheia, com ícone e nome
**Comparador de melhores preços de supermercados** e o rodapé de
autoria/contato dentro do app. Ele fica para download na página inicial
e no repositório. Para instalar: baixe o APK no celular, abra o arquivo
e permita **instalar de fontes desconhecidas** quando o Android pedir
(é normal fora da Play Store). O código fica em `android/` e o APK é
gerado com `android/gerar-apk.sh` (requer JDK e Android SDK).

## Lojas online e busca fora dos folhetos

**Mercado Livre** e **Amazon** entram no catálogo como lojas online
(região "Online"), selecionáveis como qualquer mercadinho, com
adaptador de varredura próprio (`online.py`): busca os produtos
comparados e os acompanhados, grava preço, vendedor, link do anúncio
e data no histórico. Na página fica claro que é **preço online** e que
frete/prazo podem mudar o total — frete nunca é somado por chute;
quando não dá para confirmar, aparece **"frete a conferir"**.

Limite real das plataformas: o Mercado Livre recusou a leitura
automática (HTTP 403 na API pública sem autenticação) e a Amazon não
entregou preços legíveis na página de busca. Nesses casos a loja fica
marcada como **não lida automaticamente**, sem contornar bloqueio e
sem inventar preço. O catálogo online do Atacadão responde e é usado
na busca, sempre rotulado como preço de catálogo (não é preço no app).

**Não achou nos folhetos?** Na aba Comparar preços há a busca fora dos
folhetos: digite o produto, o programa procura nas fontes online e
mostra preço, loja/vendedor, link e data, com o status de cada fonte.
O botão **Acompanhar este produto** salva na lista de acompanhamento
do usuário; o produto entra na varredura e no histórico dia após dia,
com o mesmo mini gráfico e veredito de barato/caro. Se não achar em
nenhuma fonte, a página diz claramente e oferece acompanhar mesmo
assim, para avisar quando aparecer.

## Publicação

- Comparador: `https://servidor.tail99836a.ts.net` (Funnel 443 →
  `127.0.0.1:8899`)
- Denyflix/Jellyfin: `https://servidor.tail99836a.ts.net:8443`
  (Funnel 8443 → `127.0.0.1:8096`, exige login)
- A ponte do PostgreSQL escuta só em `127.0.0.1:5433` do servidor.
  Conferir o Funnel com: `docker exec tailscale tailscale funnel status`

## Limitações conhecidas

- A extração é OCR das páginas dos folhetos: nomes podem vir abreviados
  ou com erro de leitura, e nem todo item do folheto é capturado. A
  trava de qualidade impede publicar extração fraca por cima de dados
  bons, mas uma varredura publicada pode ter menos itens que a leitura
  manual completa.
- O preço no app é identificado pela marcação "no app" no folheto;
  quando o folheto só mostra preço normal, o item entra como
  "sem preço no app".
- A API de folhetos do Atacadão (GraphQL da loja) pode recusar a
  consulta automatizada; nesse caso a varredura registra o erro no log
  e não publica dados parciais como se fossem completos.
- Imagem: oficial do catálogo quando o casamento nome/tamanho é forte,
  senão recorte do folheto, senão espaço reservado com o nome. Imagem
  errada é pior que nenhuma.

## Experiência do usuário (CX/UX)

O projeto tem um agente especialista em CX e UX. Papel, princípios, revisão das telas e fila de melhorias em [docs/agente-cx-ux.md](docs/agente-cx-ux.md).
