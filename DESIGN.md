# IlhaDraft: design

Tirado do código atual (`app.py`). Quando mudar uma cor, fonte ou componente lá, atualize aqui.

## Cores (`COR` em app.py)

Tema escuro, neutro e um pouco frio, com dourado como única cor de marca.

| Token | Hex | Uso |
|---|---|---|
| `bg` | `#101216` | fundo da janela |
| `card` | `#181b21` | fundo do cartão (cada assunto da tela) |
| `borda` | `#23272e` | borda de 1 px do cartão e divisória dentro dele |
| `tile` | `#20242b` | bloco dentro do cartão: número, ban, anotação, fase de troca, sua linha no placar |
| `tile2` | `#2a2f38` | dentro do bloco: campo de texto, botão secundário |
| `sup` / `sup2` | `#191c22` / `#23272f` | janela de configurações, ícone sem imagem |
| `linha` | `#262a32` | separadores finos |
| `txt` | `#eceae4` | texto principal (branco quente) |
| `mut` | `#8b8f98` | texto secundário, títulos de seção, aba inativa |
| `ouro` | `#d6b46a` | marca: botão principal, aba ativa, destaque |
| `link` | `#9fb4d8` | ação em texto ("abrir tudo", "apagar") |
| `bom` | `#5bd68b` | bom / na frente / ganha |
| `med` | `#e8c15a` | atenção / parelho |
| `ruim` | `#f07167` | ruim / atrás / perde |
| `ap` | `#8fa3ff` | dano mágico |
| `ad` | `#f2a15f` | dano físico |

Regras:
- `bom`, `med` e `ruim` são estado. Sempre com uma palavra ou número ao lado, nunca só a cor.
- `ouro` aparece pouco: um botão principal por tela, a aba ativa e o nome do app.
- Texto nunca usa a cor de uma série do gráfico; a série fica na marca (linha, barra, bolinha) ao lado.

### Gráficos (`VIZ`)

Validados com a skill dataviz contra o fundo `#191c22` (modo escuro); o cartão (`#181b21`) é praticamente o mesmo fundo.

| Token | Hex | Uso |
|---|---|---|
| `voce` | `#338ced` | você / na frente |
| `neg` | `#eb6263` | atrás |
| `ref` | `#8b8f98` | referência do elo (linha tracejada) |
| `zero` | `#3a3d45` | linha do zero |
| `grade` | `#23272f` | grade, bem apagada |

Linhas de 2 px, rótulo direto no fim da linha ("você 72", "elo 80"), sem legenda separada, uma escala só por gráfico, foco com cruz e valor ao passar o mouse. Barras divergentes com 2 px de espaço entre elas.

## Tipografia

Segoe UI do Windows, em três pesos: `F` (Segoe UI), `FB` (Semibold) e `FX` (Black).

| Papel | Fonte | Uso |
|---|---|---|
| Nome do campeão no Pick | FX 24 | a resposta principal da tela |
| Título de tela | FX 18 | tela de espera |
| Nome do app / Configurações | FX 17 / 16 | topo |
| Número grande | FX 15 | winrate, recorde, elo |
| Destaque | FB 12–14 | keystone, item recomendado |
| Aba | F 11 (ativa FB 11) | barra de abas |
| Corpo | F 10 | frases e explicações |
| Secundário | F 9 | detalhes, legendas |
| Título de seção | FB 9, MAIÚSCULAS, cor `mut` | rótulo de bloco |
| Mínimo | F 8 | nota de rodapé, tecla da habilidade, bolinha |
| Eixo de gráfico | F 7 | só os números dos eixos |

Não usar menos que 8 fora dos eixos dos gráficos.

## Espaço

- Margem da janela `M` = 16 px; espaço entre cartões e entre as colunas `G` = 12 px.
- Dentro do cartão: 16 × 14 px. Do título do cartão até o conteúdo: 10 px.
- Dentro do bloco (`_caixa`, `tile`): 12 × 10 px; entre blocos lado a lado: 6 a 8 px.
- Linhas de uma lista: 3 a 10 px.

## Layout

`_preparar_layout()` monta três áreas a cada tela: **topo** (faixa inteira), **esq** e **dir** (as duas colunas) e **base** (faixa inteira). Com a área de conteúdo a partir de `LARGA` = 720 px (vezes o zoom do Windows), são duas colunas do mesmo tamanho; abaixo disso, esq e dir viram uma coluna só, na ordem esq e depois dir. Mudar a largura refaz a tela. A janela abre com 880 × 800 e guarda o tamanho e a posição em `geo`.

Onde vai cada coisa:
- **Espera**: título no topo; revisão da última partida na esquerda; Rumo ao Mestre, pool, bans e o seu histórico na direita.
- **Pick**: rival, o cartão principal (campeão, veredito, números e "Ver runas") e o porquê na esquerda; bans, anotação e "Também dá" na direita.
- **Runas**: runas na esquerda; feitiços e habilidades na direita.
- **Itens**: começo, ordem e a tabela de itens (com botas) na esquerda; contra o rival, o que combina, situacionais e "Mandar build pro LoL" na direita.
- **Lane**: o plano, "Quando trocar" e o jungle na esquerda; anotação, os dois times e a composição na direita.
- **Agora**: você contra o rival e o ouro no topo; o próximo item na esquerda; dano deles e o que combina na direita; o placar dos 10 na base (largura toda).

## Componentes

- **Cartão** (`_secao(titulo, meta=…, col=…)`): fundo `card`, borda de 1 px `borda`, título pequeno em maiúsculas (`mut`) e, à direita, um detalhe opcional (`meta`: "58 jogos de Poppy", "1 de 20"). Um assunto por cartão. É o bloco básico de toda tela; `cartao=False` dá um bloco sem fundo.
- **Bloco** (`_caixa`): fundo `tile`, sem borda, dentro do cartão. Para o que se lê junto (número + legenda, ban, anotação, o que dá pra comprar agora).
- **Abas** (`_desenhar_abas`): texto simples, a ativa em `txt` com sublinhado dourado de 2 px; as outras em `mut`. Draft: Pick, Runas, Itens, Lane. Partida: Agora, Itens, Lane.
- **Seletor de opções** (`_segmentado`): botões lado a lado dentro de uma borda `borda` de 1 px; o aceso em `tile2` com texto `txt` em negrito, os outros no fundo do cartão em `mut`. Uma linha `mut` 8 px embaixo diz o que a opção escolhida faz. Usado no "Pensando em" da aba Agora.
- **Botão** (`Botao`): fundo liso (dourado no principal) com texto escuro `#14110a`, clareia 15% ao passar o mouse. Sem borda, sem sombra.
- **Link de ação**: texto em `link`, mão no cursor. Para ações secundárias.
- **Ícone** (`_icone`): caixa de tamanho fixo para alinhar ícones de tamanhos diferentes; sem imagem, mostra a inicial em `mut` sobre `sup2`. Borda colorida de 2 px só para marcar estado (ex.: item que você já tem).
- **Blocos de número** (`_numeros`), lado a lado e do mesmo tamanho: número grande em cima, legenda pequena embaixo, referência do elo em `mut`. A cor do número diz bom/ruim; com poucos jogos fica cinza.
- **Fase de troca** ("Quando trocar"): um bloco por fase, com a fase, quando, quem é mais forte (colorido, à direita) e a frase embaixo.
- **Marcador**: bolinha ● (F 8) na cor do tom (`bom`, `med` ou `ruim`) e a frase em `txt`, para listas de risco (jungle) e os porquês da revisão. Só a bolinha leva cor, nunca a frase inteira.
- **Gráfico** (`_canvas`): Canvas com dica de mouse; altura fixa e a largura do cartão.
- **Janela pequena** (`_tela_compacta`): ícone do próximo item, "COMPRA AGORA" ou "PRÓXIMO ITEM", o nome, o ouro e o link "abrir tudo". Nada além disso.

## Escrita na tela

Ver PRODUCT.md, "Tom de voz". Títulos de seção são substantivos curtos ("Sua última partida", "Rumo ao Mestre", "Quando trocar"). Frases começam pela conclusão.

## Não fazer

- Gradiente, sombra, brilho, borda arredondada falsa, ícone decorativo.
- Mais de um botão dourado na mesma tela.
- Cor como única informação.
- Tabelas largas numa coluna: uma coluna tem uns 400 px. O que precisa de largura (o placar) vai na base.
- Texto em inglês na interface.
