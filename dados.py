# -*- coding: utf-8 -*-
"""
Base de conhecimento do IlhaDraft.
Tudo aqui pode ser editado. Serve de apoio quando o patch atual ainda tem poucos jogos de um matchup
(as estatísticas reais vêm do coletor.py). Campeões que não estão aqui são criados automaticamente
a partir dos dados do patch.

Formato de CAMPEOES:  Nome | dano | rotas | tags
  dano:  AD, AP ou MX (misto)
  rotas: t=top j=jungle m=mid a=adc s=suporte (a primeira é a principal)
  tags:
    d = tem dashes/saltos           r = é range (ataca de longe)
    k = kita bem (foge e bate)      t = dano verdadeiro ou %HP (destrói tanque)
    j = all-in forte                s = muita cura/sustain
    e = fraco no early, escala      c = combo que um silêncio corta
    a = acumula muita armadura      f = frontline/tanque
    g = engage/iniciação            q = muito controle (CC)
    l = forte no early (lane bully) b = seguro para escolher primeiro (blind)
    x = anula dashes (Poppy)        m = tem silêncio (Cho'Gath)
"""

CAMPEOES = """
Aatrox|AD|t|d j s g l
Ahri|AP|m|d g
Akali|AP|m t|d c
Akshan|AD|m t|r d
Alistar|AP|s|f g q
Ambessa|AD|t m|d j
Amumu|AP|j s|f g q
Anivia|AP|m|r q
Annie|AP|m s|r g
Aphelios|AD|a|r
Ashe|AD|a s|r q
Aurelion Sol|AP|m|r e
Aurora|AP|m t|r d
Azir|AP|m|r e
Bard|AP|s|r q
Bel'Veth|AD|j|d
Blitzcrank|AP|s|g q
Brand|AP|s m|r
Braum|AP|s|f q
Briar|AD|j|d s
Caitlyn|AD|a|r
Camille|AD|t|d t g
Cassiopeia|AP|m t|r
Cho'Gath|AP|t|f m s e b
Corki|MX|m|r
Darius|AD|t|j l
Diana|AP|j m|d g
Dr. Mundo|AD|t j|f s e
Draven|AD|a|r l
Ekko|AP|j m|d
Elise|AP|j|
Evelynn|AP|j|
Ezreal|AD|a|r d
Fiddlesticks|AP|j|g
Fiora|AD|t|d t
Fizz|AP|m|d
Galio|AP|m s|f g
Gangplank|AD|t m|r e
Garen|AD|t|j b
Gnar|AD|t|r k d
Gragas|AP|t j|d g f
Graves|AD|j|r d
Gwen|AP|t j|d t
Hecarim|AD|j|g d
Heimerdinger|AP|t m s|r
Hwei|AP|m s|r
Illaoi|AD|t|j s
Irelia|AD|t m|d c
Ivern|AP|j|
Janna|AP|s|q
Jarvan IV|AD|j|g d
Jax|AD|t j|d
Jayce|AD|t m|r k d l
Jhin|AD|a|r
Jinx|AD|a|r
K'Sante|AD|t|d f g
Kai'Sa|MX|a|r d
Kalista|AD|a|r d
Karma|AP|s m|r
Karthus|AP|j|r
Kassadin|AP|m|d e
Katarina|AP|m|d
Kayle|MX|t|r e
Kayn|AD|j|d
Kennen|AP|t|r k g
Kha'Zix|AD|j|d
Kindred|AD|j|r
Kled|AD|t|d j g
Kog'Maw|MX|a|r
LeBlanc|AP|m|d
Lee Sin|AD|j|d
Leona|AP|s|f g q
Lillia|AP|j|
Lissandra|AP|m|q g
Lucian|AD|a|r d
Lulu|AP|s|
Lux|AP|s m|r
Malphite|AP|t s|f g a b
Malzahar|AP|m|r
Maokai|AP|s j t|f g
Master Yi|AD|j|
Mel|AP|m|r
Milio|AP|s|
Miss Fortune|AD|a|r
Mordekaiser|AP|t|j
Morgana|AP|s|q
Naafiri|AD|m|d
Nami|AP|s|
Nasus|AD|t|e s
Nautilus|AP|s|f g q
Neeko|AP|m s|g
Nidalee|AP|j|
Nilah|AD|a|d
Nocturne|AD|j|g
Nunu & Willump|AP|j|f g
Olaf|AD|t j|j t
Orianna|AP|m|r
Ornn|MX|t|f g a b
Pantheon|AD|t s|d l
Poppy|AD|t s j|f x d a
Pyke|AD|s|g
Qiyana|AD|m|d
Quinn|AD|t|r k d
Rakan|AP|s|g
Rammus|MX|j|f g a
Rek'Sai|AD|j|
Rell|AP|s|f g
Renata Glasc|AP|s|
Renekton|AD|t|d j l
Rengar|AD|t j|d
Riven|AD|t|d c
Rumble|AP|t|
Ryze|AP|m t|
Samira|AD|a|d
Sejuani|AP|j|f g
Senna|AD|s|r
Seraphine|AP|s m|r
Sett|AD|t|j t
Shaco|AD|j|
Shen|MX|t|f t b
Shyvana|MX|j|
Singed|AP|t|f
Sion|AD|t|f g e b
Sivir|AD|a|r
Skarner|MX|j t|f g
Smolder|AD|a|r e
Sona|AP|s|
Soraka|AP|s|
Swain|AP|s m t|s
Sylas|AP|m j|d s
Syndra|AP|m|r
Tahm Kench|AP|t s|f
Taliyah|AP|m j|r
Talon|AD|m|d
Taric|AP|s|f
Teemo|AP|t|r k
Thresh|AP|s|g q
Tristana|AD|a|r d
Trundle|AD|t j|t s
Tryndamere|AD|t|d
Twisted Fate|AP|m|r
Twitch|AD|a|r
Udyr|MX|j t|j
Urgot|AD|t|r j
Varus|AD|a|r
Vayne|AD|a t|r k t d
Veigar|AP|m|r
Vel'Koz|AP|s m|r
Vex|AP|m|r
Vi|AD|j|g d
Viego|AD|j|d
Viktor|AP|m|r
Vladimir|AP|m t|s e
Volibear|MX|t j|f j g
Warwick|AD|j t|s d
Wukong|AD|t j|d g
Xayah|AD|a|r
Xerath|AP|s m|r
Xin Zhao|AD|j|d g
Yasuo|AD|m t|d c
Yone|AD|m t|d c
Yorick|AD|t|e
Yuumi|AP|s|
Zac|AP|j t|f g d
Zed|AD|m|d
Zeri|AD|a|r
Ziggs|AP|m a|r
Zilean|AP|s|
Zoe|AP|m|r
Zyra|AP|s|r
"""

# Sua pool (recebe bônus na recomendação). Pode trocar à vontade.
POOL = ["Poppy", "Ornn", "Volibear", "Cho'Gath"]

# Notas feitas à mão para a sua pool: inimigo -> [Poppy, Ornn, Volibear, Cho'Gath]
# -2 difícil, -1 desfavorável, 0 equilibrado, +1 favorável, +2 muito favorável
NOTAS_POOL = {
    "Aatrox": [1, 0, 0, 0], "Akali": [2, 0, -1, 1], "Ambessa": [2, 0, 0, 0],
    "Aurora": [0, 0, -1, 0], "Camille": [1, -1, 0, -1], "Cho'Gath": [0, 0, 0, 0],
    "Darius": [-1, 0, 0, -1], "Dr. Mundo": [0, -1, 1, 0], "Fiora": [-1, -2, -1, -2],
    "Gangplank": [1, 1, 2, 1], "Garen": [0, 1, 0, 0], "Gnar": [1, 0, -1, 0],
    "Gragas": [1, 0, 0, 0], "Gwen": [0, -2, -1, -1], "Illaoi": [0, 0, 0, 1],
    "Irelia": [2, 0, 0, 1], "Jax": [1, 0, 0, 0], "Jayce": [0, -1, -1, 0],
    "K'Sante": [1, 0, 0, -1], "Kayle": [1, -1, 1, 0], "Kennen": [-1, 0, -1, 0],
    "Kled": [2, 0, 0, 0], "Malphite": [-1, 0, 0, 1], "Mordekaiser": [0, -1, 0, 0],
    "Nasus": [1, 1, 2, 1], "Olaf": [0, 0, 0, -1], "Ornn": [0, 0, 1, 0],
    "Pantheon": [1, 0, 0, 0], "Poppy": [0, 0, 0, 0], "Quinn": [0, -1, -1, -1],
    "Renekton": [1, 0, 0, 0], "Rengar": [2, 0, 0, 0], "Riven": [2, 1, 0, 1],
    "Rumble": [-1, 0, 0, 0], "Sett": [0, 0, 0, 0], "Shen": [0, 1, 0, 0],
    "Sion": [0, 1, 1, 0], "Singed": [0, 1, 1, 1], "Teemo": [-1, 0, -1, -1],
    "Trundle": [0, -1, 0, -1], "Tryndamere": [2, 1, 0, 1], "Urgot": [0, 0, 0, 0],
    "Vayne": [-1, -2, -2, -2], "Vladimir": [0, 0, 1, 0], "Volibear": [0, 0, 0, 0],
    "Warwick": [1, 0, 0, 0], "Wukong": [1, 0, 0, 0], "Yasuo": [2, 1, 0, 1],
    "Yone": [2, 1, 0, 1], "Yorick": [0, 0, 1, 0], "Zac": [1, 0, 0, 0],
}

# Plano de lane contra cada campeão (vale para qualquer pick seu)
DICAS = {
    "Aatrox": "Fique fora da borda do Q (o ponto doce). Ele cura muito: compre anticura cedo (Bramble Vest / Thornmail).",
    "Akali": "Ela vive de entrar e sair. Poppy W segura o R dela e Cho W silencia o combo. Compre resistência mágica cedo.",
    "Ambessa": "Ela depende de dashes curtos para o combo. Sem eles, perde a troca.",
    "Aurora": "Ela é range e tem mobilidade: farme sob torre no começo e procure ganks quando ela gastar o E.",
    "Camille": "O dano verdadeiro do Q dela atravessa a armadura dos tanques. Bloqueie o E (gancho) e não fique perto da parede.",
    "Cho'Gath": "Espelho de tanques: quem acumular mais farm e stacks ganha. Desvie do Q (knock-up) andando para o lado.",
    "Darius": "Nunca deixe chegar a 5 stacks da passiva. Faça trocas curtas e saia quando ele usar o E. Ele fica fraco se tomar gank.",
    "Dr. Mundo": "Mundo é fraco antes do 6 e escala muito. Pressione cedo e compre anticura.",
    "Fiora": "Pior matchup para tanques: os vitais dão dano verdadeiro e o parry anula stuns. Guarde o stun para depois do W dela.",
    "Gangplank": "GP sofre no early contra melee. Pressione os níveis 1 a 3 e force ele a usar o W (laranja).",
    "Garen": "O Q dele silencia. Troque quando o Q estiver em recarga e cuidado com a execução do R.",
    "Gnar": "Ele kita no Mini e fica perigoso no Mega Gnar. Acompanhe a barra de fúria dele e jogue para trás quando estiver cheia.",
    "Gragas": "Bloqueie o E (barriga). Sem ele, o Gragas não tem como forçar troca.",
    "Gwen": "O W dela anula quem está fora da névoa e o dano é mágico e verdadeiro. Entre na névoa ou espere ela sair.",
    "Illaoi": "Desvie do E (o espírito). Se ela acertar, saia da lane. Nunca lute dentro do R dela.",
    "Irelia": "Ela depende do Q reset. Poppy W e Cho W cortam o combo. Não lute com ela de passiva cheia.",
    "Jax": "Espere o E (contra-ataque) acabar antes de trocar. Bloqueie o Q (salto).",
    "Jayce": "Muito poke. Leve Second Wind e Doran's Shield e não fique na lane com a vida baixa.",
    "K'Sante": "O R dele tira as resistências e te leva para fora do time. Segure os stuns para quando ele usar o W.",
    "Kayle": "Kayle é muito fraca antes do 6 e do 11. Deixe ela atrás em farm e jogue no mapa. No late ela vence quase tudo.",
    "Kennen": "Ele é range e dá poke mágico. Compre Mercury's Treads e resistência mágica e jogue para teleporte e mapa.",
    "Kled": "Bloqueie o E e espere ele perder a montaria. Sem o Skaarl, ele fica fraco.",
    "Malphite": "A armadura dele anula dano físico. Cho causa dano mágico e não sofre com isso.",
    "Mordekaiser": "Desvie do Q (o centro dá mais dano). Compre resistência mágica e não deixe ele ficar com escudo cheio.",
    "Nasus": "Nasus é fraco no early. Negue os stacks de Q e force trocas antes do nível 6.",
    "Olaf": "Ele ignora CC no R e o E dá dano verdadeiro. Kite enquanto o R estiver ativo.",
    "Ornn": "Ornn não pune no early. Pressione cedo; no late ele vira um tanque enorme.",
    "Pantheon": "Forte no early, cai depois. Bloqueie o W (salto) e jogue seguro até o nível 6.",
    "Poppy": "Fique longe da parede quando o E dela estiver pronto. O W dela corta suas dashes.",
    "Quinn": "Ela kita e cega com o Q. Compre botas e jogue sob torre. Poppy W bloqueia o E (salto).",
    "Renekton": "Forte no early. Saia da troca quando a fúria estiver acima de 50. Bloqueie o E.",
    "Rengar": "Não fique perto do arbusto. O salto dele é bloqueado pelo W da Poppy.",
    "Riven": "A Riven depende de animation cancel e dashes. Poppy W e Cho W quebram o combo.",
    "Rumble": "Ele tem poke mágico e zona com o E. Compre resistência mágica cedo e não fique no Overheat dele.",
    "Sett": "O W dele dá dano verdadeiro com base no dano recebido. Não troque quando a barra de garra estiver cheia.",
    "Shen": "O Q dele dá %HP. A lane é tranquila, mas fique atento ao R e pingue quando ele sumir.",
    "Sion": "Sion escala com vida. Desvie do Q carregado e não o deixe farmar de graça.",
    "Singed": "Não o persiga. Farme, pressione a torre e jogue no mapa.",
    "Teemo": "Ele te cega e dá poke. Doran's Shield, Second Wind e farm sob torre. Peça ganks: ele morre fácil.",
    "Trundle": "O R dele rouba as resistências dos tanques. Contra ele, um tanque puro sai prejudicado.",
    "Tryndamere": "Bloqueie o E. Guarde os stuns para depois do R dele acabar.",
    "Urgot": "Fique fora do cone das pernas (passiva) e cuidado com a execução do R.",
    "Vayne": "Ela dá dano verdadeiro e kita. Jogue sob torre, compre armadura e vida e peça ganks.",
    "Vladimir": "Vlad é fraco no early. Pressione antes do 6 e force o uso do W (poça).",
    "Volibear": "Quem tiver o Q de stun pronto ganha a troca. Não lute dentro do R (torre desligada).",
    "Warwick": "Ele cura muito com a vida baixa. Anticura cedo e bloqueie o R (salto).",
    "Wukong": "Bloqueie o E e espere o W (clone) antes de trocar.",
    "Yasuo": "Ele depende de dashes em minions. Bloqueie ou silencie o E, e o Yasuo não faz nada.",
    "Yone": "Bloqueie o E dele (a alma) e o R. Cho W silencia o combo.",
    "Yorick": "Mate os ghouls e a donzela rápido. Ele quer split, então não deixe ele farmar sozinho.",
    "Zac": "Bloqueie o E (salto longo). Pise nas gotas dele para que não cure.",
}

# Counters conhecidos (inimigo -> campeões que costumam vencer a lane). Dão um bônus extra.
COUNTERS = {
    "Darius": ["Vayne", "Quinn", "Kayle", "Gnar", "Teemo", "Urgot"],
    "Garen": ["Teemo", "Vayne", "Quinn", "Kayle"],
    "Malphite": ["Mordekaiser", "Sylas", "Cho'Gath", "Cassiopeia"],
    "Ornn": ["Fiora", "Vayne", "Gwen"], "Sion": ["Fiora", "Vayne", "Gwen"],
    "Dr. Mundo": ["Fiora", "Vayne", "Gwen"], "Cho'Gath": ["Fiora", "Vayne", "Gwen"],
    "K'Sante": ["Fiora", "Vayne", "Gwen"],
    "Irelia": ["Poppy", "Warwick"], "Yasuo": ["Poppy", "Renekton", "Pantheon"],
    "Yone": ["Poppy", "Renekton", "Pantheon"], "Riven": ["Poppy", "Renekton", "Malphite"],
    "Jax": ["Malphite", "Poppy"], "Mordekaiser": ["Gwen", "Fiora", "Vayne"],
    "Nasus": ["Vayne", "Teemo", "Quinn"], "Fiora": ["Kennen", "Quinn", "Poppy"],
    "Kayle": ["Jayce", "Pantheon", "Renekton"], "Gangplank": ["Volibear", "Irelia", "Renekton"],
}


# Jungle: quanto cada um ameaça o top no começo do jogo.
# 2 = forte cedo, ganka no nível 3 · 1 = ganka mais depois do 6 ou com a lane empurrada · 0 = prefere farmar
# O texto (opcional) substitui a frase padrão.
JUNGLE = {
    "Lee Sin": (2, ""), "Elise": (2, "ganka cedo e com torre fica mais forte ainda; não fica na torre com pouca vida"),
    "Jarvan IV": (2, ""), "Xin Zhao": (2, ""), "Rek'Sai": (2, "anda por baixo da terra; sem ward você não vê ela chegando"),
    "Nidalee": (2, "ganka e invade cedo"), "Shaco": (2, "some do mapa, põe caixa no arbusto e ganka no nível 2 ou 3"),
    "Pantheon": (2, ""), "Rengar": (2, "pula de qualquer arbusto; fica longe do mato do rio sem ward"),
    "Warwick": (2, "sente sangue: com pouca vida ele vem atrás de você"), "Volibear": (2, ""), "Vi": (2, ""),
    "Nunu & Willump": (2, "a bola de neve chega de longe; olha o rio"), "Talon": (2, "atravessa parede; ganka por onde não tem ward"),
    "Qiyana": (2, ""), "Briar": (2, ""), "Kha'Zix": (1, ""), "Sejuani": (1, ""), "Zac": (1, "ganka de muito longe, olha o mato"),
    "Nocturne": (1, "depois do 6 a ultimate apaga a sua tela e ele vem de qualquer lugar"),
    "Evelynn": (1, "invisível depois do 6; ward de controle no mato do rio"),
    "Fiddlesticks": (1, "depois do 6 aparece do mato com a ultimate"), "Viego": (1, ""), "Graves": (1, ""), "Kindred": (1, ""),
    "Hecarim": (1, "chega rápido no nível 6; não empurra a lane sem ward"), "Amumu": (1, ""), "Rammus": (1, ""),
    "Diana": (1, ""), "Ekko": (1, ""), "Udyr": (1, ""), "Wukong": (1, ""), "Skarner": (1, ""), "Maokai": (1, ""),
    "Poppy": (1, ""), "Taliyah": (1, ""), "Kayn": (1, ""), "Naafiri": (1, ""), "Gragas": (1, ""), "Trundle": (1, ""),
    "Olaf": (1, ""), "Ivern": (0, ""), "Karthus": (0, "não ganka muito, mas a ultimate acaba com você de qualquer lugar"),
    "Master Yi": (0, ""), "Bel'Veth": (0, ""), "Lillia": (0, ""), "Shyvana": (0, ""), "Zyra": (0, ""),
    "Dr. Mundo": (0, ""), "Jax": (0, ""), "Mordekaiser": (0, ""), "Nautilus": (1, ""), "Rumble": (0, ""), "Sylas": (1, ""),
}


# Picos de força: quanto o campeão é forte em cada fase da lane, de -1 (fraco) a +1 (forte):
# (nível 2-3, nível 6, primeiro item) e uma frase opcional. Quem não está aqui usa as tags de CAMPEOES
# (l = forte cedo, e = escala, j/g = ultimate que decide luta). Com partidas coletadas, os dados mandam.
PICOS = {
    "Poppy": (0, 1, 0, "a ultimate tira o rival da luta; no 6 dá pra forçar troca com o jungle"),
    "Ornn": (-1, 1, 1, "fraco pra matar cedo; fica forte com itens e com a ultimate"),
    "Volibear": (1, 1, 0, "nível 2 e 3 fortes com o Q e o W; no 6 mergulha torre"),
    "Cho'Gath": (-1, 1, 0, "fraco no começo; o 6 com o Banquete muda a troca"),
    "Darius": (1, 1, 1, "fortíssimo do 1 ao 3 com a passiva; no 6 executa"),
    "Garen": (0, 1, 0, "no 6 a ultimate executa com pouca vida"),
    "Irelia": (0, 1, 1, "fica forte com a passiva cheia e com o primeiro item"),
    "Fiora": (0, 1, 1, "no 6 a ultimate cura e ganha a troca longa"),
    "Jax": (-1, 0, 1, "fraco cedo; com o primeiro item fica muito forte"),
    "Renekton": (1, 1, 0, "forte cedo; cai depois do meio do jogo"),
    "Sett": (1, 0, 0, ""), "Mordekaiser": (0, 1, 1, "no 6 te prende sozinho com ele"),
    "Camille": (0, 1, 1, "Força da Trindade é o pico dela"), "Kayle": (-1, 1, 1, "no 6 ela vira ranged; antes disso é fraca"),
    "Nasus": (-1, 1, 1, "fraco cedo; escala com os acúmulos do Q"), "Malphite": (-1, 1, 0, ""), "Sion": (-1, 0, 0, ""),
    "K'Sante": (0, 1, 0, ""), "Aatrox": (1, 1, 0, ""), "Riven": (1, 1, 0, "forte cedo com o combo e a Ignição"),
    "Teemo": (1, 0, 1, ""), "Gnar": (0, 1, 0, "quando a barra enche vira Mega Gnar"), "Yorick": (0, 1, 1, ""),
    "Gwen": (-1, 1, 1, ""), "Olaf": (1, 1, 0, ""), "Kennen": (0, 1, 0, ""), "Jayce": (1, 0, 1, ""),
    "Pantheon": (1, 0, -1, "forte cedo e cai com o tempo"), "Urgot": (0, 1, 0, ""), "Shen": (0, 1, 0, "no 6 a ultimate é global"),
    "Tryndamere": (0, 1, 1, ""), "Rumble": (0, 1, 0, ""), "Gragas": (0, 1, 0, ""), "Ambessa": (1, 1, 0, ""),
    "Trundle": (1, 1, 0, ""), "Vladimir": (-1, 1, 1, ""), "Quinn": (1, 0, 0, ""), "Vayne": (-1, 0, 1, ""),
    "Wukong": (1, 1, 0, ""), "Dr. Mundo": (-1, 1, 1, ""), "Illaoi": (0, 1, 0, "no 6 a ultimate cria tentáculos: não luta perto deles"),
}
