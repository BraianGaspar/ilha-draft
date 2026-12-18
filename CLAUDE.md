# IlhaDraft: contexto do projeto

Este arquivo dá o contexto para continuar o desenvolvimento com o Claude (o Claude Code lê este arquivo sozinho; em outro chat, cole o conteúdo dele na primeira mensagem). Mantenha-o atualizado quando algo importante mudar.

## O que é

Assistente de draft para a rota do topo do League of Legends, feito para uso pessoal de um jogador **Diamante, main top, servidor BR**. A pool fica em `dados.py → POOL` (hoje: Poppy, Ornn, Volibear e Cho'Gath).

Durante a seleção de campeões, o programa lê o draft ao vivo pelo client e recomenda:
1. o melhor campeão para o top contra o time inimigo (qualquer campeão; a pool recebe bônus);
2. as runas, com importação para o client;
3. os feitiços, com colocação no client;
4. a build (início, botas, núcleo do patch e situacionais);
5. o plano de lane e o **porquê** de cada recomendação.

O objetivo é ajudar o jogador a sair do Diamante. As explicações importam tanto quanto a recomendação.

## Restrições do projeto

- **Só a biblioteca padrão do Python** (3.10+). Interface em Tkinter. Nada de pip para rodar; o PyInstaller é usado só no `criar_exe.bat`.
- **Windows** é o alvo: scripts `.bat` com quebra de linha CRLF, caminhos padrão `C:\Riot Games\League of Legends`.
- **Tudo em português do Brasil**: interface, mensagens, comentários e README.
- **Funcionar sem estatísticas e sem internet:** o motor sempre cai para a base de conhecimento (`dados.py`).
- **Regras da Riot** (não quebrar):
  - partida em andamento: ler **só** pela Live Client Data API oficial (`https://127.0.0.1:2999`, em `ao_vivo.py`); nunca ler memória nem arquivos do jogo, nunca escrever nada no jogo e não mostrar o que o jogo não mostra (nada de timers de habilidade, de feitiço ou de jungle inimigos). Hoje ela é usada só para sugerir o próximo item (decidido pelo jogador em 15/12/2026);
  - não automatizar ações no jogo;
  - não revelar nomes escondidos no draft ranqueado;
  - não contornar o captcha do portal de desenvolvedor;
  - não ler cookies nem sessões do navegador;
  - respeitar os limites da API;
  - a chave da API nunca vai para o git (`chave.txt` está no `.gitignore`).

## Arquitetura

| Arquivo | Papel |
|---|---|
| `app.py` | Janela Tkinter com abas. Fora do draft: os passos (abrir o LoL, entrar na fila). No draft: **Pick** (rival, quem pegar com veredito em frase curta, winrates reais, por quê, outras opções), **Runas** (runas e feitiços com botões), **Itens**, **Lane** (plano e os dois times). Na partida: **Agora** (frente/atrás na lane, próximo item, o que comprar com o ouro, dano mágico × físico deles, quem tá forte), **Itens**, **Lane** (os dois times com K/D e itens). A tela é redesenhada só quando a assinatura muda; o ouro e o minuto atualizam no lugar. Páginas de runas cheias: pergunta (messagebox) antes de usar a página selecionada. A ⚙ tem a chave, a opção de coleta e "sempre por cima". **Coleta só com o app aberto** (pedido do jogador, para não gastar RAM/CPU): ao carregar o patch o app inicia o coletor sem janela e com prioridade abaixo do normal (`--minutos 100000 --analisar-a-cada 20 --pai <PID do app> --sem-portal`, log em `dados_coletados/coleta.log`), encerra ao fechar, e o coletor também para sozinho se o PID do app sumir (`processo_vivo`). Na partida a aba Agora tem o próximo item (com winrate e alternativas) e o **placar dos 10** (nível, K/D/A, CS, ouro em itens, todos os itens, total por time); a aba Itens vira tabela (usam × ganham) marcando o que você já tem. O ouro no bolso só existe para o próprio jogador na API. `--demo` simula draft e partida. Fora do draft, a tela de espera mostra a **revisão** da sua última partida (setas para as anteriores), o que se repete nos últimos 10 jogos e os seus campeões. No draft: o seu recorde no Pick, a ordem de habilidades nas Runas, a ordem de itens e o botão **Mandar build pro LoL** nos Itens, e o jungle (deles e o seu) na Lane. O app grava o seu Riot ID (nome#tag) em `dados_coletados/meu.json` quando o client conecta e relê a conta logada a cada 30 s (`LCU._eu`): **trocar de conta** apaga o histórico da anterior da tela e relê campeões e maestria. **Quando a partida acaba** (sai de `FASES_EM_JOGO`), o app chama `coletor.pedir_sincronia()` e a revisão avisa "Puxando ela da Riot" até a partida chegar. **Janela pequena** (`_entrar_compacto`/`_sair_compacto`): na partida a janela vira um quadradinho por cima do jogo só com o próximo item, o que dá pra comprar e o ouro (automático com `compacto_auto`, opção na ⚙; posição em `geo_compacto`). A tela de espera tem a revisão (4 números de relance, o porquê, **gráficos** de CS por minuto contra o elo e de ouro contra o rival com o minuto em que a lane virou, ordem de habilidades com ícones e o campo de **anotação**), **Rumo ao Mestre** (PdL, gráfico, semanas, quem mais rende), **sua pool no patch** e **bans**. O Pick sugere ban antes de você escolher e mostra a sua anotação contra o rival; a Lane tem **Quando trocar** (picos de força). Gráficos em Canvas com foco ao passar o mouse; cores em `VIZ` (validadas com a skill dataviz). Anotações em `anotacoes.json` (fora do git). **Log de erros:** `registrar_erro(onde)` grava em `dados_coletados/erros.log` (mesmo erro no mesmo lugar só de novo depois de 10 min; passou de 300 KB vira `erros.log.1`). Ganchos em `sys.excepthook`, `threading.excepthook` e `report_callback_exception`; o loop do client (`trabalhador`) e o da janela (`_loop` → `_passo`) seguem rodando depois de um erro. A ⚙ mostra quantos erros tem e abre a pasta. |
| `ao_vivo.py` | Live Client Data API (`/liveclientdata/allgamedata`): campeões, itens, abates/mortes, nível, a runa principal de cada um (a do TAB), o seu ouro e o tempo. Acha você pelo Riot ID e não devolve nomes de jogadores. `motor.analise_ao_vivo()` usa isso para dizer o próximo item (dano real mágico × físico pelos itens comprados, anticura, crítico) e o que dá para comprar com o ouro atual. |
| `icones.py` | Imagens do Data Dragon (campeão, item, feitiço, runa) baixadas em segundo plano para `cache/<versão>/img/`. Sem internet, a janela mostra a inicial do nome. `itens_no_texto()` acha os itens citados nas linhas da build. `habilidades(pat, nome)` baixa o arquivo do campeão (`champion/<alias>.json`) e devolve Q, W, E e R com o ícone (tipo `habilidade`). |
| `lcu.py` | API local do client (LCU). Credenciais pelo `lockfile` ou pela linha de comando do `LeagueClientUx.exe` (PowerShell). `ler_sessao()` converte a sessão do draft em nomes. Durante a partida, `fase()` (`/lol-gameflow/v1/gameflow-phase`) e `ler_partida()` (`/lol-gameflow/v1/session`) dão os campeões e as rotas da partida em andamento; é o **client** que responde, não o jogo, e nenhum nome de jogador é lido. Com isso a janela mostra só Itens e Como jogar. Grava runas apagando a página antiga do IlhaDraft e criando de novo (`DELETE` + `POST /lol-perks/v1/pages`; com as páginas cheias levanta `PaginasCheias` e só usa a página selecionada com `substituir=` depois que o jogador confirma) e feitiços (`PATCH /lol-champ-select/v1/session/my-selection`). Erros do client viram `ErroLCU` com a mensagem dele. `ler_sessao()` também devolve `pos_aliados` (rota de cada aliado, do `assignedPosition`; a dos inimigos fica escondida). `exportar_build()` grava a build como conjunto de itens (`GET/PUT /lol-item-sets/v1/item-sets/{summonerId}/sets`), trocando só o conjunto `IlhaDraft` daquele campeão. |
| `patch.py` | Data Dragon: versão atual, `champion.json`, `runesReforged.json` e `item.json` em en_US e pt_BR, com cache em `cache/<versão>/`. Os campeões são indexados pelo **id numérico** (o mesmo do client e da API). |
| `coletor.py` | API oficial da Riot (league-v4 + match-v5). Busca puuids de Mestre+ e Diamante, baixa ranqueadas solo (fila 420) dos últimos 14 dias e salva em SQLite (`dados_coletados/partidas.db`). `analisar()` gera `estatisticas.json`. Também cuida da captura semiautomática da chave (abre o portal no Edge e lê a área de transferência). **Vários servidores em paralelo** (`--servidores`, o app usa `br1,kr,euw1`; br1 e na1 dividem o limite de americas): uma thread por servidor, com um `Limitador` por host (`limitador(host)`), e cada thread com a própria conexão SQLite. **Linha do tempo** (`/matches/{id}/timeline`) de toda partida com um campeão da pool no top e de 30% das outras (`--linha-do-tempo`): `salvar_linha()` grava na tabela `linha` CS aos 10 e 14, ouro e diferença pro rival de lane, mortes e abates antes dos 14, itens na ordem de compra (lendários e botas, desfazendo `ITEM_UNDO`), sequência e ordem de habilidades. **Histórico pessoal:** `sincronizar_meu()` baixa as suas últimas 30 ranqueadas (solo e flex) pelo seu puuid (linhas com `meu=1`), assim que o Riot ID aparece e depois a cada análise. A linha do tempo também guarda a **curva** minuto a minuto até os 20 (CS, ouro e nível seus e do rival). `sincronizar_meu()` anota o elo e o PdL (`league-v4/entries/by-puuid`) na tabela `pdl`. **O puuid do client não serve na API pública** (cada chave recebe o puuid criptografado do seu jeito; o do client dá 400 "Exception decrypting"). Por isso o app grava só o Riot ID (`salvar_riot_id`) e o coletor acha o puuid pela account-v1 (`achar_puuid`, `/riot/account/v1/accounts/by-riot-id/{nome}/{tag}`) e guarda junto, em `dados_coletados/meu.json`, fora do git. Conferido com a chave real: liga e 30 partidas. As linhas `meu=1` e o `pdl` guardam o `dono` (puuid), e `analisar_meu(db, puuid)` só usa a conta logada. **Tempo real:** o loop principal sincroniza o seu histórico a cada 3 min e, depois de um pedido (`dados_coletados/sincronizar.txt`), tenta aos 20 s, 1, 2, 4, 7 e 10 min até a partida aparecer; `atualizar_meu()` troca só a parte `meu` do `estatisticas.json` (gravação atômica com `os.replace`), e o app recarrega sozinho pelo mtime. Banco em modo WAL e `commit` antes de cada chamada de rede, para as threads não se travarem. |
| `motor.py` | Recomendação. `configurar(patch, stats)` liga os dados. Ver a seção "Lógica do motor". |
| `dados.py` | Base de conhecimento editável: `CAMPEOES` (dano, rotas, tags), `POOL`, `NOTAS_POOL` (-2 a +2 por matchup), `COUNTERS` e `DICAS`. `JUNGLE`: ameaça de gank de cada jungle (0 a 2) e uma frase. `PICOS`: força de cada campeão no nível 2-3, no 6 e no primeiro item (-1 a +1) e uma frase. |
| `testes/teste_offline.py` | Teste do fluxo inteiro com um patch falso e partidas simuladas: `python testes/teste_offline.py`. **Rode depois de qualquer mudança.** |

### Formato de `estatisticas.json`

```json
{"patch": "16.24", "patches_usados": ["16.24"], "partidas": 4210, "gerado_em": "...",
 "posicoes": {"<champId>": {"TOP": 120, "JUNGLE": 3}},
 "top": {"<champId>": {"jogos": 0, "vitorias": 0,
   "vs": {"<rivalId>": [jogos, vitorias]},
   "runas": [{"estilo1", "estilo2", "perks": [9 ids], "jogos", "vitorias"}],
   "ks_vs": {"<rivalId>": {"<keystoneId>": [jogos, vitorias]}},
   "itens": [{"id", "jogos", "vitorias"}], "botas": [...], "feiticos": [{"par": [4, 12], ...}],
   "itens_vs": {"<rivalId>": {"<itemId>": [jogos, vitorias]}},
   "pares": {"<itemA>-<itemB>": [jogos, vitorias]}, "itens_ks": {"<keystoneId>": {"<itemId>": [jogos, vitorias]}},
   "linha": {"jogos", "primeiro": [{"id", "jogos", "vitorias"}], "seq": [{"ids": [3 itens], ...}],
     "skills": [{"ordem": "QEW", ...}], "primeiro_vs": {"<rivalId>": {"<itemId>": [j, v]}},
     "ref": {"cs10", "cs14", "mortes14", "t_lend1", "jogos"}, "curva": {"cs": [21], "ouro": [21]},
     "curva_vs": {"<rivalId>": {"jogos", "vitorias", "ouro": [diferença média por minuto], "nivel": [...]}}}}},
 "meu": {"jogos", "vitorias", "campeoes": {"<champId>": [j, v]}, "vs": {"<champId>": {"<rivalId>": [j, v]}},
   "solo": {"<champId>": [j, v]}, "semanas": {"2026-50": [v, d]}, "pdl": [{"quando", "tier", "divisao", "pdl", "vitorias", "derrotas"}],
   "recentes": [20 partidas: campeao, rival, vitoria, k, d, a, cs, cs10, cs14, dif10, dif14, mortes14, t_lend1, ordem, curva…]}}
```

A ordem de `perks` é a mesma que o client espera em `selectedPerkIds`: 4 da árvore primária, 2 da secundária, 3 fragmentos.

### Lógica do motor

- `matchup(c, e)`: parte da heurística (tags + `NOTAS_POOL` + `COUNTERS`). Com dados, mistura com a winrate encolhida: `wr = (v + 0.5·20) / (j + 20)`, convertida para a escala -2..+2 por `(wr - 0,5)·20`, com peso `j / (j + 40)`.
- `recomendar()` soma à nota do matchup:
  - força do campeão no patch: ±0,3;
  - pick fora de rota: -0,4;
  - o que falta no time (AP, AD, frontline, engage);
  - bônus por dashes inimigas (campeões com a tag `x`);
  - familiaridade: pool +0,5 e maestria, com teto de 0,8.
- **Blind** (o top deles ainda não escolheu e ninguém do time deles parece top): `tops_provaveis()` pega os 10 mais jogados no top do patch (`posicoes`, 30+ jogos; sem dados, os tops da base), sem quem já foi escolhido ou banido, com peso pela frequência; `nota_blind()` = 0,65 × média dos matchups + 0,35 × o pior entre os que aparecem em 5%+ (+0,2 pra quem tem a tag `b`). Rótulo `rotulo_blind`: "Bom no blind", "Dá pra dar blind", "Arriscado no blind". `recomendar()` devolve `blind` (os prováveis) e a tela mostra os ícones com a chance; tocar num deles confirma o rival.
- `runas()`: com dados, escolhe a página de melhor winrate encolhida entre as que têm pelo menos 5% dos jogos, preferindo a keystone que mais vence contra aquele rival (mínimo de 12 jogos). Sem dados, usa regras por campeão ou arquétipo.
- `inimigo_top()`: usa a frequência em `posicoes` quando há dados; senão, as rotas de `dados.py`.
- `build()` ganha a linha "Contra o rival" com `itens_contra()`: itens lendários que mais venceram naquele matchup (15+ jogos no matchup, item em 15%+ deles, winrate encolhida).
- `numeros()` dá as winrates que a tela mostra (geral com 20+ jogos, matchup com 8+). `resumo_time()` resume um time (dano, tanque, engage, cura).
- `analise_ao_vivo()`: dano de cada inimigo = kit (120 × nível) + preço dos itens de dano, com peso por abates − mortes. Você × rival de lane pelo ouro em itens, nível e K/D (±1000 = frente/atrás). Ordem do próximo item: botas (na lane, pelo dano do rival) → **fechar item já começado** → **primeiro item é pra lane** (sem lendário e antes dos 14 min: atrás, defesa contra o rival; senão `_primeiro_item`: o primeiro que mais ganha contra o rival com 8+ jogos, ou o primeiro mais comum que mais ganha com o campeão, só com 10%+ das partidas; o resto do time fica pro segundo item) (componentes seus somando 400+ de ouro de um item que faz sentido) → **amassando** (1000+ = frente; 2500+ = amassando): defesa só contra quem tá forte (abates ≥ mortes + 2 ou 90% do seu ouro em itens); sem ninguém forte, pula a defesa e segue a build → anticura (2+ curandeiros com item de roubo de vida de 1000+) → na frente: defesa contra o inimigo mais forte → atrás: defesa contra o rival → **equilibrar armadura × resistência mágica** com o dano deles → dano dominante (60%+) → núcleo da build. Entre itens que resolvem o mesmo problema (`melhor`), soma a winrate com o campeão (`stats_item`, 15+ jogos) e a sinergia com a sua build (`nota_sinergia`); as listas de defesa seguem o **estilo da sua build** (`estilo_build`: lutador, dano mágico ou tanque, pelo ouro nos lendários; sem lendário, pelo item mais feito com o campeão; híbrido de lutador como a Faca de Statikk conta como lutador) e somam os itens com aquele atributo que o pessoal faz com o campeão, só do mesmo estilo. **Foco** (`foco=None|"lane"|"time"`, botões "Pensando em" na aba Agora, `App.foco_item`): no automático o rival decide o primeiro item e também o segundo enquanto a lane rola (antes dos 15 min e sem estar na frente); "lane" segue no rival (o que mais ganha dele + núcleo do mesmo estilo, pela sinergia). Devolve também `opcoes` (alternativas), `numeros` (winrate do item geral e contra o rival) e `runa_rival` (`aviso_runa`: a runa principal do rival, que o jogo mostra no TAB e vem em `allPlayers[].runes.keystone`, com uma frase do que ela muda na lane, de `RUNA_RIVAL`).
- `sinergias(campeao, base, keystone)`: itens que combinam com os que você tem (ou vai fazer) e com a runa principal. Soma: dupla nos dados (`pares`, 6+ jogos: quanto de quem faz A faz B e se ganha mais), o que o item dá pra runa lido dos atributos do `item.json` (`_runa_e_item`: vida pro Aperto, resistências pro Pós-Choque, dano e cura pro Conquistador, velocidade de ataque pro Ritmo Fatal…) e `itens_ks`, quanto os jogadores do campeão usam o item, mesmo estilo de build (`estilo_build`: ad, ap ou tanque pelo ouro nos itens) e vida pra bruiser sem vida; dois itens de Sheen ou de Hidra não somam. O passo do núcleo em `analise_ao_vivo` usa essa nota para escolher entre os próximos itens. A runa principal na partida vem de `activePlayer.fullRunes.keystone` (só a sua). A tela mostra "Combina com sua build" na aba Agora e na aba Itens (no draft: depois do primeiro item, com a runa recomendada).
- **Seu histórico** (`meu_numeros`): no `matchup()`, o seu resultado naquele matchup (2+ jogos) entra com peso `j / (j + 8)` e a frase "Você nesse matchup: 3 vitórias e 1 derrota"; no `recomendar()`, a sua winrate com o campeão (5+ jogos) soma até ±0,4 na familiaridade.
- `ordem_itens()` (primeiro item, ordem dos 3 primeiros com 5+ jogos, primeiro item contra o rival) e `habilidades()` (ordem de maximizar com 8+ jogos) vêm de `linha`.
- `revisao(jogo)` compara uma partida sua com a referência do elo para o campeão (precisa de 10+ linhas do tempo): CS aos 10 (abaixo de 85% = ruim), mortes antes dos 14 (2+ = ruim), primeiro item (90 s depois da mediana = ruim), ouro contra o rival aos 14 (±800) e ordem de habilidades. `padroes()` acha o que se repete nos últimos 10 jogos.
- `sugerir_bans()`: soma o quanto o campeão é difícil pra sua pool (média das notas de matchup), o seu histórico contra ele, a força no patch (±0,5) e o quanto aparece no top; nunca sugere campeão da pool.
- `forca_pool()`: a sua pool ordenada pela winrate encolhida no patch. `progresso()`: elo, PdL que faltam pro Mestre (`pdl_absoluto`, 100 por divisão; ~22 PdL por vitória), semanas e quem mais rende na solo (3+ jogos).
- `picos(meu, rival)`: quem é mais forte no nível 2-3, no 6 e no primeiro item. Com 5+ linhas do tempo do matchup, usa o ouro ganho ou perdido em cada janela (±120); senão, `PICOS` e as tags.
- `jungler(nomes)` acha o jungle pela frequência no patch (ou pela base); `jungle(meu, seu_jg, jg_deles, rival)` devolve as frases de risco de gank e de jogo junto com o seu jungle.
- A tela mostra winrate de item, runa e matchup; com menos de 15 jogos o número fica cinza ("poucos jogos ainda"). `estatisticas.json` guarda os 25 itens mais usados por campeão.

## Estado atual

- Feito: leitura do draft, recomendação, importação de runas e feitiços, Data Dragon, coletor com estatísticas (br1, kr e euw1 em paralelo), linha do tempo, histórico pessoal e revisão pós-jogo, ordem de itens e de habilidades, sinergia de itens, jungle, build exportada pro client, captura da chave pelo Edge, modo demo, `.exe`, interface simplificada com ícones e configurações (⚙).
- O jogador já tem uma **Personal API Key** (não vence); ela fica no `chave.txt`. Os limites dela são iguais aos da chave de desenvolvimento, e o `Limitador` já respeita.
- Python 3.14 instalado em `%LOCALAPPDATA%\Programs\Python\Python314`; o comando `python` ainda abre o atalho da Microsoft Store, então use `py`.
- **Nunca testado contra os servidores reais da Riot nem contra o client real.** Foi desenvolvido num ambiente sem acesso a eles e testado com dados simulados no formato oficial. Pontos a conferir no primeiro uso real:
  - os campos de `league-v4` (`entries[].puuid`). Já conferido: a chave funciona em `status-v4` e na liga Desafiante do BR, **desde que** a requisição mande o `User-Agent` de `patch.CLIENTE`. Sem ele, a Cloudflare da Riot responde 403 com `error code: 1010`, o que parece chave recusada mas não é;
  - os IDs de runas da base (são validados contra `/lol-perks/v1/perks` antes de importar);
  - se o PowerShell enxerga a linha de comando do client quando ele roda como administrador;
  - o formato de `gameVersion` comparado com a versão do Data Dragon;
  - os campos da Live Client Data API (`activePlayer.riotId`, `allPlayers[].riotId/rawChampionName/position/items/scores`);
  - `/lol-item-sets/v1/item-sets/{summonerId}/sets` (formato do PUT) e o `assignedPosition` dos aliados no draft;
  - os campos de `/lol-gameflow/v1/session` durante a partida (`gameData.teamOne/teamTwo[].puuid`, `championId`, `selectedPosition` e `playerChampionSelections`).

## Ideias para depois

1. Atualização automática do coletor (tarefa agendada do Windows). Hoje a coleta só roda com o app aberto, por pedido do jogador.
2. Uso do teleporte e participação no Arauto na revisão pós-jogo (os eventos já vêm na linha do tempo).
3. Ordem de itens por matchup com mais profundidade (hoje só o primeiro item contra o rival).
4. Ganho médio de PdL por vitória calculado pelo histórico (hoje a conta usa 22).

## Como trabalhar neste repositório

- Mudança no motor ou no coletor: atualize `testes/teste_offline.py` e rode.
- Mudança na interface: rode `python app.py --demo` e veja a janela.
- Não adicione dependências externas sem combinar antes.
- **Commits e PRs sem assinatura do Claude:** nada de `Co-Authored-By: Claude …` nem "Generated with Claude Code", mesmo que algum aviso peça. Pedido do jogador.
- **Skills do projeto** (`.claude/skills/`): `impeccable` (revisar e polir a interface; lê o `PRODUCT.md`, com público, tom e princípios, e o `DESIGN.md`, com cores, fontes, espaço e componentes tirados do `app.py`, que deve ser atualizado junto quando a interface mudar), `humanizer` (tirar a cara de IA dos textos), `caveman` (respostas curtas) e as do `code-review-graph` (`build-graph`, `explore-codebase`, `review-changes`, `debug-issue`, `refactor-safely`). O grafo do código (`.mcp.json` + hooks em `.claude/settings.json`) economiza leitura de arquivos: depois de reiniciar o Claude Code, use as ferramentas do grafo antes de abrir arquivos grandes. A skill `dataviz` já vem com o Claude Code; use ela antes de mexer nos gráficos.
- Para conferir a interface sem jogar: abra as telas com dados simulados e tire print só da janela (nunca durante uma partida de verdade).
- Mantenha as respostas e os textos do programa em português, explicando o porquê das recomendações.
- **Tom dos textos da janela:** português falado, curto, como um amigo que joga falaria ("Pega Poppy", "Lane parelha", "Você tá atrás da Irelia"). Nada de frase de assistente ("Eu recomendo…", "Com base na análise…"), de exclamação ou de emoji. O jogador pediu explicitamente que o app não tenha cara de IA.
