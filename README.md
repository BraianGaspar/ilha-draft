# IlhaDraft

Assistente de draft para a **ilha** (rota do topo) no League of Legends. Ele roda ao lado do client e, durante o draft, lê o seu time, os inimigos e os bans. Com isso, recomenda:

- **o melhor pick** entre todos os campeões do patch (os da sua pool aparecem com ★), com nota e motivo;
- **as runas**, que podem ser importadas para o client com um clique;
- **os feitiços**, colocados no client com um clique (o Flash continua na tecla que você usa);
- **a build**: início, botas, núcleo do patch e itens situacionais de acordo com o time inimigo;
- **um plano de lane** contra o adversário.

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

## Coletar as estatísticas do patch

1. Abra `coletar.bat` e escolha por quantos minutos coletar.
2. Se não houver chave, ou se ela tiver vencido, o coletor **abre o portal da Riot no Edge**, onde você já está logado. Marque o captcha, clique em **Regenerate API Key** e depois no botão de copiar. O coletor **detecta a chave copiada**, testa e salva no `chave.txt` sozinho.
   Se a chave vencer no meio da coleta, o mesmo acontece, e a coleta continua de onde parou.

Também dá para fazer à mão: renomeie `chave.txt.exemplo` para `chave.txt` e cole a chave dentro dele.

Detalhes:

- A chave de desenvolvimento **vence a cada 24 horas**, e o botão de regenerar tem captcha. Por isso o programa não regenera a chave sozinho: ele só abre a página e pega o que você copiar.
- **Para nunca mais renovar:** no portal, vá em *Register Product → Personal API Key*, descreva o projeto (uso pessoal, estatísticas do top para o próprio draft) e envie. Depois de aprovada, a chave não vence. Cole ela no `chave.txt` uma vez.
- Por causa dos limites da chave de desenvolvimento, o coletor pega **por volta de 2 a 3 mil partidas por hora**. No começo de um patch, rode 2 ou 3 horas. Depois, rodar de vez em quando completa os dados.
- As partidas ficam em `dados_coletados/partidas.db`. Se o patch atual ainda tiver poucas partidas, a análise também usa o patch anterior, e a janela avisa.
- Para mudar o servidor ou o elo: `python coletor.py --servidor br1 --elo MASTER --minutos 120`.

## Usar no draft

1. Abra o client do LoL e faça login.
2. Abra `iniciar.bat`.
3. Entre numa fila. Quando a seleção de campeões começar, a janela se preenche sozinha.

Na janela:

- **Rival no top**: o programa adivinha qual inimigo vai para o top pela frequência de cada campeão na rota. Se errar, escolha na lista.
- O campeão em que você passar o mouse ou travar aparece no painel da direita. Clique em outro da lista ou use **Ver outro** para analisar qualquer campeão.
- **Importar runas** cria ou atualiza uma página chamada `IlhaDraft: <campeão>`. Se o limite de páginas estiver cheio, apague uma antes.

Se não conectar, verifique se o client está aberto. Se o LoL estiver instalado fora de `C:\Riot Games`, coloque o caminho em `config.json` (`"pasta_league"`).

## Gerar .exe (opcional)

`criar_exe.bat` gera `dist\IlhaDraft.exe` e `dist\IlhaDraft-Coletor.exe`. Depois disso não é preciso ter o Python. Deixe o `chave.txt` e o `config.json` na mesma pasta dos executáveis.

## Personalizar

Tudo fica em `dados.py`, que abre em qualquer editor de texto:

- `POOL`: seus campeões, que recebem bônus;
- `NOTAS_POOL`: suas notas de cada matchup, de -2 a +2;
- `COUNTERS` e `DICAS`: counters conhecidos e plano de lane;
- `CAMPEOES`: dano, rotas e características (tags). Campeões novos que não estão nessa lista são criados automaticamente a partir dos dados do patch.

## Posso tomar ban?

Até onde sei, o risco é baixo, mas não é zero:

- O programa usa a **API local do client** (LCU), a mesma usada por Porofessor, Blitz, Mobalytics, U.GG e OP.GG Desktop. Ele só **lê** a seleção de campeões e, quando você clica, grava runas e feitiços, o que esses apps também fazem.
- Ele **não** lê nem mexe no jogo em andamento, **não** automatiza ações e **não** tenta revelar nomes de jogadores escondidos no draft ranqueado. Essas são as coisas que a Riot proíbe e pune.
- A diferença para os apps grandes é que eles são aprovados pela Riot e este não. A Riot também diz que a API local não tem suporte oficial e pode mudar sem aviso.
- O coletor usa a **API pública oficial** da Riot, feita para isso. As regras: não compartilhe a chave (por isso o `chave.txt` fica fora do git), respeite os limites de requisição (o coletor já respeita) e não venda os dados.

As regras da Riot podem mudar. Antes de usar, confira as políticas atuais em <https://developer.riotgames.com/policies/general>.

## Estrutura

```
app.py          janela e ciclo de leitura do draft
lcu.py          conexão com a API local do client
motor.py        recomendação: picks, runas, feitiços, build
patch.py        dados oficiais do patch (Data Dragon)
coletor.py      coleta de partidas + estatisticas.json
dados.py        base de conhecimento editável
testes/         teste offline do fluxo completo (python testes/teste_offline.py)
CLAUDE.md       contexto do projeto para continuar o desenvolvimento com o Claude
```

## Limitações

- O coletor usa a build final de cada partida. A ordem de compra exigiria uma consulta a mais por partida, então o "núcleo" mostra os itens mais frequentes, não a ordem.
- O rival de lane é um palpite até o draft terminar. A Riot não mostra a rota dos inimigos.
- Notas, dicas e páginas genéricas da base de conhecimento refletem o meta até meados de 2026. Quanto mais partidas coletadas, menos elas pesam.
