# IlhaDraft: design

Tirado do código atual (`app.py`). Quando mudar uma cor, fonte ou componente lá, atualize aqui.

## Cores (`COR` em app.py)

Tema escuro, neutro e um pouco frio, com dourado como única cor de marca.

| Token | Hex | Uso |
|---|---|---|
| `bg` | `#101216` | fundo da janela |
| `sup` | `#191c22` | caixas, blocos de número, cartões |
| `sup2` | `#23272f` | superfície acima da caixa; ícone sem imagem |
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

Validados com a skill dataviz contra o fundo `#191c22` (modo escuro).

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

- Margem lateral da janela: 20 px (todo `_secao` usa `padx=20`).
- Entre seções: 18 px no padrão; 26 px antes de uma seção que abre um assunto novo.
- Dentro da caixa (`_caixa`): 14 × 12 px.
- Título de seção até o conteúdo: 8 px.
- Linhas de uma lista: 2 a 6 px.

## Componentes

- **Seção** (`_secao`): sem moldura. Título pequeno em maiúsculas e o conteúdo embaixo. É o bloco básico de toda tela.
- **Caixa** (`_caixa`): fundo `sup`, sem borda. Para agrupar o que se lê junto (número + legenda, cartão de ban).
- **Abas** (`_desenhar_abas`): texto simples, a ativa em `txt` com sublinhado dourado de 2 px; as outras em `mut`. Draft: Pick, Runas, Itens, Lane. Partida: Agora, Itens, Lane.
- **Botão** (`Botao`): fundo liso (dourado no principal) com texto escuro `#14110a`, clareia 15% ao passar o mouse. Sem borda, sem sombra.
- **Link de ação**: texto em `link`, mão no cursor. Para ações secundárias.
- **Ícone** (`_icone`): caixa de tamanho fixo para alinhar ícones de tamanhos diferentes; sem imagem, mostra a inicial em `mut` sobre `sup2`. Borda colorida de 2 px só para marcar estado (ex.: item que você já tem).
- **Bloco de número** (`_numero`): número grande em cima, legenda pequena embaixo, referência do elo em `mut`. A cor do número diz bom/ruim; com poucos jogos fica cinza.
- **Selo** (você / rival / parelho): texto curto colorido em "Quando trocar".
- **Marcador**: bolinha ● (F 8) na cor do tom (`bom`, `med` ou `ruim`) e a frase em `txt`, para listas de risco (jungle) e os porquês da revisão. Só a bolinha leva cor, nunca a frase inteira.
- **Gráfico** (`_canvas`): Canvas com dica de mouse; altura fixa e largura da janela.
- **Janela pequena** (`_tela_compacta`): ícone do próximo item, "COMPRA AGORA" ou "PRÓXIMO ITEM", o nome, o ouro e o link "abrir tudo". Nada além disso.

## Escrita na tela

Ver PRODUCT.md, "Tom de voz". Títulos de seção são substantivos curtos ("Sua última partida", "Rumo ao Mestre", "Quando trocar"). Frases começam pela conclusão.

## Não fazer

- Gradiente, sombra, brilho, borda arredondada falsa, ícone decorativo.
- Mais de um botão dourado na mesma tela.
- Cor como única informação.
- Tabelas largas: a janela tem 480 px. Preferir blocos de número e listas.
- Texto em inglês na interface.
