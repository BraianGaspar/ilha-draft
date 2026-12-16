# IlhaDraft: produto

## Para quem

Um jogador só: main top, servidor BR, entre Esmeralda e Diamante, querendo chegar no Mestre. Joga solo/duo, conhece o jogo a fundo e não precisa de explicação de mecânica básica. Pool curta (hoje Poppy, Ornn, Volibear e Cho'Gath).

## Onde e quando a tela é usada

- **No draft** (30 a 90 segundos por decisão): a janela fica ao lado do client, às vezes em cima dele. A pessoa olha de relance entre um pick e outro. A resposta principal (quem pegar, a runa, o ban) precisa ser lida em 2 segundos, sem rolar.
- **Na partida:** uma janela pequena por cima do jogo, olhada na base ou morto. Só o próximo item, o que dá pra comprar agora e o ouro.
- **Entre partidas:** com calma. A revisão da última partida, o caminho até o Mestre e as anotações. Aqui dá pra ler mais.

## O que o produto faz

Lê o draft pelo client e recomenda o campeão, as runas, os feitiços, a build e o plano de lane contra o rival, sempre com o porquê. Na partida, sugere o próximo item pelo que os inimigos estão fazendo. Depois, compara a partida com quem joga o mesmo campeão no elo e mostra onde a lane virou.

O porquê importa tanto quanto a recomendação: o objetivo é o jogador aprender e subir, não só copiar.

## Modo

**Operate.** É uma ferramenta usada sob pressão de tempo. Ler rápido, achar as coisas sempre no mesmo lugar e confiar no número valem mais que expressão visual. A marca aparece nos detalhes: o dourado nos destaques, o tom da escrita, os gráficos limpos.

## Tom de voz

Um amigo que joga bem falando no Discord. Português falado, curto, direto.

- Sim: "Pega Poppy", "Lane parelha", "Você tá atrás da Irelia", "Janela dele: segura perto da torre e farma."
- Não: "Eu recomendo…", "Com base na análise…", "Ótima escolha!", exclamação, emoji, linguagem de assistente ou de IA.
- Números sempre com o contexto: "52% no top", "Você perdeu 3 de 4 contra ele".
- Quando os dados são poucos, dizer isso ("poucos jogos ainda") em vez de esconder.

## Antirreferências

- Apps de LoL cheios de anúncio, abas e números sem hierarquia (overlays de site de estatística).
- Estética "gamer": neon, gradiente, brilho, cantos chanfrados, fonte futurista.
- Painel de IA que explica demais e decide de menos.

## Princípios

1. **A decisão primeiro.** Em cada tela, a primeira coisa é a resposta (quem pegar, que item); o porquê vem logo embaixo, e o resto depois.
2. **Nada de informação que o jogo não mostra.** Regra da Riot e do projeto: nada de timers inimigos, nomes escondidos ou leitura do jogo fora da API oficial.
3. **Confiança proporcional aos dados.** Número com poucos jogos fica cinza. Sem dados, o app cai para a base de conhecimento e não finge certeza.
4. **Calmo por padrão.** Cor forte só para o que pede ação ou mostra bom/ruim.
5. **Funciona sem internet e sem estatísticas.**

## Plataforma e limites

- Windows, app de desktop em Tkinter (só a biblioteca padrão do Python). Nada de web, CSS ou fontes baixadas: a fonte é a Segoe UI do sistema.
- Janela normal de 480×820 (mínimo 420×560), escala pelo DPI. Janela pequena na partida: 340×196.
- Tema escuro só, para não ofuscar ao lado do client do LoL.
- Tudo em português do Brasil.
