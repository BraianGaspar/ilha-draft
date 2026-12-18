# -*- coding: utf-8 -*-
"""Motor de recomendação: escolhe o campeão, as runas, os feitiços e a build.

Duas fontes de informação, misturadas:
  1. estatisticas.json: partidas reais do patch atual (gerado pelo coletor.py). Quanto mais jogos, mais peso.
  2. dados.py: base de conhecimento (características dos campeões, notas da sua pool, dicas).
     Vale quando o patch ainda tem poucos jogos de um matchup.
"""
import math
import re

from dados import CAMPEOES, POOL, NOTAS_POOL, DICAS, COUNTERS, JUNGLE, PICOS


def norm(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


CH = {}
for _l in CAMPEOES.strip().splitlines():
    _n, _d, _r, _t = (_l.split("|") + ["", "", ""])[:4]
    CH[norm(_n)] = {"name": _n, "dmg": _d, "roles": _r.split(), "tags": set(_t.split())}
ALIAS = {"monkeyking": "wukong", "nunu": "nunuwillump", "renata": "renataglasc"}

POOL_N = [norm(p) for p in POOL]
NOTA_N = {norm(k): v for k, v in NOTAS_POOL.items()}
DICA_N = {norm(k): v for k, v in DICAS.items()}
COUNTER_N = {norm(k): {norm(x) for x in v} for k, v in COUNTERS.items()}
TOPS_BASE = [c["name"] for c in CH.values() if "t" in c["roles"]]
TOPS = list(TOPS_BASE)

PATCH = None   # patch.Patch
STATS = None   # conteúdo de estatisticas.json
POS_ROTA = {"TOP": "t", "JUNGLE": "j", "MIDDLE": "m", "BOTTOM": "a", "UTILITY": "s"}


def info(name):
    k = norm(name)
    k = ALIAS.get(k, k)
    return CH.get(k) or {"name": name, "dmg": "AD", "roles": [], "tags": set(), "desconhecido": True}


def configurar(patch=None, stats=None):
    """Liga os dados do patch (todos os campeões) e as estatísticas coletadas."""
    global PATCH, STATS, TOPS
    PATCH, STATS = patch, stats
    if patch:
        for cid, c in patch.campeoes.items():
            k = norm(c["nome"])
            if k in CH or ALIAS.get(k) in CH:
                continue
            tags = set()
            cl = c["classes"]
            if c["range"]: tags.add("r")
            if "Tank" in cl: tags.update("fg")
            if "Fighter" in cl: tags.add("j")
            if "Assassin" in cl: tags.add("d")
            roles = []
            for cls, r in (("Tank", "t"), ("Fighter", "t"), ("Mage", "m"), ("Assassin", "m"), ("Marksman", "a"), ("Support", "s")):
                if cls in cl and r not in roles:
                    roles.append(r)
            CH[k] = {"name": c["nome"], "dmg": c["dmg"], "roles": roles, "tags": tags, "auto": True}
    if stats and patch:
        for cid_s, pos in stats.get("posicoes", {}).items():
            nome = patch.nome(int(cid_s))
            tot = sum(pos.values())
            if not nome or tot < 30:
                continue
            ordem = sorted(pos.items(), key=lambda x: -x[1])
            roles = [POS_ROTA[p] for p, n in ordem if n / tot >= 0.12 and p in POS_ROTA]
            if roles:
                info(nome)["roles"] = roles
        tops = [patch.nome(int(c)) for c, s in stats.get("top", {}).items() if s["jogos"] >= 20]
        TOPS = sorted(set(t for t in tops if t))
    else:
        TOPS = list(TOPS_BASE)


def _cid(nome):
    return PATCH.id(nome) if PATCH else None


def _st(nome):
    if not STATS:
        return None
    cid = _cid(nome)
    return STATS["top"].get(str(cid)) if cid else None


def _enc(jogos, vit, k=20, base=0.5):
    """Winrate 'encolhida' em direção a 50%: com poucos jogos, não acredita demais."""
    return (vit + base * k) / (jogos + k)


def _top_share(nome):
    if not (STATS and PATCH):
        return None
    pos = STATS.get("posicoes", {}).get(str(_cid(nome)))
    if not pos:
        return None
    tot = sum(pos.values())
    return pos.get("TOP", 0) / tot if tot >= 30 else None


def rotulo(v):
    if v >= 1.5: return "Muito favorável"
    if v >= 0.5: return "Favorável"
    if v > -0.5: return "Equilibrado"
    if v > -1.5: return "Desfavorável"
    return "Difícil"


def fonte_stats():
    if not STATS:
        return None
    n = f"{STATS.get('partidas', 0):,}".replace(",", ".")
    return f"patch {STATS.get('patch')}, {n} partidas"


# ---------------------------------------------------------------- análise do draft

ROTAS = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")


def _rotas(nome):
    """Chance de o campeão ir em cada rota: pelas partidas do patch (30+ jogos) ou pela ordem das rotas na base."""
    pos = STATS.get("posicoes", {}).get(str(_cid(nome))) if (STATS and PATCH) else None
    if pos and sum(pos.values()) >= 30:
        tot = sum(pos.values())
        return {r: (pos.get(r, 0) + 0.5) / (tot + 2.5) for r in ROTAS}
    letras = [x for x in info(nome)["roles"] if x in "tjmas"]
    peso = {r: 0.02 for r in ROTAS}
    for k, l in enumerate(letras):
        peso[{v: k_ for k_, v in POS_ROTA.items()}[l]] = (0.7, 0.25, 0.1, 0.05, 0.05)[k]
    tot = sum(peso.values())
    return {r: v / tot for r, v in peso.items()}


def candidatos_top(inimigos):
    """Quem pode ser o top deles, com a chance de cada um. Olha o time inteiro junto: se a Irelia e a Gwen
    jogam de top, mas o Corki tá no meio, a Irelia não tem pra onde ir... e vice-versa. Soma todas as formas
    de dividir as rotas entre os campeões já escolhidos (quem ainda não escolheu fica com a rota que sobrar)."""
    from itertools import permutations
    nomes = [n for n in inimigos if n][:5]
    if not nomes:
        return []
    probs = [_rotas(n) for n in nomes]
    top, total = [0.0] * len(nomes), 0.0
    for rotas in permutations(ROTAS, len(nomes)):
        w = 1.0
        for p, r in zip(probs, rotas):
            w *= p[r]
        total += w
        if "TOP" in rotas:
            top[rotas.index("TOP")] += w
    if not total:
        return []
    out = [(n, t / total) for n, t in zip(nomes, top)]
    return sorted((x for x in out if x[1] >= 0.05), key=lambda x: -x[1])


def inimigo_top(inimigos):
    """Adivinha quem vai para o top no time inimigo (o mais provável, se tiver chance de verdade)."""
    c = candidatos_top(inimigos)
    return c[0][0] if c and c[0][1] >= 0.25 else None


def duvida_top(inimigos):
    """Quando dois campeões deles podem ser o top: [(nome, chance)] dos que têm 20%+; senão, lista vazia."""
    c = [x for x in candidatos_top(inimigos) if x[1] >= 0.2]
    return c[:3] if len(c) >= 2 and c[0][1] < 0.75 else []


def tops_provaveis(fora=(), n=10):
    """Quem o time deles mais deve pegar de top quando ainda não pegou: os mais jogados no top do patch
    (ou da base, sem dados), tirando quem já foi escolhido ou banido. [(nome, peso)] com os pesos somando 1."""
    fora = {norm(x) for x in fora}
    lista = []
    if STATS and PATCH and STATS.get("posicoes"):
        for cid, pos in STATS["posicoes"].items():
            j = pos.get("TOP", 0)
            nome = PATCH.nome(int(cid)) if j >= 30 else None
            if nome and norm(nome) not in fora:
                lista.append((nome, j))
        lista.sort(key=lambda x: -x[1])
    if not lista:
        # sem dados: os tops da base, os de rota principal primeiro, todos com o mesmo peso
        base = [t for t in TOPS_BASE if norm(t) not in fora]
        lista = [(t, 1) for t in sorted(base, key=lambda t: info(t)["roles"][:1] != ["t"])]
    lista = lista[:n]
    tot = sum(j for _, j in lista) or 1
    return [(nome, j / tot) for nome, j in lista]


def nota_blind(c, provaveis):
    """(nota, motivos, pior) de pegar c sem saber o rival: média dos matchups com os tops prováveis, pesando o
    pior caso. Um pick que só perde feio pra um campeão comum é pior do que parece na média."""
    notas = [(matchup(c, t)[0], t, p) for t, p in provaveis if norm(t) != norm(c)]
    if not notas:
        return 0.0, [], None
    ptot = sum(p for _, _, p in notas)
    media = sum(v * p for v, _, p in notas) / ptot
    # o pior entre os que aparecem de verdade (5%+ dos tops), não um pick raro
    comuns = [x for x in notas if x[2] >= 0.05] or notas
    pv, pn, _ = min(comuns)
    base = 0.65 * media + 0.35 * pv
    if "b" in info(c)["tags"]:
        base += 0.2
    mot = [f"Blind: contra os tops mais jogados agora fica {rotulo(media).lower()} na média."]
    if pv <= -0.5:
        mot.append(f"O perigo é {pn}: {rotulo(pv).lower()}. Se ele aparecer, joga seguro.")
    else:
        bom = max(comuns)
        mot.append(f"Não perde feio pra nenhum deles. Pior caso: {pn}, {rotulo(pv).lower()}.")
        if bom[0] >= 0.5:
            mot.append(f"Se vier {bom[1]}, a lane é sua.")
    return base, mot, (pn, pv)


def rotulo_blind(v):
    if v >= 0.5: return "Bom no blind"
    if v > -0.3: return "Dá pra dar blind"
    return "Arriscado no blind"


def analisar_times(aliados, inimigos):
    def perfil(lista):
        ad = ap = 0.0
        for n in lista:
            d = info(n)["dmg"]
            if d == "AD": ad += 1
            elif d == "AP": ap += 1
            else: ad += .5; ap += .5
        tags = [info(n)["tags"] for n in lista]
        return {
            "ad": ad, "ap": ap, "n": len(lista),
            "front": sum("f" in t for t in tags), "engage": sum("g" in t for t in tags),
            "dash": sum("d" in t for t in tags), "cura": sum("s" in t for t in tags),
            "cc": sum("q" in t for t in tags), "verdadeiro": sum("t" in t for t in tags),
            "crit": sum(1 for n in lista if info(n)["roles"][:1] == ["a"] and info(n)["dmg"] == "AD"),
        }
    a, i = perfil(aliados), perfil(inimigos)
    precisa = set()
    if a["n"] >= 2:
        tot = a["ad"] + a["ap"]
        if tot and a["ap"] / tot < 0.3: precisa.add("ap")
        if tot and a["ad"] / tot < 0.3: precisa.add("ad")
        if a["front"] == 0: precisa.add("front")
        if a["engage"] == 0: precisa.add("engage")
    return a, i, precisa


# ---------------------------------------------------------------- matchup

def _porque_pool(c, e):
    t = e["tags"]; h = lambda x: x in t
    rng = h("r") or h("k")
    nome = e["name"]
    if c == "Poppy":
        L = [h("d") and f"O W da Poppy trava as dashes de {nome}. Sem elas, ela fica sem lane.",
             rng and "Ele é range e vai te dar poke. Vai de Second Wind e espera ele errar a posição pra dar o E na parede.",
             h("j") and "No all-in longo ele ganha. Troca curto (Q, pega o escudo da passiva) e sai.",
             h("a") and "Ele faz armadura e o seu dano físico some.",
             h("e") and "Ele é fraco no começo. Pressiona cedo com o E na parede."]
    elif c == "Ornn":
        L = [h("t") and "O dano dele ignora a resistência que o Ornn junta, e isso piora com o tempo.",
             rng and "O W (Bellows Breath) dá escudo e deixa o alvo frágil. Troque com W e use a pilastra do Q para se proteger.",
             h("j") and "Troca curto com Q e E na pilastra. Nada de all-in longo.",
             h("e") and "Ninguém pune cedo. Você ganha depois, com os itens melhorados e o R pro time.",
             (not h("t")) and "Lane tranquila: farma, pega os upgrades de graça e vira o engage do time no meio do jogo."]
    elif c == "Volibear":
        L = [rng and "Ele te kita. Vai de Phase Rush e só entra de Q depois que ele gastar o dash.",
             h("e") and "Ele é fraco no começo. No nível 2 ou 3, Q e W ganham a troca, e dá pra ir de Incendiar.",
             (h("d") and not h("r")) and "Ele se mexe muito. Guarda o Q pra quando ele vier em você.",
             h("t") and "Ele derrete tanque. Faz vida e dano, não só resistência.",
             (h("a") or h("s")) and "Contra tanque ou cura o Voli cai no late. Ganha a lane cedo e roda pro mapa."]
    else:
        L = [h("c") and "O W (Feral Scream) silencia e corta o combo e as dashes dele.",
             rng and "Você vai tomar poke. Phase Rush, zona com o Q e farma com a passiva pra segurar a vida.",
             h("t") and "O dano dele come vida em porcentagem. Não faz só vida.",
             h("a") and "Ele faz armadura, mas seu dano é mágico, então tanto faz.",
             h("j") and "O all-in dele é forte. Usa o Q pra afastar e evita troca longa antes dos itens."]
    return [x for x in L if x]


def _heuristica(cand, inimigo):
    c, e = info(cand), info(inimigo)
    ct, et = c["tags"], e["tags"]
    kc, ke = norm(cand), norm(inimigo)
    if kc in POOL_N and ke in NOTA_N and c["name"] in ("Poppy", "Ornn", "Volibear", "Cho'Gath"):
        i = ["Poppy", "Ornn", "Volibear", "Cho'Gath"].index(c["name"])
        mot = _porque_pool(c["name"], e) or ["Nenhum dos dois tem vantagem clara. Ganha quem farmar mais e usar melhor o teleporte."]
        return float(NOTA_N[ke][i]), mot
    v, mot = 0.0, []
    if kc in COUNTER_N.get(ke, ()):
        v += 0.8; mot.append(f"Counter conhecido de {e['name']}.")
    if "x" in ct and "d" in et:
        v += 1.2; mot.append(f"{c['name']} trava dashes, e {e['name']} vive delas.")
    if "m" in ct and "c" in et:
        v += 1.0; mot.append(f"O silêncio de {c['name']} corta o combo de {e['name']}.")
    if "t" in et and "f" in ct:
        v -= 1.0; mot.append(f"{e['name']} tem dano que fura tanque.")
    if "t" in ct and "f" in et:
        v += 0.8; mot.append(f"Seu dano fura tanque, e {e['name']} é tanque.")
    if "r" in et and "r" not in ct:
        if "d" in ct:
            v -= 0.4; mot.append(f"{e['name']} é range, mas você tem como chegar nele.")
        else:
            v -= 1.0; mot.append(f"{e['name']} é range, vai te dar poke e kitar, e você não tem como chegar nele.")
    if "r" in ct and "r" not in et:
        if "d" in et:
            v += 0.3; mot.append("Você é range, mas ele tem dash pra te alcançar.")
        else:
            v += 0.7; mot.append("Você é range contra melee parado. A lane é sua no poke.")
    if "a" in et and c["dmg"] == "AD" and "t" not in ct:
        v -= 0.8; mot.append(f"{e['name']} faz armadura e corta seu dano físico.")
    if "e" in et and ("l" in ct or "j" in ct):
        v += 0.8; mot.append(f"{e['name']} é fraco no começo e dá pra punir.")
    if "e" in ct and "l" in et:
        v -= 0.6; mot.append(f"{e['name']} é forte no começo e você escala. Joga seguro até ter itens.")
    if not mot:
        mot.append("Nenhum dos dois tem vantagem clara. Ganha quem farmar mais e jogar melhor o mapa.")
    return max(-2.0, min(2.0, v)), mot


def matchup(cand, inimigo):
    """Retorna (nota de -2 a 2, motivos, dados) do seu campeão contra o inimigo de lane."""
    h, mot = _heuristica(cand, inimigo)
    st = _st(cand)
    eid = _cid(inimigo)
    dados = None
    if st and eid and str(eid) in st["vs"]:
        j, v = st["vs"][str(eid)]
        if j >= 5:
            wr = _enc(j, v)
            d = max(-2.0, min(2.0, (wr - 0.5) * 20))
            w = j / (j + 40)
            h = w * d + (1 - w) * h
            dados = (j, v)
            mot = [f"Em Diamante+ neste patch: {v / j:.0%} de vitória em {j} jogos contra {info(inimigo)['name']}."] + mot
    pm = meu_numeros(cand, inimigo)["mu"]
    if pm and pm[0] >= 2:
        # o seu histórico pesa bastante: 6 jogos seus valem quase tanto quanto o resto junto
        j, v = pm
        d = max(-2.0, min(2.0, (_enc(j, v, k=6) - 0.5) * 20))
        w = j / (j + 8)
        h = w * d + (1 - w) * h
        mot = [f"Você nesse matchup: {v} vitória{'s' * (v != 1)} e {j - v} derrota{'s' * (j - v != 1)}."] + mot
    return max(-2.0, min(2.0, h)), mot, dados


# ---------------------------------------------------------------- recomendação

def recomendar(estado, top_n=8):
    """estado: aliados, inimigos, banidos, inimigo_top (opcional), dono (set de nomes normalizados, opcional),
    maestria (dict nome->pontos, opcional)."""
    aliados = estado.get("aliados", [])
    inimigos = estado.get("inimigos", [])
    rival = estado.get("inimigo_top") or inimigo_top(inimigos)
    # sem certeza do top deles (ninguém confirmou): o pick tem que aguentar todos os que podem ser
    duvida = [] if estado.get("inimigo_top") else duvida_top(inimigos)
    a, i, precisa = analisar_times(aliados, inimigos)
    indisponivel = {norm(x) for x in aliados + inimigos + estado.get("banidos", [])}
    dono = estado.get("dono")
    maestria = {norm(k): v for k, v in (estado.get("maestria") or {}).items()}
    cands = list(dict.fromkeys(POOL + TOPS))
    # sem rival nem dúvida: o top deles ainda não escolheu, então o pick tem que aguentar os tops mais jogados
    provaveis = [] if (rival or duvida) else tops_provaveis(aliados + inimigos + estado.get("banidos", []))
    res = []
    for c in cands:
        k = norm(c)
        if k in indisponivel:
            continue
        if dono is not None and k not in dono and k not in POOL_N:
            continue
        ci = info(c)
        mot, dados, pior_blind = [], None, None
        if duvida:
            notas = [(matchup(c, n), p) for n, p in duvida]
            ptot = sum(p for _, p in duvida)
            media = sum(m[0] * p for m, p in notas) / ptot
            pior = min(m[0] for m, _ in notas)
            base = 0.6 * media + 0.4 * pior      # pesa o pior caso: melhor um pick que aguenta os dois
            (_, mot, dados) = notas[0][0]
            mot = list(mot)
            for (m, p), (n, _) in zip(notas, duvida):
                mot.append(f"Se for {n} ({p:.0%} de chance): {rotulo(m[0]).lower()}.")
        elif rival:
            base, mot, dados = matchup(c, rival)
        else:
            base, mot, pior_blind = nota_blind(c, provaveis)
        extra = 0.0
        st = _st(c)
        if st and st["jogos"] >= 30:
            wr = _enc(st["jogos"], st["vitorias"], k=60)
            b = max(-0.3, min(0.3, (wr - 0.5) * 10))
            extra += b
            if abs(b) >= 0.1:
                mot.append(f"Tá {'forte' if b > 0 else 'fraco'} no patch: {st['vitorias'] / st['jogos']:.1%} de vitória no top em {st['jogos']} jogos.")
        share = _top_share(c)
        if share is not None:
            if share < 0.05:
                extra -= 0.4; mot.append("Quase ninguém joga ele no top nesse patch.")
        elif ci["roles"][:1] != ["t"]:
            extra -= 0.4; mot.append("É mais de outra rota. No top é pick fora do padrão.")
        if "ap" in precisa and ci["dmg"] in ("AP", "MX"):
            extra += 0.6 if ci["dmg"] == "AP" else 0.3
            mot.append("Seu time tá sem dano mágico e ele resolve isso.")
        if "ad" in precisa and ci["dmg"] in ("AD", "MX"):
            extra += 0.4; mot.append("Seu time tá sem dano físico.")
        if "front" in precisa and "f" in ci["tags"]:
            extra += 0.6; mot.append("Seu time não tem tanque. Você seria a frente.")
        if "engage" in precisa and "g" in ci["tags"]:
            extra += 0.4; mot.append("Seu time não tem quem inicie a luta. Ele inicia.")
        if i["dash"] >= 3 and "x" in ci["tags"]:
            extra += 0.4; mot.append("O time deles tem dash pra todo lado, e a Poppy trava tudo.")
        fam = 0.0
        if k in POOL_N:
            fam += 0.5; mot.append("Tá na sua pool.")
        pts = maestria.get(k, 0)
        if pts > 20000:
            fam += min(0.4, math.log10(pts / 20000 + 1) * 0.4)
        pc = meu_numeros(c)["camp"]
        if pc and pc[0] >= 5:
            b = max(-0.4, min(0.4, (_enc(pc[0], pc[1], k=10) - 0.5) * 3))
            fam += b
            if abs(b) >= 0.1:
                mot.append(f"Você ganha {pc[1] / pc[0]:.0%} com ele ({pc[0]} jogos seus).")
        nota = base + extra + min(fam, 0.8)
        res.append({"campeao": ci["name"], "nota": round(nota, 2), "matchup": base, "dados": dados,
                    "rotulo": rotulo(base) if rival else rotulo_blind(base),
                    "motivos": mot, "pool": k in POOL_N, "pior_blind": pior_blind})
    res.sort(key=lambda r: (-r["nota"], not r["pool"]))
    notas_time = []
    if "ap" in precisa: notas_time.append("Seu time tá quase todo físico. Dano mágico no top ajuda.")
    if "ad" in precisa: notas_time.append("Seu time tá quase todo mágico. Dano físico no top ajuda.")
    if "front" in precisa: notas_time.append("Ninguém do seu time é tanque até agora.")
    if "engage" in precisa: notas_time.append("Falta quem inicie luta no seu time.")
    return {"rival": rival, "lista": res[:top_n], "time": notas_time, "perfil_inimigo": i, "duvida": duvida,
            "blind": provaveis}


# ---------------------------------------------------------------- runas
R = {"Precisão": 8000, "Dominação": 8100, "Feitiçaria": 8200, "Inspiração": 8300, "Determinação": 8400}
P = {
    "Grasp of the Undying": 8437, "Demolish": 8446, "Conditioning": 8429, "Second Wind": 8444,
    "Bone Plating": 8473, "Overgrowth": 8451, "Revitalize": 8453, "Unflinching": 8242,
    "Phase Rush": 8230, "Arcane Comet": 8229, "Manaflow Band": 8226, "Nimbus Cloak": 8275,
    "Transcendence": 8210, "Celerity": 8234, "Scorch": 8237, "Waterwalking": 8232,
    "Conqueror": 8010, "Press the Attack": 8005, "Fleet Footwork": 8021, "Triumph": 9111,
    "Legend: Alacrity": 9104, "Last Stand": 8299,
    "Biscuit Delivery": 8345, "Cosmic Insight": 8347,
}
FRAG = {"Força adaptativa": 5008, "Velocidade de ataque": 5005, "Aceleração de habilidade": 5007,
        "Vida": 5011, "Tenacidade": 5013, "Vida escalável": 5001}
_RUNA_EN = {v: k for k, v in P.items()}
_EST_PT = {v: k for k, v in R.items()}
_FRAG_PT = {v: k for k, v in FRAG.items()}


def nome_runa(i):
    if 5000 <= i < 6000:
        return (PATCH.fragmentos.get(i) if PATCH else None) or _FRAG_PT.get(i, str(i))
    return (PATCH.runas.get(i) if PATCH else None) or _RUNA_EN.get(i, str(i))


def nome_estilo(i):
    return (PATCH.estilos.get(i) if PATCH else None) or _EST_PT.get(i, str(i))


def _montar(estilo1, estilo2, ids, motivo, fonte):
    return {"primaryStyleId": estilo1, "subStyleId": estilo2, "selectedPerkIds": ids, "motivo": motivo, "fonte": fonte,
            "ks": nome_runa(ids[0]), "arvore": nome_estilo(estilo1), "menores": [nome_runa(x) for x in ids[1:4]],
            "sec_arvore": nome_estilo(estilo2), "sec": [nome_runa(x) for x in ids[4:6]],
            "frag": [nome_runa(x) for x in ids[6:9]]}


def _pagina(ks, arvore, menores, sec_arvore, sec, frag, motivo):
    ids = [P[ks]] + [P[m] for m in menores] + [P[s] for s in sec] + [FRAG[f] for f in frag]
    return _montar(R[arvore], R[sec_arvore], ids, motivo, "base")


def _runas_dados(campeao, rival):
    st = _st(campeao)
    if not st or not st.get("runas"):
        return None
    paginas = st["runas"]
    total = st["jogos"]
    minimo = max(5, int(0.05 * total))
    usaveis = [p for p in paginas if p["jogos"] >= minimo] or paginas[:1]
    ks_bom, extra = None, ""
    eid = _cid(rival) if rival else None
    if eid and str(eid) in st.get("ks_vs", {}):
        kv = {int(k): v for k, v in st["ks_vs"][str(eid)].items() if v[0] >= 12}
        if len(kv) >= 2:
            ks_bom = max(kv, key=lambda k: _enc(kv[k][0], kv[k][1]))
            j, v = kv[ks_bom]
            if any(p["perks"][0] == ks_bom for p in usaveis):
                extra = f" Contra {info(rival)['name']}, {nome_runa(ks_bom)} ganhou {v / j:.0%} em {j} jogos."
            else:
                ks_bom = None
    if ks_bom:
        usaveis = [p for p in usaveis if p["perks"][0] == ks_bom]
    melhor = max(usaveis, key=lambda p: _enc(p["jogos"], p["vitorias"], k=30))
    mot = (f"A página que mais ganha entre as mais usadas em Diamante+: "
           f"{melhor['vitorias'] / melhor['jogos']:.0%} em {melhor['jogos']} jogos." + extra)
    return _montar(melhor["estilo1"], melhor["estilo2"], melhor["perks"], mot, "dados")


def runas(campeao, rival):
    d = _runas_dados(campeao, rival)
    if d:
        return d
    c = info(campeao)
    e = info(rival) if rival else {"tags": set(), "name": ""}
    et = e["tags"]
    rng = "r" in et or "k" in et
    burst = "j" in et or "d" in et
    f3 = "Tenacidade" if "q" in et else "Vida"
    terc = "Second Wind" if rng else ("Bone Plating" if burst else "Conditioning")
    tanque = ["Demolish", terc, "Overgrowth"]
    nome = c["name"]
    if nome in ("Volibear", "Cho'Gath") and rng:
        return _pagina("Phase Rush", "Feitiçaria",
                       ["Nimbus Cloak", "Celerity", "Waterwalking" if nome == "Volibear" else "Scorch"],
                       "Determinação", ["Second Wind", "Unflinching"],
                       ["Velocidade de ataque" if nome == "Volibear" else "Aceleração de habilidade", "Força adaptativa", "Vida"],
                       "Phase Rush te dá velocidade pra grudar em quem kita. Grasp não faz isso.")
    if nome == "Poppy":
        sec = ("Inspiração", ["Biscuit Delivery", "Cosmic Insight"]) if rng else ("Precisão", ["Triumph", "Legend: Alacrity"])
        return _pagina("Grasp of the Undying", "Determinação", tanque, sec[0], sec[1],
                       ["Força adaptativa", "Força adaptativa", f3],
                       "Grasp combina com as trocas curtas da Poppy. " + ("Biscoito e Second Wind seguram o poke." if rng else "Triumph te segura vivo nas lutas."))
    if nome == "Volibear":
        return _pagina("Grasp of the Undying", "Determinação", tanque, "Precisão", ["Triumph", "Legend: Alacrity"],
                       ["Velocidade de ataque", "Força adaptativa", f3], "Grasp ganha as trocas do começo, e Alacrity acelera a passiva.")
    if "f" in c["tags"] or nome in ("Ornn", "Cho'Gath"):
        return _pagina("Grasp of the Undying", "Determinação", tanque, "Inspiração", ["Biscuit Delivery", "Cosmic Insight"],
                       ["Aceleração de habilidade", "Força adaptativa", f3],
                       "Grasp e Demolish pra troca curta e pressão de torre. Inspiração dá vida e recarga.")
    if "r" in c["tags"] and c["dmg"] == "AP":
        return _pagina("Arcane Comet", "Feitiçaria", ["Manaflow Band", "Transcendence", "Scorch"], "Determinação",
                       ["Second Wind", "Unflinching"], ["Aceleração de habilidade", "Força adaptativa", f3],
                       "Comet pro poke de longe e Second Wind pra ficar na lane. Página genérica: com partidas baixadas, vem a do patch.")
    if "r" in c["tags"]:
        return _pagina("Press the Attack", "Precisão", ["Triumph", "Legend: Alacrity", "Last Stand"], "Determinação",
                       ["Second Wind", "Overgrowth"], ["Velocidade de ataque", "Força adaptativa", f3],
                       "PTA ganha troca de ataque básico. Página genérica: com partidas baixadas, vem a do patch.")
    return _pagina("Conqueror", "Precisão", ["Triumph", "Legend: Alacrity", "Last Stand"], "Determinação",
                   ["Bone Plating" if burst else "Second Wind", "Overgrowth"],
                   ["Força adaptativa" if c["dmg"] != "AP" else "Aceleração de habilidade", "Força adaptativa", f3],
                   "Conqueror é a runa padrão de bruiser em trocas longas. (Página genérica: rode o coletor para usar a do patch.)")


# ---------------------------------------------------------------- feitiços
FEITICO = {"Flash": 4, "Teleporte": 12, "Incendiar": 14, "Fantasma": 6, "Exaustão": 3, "Barreira": 21,
           "Purificar": 1, "Curar": 7, "Golpear": 11}
_FEIT_PT = {v: k for k, v in FEITICO.items()}


def feiticos(campeao, rival):
    """Retorna ([id1, id2], texto, motivo). O Flash sempre vem primeiro na lista."""
    st = _st(campeao)
    if st and st.get("feiticos"):
        f = st["feiticos"][0]
        par = sorted(f["par"], key=lambda x: x != 4)
        return par, " + ".join(_FEIT_PT.get(x, str(x)) for x in par), \
            f"A dupla mais usada no patch: aparece em {f['jogos'] / st['jogos']:.0%} dos jogos e ganha {f['vitorias'] / f['jogos']:.0%}."
    c = info(campeao); e = info(rival) if rival else {"tags": set()}
    if ("l" in c["tags"] or c["name"] == "Volibear") and "e" in e["tags"]:
        return [4, 14], "Flash + Incendiar", f"{rival} é fraco no começo. Incendiar transforma a vantagem em abate."
    return [4, 12], "Flash + Teleporte", "Com Teleporte você joga no mapa e volta pra lane sem perder farm."


# ---------------------------------------------------------------- build

BUILDS = {
    "Poppy": ["@PRIMEIRO", "Unending Despair", "Jak'Sho, The Protean"],
    "Ornn": ["@PRIMEIRO", "Heartsteel", "Jak'Sho, The Protean"],
    "Volibear": ["Heartsteel", "Unending Despair", "Spirit Visage"],
    "Cho'Gath": ["Heartsteel", "Unending Despair", "@PRIMEIRO"],
}


def _it(nome_en):
    return PATCH.item_pt(nome_en) if PATCH else nome_en


def build(campeao, perfil_inimigo, rival):
    c = info(campeao)
    i = perfil_inimigo
    tot = (i["ad"] + i["ap"]) or 1
    linhas = []
    st = _st(campeao)
    usa_dados = bool(st and st.get("itens") and PATCH)

    inicio = _it("Doran's Shield") + " + " + _it("Health Potion")
    if rival and "r" not in info(rival)["tags"] and "l" in c["tags"]:
        inicio = _it("Doran's Blade") + " + " + _it("Health Potion")
    linhas.append(("Início", inicio))

    if i["ap"] / tot >= 0.6 or i["cc"] >= 2:
        botas, mb = _it("Mercury's Treads"), "eles têm muito dano mágico ou controle"
    elif i["ad"] / tot >= 0.6:
        botas, mb = _it("Plated Steelcaps"), "eles são quase todos físicos"
    elif usa_dados and st.get("botas"):
        b = st["botas"][0]
        botas, mb = PATCH.itens.get(b["id"], {}).get("nome", str(b["id"])), "a mais usada no patch"
    else:
        botas, mb = _it("Plated Steelcaps") + " ou " + _it("Mercury's Treads"), "escolhe pelo dano que mais te bate"
    linhas.append(("Botas", f"{botas} ({mb})"))

    if usa_dados:
        tops = st["itens"][:4]
        txt = " → ".join(f"{PATCH.itens.get(x['id'], {}).get('nome', x['id'])} ({x['jogos'] / st['jogos']:.0%})" for x in tops)
        linhas.append(("Núcleo do patch", txt + "  (% = em quantos jogos aparece)"))
    else:
        primeiro = _it(_primeiro_base(i, rival))
        if c["name"] in BUILDS:
            nucleo = [primeiro if x == "@PRIMEIRO" else _it(x) for x in BUILDS[c["name"]]]
        elif "f" in c["tags"]:
            nucleo = [primeiro, _it("Unending Despair"), _it("Jak'Sho, The Protean")]
        elif c["dmg"] == "AP":
            nucleo = [_it("Liandry's Torment") + " ou " + _it("Riftmaker"), _it("Zhonya's Hourglass")]
        else:
            nucleo = [f"{_it('Black Cleaver')} ou {_it('Trinity Force')}", _it("Sterak's Gage")]
        linhas.append(("Núcleo", " → ".join(nucleo)))

    contra = itens_contra(campeao, rival)
    if contra:
        txt = ", ".join(f"{PATCH.itens[i]['nome']} ({v / j:.0%} em {j})" for i, j, v in contra)
        linhas.append(("Contra o rival", f"Quem mais ganhou contra {info(rival)['name']} fez: {txt}"))

    sit = []
    if i["ap"] / tot >= 0.5:
        sit.append(f"{_it('Kaenic Rookern')} ou {_it('Force of Nature')} (muito dano mágico)")
    if i["ad"] / tot >= 0.5:
        sit.append(_it("Thornmail") + ((" e " + _it("Randuin's Omen") + " (ADC de crítico)") if i["crit"] else "") + " (muito dano físico)")
    if i["cura"] >= 2:
        sit.append(f"{_it('Bramble Vest')} cedo → {_it('Thornmail')} (anticura: o time inimigo cura muito)")
    if i["verdadeiro"] >= 2:
        sit.append("Priorize vida (" + _it("Heartsteel") + ", " + _it("Warmog's Armor") + "): dano verdadeiro ignora resistência")
    if i["cc"] >= 3:
        sit.append("Tenacidade nas botas e nos fragmentos")
    if not sit:
        sit.append(_it("Jak'Sho, The Protean") + " (time inimigo com dano misto)")
    linhas.append(("Situacional", "; ".join(sit)))
    return linhas


def dica(rival):
    return DICA_N.get(norm(rival or ""), "")


# ---------------------------------------------------------------- partida ao vivo

ANTICURA = {"Thornmail", "Bramble Vest", "Executioner's Calling", "Mortal Reminder", "Chempunk Chainsword",
            "Oblivion Orb", "Morellonomicon"}


def _iid(nome_en):
    return PATCH.item_id_por_en.get(nome_en) if PATCH else None


def _arvore(iid, prof=3):
    """Componentes de um item (com os componentes dos componentes)."""
    out = []
    for c in (PATCH.itens.get(iid) or {}).get("de", []):
        out.append(c)
        if prof > 1:
            out += _arvore(c, prof - 1)
    return out


def _primeiro_base(perfil, rival=None):
    """Primeiro item de tanque sem dados. O primeiro item é comprado na lane, então quem decide é o rival;
    sem rival, o time deles."""
    if rival:
        return "Hollow Radiance" if info(rival)["dmg"] == "AP" else "Sunfire Aegis"
    return "Hollow Radiance" if perfil["ap"] > perfil["ad"] else "Sunfire Aegis"


def _nucleo_ids(campeao, perfil, rival=None):
    """Ids do núcleo da build: o do patch (estatísticas) ou o da base de conhecimento."""
    st = _st(campeao)
    if st and st.get("itens"):
        return [x["id"] for x in st["itens"][:4]]
    c = info(campeao)
    primeiro = _primeiro_base(perfil, rival)
    if c["name"] in BUILDS:
        nomes = [primeiro if x == "@PRIMEIRO" else x for x in BUILDS[c["name"]]]
    elif "f" in c["tags"]:
        nomes = [primeiro, "Unending Despair", "Jak'Sho, The Protean"]
    elif c["dmg"] == "AP":
        nomes = ["Liandry's Torment", "Zhonya's Hourglass", "Rabadon's Deathcap"]
    else:
        nomes = ["Black Cleaver", "Sterak's Gage", "Death's Dance"]
    return [i for i in (_iid(n) for n in nomes) if i]


def itens_contra(campeao, rival, n=3):
    """Itens que mais venceram com o campeão contra esse rival: [(id, jogos, vitórias)]. Precisa de 15+ jogos."""
    st, eid = _st(campeao), _cid(rival) if rival else None
    if not st or not eid or not PATCH:
        return []
    d = st.get("itens_vs", {}).get(str(eid))
    j_mu = (st.get("vs", {}).get(str(eid)) or [0, 0])[0]
    if not d or j_mu < 15:
        return []
    minimo = max(4, int(0.15 * j_mu))
    ok = [(int(i), j, v) for i, (j, v) in d.items() if j >= minimo and int(i) in PATCH.itens]
    ok.sort(key=lambda x: -_enc(x[1], x[2], k=10))
    return ok[:n]


def numeros(campeao, rival=None):
    """Winrates reais para mostrar na tela: geral no top e no matchup. (jogos, vitórias) ou None."""
    st = _st(campeao)
    geral = (st["jogos"], st["vitorias"]) if st and st["jogos"] >= 20 else None
    mu = None
    if st and rival and _cid(rival):
        x = st.get("vs", {}).get(str(_cid(rival)))
        if x and x[0] >= 8:
            mu = tuple(x)
    return {"geral": geral, "mu": mu, "meu": meu_numeros(campeao, rival)}


def meu_numeros(campeao, rival=None):
    """Seu histórico: (jogos, vitórias) com o campeão e no matchup. None quando não tem."""
    m = (STATS or {}).get("meu") or {}
    cid = _cid(campeao)
    if not m or not cid:
        return {"camp": None, "mu": None}
    camp = m.get("campeoes", {}).get(str(cid))
    mu = None
    if rival and _cid(rival):
        mu = (m.get("vs", {}).get(str(cid)) or {}).get(str(_cid(rival)))
    return {"camp": tuple(camp) if camp else None, "mu": tuple(mu) if mu else None}


def resumo_time(nomes):
    """Frases curtas sobre um time: dano, tanque, engage, cura."""
    if not nomes:
        return []
    p = analisar_times([], nomes)[1]
    tot = (p["ad"] + p["ap"]) or 1
    out = []
    if p["ap"] / tot >= 0.65:
        out.append("dano quase todo mágico")
    elif p["ad"] / tot >= 0.65:
        out.append("dano quase todo físico")
    else:
        out.append("dano misto")
    tanques = [n for n in nomes if "f" in info(n)["tags"]]
    out.append("tanque: " + (", ".join(tanques) if tanques else "ninguém"))
    eng = [n for n in nomes if "g" in info(n)["tags"] and n not in tanques]
    if eng or tanques:
        out.append("engage: " + ", ".join((eng + [t for t in tanques if "g" in info(t)["tags"]])[:2] or ["pouco"]))
    else:
        out.append("sem engage")
    cura = [n for n in nomes if "s" in info(n)["tags"]]
    if len(cura) >= 2:
        out.append("curam muito: " + ", ".join(cura[:3]))
    return out


def _valor(j):
    """Ouro gasto em itens (dá para ver no TAB)."""
    return sum((PATCH.itens.get(i) or {}).get("preco", 0) for i in j["itens"]) if PATCH else 0


def item_visivel(iid):
    """Itens que valem mostrar: sem poção, sem ward e sem trinket."""
    x = (PATCH.itens.get(iid) or {}) if PATCH else {}
    return bool(x) and not set(x.get("tags", [])) & {"Consumable", "Trinket"}


def stats_item(campeao, iid, rival=None):
    """Números de um item com esse campeão: geral (jogos, vitórias, % dos jogos em que aparece) e contra o rival."""
    st = _st(campeao)
    if not st:
        return {"geral": None, "vs": None}
    x = next((x for x in st.get("itens", []) + st.get("botas", []) if x["id"] == iid), None)
    geral = (x["jogos"], x["vitorias"], x["jogos"] / st["jogos"]) if x and x["jogos"] >= 5 else None
    vs = None
    eid = _cid(rival) if rival else None
    if eid:
        y = (st.get("itens_vs", {}).get(str(eid)) or {}).get(str(iid))
        if y and y[0] >= 4:
            vs = tuple(y)
    return {"geral": geral, "vs": vs}


def tabela_itens(campeao, rival=None):
    """Linhas para a aba Itens: [(id, jogos, vitórias, % dos jogos)] do núcleo e das botas, e os melhores contra o rival."""
    st = _st(campeao)
    if not st or not PATCH:
        return None
    tot = st["jogos"] or 1
    linha = lambda x: (x["id"], x["jogos"], x["vitorias"], x["jogos"] / tot)
    return {"jogos": st["jogos"],
            "nucleo": [linha(x) for x in st.get("itens", [])[:6] if x["id"] in PATCH.itens],
            "botas": [linha(x) for x in st.get("botas", [])[:3] if x["id"] in PATCH.itens],
            "contra": itens_contra(campeao, rival, 4) if rival else []}


def _dano_de(e):
    """Quanto de dano mágico e físico um inimigo está causando: o kit cresce com o nível e os itens somam o preço."""
    d = info(e["campeao"])["dmg"]
    kit = 120 * max(e.get("nivel", 1), 1)
    ap = kit if d == "AP" else kit / 2 if d == "MX" else 0
    ad = kit - ap
    cura = crit = False
    for i in e["itens"]:
        x = PATCH.itens.get(i)
        if not x:
            continue
        t = set(x["tags"])
        if "SpellDamage" in t:
            ap += x["preco"]
        elif t & {"Damage", "CriticalStrike", "AttackSpeed"}:
            ad += x["preco"]
        # roubo de vida em item de verdade (o Doran também tem a tag, mas não faz ninguém "curar muito")
        cura = cura or (bool(t & {"LifeSteal", "SpellVamp"}) and x["preco"] >= 1000)
        crit = crit or "CriticalStrike" in t
    peso = 1 + 0.15 * max(e["abates"] - e["mortes"], 0)       # quem está forte pesa mais
    return ap * peso, ad * peso, cura or "s" in info(e["campeao"])["tags"], crit


def _defesas(itens):
    """Ouro que você já tem em armadura e em resistência mágica (itens e componentes)."""
    ar = mr = 0
    for i in itens:
        x = PATCH.itens.get(i) or {}
        t = set(x.get("tags", []))
        if "Armor" in t:
            ar += x.get("preco", 0)
        if "SpellBlock" in t or "MagicResist" in t:
            mr += x.get("preco", 0)
    return ar, mr


# ------------------------------------------------------------------ sinergia entre itens e com a runa
# O que cada runa principal aproveita, lido dos atributos do item (item.json -> stats).
_SEG = (8008, 8005, 8021)          # Ritmo Fatal, Pressione o Ataque, Agilidade nos Pés
_EXPLOSAO = (8112, 8128, 8369, 8229)


def _runa_e_item(ks, x):
    """(bônus, frase) de quanto um item alimenta a runa principal. Sem relação: (0, '')."""
    st, tags = x.get("stats", {}), set(x.get("tags", []))
    hp, ad, ap = st.get("FlatHPPoolMod", 0), st.get("FlatPhysicalDamageMod", 0), st.get("FlatMagicDamageMod", 0)
    ar, mr, vel = st.get("FlatArmorMod", 0), st.get("FlatSpellBlockMod", 0), st.get("PercentAttackSpeedMod", 0)
    r = nome_runa(ks)
    dano = f"{ad:.0f} de dano" if ad >= ap else f"{ap:.0f} de poder"
    if ks == 8437 and hp:
        return 0.6 * min(hp / 500, 1), f"dá {hp:.0f} de vida, e {r} cresce com a sua vida máxima"
    if ks == 8439 and ar + mr:
        res = " e ".join(t for t in (f"{ar:.0f} de armadura" if ar else "", f"{mr:.0f} de resistência mágica" if mr else "") if t)
        return 0.6 * min((ar + mr) / 60, 1), f"dá {res}, e {r} cresce com as suas resistências"
    if ks == 8010 and (ad or ap):
        cura = st.get("PercentLifeStealMod") or tags & {"LifeSteal", "SpellVamp"}
        return (0.3 * min(max(ad, ap) / 50, 1) + 0.3 * bool(cura),
                f"dá {dano}" + (" e cura" if cura else "") + f", e {r} rende em luta longa")
    if ks in _SEG and vel:
        return 0.6 * min(vel / 0.35, 1), f"dá {vel:.0%} de velocidade de ataque, e {r} carrega batendo"
    if ks in _EXPLOSAO and (ad or ap):
        return 0.5 * min(max(ad, ap) / 60, 1), f"dá {dano}, e {r} vale mais com dano de explosão"
    if ks == 8230 and "AbilityHaste" in tags:
        return 0.4, f"tem aceleração, e {r} ativa mais vezes"
    if ks == 8351 and "Slow" in tags:
        return 0.4, f"tem lentidão, que soma com {r}"
    return 0, ""


# itens que fazem sentido em cada estilo de build (sem estatísticas, a sinergia escolhe entre eles)
ESTILOS = {
    "ad": ["Black Cleaver", "Sterak's Gage", "Death's Dance", "Sundered Sky", "Trinity Force", "Eclipse", "Hullbreaker",
           "Titanic Hydra", "Spear of Shojin", "Maw of Malmortius", "Wit's End", "Blade of The Ruined King",
           "Ravenous Hydra", "Overlord's Bloodmail", "Experimental Hexplate", "Stridebreaker", "Iceborn Gauntlet"],
    "ap": ["Liandry's Torment", "Riftmaker", "Zhonya's Hourglass", "Rabadon's Deathcap", "Nashor's Tooth",
           "Rylai's Crystal Scepter", "Cosmic Drive", "Hextech Rocketbelt", "Void Staff", "Hollow Radiance"],
    "tanque": ["Sunfire Aegis", "Hollow Radiance", "Unending Despair", "Jak'Sho, The Protean", "Thornmail",
               "Randuin's Omen", "Frozen Heart", "Kaenic Rookern", "Force of Nature", "Spirit Visage",
               "Warmog's Armor", "Heartsteel", "Abyssal Mask", "Iceborn Gauntlet"],
}
_NOME_ESTILO = {"ad": "lutador", "ap": "dano mágico", "tanque": "tanque"}
_UNICOS = (3057, 3077)  # Sheen e Tiamat: não dá pra ter dois itens com o mesmo passivo


def _estilo_item(iid):
    x = PATCH.itens.get(iid) or {}
    t = set(x.get("tags", []))
    st = x.get("stats", {})
    # híbrido de lutador (Faca de Statikk, Pistola Laminar): dano físico e velocidade de ataque contam como lutador
    hibrido = t & {"Damage", "AttackSpeed"} and st.get("FlatPhysicalDamageMod", 0) >= st.get("FlatMagicDamageMod", 0) > 0
    if "SpellDamage" in t and not hibrido:
        return "ap"
    if t & {"Damage", "AttackSpeed", "CriticalStrike"}:
        return "ad"
    if t & {"Health", "Armor", "SpellBlock", "MagicResist"}:
        return "tanque"
    return None


def estilo_build(campeao, ids):
    """ad, ap ou tanque, pelo ouro que você já pôs em cada tipo de item (sem itens: pelo campeão)."""
    soma = {"ad": 0, "ap": 0, "tanque": 0}
    for i in ids:
        e = _estilo_item(i)
        if e and (PATCH.itens.get(i) or {}).get("lendario"):
            soma[e] += PATCH.itens[i]["preco"]
    if any(soma.values()):
        return max(soma, key=soma.get)
    # sem lendário ainda: o que o pessoal mais faz com o campeão no patch
    st = _st(campeao)
    for x in (st or {}).get("itens", [])[:3]:
        e = _estilo_item(x["id"])
        if e:
            return e
    c = info(campeao)
    return "tanque" if "f" in c["tags"] or c["name"] in BUILDS else "ap" if c["dmg"] == "AP" else "ad"


def _par(st, a, b):
    k = f"{min(a, b)}-{max(a, b)}"
    return (st or {}).get("pares", {}).get(k)


def _unico(iid):
    arv = set(_arvore(iid))
    return next((u for u in _UNICOS if u in arv), None)


def nota_sinergia(campeao, iid, base, keystone=None, estilo=None):
    """Quanto um item combina com os itens da base (os seus) e com a runa principal.
    Retorna (nota, motivos, par) — par = (jogos, vitórias, item da base) da melhor dupla nos dados."""
    it = PATCH.itens
    x = it.get(iid)
    if not x:
        return -9, [], None
    st = _st(campeao)
    estilo = estilo or estilo_build(campeao, base)
    tags = set(x["tags"])
    nota, motivos, par = 0.0, [], None
    g = next((y for y in (st or {}).get("itens", []) if y["id"] == iid), None)
    wr_b = _enc(g["jogos"], g["vitorias"], k=15) if g else 0.5
    # 1) dados: quem fez os dois juntos
    lend = [b for b in base if (it.get(b) or {}).get("lendario") and b != iid]
    melhor = None
    for b in lend:
        p = _par(st, iid, b)
        if not p or p[0] < 6:
            continue
        jb = next((y["jogos"] for y in st.get("itens", []) if y["id"] == b), 0)
        juntos = p[0] / jb if jb else 0
        lift = _enc(p[0], p[1], k=15, base=wr_b) - wr_b
        n = lift * 10 + juntos
        if melhor is None or n > melhor[0]:
            melhor = (n, p, b, juntos, lift)
    if melhor:
        n, p, b, juntos, lift = melhor
        nota += n
        par = (p[0], p[1], b)
        frase = f"Vai junto com {it[b]['nome']}: {juntos:.0%} de quem faz {it[b]['nome']} faz esse também"
        if p[0] >= 15 and abs(lift) >= 0.02:
            frase += f", e ganha {'mais' if lift > 0 else 'menos'} quando faz os dois"
        motivos.append(frase + ".")
    # 2) runa principal: o que o item dá pra ela e o que os dados dizem
    if keystone:
        d = ((st or {}).get("itens_ks", {}).get(str(keystone)) or {}).get(str(iid))
        if d and d[0] >= 10:
            nota += (_enc(d[0], d[1], k=15, base=wr_b) - wr_b) * 10
        bonus, frase = _runa_e_item(keystone, x)
        if bonus > 0.1:
            nota += bonus
            motivos.append("Pra runa: " + frase + ".")
    # 3) o que o pessoal faz com esse campeão
    if g and st and st["jogos"] >= 20:
        uso = g["jogos"] / st["jogos"]
        nota += 0.8 * uso
        if g["jogos"] >= 15:
            nota += (wr_b - _enc(st["jogos"], st["vitorias"], k=15)) * 5
        if uso >= 0.15:
            motivos.append(f"{uso:.0%} dos {info(campeao)['name']} no top fazem esse.")
    # 4) mesmo estilo de build; e bruiser sem vida ainda precisa de vida
    e = _estilo_item(iid)
    if e == estilo:
        nota += 0.3
    elif e and not (estilo == "tanque" and e == "ap" and tags & {"Health"}):
        nota -= 0.6
    hp_base = sum(it[b].get("stats", {}).get("FlatHPPoolMod", 0) for b in lend)
    if estilo in ("ad", "ap") and lend and hp_base < 300 and x.get("stats", {}).get("FlatHPPoolMod", 0) >= 300:
        nota += 0.3
        motivos.append("Você ainda não tem vida nos itens, e quem luta corpo a corpo precisa durar na troca.")
    # 5) passivo repetido (duas Hidras, dois itens de Sheen) não soma
    u = _unico(iid)
    if u and any(_unico(b) == u for b in lend):
        nota -= 3
    return nota, motivos, par


def sinergias(campeao, base, keystone=None, n=3, excluir=()):
    """Os itens que mais combinam com a base (itens que você tem ou vai fazer) e com a runa principal.
    [{id, nota, motivos, par}] — par = (jogos, vitórias, item) de quem fez os dois juntos."""
    if not PATCH:
        return []
    it = PATCH.itens
    base = [b for b in base if b in it]
    estilo = estilo_build(campeao, base)
    st = _st(campeao)
    cand = {i for i in (_iid(nm) for nm in ESTILOS[estilo]) if i}
    cand |= {y["id"] for y in (st or {}).get("itens", [])[:15] if y["jogos"] >= 0.08 * st["jogos"]}
    cand |= set(_nucleo_ids(campeao, analisar_times([], [])[1]))
    tenho_arv = set(base)
    out = []
    for i in cand - tenho_arv - set(excluir):
        if not (it.get(i) or {}).get("lendario"):
            continue
        nota, mot, par = nota_sinergia(campeao, i, base, keystone, estilo)
        if mot and nota > 0:
            out.append({"id": i, "nota": nota, "motivos": mot, "par": par})
    out.sort(key=lambda d: -d["nota"])
    return out[:n]


def _primeiro_item(campeao, rival, tenho, nucleo):
    """O primeiro item lendário pensado na lane: o que mais ganha contra esse rival, senão o primeiro que mais ganha
    com o campeão, senão o primeiro do núcleo. (id, porquê)"""
    it = PATCH.itens
    ok = lambda i: i not in tenho and (it.get(i) or {}).get("lendario")
    o = ordem_itens(campeao, rival) or {}
    contra = [x for x in o.get("contra", []) if x[1] >= 8 and ok(x[0])]
    if contra:
        i, j, v = contra[0]
        return i, f"Primeiro item é pra lane. Contra {rival}, quem começa com {it[i]['nome']} ganha {v / j:.0%} ({j} jogos)."
    # só o que é comum de verdade (10% das partidas): um item com 16 jogos e 69% é acaso, não build
    prim = [x for x in o.get("primeiro", []) if x[1] >= max(10, 0.1 * o.get("jogos", 0)) and ok(x[0])]
    if prim:
        i, j, v = prim[0]
        return i, (f"Primeiro item é pra ganhar a lane contra {rival}. {it[i]['nome']} é o primeiro que mais ganha "
                   f"com {info(campeao)['name']} ({v / j:.0%} em {j}). O resto do time deles fica pro segundo item.")
    i = next((x for x in nucleo if ok(x)), None)
    if i is None:
        return None, None
    return i, f"Primeiro item é pra ganhar a lane contra {rival}. O resto do time deles fica pro segundo item."


# o que a runa principal do rival diz sobre a lane (o jogo mostra ela no TAB)
RUNA_RIVAL = {
    8369: ("First Strike", "ganha ouro quando abre a troca. Não deixa ele bater primeiro de graça: espera ele entrar e responde."),
    8005: ("Press the Attack", "três acertos seguidos e você toma mais dano. Sai da troca antes do terceiro."),
    8008: ("Lethal Tempo", "fica mais forte quanto mais a troca dura. Troca curta e sai."),
    8021: ("Fleet Footwork", "cura e corre no ataque carregado. Poke não resolve, a lane se decide no all-in."),
    8010: ("Conqueror", "troca longa é dele. Faz troca curta, ainda mais antes dos itens."),
    8112: ("Electrocute", "explode em troca curta. Não fica parado na frente dele com o combo dele pronto."),
    8128: ("Dark Harvest", "fica mais forte a cada abate. Não morre pra ele cedo."),
    9923: ("Hail of Blades", "os três primeiros ataques saem rápidos. Do 1 ao 3 ele ganha troca curta."),
    8214: ("Summon Aery", "poke em toda troca. Farma atrás da wave e entra quando ele errar."),
    8229: ("Arcane Comet", "poke com habilidade. Anda de lado e não fica parado na linha dele."),
    8230: ("Phase Rush", "foge rápido depois de três acertos. Não persegue ele pra longe da sua torre."),
    8437: ("Grasp of the Undying", "ganha troca e vida a cada ataque carregado. Não deixa ele bater de graça."),
    8439: ("Aftershock", "fica muito resistente logo depois de te prender. Espera passar pra soltar o dano."),
    8465: ("Guardian", "joga pra proteger o time. Na lane ele é passivo: farma e empurra."),
    8351: ("Glacial Augment", "deixa lento em todo controle. Não troca perto dele sem ter como sair."),
    8360: ("Unsealed Spellbook", "troca de feitiço no meio do jogo. Olha o que ele tem quando volta pra base."),
}


def aviso_runa(rival, ks):
    """{id, nome, frase} do que a runa principal do rival muda na lane, ou None."""
    if not rival or not ks or ks not in RUNA_RIVAL:
        return None
    en, frase = RUNA_RIVAL[ks]
    nome = (PATCH.runas.get(ks) if PATCH else None) or en
    return {"id": ks, "nome": nome, "frase": f"{rival} tá de {nome}: {frase}"}


def analise_ao_vivo(campeao, jogo, rival_nome=None, foco=None):
    """Lê a partida e diz: você está na frente ou atrás, quem está forte, qual o próximo item e por quê.
    Leva em conta o que você já comprou: item começado, armadura × resistência mágica e o que mais ganha com o campeão.

    jogo: o que ao_vivo.ler() devolve. foco: None (o app decide), "lane" (itens pra ganhar do rival) ou "time".
    Retorna None sem dados do patch (os itens precisam do item.json)."""
    if not PATCH or not jogo or not jogo.get("inimigos"):
        return None
    it = PATCH.itens
    ap = ad = 0.0
    ameacas, curam, critam = [], [], 0
    for e in jogo["inimigos"]:
        e_ap, e_ad, cura, crit = _dano_de(e)
        ap += e_ap; ad += e_ad
        critam += crit
        if cura:
            curam.append(e["campeao"])
        ameacas.append({"campeao": e["campeao"], "forca": e_ap + e_ad, "magico": e_ap >= e_ad, "ouro": _valor(e),
                        "ap": e_ap, "ad": e_ad, "cura": bool(cura),
                        "itens": sum(1 for i in e["itens"] if (it.get(i) or {}).get("lendario")),
                        "abates": e["abates"], "mortes": e["mortes"], "nivel": e.get("nivel", 1)})
    share_ap = share_time = ap / ((ap + ad) or 1)
    ameacas.sort(key=lambda x: -x["forca"])
    pior = ameacas[0]

    eu = jogo["meu"]
    rival = next((e for e in jogo["inimigos"] if e.get("posicao") == "TOP"), None) or \
        next((e for e in jogo["inimigos"] if e["campeao"] == rival_nome), None)
    rnome = rival["campeao"] if rival else rival_nome
    situacao, texto_sit, dif = "parelho", "", 0
    if rival:
        dif = _valor(eu) - _valor(rival) + 350 * (eu.get("nivel", 1) - rival.get("nivel", 1)) \
            + 300 * ((eu["abates"] - eu["mortes"]) - (rival["abates"] - rival["mortes"]))
        r = rival["campeao"]
        if dif >= 1000:
            situacao, texto_sit = "frente", f"Você tá na frente na lane contra {r}."
        elif dif <= -1000:
            situacao, texto_sit = "atras", f"Você tá atrás de {r}. Segura a lane, farma perto da torre e não troca sem a jungle."
        else:
            texto_sit = f"Lane parelha contra {r}."
        if dif >= 2500:
            texto_sit = f"Você tá amassando {r}."

    tenho = set(eu["itens"])
    ks = eu.get("keystone")
    nomes_en = {it[i]["nome_en"] for i in tenho if i in it}
    tem_bota = any((it.get(i) or {}).get("bota") for i in tenho)
    n_lend = sum(1 for i in tenho if (it.get(i) or {}).get("lendario"))
    c = info(campeao)
    # lutador ou tanque pelo que você já comprou: lutador que precisa de defesa faz item de lutador
    estilo = estilo_build(campeao, tenho)
    tanque = estilo == "tanque"
    tempo = jogo.get("tempo", 0)
    perfil = analisar_times([], [e["campeao"] for e in jogo["inimigos"]])[1]
    nucleo = _nucleo_ids(campeao, perfil, rnome)
    # primeiro item: ainda é a lane, e quem te bate é o rival, não o time deles
    lane = n_lend == 0 and tempo < 840 and foco != "time"
    # foco no rival também no segundo item: lane ainda rolando e sem estar amassando (ou você pediu)
    foco_lane = bool(rnome) and foco != "time" and not lane and n_lend <= 2 and (
        foco == "lane" or (n_lend == 1 and tempo < 900 and situacao != "frente"))
    r_ap = None
    if rival:
        r_ap = _dano_de(rival)[0] >= _dano_de(rival)[1]
    elif rnome:
        r_ap = info(rnome)["dmg"] == "AP"
    # amassando a lane: defesa só contra quem tá forte de verdade
    amassando = situacao == "frente" and dif >= 2500
    meu_ouro = _valor(eu)
    perigosos = [a for a in ameacas if a["abates"] >= a["mortes"] + 2 or a["ouro"] >= 0.9 * meu_ouro]
    if amassando:
        p_ap, p_ad = sum(a["ap"] for a in perigosos), sum(a["ad"] for a in perigosos)
        share_def = p_ap / ((p_ap + p_ad) or 1)
    else:
        share_def = share_ap
    defender = not amassando or bool(perigosos)

    def wr(i):
        g = stats_item(campeao, i, rnome)["geral"]
        return _enc(g[0], g[1], k=15) if g and g[0] >= 15 else None

    def nota(i):
        """Winrate com o campeão + o quanto combina com os seus itens e a runa."""
        w = wr(i)
        return (0 if w is None else (w - 0.5) * 20) + nota_sinergia(campeao, i, list(tenho), ks, estilo)[0]

    st_c = _st(campeao) or {}

    def melhor(nomes, atributo=None):
        """Entre itens que resolvem o mesmo problema, o que mais ganha com o seu campeão e combina com a sua build.
        atributo (ex.: FlatSpellBlockMod): soma os itens com ele que o pessoal faz com o campeão (5%+ dos jogos)."""
        extra = []
        if atributo and st_c.get("jogos"):
            extra = [x["id"] for x in st_c.get("itens", [])[:20] if x["jogos"] >= 0.05 * st_c["jogos"]
                     and (it.get(x["id"]) or {}).get("lendario") and (it[x["id"]].get("stats") or {}).get(atributo, 0) > 0
                     and _estilo_item(x["id"]) in (estilo, None)]     # lutador não ganha item de tanque só porque é comum
        ids = [i for i in dict.fromkeys(extra + [_iid(n) for n in nomes]) if i and i not in tenho and i in it]
        if not ids:
            return None
        return max(ids, key=lambda i: nota(i) - 0.05 * ids.index(i))

    ap_build = estilo == "ap"
    LISTA_MR = (["Kaenic Rookern", "Force of Nature", "Spirit Visage", "Hollow Radiance"] if tanque else
                ["Banshee's Veil", "Abyssal Mask"] if ap_build else
                ["Maw of Malmortius", "Wit's End", "Spirit Visage", "Kaenic Rookern"])
    LISTA_AR = ((["Randuin's Omen", "Thornmail", "Frozen Heart"] if critam >= 2 else
                 ["Thornmail", "Frozen Heart", "Randuin's Omen", "Sunfire Aegis"]) if tanque else
                ["Zhonya's Hourglass"] if ap_build else ["Death's Dance", "Sterak's Gage", "Overlord's Bloodmail"])
    LISTA_CURA = ["Thornmail"] if tanque else ["Morellonomicon"] if ap_build else ["Chempunk Chainsword", "Mortal Reminder"]

    item = porque = None
    # 1) botas
    if not tem_bota and (n_lend >= 1 or tempo >= 600):
        if lane and r_ap is not None:
            item = _iid("Mercury's Treads" if r_ap else "Plated Steelcaps")
            porque = f"Ainda é a lane, e o dano de {rnome} é {'mágico' if r_ap else 'físico'}."
        else:
            nome = "Mercury's Treads" if share_ap >= 0.55 else "Plated Steelcaps"
            item = _iid(nome)
            porque = (f"{share_ap:.0%} do dano deles é mágico, e as Mercúrio ainda dão tenacidade." if share_ap >= 0.55
                      else f"{1 - share_ap:.0%} do dano deles é físico.")
    # 2) item já começado: fecha ele primeiro
    if not item:
        sensatos = set(nucleo) | {i for i in (_iid(n) for n in LISTA_MR + LISTA_AR + LISTA_CURA) if i}
        st = _st(campeao)
        sensatos |= {x["id"] for x in (st or {}).get("itens", [])[:12]}
        comeco = []
        for i in sensatos - tenho:
            if not (it.get(i) or {}).get("lendario"):
                continue
            arv = set(_arvore(i))
            ja = sum(it[x]["preco"] for x in tenho if x in arv and not it[x]["lendario"])
            if ja >= 400:
                comeco.append((ja, i))
        if comeco:
            ja, item = max(comeco)
            partes = [it[x]["nome"] for x in tenho if x in set(_arvore(item)) and not it[x]["lendario"]]
            porque = f"Você já tem {', '.join(partes)}. Fecha {it[item]['nome']} antes de começar outro."
    # 2b) primeiro item: pra ganhar (ou segurar) a lane contra o rival
    if not item and lane and rnome:
        if situacao == "atras" and r_ap is not None:
            item = melhor(LISTA_MR if r_ap else LISTA_AR, "FlatSpellBlockMod" if r_ap else "FlatArmorMod")
            if item:
                porque = f"{rnome} tá te matando. Defesa contra o dano {'mágico' if r_ap else 'físico'} dele antes de tudo."
        if not item:
            item, porque = _primeiro_item(campeao, rnome, tenho, nucleo)
    # 2c) foco no rival depois do primeiro item: o que ganha dele e combina com a sua build, sem olhar o time deles
    if not item and foco_lane:
        if situacao == "atras" and r_ap is not None:
            item = melhor(LISTA_MR if r_ap else LISTA_AR, "FlatSpellBlockMod" if r_ap else "FlatArmorMod")
            if item:
                porque = f"{rnome} ainda tá na sua frente. Defesa de {_NOME_ESTILO[estilo]} contra o dano {'mágico' if r_ap else 'físico'} dele."
        if not item:
            contra = [i for i, _, _ in itens_contra(campeao, rnome, 5) if i not in tenho and (it.get(i) or {}).get("lendario")]
            cand = list(dict.fromkeys(contra + [i for i in nucleo if i not in tenho]))
            cand = [i for i in cand if _estilo_item(i) in (estilo, None)] or cand
            if cand:
                item = max(cand, key=lambda i: nota(i) + (1.0 if i in contra else 0) - 0.1 * cand.index(i))
                porque = (f"Foco em {rnome}: mais um item de {_NOME_ESTILO[estilo]} pra continuar ganhando a troca"
                          + (", e é dos que mais ganham contra ele." if item in contra else "."))
    # 3) anticura (amassando, só se quem cura tá forte)
    curam_ok = [a["campeao"] for a in ameacas if a["cura"] and (not amassando or a in perigosos)]
    if not item and len(curam_ok) >= 2 and not nomes_en & ANTICURA and (n_lend >= 1 or tempo >= 900):
        curam = curam_ok
        item = melhor(LISTA_CURA)
        porque = f"{' e '.join(curam[:2])} curam muito. Sem anticura, as lutas longas são deles."
    # 4) na frente: o problema é o mais forte deles; atrás: aguentar o rival
    if not item and n_lend >= 1 and situacao == "frente" and pior["campeao"] != rnome and pior in perigosos:
        item = melhor(LISTA_MR if pior["magico"] else LISTA_AR, "FlatSpellBlockMod" if pior["magico"] else "FlatArmorMod")
        if item:
            porque = (f"Sua lane tá ganha. Agora quem pode virar o jogo é {pior['campeao']} "
                      f"({pior['abates']}/{pior['mortes']}), com dano {'mágico' if pior['magico'] else 'físico'}. "
                      f"Esse item segura esse dano nas lutas.")
    if not item and situacao == "atras" and rival:
        r_ap = _dano_de(rival)[0] >= _dano_de(rival)[1]
        item = melhor(LISTA_MR if r_ap else LISTA_AR, "FlatSpellBlockMod" if r_ap else "FlatArmorMod")
        if item:
            porque = f"{rival['campeao']} tá te matando. Defesa contra o dano {'mágico' if r_ap else 'físico'} dele antes de tudo."
    # 5) equilibra as suas defesas com o dano deles
    if not item and defender and (n_lend >= 1 or tempo >= 900):
        share_ap = share_def
        ar, mr = _defesas(tenho)
        if share_ap >= 0.45 and mr < 0.6 * ar and ar >= 800:
            item = melhor(LISTA_MR, "FlatSpellBlockMod")
            porque = (f"Você já tem {ar} de ouro em armadura e só {mr} em resistência mágica, "
                      f"mas {share_ap:.0%} do dano deles é mágico.")
        elif share_ap <= 0.55 and ar < 0.6 * mr and mr >= 800:
            item = melhor(LISTA_AR, "FlatArmorMod")
            porque = (f"Você já tem {mr} de ouro em resistência mágica e só {ar} em armadura, "
                      f"mas {1 - share_ap:.0%} do dano deles é físico.")
    share_ap = share_def
    forte = defender and (n_lend >= 1 or share_ap >= 0.7 or share_ap <= 0.3)
    if not item and forte and share_ap >= 0.6:
        item = melhor(LISTA_MR, "FlatSpellBlockMod")
        porque = f"{share_ap:.0%} do dano deles é mágico" + (f", e {pior['campeao']} é quem mais bate." if pior["magico"] else ".")
    if not item and forte and share_ap <= 0.4:
        item = melhor(LISTA_AR, "FlatArmorMod")
        porque = f"{1 - share_ap:.0%} do dano deles é físico" + (" e tem crítico: Randuin corta esse dano." if critam >= 2 and tanque else ".")
    # 6) núcleo da build: entre os próximos da lista, o que mais combina com o que você já tem e com a sua runa
    if not item:
        faltam = [i for i in nucleo if i not in tenho][:3]
        extra = ""
        if faltam:
            # a ordem de quem mais usa pesa (-0,25 por posição); a sinergia pode passar um item na frente
            notas = [nota_sinergia(campeao, i, list(tenho), ks)[:2] for i in faltam]
            k = max(range(len(faltam)), key=lambda k: notas[k][0] - 0.25 * k)
            item, mot = faltam[k], notas[k][1]
            extra = (" " + mot[0]) if mot and n_lend >= 1 else ""
        if not defender:
            porque = (f"Você tá amassando {rnome} e ninguém deles tá forte. Item de defesa agora é ouro parado: "
                      f"fecha o que te deixa mais forte." + extra)
        elif 0.4 < share_ap < 0.6:
            porque = "O dano deles tá dividido. Segue a build principal." + extra
        else:
            tipo = "mágico" if share_ap >= 0.6 else "físico"
            porque = (f"Fecha primeiro o item principal. Depois vem defesa contra dano {tipo} "
                      f"({max(share_ap, 1 - share_ap):.0%} do dano deles)." + extra)
    if not item:
        item = melhor(["Warmog's Armor", "Jak'Sho, The Protean"] if tanque else
                      ["Zhonya's Hourglass", "Banshee's Veil"] if ap_build else ["Sterak's Gage", "Guardian Angel"])
        porque = "Build principal fechada. Mais vida pra durar nas lutas."
    if item and porque and n_lend >= 1:
        mot = nota_sinergia(campeao, item, list(tenho), ks, estilo)[1]
        if mot and mot[0] not in porque:
            porque += " " + mot[0]

    # outras opções que também fazem sentido agora, com números
    candidatos = [i for i in dict.fromkeys(nucleo + [_iid(n) for n in
                  (LISTA_MR if share_ap >= 0.5 else LISTA_AR) + (LISTA_AR if share_ap >= 0.5 else LISTA_MR)])
                  if i and i not in tenho and i != item and (it.get(i) or {}).get("lendario")]
    opcoes = sorted(candidatos, key=lambda i: -(wr(i) or 0))[:3]

    combina = sinergias(campeao, list(tenho) + ([item] if item else []), ks, 3, excluir={item} | set(opcoes))
    base = {"runa_rival": aviso_runa(rnome, (rival or {}).get("keystone")),
            "share_ap": share_time, "amassando": amassando, "estilo": estilo, "foco": "lane" if (lane or foco_lane) else "time", "combina": combina, "keystone": ks, "ameacas": ameacas, "pior": pior, "situacao": situacao, "texto_situacao": texto_sit,
            "opcoes": opcoes, "numeros": stats_item(campeao, item, rnome) if item else None}
    if not item:
        return {**base, "item": None, "porque": "Build completa.", "agora": None, "dica_ouro": ""}

    # o que dá para comprar agora com o ouro que você tem
    ouro = jogo.get("ouro", 0)
    arv = _arvore(item)
    falta = it[item]["preco"] - sum(it[i]["preco"] for i in tenho if i in arv)
    agora, dica = None, ""
    if ouro >= falta:
        agora, dica = item, f"Já dá pra fechar {it[item]['nome']}. Volta pra base quando for seguro."
    else:
        compraveis = [i for i in dict.fromkeys(arv) if i not in tenho and it.get(i) and it[i]["preco"] <= ouro]
        if compraveis:
            agora = max(compraveis, key=lambda i: it[i]["preco"])
            dica = f"Com {ouro:.0f} de ouro já dá pra pegar {it[agora]['nome']} ({it[agora]['preco']})."
        else:
            barato = min((it[i]["preco"] for i in arv if i not in tenho and it.get(i)), default=falta)
            dica = f"Faltam {max(barato - ouro, 0):.0f} de ouro pra próxima parte."
    return {**base, "item": item, "porque": porque, "agora": agora, "dica_ouro": dica}


# ------------------------------------------------------------------ ordem de itens e de habilidades
def _linha_st(campeao):
    st = _st(campeao)
    return (st or {}).get("linha") or {}


def ordem_itens(campeao, rival=None):
    """Pela linha do tempo das partidas: qual o primeiro item, a ordem dos 3 primeiros (com botas) e o primeiro
    item contra esse rival. Listas de (id ou [ids], jogos, vitórias), já na ordem do que mais ganha."""
    ln = _linha_st(campeao)
    if not ln or not PATCH:
        return None
    ok = lambda i: i in PATCH.itens
    chave = lambda x: -_enc(x[1], x[2], k=10)
    # primeiro item raro (menos de 10% das partidas) vai pro fim: winrate alta em poucos jogos é acaso
    raro = lambda x: x[1] < max(10, 0.1 * ln.get("jogos", 0))
    prim = sorted([(x["id"], x["jogos"], x["vitorias"]) for x in ln.get("primeiro", []) if ok(x["id"])],
                  key=lambda x: (raro(x), chave(x)))
    seq = sorted([(x["ids"], x["jogos"], x["vitorias"]) for x in ln.get("seq", []) if all(map(ok, x["ids"]))],
                 key=chave)
    vs = []
    eid = _cid(rival) if rival else None
    if eid:
        d = ln.get("primeiro_vs", {}).get(str(eid)) or {}
        vs = sorted([(int(i), j, v) for i, (j, v) in d.items() if ok(int(i))], key=chave)
    # só mostra sequência com pelo menos 5 jogos (com menos é acaso)
    return {"jogos": ln.get("jogos", 0), "primeiro": prim[:3], "seq": [x for x in seq if x[1] >= 5][:3], "contra": vs[:3]}


def habilidades(campeao):
    """Ordem de maximizar Q, W e E: [(ordem, jogos, vitórias)], da que mais ganha (com 8+ jogos) para a menos."""
    ln = _linha_st(campeao)
    hs = [(x["ordem"], x["jogos"], x["vitorias"]) for x in ln.get("skills", [])]
    if not hs:
        return []
    usadas = [h for h in hs if h[1] >= 8] or hs[:1]
    return sorted(usadas, key=lambda x: -_enc(x[1], x[2], k=10)) + [h for h in hs if h not in usadas]


# ------------------------------------------------------------------ revisão pós-jogo
def _mmss(seg):
    return f"{int(seg) // 60}:{int(seg) % 60:02d}"


def revisao(jogo):
    """Uma partida sua comparada com quem joga o mesmo campeão em Diamante+.
    jogo: item de estatisticas['meu']['recentes']. Retorna {titulo, venceu, linhas: [(tom, texto)], tabela}."""
    nome = PATCH.nome(jogo["campeao"]) if PATCH else str(jogo["campeao"])
    rival = PATCH.nome(jogo["rival"]) if PATCH and jogo.get("rival") else None
    ref = (_linha_st(nome).get("ref") or {}) if (_linha_st(nome).get("ref") or {}).get("jogos", 0) >= 10 else {}
    linhas, tabela = [], []
    cs10, r10 = jogo.get("cs10"), ref.get("cs10")
    if cs10 is not None:
        tabela.append(("CS aos 10", cs10, r10))
        if r10 and cs10 < 0.85 * r10:
            linhas.append(("ruim", f"Farm atrás: {cs10} de CS aos 10. Quem joga de {nome} em Diamante+ faz uns {r10:.0f}. "
                                   f"Cada 15 de CS é quase um componente de item."))
        elif r10 and cs10 >= 1.05 * r10:
            linhas.append(("bom", f"Farm bom: {cs10} de CS aos 10 (o normal é {r10:.0f})."))
    if jogo.get("cs14") is not None:
        tabela.append(("CS aos 14", jogo["cs14"], ref.get("cs14")))
    m14, rm = jogo.get("mortes14"), ref.get("mortes14")
    if m14 is not None:
        tabela.append(("Mortes antes dos 14", m14, rm))
        if m14 >= 2:
            linhas.append(("ruim", f"Morreu {m14} vezes antes dos 14 min" + (f" (o normal é {rm:.1f})" if rm is not None else "")
                           + ". Cada morte cedo é ouro e placa pro rival, e o top fica sem você no Arauto."))
        elif m14 == 0:
            linhas.append(("bom", "Não morreu antes dos 14 min."))
    t1, rt = jogo.get("t_lend1"), ref.get("t_lend1")
    if t1:
        tabela.append(("Primeiro item", _mmss(t1), _mmss(rt) if rt else None))
        if rt and t1 > rt + 90:
            linhas.append(("ruim", f"O primeiro item saiu aos {_mmss(t1)}; o normal é {_mmss(rt)}. "
                                   f"Farm perdido ou volta à base na hora errada atrasa tudo."))
        elif rt and t1 < rt - 60:
            linhas.append(("bom", f"Primeiro item cedo: {_mmss(t1)} (o normal é {_mmss(rt)})."))
    d14 = jogo.get("dif14")
    if d14 is not None and rival:
        tabela.append((f"Ouro contra {rival} aos 14", f"{d14:+d}", None))
        if d14 <= -800:
            linhas.append(("ruim", f"Saiu da lane {abs(d14)} de ouro atrás de {rival}."))
        elif d14 >= 800:
            linhas.append(("bom", f"Ganhou a lane: {d14} de ouro na frente de {rival} aos 14."))
    hs = habilidades(nome)
    if jogo.get("ordem") and hs and hs[0][1] >= 10 and jogo["ordem"] != hs[0][0]:
        linhas.append(("med", f"Você maximizou {' > '.join(jogo['ordem'])}; o que mais ganha com {nome} é "
                              f"{' > '.join(hs[0][0])} ({hs[0][2] / hs[0][1]:.0%} em {hs[0][1]} jogos)."))
    if not ref:
        linhas.append(("mut", f"Ainda não tem partidas de {nome} suficientes pra comparar com o elo."))
    return {"titulo": f"{'Vitória' if jogo['vitoria'] else 'Derrota'} de {nome}" + (f" contra {rival}" if rival else ""),
            "venceu": bool(jogo["vitoria"]), "kda": f"{jogo.get('k', 0)}/{jogo.get('d', 0)}/{jogo.get('a', 0)}",
            "linhas": linhas, "tabela": tabela, "campeao": nome, "rival": rival}


def padroes(n=10):
    """O que se repete nos seus últimos jogos: mortes cedo, farm, primeiro item e lane. Lista de (tom, texto)."""
    m = (STATS or {}).get("meu") or {}
    rec = (m.get("recentes") or [])[:n]
    if len(rec) < 3:
        return []
    out = []
    com_m = [r for r in rec if r.get("mortes14") is not None]
    cedo = sum(1 for r in com_m if r["mortes14"] >= 2)
    if com_m and cedo >= max(2, len(com_m) * 0.4):
        out.append(("ruim", f"Em {cedo} dos últimos {len(com_m)} jogos você morreu 2 vezes ou mais antes dos 14 min. "
                            f"É o que mais tá custando jogo."))
    abaixo = tot = 0
    for r in rec:
        nome = PATCH.nome(r["campeao"]) if PATCH else None
        r10 = ((_linha_st(nome).get("ref") or {}).get("cs10")) if nome else None
        if r10 and r.get("cs10") is not None:
            tot += 1
            abaixo += r["cs10"] < 0.85 * r10
    if tot >= 3 and abaixo >= tot * 0.5:
        out.append(("ruim", f"Farm abaixo do elo em {abaixo} de {tot} jogos. Treinar last hit no começo rende mais que qualquer item."))
    difs = [r["dif14"] for r in rec if r.get("dif14") is not None and r.get("posicao") == "TOP"]
    if len(difs) >= 3:
        media = sum(difs) / len(difs)
        if media <= -400:
            out.append(("ruim", f"Na média você sai da lane {abs(media):.0f} de ouro atrás. Joga mais seguro e escolhe matchups melhores."))
        elif media >= 400:
            out.append(("bom", f"Na média você sai da lane {media:.0f} de ouro na frente. A lane tá boa; o jogo se decide depois."))
    if not out:
        out.append(("bom", "Nada se repete de ruim nos últimos jogos."))
    return out


# ------------------------------------------------------------------ jungle
def jungler(nomes):
    """Quem joga de jungle entre esses campeões (pela frequência no patch ou pela base)."""
    melhor, peso = None, 0.0
    for n in nomes:
        pos = (STATS or {}).get("posicoes", {}).get(str(_cid(n))) if STATS else None
        if pos and sum(pos.values()) >= 20:
            p = pos.get("JUNGLE", 0) / sum(pos.values())
        else:
            r = info(n)["roles"]
            p = 0.9 if r[:1] == ["j"] else 0.4 if "j" in r else 0
        if p > peso and p >= 0.3:
            melhor, peso = n, p
    return melhor


def _ameaca_jg(nome):
    k = norm(nome)
    for n, v in JUNGLE.items():
        if norm(n) == k:
            return v
    return (1, "")


def jungle(meu, aliados_jg=None, inimigo_jg=None, rival=None):
    """Frases curtas sobre o jungle deles (risco de gank) e o seu (dá pra jogar junto?)."""
    out = []
    eu = info(meu) if meu else {"tags": set()}
    if inimigo_jg:
        nivel, txt = _ameaca_jg(inimigo_jg)
        padrao = {2: "forte no começo: pode aparecer no top no nível 3, lá pelos 3:15",
                  1: "ganka mais depois do 6 ou quando a sua lane tá empurrada",
                  0: "prefere farmar; no começo o perigo é menor"}[nivel]
        frase = f"Jungle deles: {inimigo_jg}. {(txt or padrao)[0].upper()}{(txt or padrao)[1:]}."
        if nivel == 2:
            frase += " Ward no rio antes dos 3 min e não passa da metade da lane sem ver ele."
            if "d" not in eu["tags"] and "x" not in eu["tags"]:
                frase += " Você não tem dash pra fugir."
        out.append(("ruim" if nivel == 2 else "med" if nivel == 1 else "mut", frase))
    if aliados_jg:
        nivel, _ = _ameaca_jg(aliados_jg)
        controle = bool(eu["tags"] & {"q", "g", "x"})
        if nivel == 2 and controle:
            out.append(("bom", f"Seu jungle é {aliados_jg}, forte no começo, e você tem controle pra prender "
                               f"{rival or 'o rival'} na lane. Chama ele pro top no nível 3."))
        elif nivel == 2:
            out.append(("bom", f"Seu jungle é {aliados_jg}, forte no começo. Deixa a lane perto da sua torre que ele ganka fácil."))
        elif nivel == 0:
            out.append(("mut", f"Seu jungle é {aliados_jg}, que prefere farmar. Não conta com ajuda cedo; joga pela sua lane."))
        else:
            out.append(("mut", f"Seu jungle é {aliados_jg}. Ajuda mais depois do 6."))
    return out


# ------------------------------------------------------------------ ban, pool no patch e PdL
def _pick_top(nome):
    """Em quantos % das partidas coletadas o campeão aparece no top."""
    st = _st(nome)
    return st["jogos"] / (STATS["partidas"] or 1) if st and STATS else 0.0


def sugerir_bans(indisponiveis=(), n=3):
    """Quem banir: [(nome, nota, motivos)]. Junta o seu histórico contra ele, o quanto ele é difícil pra sua pool
    e o quanto ele está forte e aparece no top no patch. Nunca sugere campeão da sua pool."""
    fora = {norm(x) for x in indisponiveis} | set(POOL_N)
    meu_vs = ((STATS or {}).get("meu") or {}).get("vs") or {}
    contra = {}
    for por_rival in meu_vs.values():
        for rid, (j, v) in por_rival.items():
            x = contra.setdefault(rid, [0, 0]); x[0] += j; x[1] += v
    res = []
    for r in dict.fromkeys(TOPS):
        if norm(r) in fora:
            continue
        mot, nota = [], 0.0
        dif = sum(matchup(c, r)[0] for c in POOL) / len(POOL)
        nota -= dif / 2
        if dif <= -0.6:
            mot.append(f"Difícil pra sua pool (nota média {dif:+.1f}).")
        elif dif <= -0.25:
            mot.append("Chato pra maioria da sua pool.")
        rid = str(_cid(r)) if _cid(r) else None
        if rid and rid in contra and contra[rid][0] >= 2:
            j, v = contra[rid]
            nota += (0.5 - _enc(j, v, k=4)) * 4
            if j - v > v:
                mot.append(f"Você perdeu {j - v} de {j} contra ele.")
        st = _st(r)
        if st and st["jogos"] >= 30:
            wr = _enc(st["jogos"], st["vitorias"], k=60)
            nota += max(-0.5, min(0.5, (wr - 0.5) * 10))
            if wr >= 0.515:
                mot.append(f"Tá forte no patch: {st['vitorias'] / st['jogos']:.0%} no top.")
        pick = _pick_top(r)
        nota += min(pick * 6, 0.6)
        if pick >= 0.06:
            mot.append(f"Aparece muito: top em {pick:.0%} das partidas.")
        if mot:
            res.append((info(r)["name"], round(nota, 2), mot))
    res.sort(key=lambda x: -x[1])
    return res[:n]


def forca_pool():
    """Como cada campeão da sua pool está no patch: [(nome, jogos, vitórias, % das partidas no top)], do melhor pro pior."""
    out = []
    for c in POOL:
        st = _st(c)
        if st and st["jogos"]:
            out.append((c, st["jogos"], st["vitorias"], _pick_top(c)))
        else:
            out.append((c, 0, 0, 0.0))
    return sorted(out, key=lambda x: -(_enc(x[1], x[2], k=30) if x[1] else 0))


TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER"]
TIER_PT = {"IRON": "Ferro", "BRONZE": "Bronze", "SILVER": "Prata", "GOLD": "Ouro", "PLATINUM": "Platina",
           "EMERALD": "Esmeralda", "DIAMOND": "Diamante", "MASTER": "Mestre", "GRANDMASTER": "Grão-Mestre",
           "CHALLENGER": "Desafiante"}
DIVS = ["IV", "III", "II", "I"]


def pdl_absoluto(tier, div, pdl):
    """Elo em um número só (100 por divisão), pra desenhar o gráfico e contar o que falta."""
    if tier not in TIERS:
        return None
    t = TIERS.index(tier)
    if t >= TIERS.index("MASTER"):
        return TIERS.index("MASTER") * 400 + (pdl or 0)
    return t * 400 + DIVS.index(div if div in DIVS else "IV") * 100 + (pdl or 0)


def elo_de(v):
    """O contrário de pdl_absoluto: 2640 -> 'Diamante II · 40 PdL'."""
    if v is None:
        return ""
    t = min(int(v // 400), TIERS.index("MASTER"))
    if t >= TIERS.index("MASTER"):
        return f"Mestre · {v - t * 400:.0f} PdL"
    return f"{TIER_PT[TIERS[t]]} {DIVS[int(v % 400 // 100)]} · {v % 100:.0f} PdL"


def progresso():
    """O caminho até o Mestre: elo atual, PdL que faltam, vitórias e derrotas por semana e o campeão que mais rende."""
    m = (STATS or {}).get("meu") or {}
    hist = m.get("pdl") or []
    if not hist:
        return None
    ult = hist[-1]
    atual = pdl_absoluto(ult["tier"], ult["divisao"], ult["pdl"])
    mestre = TIERS.index("MASTER") * 400
    faltam = max(mestre - atual, 0) if atual is not None else None
    melhor = None
    for cid, (j, v) in (m.get("solo") or {}).items():
        if j >= 3 and PATCH and PATCH.nome(int(cid)):
            nota = _enc(j, v, k=6)
            if melhor is None or nota > melhor[3]:
                melhor = (PATCH.nome(int(cid)), j, v, nota)
    nome_elo = TIER_PT.get(ult["tier"], ult["tier"]) + ("" if ult["tier"] in TIERS[7:] else f" {ult['divisao']}")
    return {"elo": nome_elo, "pdl": ult["pdl"], "faltam": faltam, "vitorias_liquidas": -(-faltam // 22) if faltam else 0,
            "temporada": (ult["vitorias"], ult["derrotas"]), "semanas": m.get("semanas") or {},
            "melhor": melhor[:3] if melhor else None,
            "historico": [(h["quando"], pdl_absoluto(h["tier"], h["divisao"], h["pdl"])) for h in hist],
            "inicio_diamante": TIERS.index("DIAMOND") * 400, "mestre": mestre}


# ------------------------------------------------------------------ picos de força
FASES = [("Nível 2 e 3", "até uns 4 min", 0, (2, 5)), ("Nível 6", "uns 6 a 8 min", 1, (5, 9)),
         ("Primeiro item", "uns 10 a 13 min", 2, (9, 13))]


def _pico(nome):
    k = norm(nome)
    for n, v in PICOS.items():
        if norm(n) == k:
            return v
    t = info(nome)["tags"]
    return (1 if "l" in t else -1 if "e" in t else 0, 1 if t & {"j", "g"} else 0, 1 if "e" in t else 0, "")


def picos(meu, rival):
    """Quem é mais forte em cada fase da lane. Retorna (fases, dados, notas): fases = [(fase, quando, quem, frase)],
    quem = "voce", "ele" ou "parelho"; dados = jogos e vitórias do matchup na linha do tempo; notas = frases da base.
    Com 5+ linhas do tempo do matchup, usa a variação média de ouro em cada janela; senão, a base (PICOS e tags)."""
    if not meu or not rival:
        return [], None, []
    a, b = _pico(meu), _pico(rival)
    cv = (_linha_st(meu).get("curva_vs") or {}).get(str(_cid(rival))) if _cid(rival) else None
    out = []
    for nome, quando, k, (m0, m1) in FASES:
        quem = "voce" if a[k] > b[k] else "ele" if b[k] > a[k] else "parelho"
        dado = ""
        if cv and len(cv["ouro"]) > m1:
            ganho = cv["ouro"][m1] - cv["ouro"][m0]
            quem = "voce" if ganho >= 120 else "ele" if ganho <= -120 else "parelho"
            dado = f" Nos dados, você {'ganha' if ganho >= 0 else 'perde'} {abs(ganho)} de ouro nessa janela."
        acao = {"voce": "É a sua janela: troca e empurra a wave.",
                "ele": "Janela dele: segura perto da torre e farma.",
                "parelho": "Parelho: troca só com a wave a seu favor."}[quem]
        out.append((nome, quando, quem, acao + dado))
    notas = [x for x in (a[3] and f"{info(meu)['name']}: {a[3]}.", b[3] and f"{info(rival)['name']}: {b[3]}.") if x]
    return out, {"jogos": cv["jogos"], "vitorias": cv["vitorias"]} if cv else None, notas
