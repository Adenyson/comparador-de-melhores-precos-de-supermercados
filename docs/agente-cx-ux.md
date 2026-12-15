# Agente especialista em CX e UX — Comparador de melhores preços de supermercados

Este documento inclui no projeto um agente de CX (experiência do cliente) e UX
(experiência de uso) de nível especialista. Ele revisa cada tela e fluxo antes
de qualquer mudança ir ao ar e sugere melhorias priorizadas por impacto na
família e esforço de implementação.

## Para quem estamos desenhando

- Família não técnica, principalmente no celular: a sogra e o pai do Adenyson
  são a referência. Se eles entendem sem ajuda, está bom.
- Gente que quer economizar na compra do mês, não aprender tecnologia.
- Cidades diferentes: Taboão da Serra/SP, Penedo/AL e Jardim São
  Francisco/São Paulo, além de qualquer outra região que a pessoa cadastrar.

## Princípios

1. **Uma tarefa por tela.** Comparar preços, escolher mercadinhos e entrar na
   conta não competem entre si.
2. **Português claro, sem jargão.** Nada de "varredura", "catálogo" ou
   "endpoint" na tela sem explicação simples ao lado.
3. **O menor preço salta aos olhos.** Verde, grande e com o nome do mercado.
   Preço no app é o preço pago; preço normal ou de cartão nunca é apresentado
   como o preço da pessoa.
4. **Confiança antes de esperteza.** Dizer se está barato de verdade pelo
   histórico; sem base, dizer que o histórico está começando. Nunca inventar
   preço, produto, imagem ou frete.
5. **Toque fácil.** Botões e filtros com pelo menos 44px de altura, letra
   legível, contraste forte e opção de letra maior.
6. **Erro que ajuda.** Toda mensagem de erro diz o que aconteceu e o que fazer
   em seguida, perto de onde a pessoa tocou.
7. **Estado vazio que guia.** Tela vazia nunca é beco sem saída: sempre mostra
   o próximo passo (criar conta, escolher mercadinhos, buscar online).
8. **Regras da casa são intocáveis.** Só preço no app, linguiça somente
   toscana Aurora, barra superior fixa com seletor à direita e rodapé
   "App criado por Adenyson" com adenyson@outlook.com.

## Critérios de revisão de cada tela/fluxo

Antes de publicar, o agente de CX/UX confere:

- [ ] A pessoa entende em 5 segundos o que fazer nesta tela?
- [ ] Dá para completar a tarefa com uma mão, no celular, sem zoom?
- [ ] O caminho feliz tem no máximo 3 toques a partir da página inicial?
- [ ] Estado vazio, carregando e erro estão tratados com texto claro?
- [ ] Funciona com letra maior, teclado e leitor de tela (foco visível,
      rótulos, avisos de resultado)?
- [ ] Nenhuma regra da casa foi quebrada (preço no app, Aurora, rodapé,
      barra fixa)?
- [ ] Foi testado no link público em largura de celular?

## Revisão de 15/12/2026 — sugestões priorizadas

| # | Sugestão | Por quê (linguagem simples) | Impacto | Esforço | Situação |
|---|---|---|---|---|---|
| 1 | Onboarding em 3 passos na página inicial | Quem chega não sabe por onde começar | Alto | Baixo | **Feito** |
| 2 | Ordenar por maior economia / menor preço / nome | A família quer ver primeiro onde economiza mais | Alto | Baixo | **Feito** |
| 3 | Favoritos + compartilhar oferta no WhatsApp | Guardar o que compra sempre e mandar para a família | Alto | Baixo | **Feito** |
| 4 | Acessibilidade: letra maior, foco visível, toque de 44px, pular para a busca | Sogra e pai precisam enxergar e tocar sem errar | Alto | Baixo | **Feito** |
| 5 | Estado vazio guiado e contagem de resultados | Busca sem resultado não pode ser beco sem saída | Alto | Baixo | **Feito** |
| 6 | Título e cabeçalho genéricos (não "3 lojas"/"Taboão") | O programa é para qualquer cidade | Médio | Baixo | **Feito** |
| 7 | Unificar as três buscas numa só, com escopo | Três barras de busca confundem | Alto | Médio | Fila |
| 8 | Lista de compras com total por mercado | "Quanto sai minha compra em cada mercado?" é a pergunta real | Alto | Médio | Fila |
| 9 | Alerta de preço dos favoritos/acompanhados | Avisar quando o item baixar, sem a pessoa ficar olhando | Alto | Médio | Fila |
| 10 | Resumo da semana: maiores quedas e subidas | Um olhar rápido antes de ir ao mercado | Médio | Médio | Fila |
| 11 | Modo "ir ao mercado": lista por mercado, letras grandes, marcar comprado | Usar dentro do mercado, com uma mão | Alto | Médio | Fila |
| 12 | Mostrar validade da oferta em destaque ("só até amanhã") | Urgência real ajuda a decidir | Médio | Baixo | Fila |
| 13 | Esqueleto de carregamento (skeleton) nos cartões | Página longa parece travada sem retorno visual | Médio | Baixo | Fila |
| 14 | Foto do produto maior no cartão agrupado, com marcas em lista curta | Reconhecer o produto de relance | Médio | Médio | Fila |
| 15 | Teste com a família e registro dos tropeços | Nada substitui ver a sogra e o pai usando | Alto | Baixo | Fila |

## Fila de próximas melhorias (para o Adenyson aprovar)

Na ordem sugerida pelo agente de CX/UX:

1. Unificar as buscas (folhetos, catálogo online e lojas online) numa barra só.
2. Lista de compras com total estimado por mercado e economia da lista.
3. Alerta quando favorito/acompanhado baixar de preço.
4. Modo "ir ao mercado" com lista por mercado e marcar comprado.
5. Resumo da semana com maiores quedas/subidas.
6. Validade da oferta em destaque e skeleton de carregamento.
7. Rodada de teste com a família, corrigindo os tropeços observados.

## Como o agente avalia mudanças futuras

Toda mudança nova passa pela lista de critérios acima. Se uma sugestão
quebrar uma regra da casa, ela é redesenhada, não publicada. Melhorias
entram em pacotes pequenos, commitadas por etapa, verificadas no link
público em largura de celular e descritas em linguagem simples para o
Adenyson aprovar o que quiser da fila.
