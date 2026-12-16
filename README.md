# IlhaDraft

Assistente de draft para a **ilha** (rota do topo) no League of Legends. Ele roda ao lado do client e, durante o draft, lê o seu time, os inimigos e os bans. Com isso, recomenda:

- **o melhor pick** entre todos os campeões do patch (os da sua pool aparecem com ★), com nota e motivo;
- **as runas**, que podem ser importadas para o client com um clique;
- **os feitiços**, colocados no client com um clique (o Flash continua na tecla que você usa);
- **a build**: início, botas, núcleo do patch e itens situacionais de acordo com o time inimigo;
- **um plano de lane** contra o adversário;
- **durante a partida**, o próximo item de acordo com o que os inimigos compraram de verdade e o que dá para comprar com o seu ouro.

## Como ele decide

| Fonte | O que traz | Atualiza |
|---|---|---|
| **Data Dragon** (dados oficiais da Riot) | versão do patch, **todos os campeões**, runas e itens com nomes em português | sozinho, ao abrir o programa |
| **Coletor** (API oficial da Riot) | partidas ranqueadas solo/duo **Diamante+ do patch atual**: winrate de cada matchup no top, runas, itens e feitiços mais usados e mais vencedores | quando você roda `coletar.bat` |
| **Base de conhecimento** (`dados.py`) | características dos campeões, notas da sua pool, counters e dicas de lane | edição manual |

A nota de um matchup mistura a winrate real com a base de conhecimento. Com poucos jogos de um matchup, a base pesa mais; com muitos, os dados dominam. Assim um matchup com 6 partidas não vira verdade absoluta. Em cima disso entram o que falta no seu time (dano mágico, tanque, engage), a força do campeão no patch e a sua maestria com ele.

## Instalação (Windows)

1. Instale o **Python 3.10 ou mais novo** em <https://www.python.org/downloads/>. Na instalação, marque **"Add python.exe to PATH"**.
2. Baixe este repositório (botão **Code → Download ZIP**, ou `git clone`).
3. Para ver funcionando sem o jogo, abra `iniciar_demo.bat`.

O programa não precisa de nenhuma biblioteca extra, só do Python.

## Onde fica a chave da API

O jeito mais fácil: abra o IlhaDraft, clique na engrenagem **⚙**, cole a chave em **Chave da Riot** e clique em **Salvar**. O programa testa a chave com a Riot e grava no `chave.txt`, ao lado do programa (do `app.py` ou do `IlhaDraft.exe`). Esse arquivo nunca vai para o GitHub.

## Coletar as estatísticas do patch

Com a chave salva, o IlhaDraft baixa partidas sozinho **enquanto estiver aberto**: sem janela, com prioridade baixa no processador, e os números se atualizam a cada 20 minutos. Fechou o IlhaDraft, a coleta para. Dá para desligar na engrenagem **⚙**.

Também dá para usar o `coletar.bat`:

1. Abra `coletar.bat` e escolha por quantos minutos coletar.
2. Se não houver chave, ou se ela tiver vencido, o coletor **abre o portal da Riot no Edge**, onde você já está logado. Marque o captcha, clique em **Regenerate API Key** e depois no botão de copiar. O coletor **detecta a chave copiada**, testa e salva no `chave.txt` sozinho.
   Se a chave vencer no meio da coleta, o mesmo acontece, e a coleta continua de onde parou.

Também dá para fazer à mão: renomeie `chave.txt.exemplo` para `chave.txt` e cole a chave dentro dele.

Detalhes:

- A chave de desenvolvimento **vence a cada 24 horas**, e o botão de regenerar tem captcha. Por isso o programa não regenera a chave sozinho: ele só abre a página e pega o que você copiar.
- **Para nunca mais renovar:** no portal, vá em *Register Product → Personal API Key*, descreva o projeto (uso pessoal, estatísticas do top para o próprio draft) e envie. Depois de aprovada, a chave não vence. Cole ela no `chave.txt` uma vez.
- Os limites da chave valem por servidor, então o IlhaDraft baixa de **BR, KR e EUW ao mesmo tempo** (cerca de três vezes mais partidas por hora). Para escolher outros: `"servidores": "br1,kr"` no `config.json`, ou `python coletor.py --servidores br1,kr,euw1`.
- Ele também baixa a **linha do tempo** das partidas com um campeão da sua pool no top (e de parte das outras): CS aos 10 e aos 14, mortes antes dos 14, ordem de itens e de habilidades.
- **Seu histórico:** com o LoL aberto, o IlhaDraft descobre quem é você e baixa as suas últimas 30 ranqueadas. Ele usa isso no matchup ("você: 3V 1D contra Darius") e na revisão pós-jogo.
- As partidas ficam em `dados_coletados/partidas.db`. Se o patch atual ainda tiver poucas partidas, a análise também usa o patch anterior, e a janela avisa.
- Para mudar o servidor ou o elo: `python coletor.py --servidor br1 --elo MASTER --minutos 120`.

## Usar no draft

1. Abra o client do LoL e faça login.
2. Abra `iniciar.bat`.
3. Entre numa fila. Quando a seleção de campeões começar, a janela se preenche sozinha.

Na seleção de campeões a janela tem quatro abas:

- **Pick**: contra quem você vai (se o palpite errar, clique em **trocar**), quem pegar, se a lane é boa ou ruim e por quê, a winrate real do matchup e o **seu** resultado nele. Embaixo, outras opções: clique em uma para ver os detalhes.
- **Runas**: runas e feitiços, cada um com um botão que coloca no client, e a ordem de habilidades que mais ganha. As runas vão para uma página `IlhaDraft: <campeão>`. Se todas as suas páginas estiverem em uso, o programa pergunta antes de usar a página selecionada.
- **Itens**: começo, a ordem de itens que mais ganha, itens principais, botas, o que mais ganha contra o seu rival, o que combina com a build e a runa, e os itens de situação. O botão **Mandar build pro LoL** grava tudo isso como conjunto de itens, que aparece na loja do jogo.
- **Lane**: o plano de lane, o jungle deles (risco de gank) e o seu, e um resumo dos dois times.

Na partida, a janela vira um **quadradinho por cima do jogo** só com o próximo item, o que dá pra comprar e o seu ouro. Clique em **abrir tudo** para ver as abas (dá para desligar na ⚙).

Fora do draft, a janela mostra a **revisão da sua última partida**: CS aos 10 e 14, mortes antes dos 14, quando saiu o primeiro item e o ouro contra o rival, comparados com quem joga o mesmo campeão em Diamante+. Tem os gráficos de CS por minuto (você contra o elo) e de ouro contra o rival, com o minuto em que a lane virou, e um campo para anotar o que você aprendeu contra aquele rival: a anotação aparece no draft na próxima vez contra ele. Embaixo: **Rumo ao Mestre** (PdL, gráfico, vitórias e derrotas por semana e o campeão que mais rende pra você), **a sua pool no patch**, **bans pra próxima** e o que se repete nos seus últimos 10 jogos.

Na aba **Lane**, **Quando trocar** mostra quem é mais forte no nível 2 e 3, no 6 e no primeiro item.

Durante a partida as abas mudam sozinhas:

- **Agora**: se você está na frente ou atrás na lane, o **próximo item** e o porquê, o que dá para comprar com o ouro que você tem, quanto do dano deles é mágico ou físico e quem está forte do lado deles. Se você já ganhou a lane, ele foca no inimigo mais forte; se está atrás, em aguentar o seu rival.
- **Itens** e **Lane**: os mesmos do draft, com K/D e itens de cada um.

Se não conectar, verifique se o client está aberto. Se o LoL estiver instalado fora de `C:\Riot Games`, coloque o caminho em `config.json` (`"pasta_league"`).

## Gerar .exe (opcional)

`criar_exe.bat` gera `dist\IlhaDraft.exe` e `dist\IlhaDraft-Coletor.exe` e copia o `chave.txt` e o `config.json` para lá. Depois disso não é preciso ter o Python. Mantenha os dois `.exe` na mesma pasta: o botão **Baixar partidas agora** abre o `IlhaDraft-Coletor.exe`.

## Personalizar

Tudo fica em `dados.py`, que abre em qualquer editor de texto:

- `POOL`: seus campeões, que recebem bônus;
- `NOTAS_POOL`: suas notas de cada matchup, de -2 a +2;
- `COUNTERS` e `DICAS`: counters conhecidos e plano de lane;
- `CAMPEOES`: dano, rotas e características (tags). Campeões novos que não estão nessa lista são criados automaticamente a partir dos dados do patch.

## Posso tomar ban?

Até onde sei, o risco é baixo, mas não é zero:

- O programa usa a **API local do client** (LCU), a mesma usada por Porofessor, Blitz, Mobalytics, U.GG e OP.GG Desktop. Ele só **lê** a seleção de campeões e, quando você clica, grava runas e feitiços, o que esses apps também fazem.
- Durante a partida, ele lê só a **Live Client Data API**, a API oficial que o próprio jogo abre no seu PC (a mesma de Blitz e Porofessor): itens, abates, nível e o seu ouro, coisas que você já vê apertando TAB. Ele **não** lê a memória do jogo, **não** escreve nada no jogo, **não** mostra timers de habilidade ou de feitiço inimigo, **não** automatiza ações e **não** tenta revelar nomes de jogadores escondidos no draft ranqueado. Essas são as coisas que a Riot proíbe e pune.
- A diferença para os apps grandes é que eles são aprovados pela Riot e este não. A Riot também diz que a API local não tem suporte oficial e pode mudar sem aviso.
- O coletor usa a **API pública oficial** da Riot, feita para isso. As regras: não compartilhe a chave (por isso o `chave.txt` fica fora do git), respeite os limites de requisição (o coletor já respeita) e não venda os dados.

As regras da Riot podem mudar. Antes de usar, confira as políticas atuais em <https://developer.riotgames.com/policies/general>.

## Estrutura

```
app.py          janela e ciclo de leitura do draft
lcu.py          conexão com a API local do client
motor.py        recomendação: picks, runas, feitiços, build
patch.py        dados oficiais do patch (Data Dragon)
ao_vivo.py      leitura da partida em andamento (Live Client Data API oficial)
icones.py       imagens de campeões, itens, feitiços e runas (Data Dragon, com cache)
coletor.py      coleta de partidas + estatisticas.json
dados.py        base de conhecimento editável
testes/         teste offline do fluxo completo (python testes/teste_offline.py)
CLAUDE.md       contexto do projeto para continuar o desenvolvimento com o Claude
```

## Limitações

- A ordem de itens e de habilidades e a revisão pós-jogo dependem da linha do tempo, que custa uma consulta a mais por partida. Por isso ela é baixada para todas as partidas da sua pool e só para uma parte das outras.
- O rival de lane é um palpite até o draft terminar. A Riot não mostra a rota dos inimigos.
- Notas, dicas e páginas genéricas da base de conhecimento refletem o meta até meados de 2026. Quanto mais partidas coletadas, menos elas pesam.
