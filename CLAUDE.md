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
  - não ler nem modificar o jogo em andamento;
  - não automatizar ações no jogo;
  - não revelar nomes escondidos no draft ranqueado;
  - não contornar o captcha do portal de desenvolvedor;
  - não ler cookies nem sessões do navegador;
  - respeitar os limites da API;
  - a chave da API nunca vai para o git (`chave.txt` está no `.gitignore`).

## Arquitetura

| Arquivo | Papel |
|---|---|
| `app.py` | Janela Tkinter. Uma thread lê a sessão do draft a cada 1,5 s e manda para uma fila; a thread da interface recalcula. Tem `--demo`, que simula um draft sem o client. |
| `lcu.py` | API local do client (LCU). Credenciais pelo `lockfile` ou pela linha de comando do `LeagueClientUx.exe` (PowerShell). `ler_sessao()` converte a sessão do draft em nomes. Grava runas (`/lol-perks/v1/pages`) e feitiços (`PATCH /lol-champ-select/v1/session/my-selection`). |
| `patch.py` | Data Dragon: versão atual, `champion.json`, `runesReforged.json` e `item.json` em en_US e pt_BR, com cache em `cache/<versão>/`. Os campeões são indexados pelo **id numérico** (o mesmo do client e da API). |
| `coletor.py` | API oficial da Riot (league-v4 + match-v5). Busca puuids de Mestre+ e Diamante, baixa ranqueadas solo (fila 420) dos últimos 14 dias e salva em SQLite (`dados_coletados/partidas.db`). `analisar()` gera `estatisticas.json`. Também cuida da captura semiautomática da chave (abre o portal no Edge e lê a área de transferência). |
| `motor.py` | Recomendação. `configurar(patch, stats)` liga os dados. Ver a seção "Lógica do motor". |
| `dados.py` | Base de conhecimento editável: `CAMPEOES` (dano, rotas, tags), `POOL`, `NOTAS_POOL` (-2 a +2 por matchup), `COUNTERS` e `DICAS`. |
| `testes/teste_offline.py` | Teste do fluxo inteiro com um patch falso e partidas simuladas: `python testes/teste_offline.py`. **Rode depois de qualquer mudança.** |

### Formato de `estatisticas.json`

```json
{"patch": "16.24", "patches_usados": ["16.24"], "partidas": 4210, "gerado_em": "...",
 "posicoes": {"<champId>": {"TOP": 120, "JUNGLE": 3}},
 "top": {"<champId>": {"jogos": 0, "vitorias": 0,
   "vs": {"<rivalId>": [jogos, vitorias]},
   "runas": [{"estilo1", "estilo2", "perks": [9 ids], "jogos", "vitorias"}],
   "ks_vs": {"<rivalId>": {"<keystoneId>": [jogos, vitorias]}},
   "itens": [{"id", "jogos", "vitorias"}], "botas": [...], "feiticos": [{"par": [4, 12], ...}]}}}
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
- `runas()`: com dados, escolhe a página de melhor winrate encolhida entre as que têm pelo menos 5% dos jogos, preferindo a keystone que mais vence contra aquele rival (mínimo de 12 jogos). Sem dados, usa regras por campeão ou arquétipo.
- `inimigo_top()`: usa a frequência em `posicoes` quando há dados; senão, as rotas de `dados.py`.

## Estado atual

- Feito: leitura do draft, recomendação, importação de runas e feitiços, Data Dragon, coletor com estatísticas, captura da chave pelo Edge, modo demo, `.exe`.
- **Nunca testado contra os servidores reais da Riot nem contra o client real.** Foi desenvolvido num ambiente sem acesso a eles e testado com dados simulados no formato oficial. Pontos a conferir no primeiro uso real:
  - os campos de `league-v4` (`entries[].puuid`);
  - os IDs de runas da base (são validados contra `/lol-perks/v1/perks` antes de importar);
  - se o PowerShell enxerga a linha de comando do client quando ele roda como administrador;
  - o formato de `gameVersion` comparado com a versão do Data Dragon.

## Ideias para depois

1. Winrate pessoal: puxar o histórico do próprio jogador (match-v5 pelo puuid dele) e usar o desempenho real dele em cada matchup e campeão, com peso alto.
2. Análise pós-jogo: CS/min, mortes antes dos 14 min, uso do teleporte, comparação com a média do elo. Isso responde "o que estou errando".
3. Ordem de itens pelo endpoint de timeline (uma requisição a mais por partida).
4. Considerar o jungler inimigo (risco de gank) e a sinergia com o próprio jungler.
5. Exportar a build como conjunto de itens do client (`Config/Champions/<alias>/Recommended/`).
6. Atualização automática do coletor (tarefa agendada do Windows) com chave pessoal (Personal API Key, que não vence).

## Como trabalhar neste repositório

- Mudança no motor ou no coletor: atualize `testes/teste_offline.py` e rode.
- Mudança na interface: rode `python app.py --demo` e veja a janela.
- Não adicione dependências externas sem combinar antes.
- Mantenha as respostas e os textos do programa em português, explicando o porquê das recomendações.
