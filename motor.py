# -*- coding: utf-8 -*-
"""Motor de recomendação: escolhe o campeão, as runas, os feitiços e a build.

Duas fontes de informação, misturadas:
  1. estatisticas.json: partidas reais do patch atual (gerado pelo coletor.py). Quanto mais jogos, mais peso.
  2. dados.py: base de conhecimento (características dos campeões, notas da sua pool, dicas).
     Vale quando o patch ainda tem poucos jogos de um matchup.
"""
import math
import re

from dados import CAMPEOES, POOL, NOTAS_POOL, DICAS, COUNTERS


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

def inimigo_top(inimigos):
    """Adivinha quem vai para o top no time inimigo."""
    melhor, peso = None, 0
    for n in inimigos:
        share = _top_share(n)
        if share is not None:
            p = share * 3
        else:
            r = info(n)["roles"]
            p = (3 - r.index("t") * 0.8) / 3 if "t" in r else 0
        if p > peso and p > 0.15:
            melhor, peso = n, p
    return melhor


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
        L = [h("d") and f"O W da Poppy (Steadfast Presence) bloqueia as dashes de {nome}, e a principal ferramenta da lane some.",
             rng and "Lane contra range: você vai tomar poke. Use Second Wind e procure o E na parede quando ele errar o posicionamento.",
             h("j") and "Ele vence all-ins longos. Faça trocas curtas (Q, pegar o escudo da passiva) e saia.",
             h("a") and "Ele empilha armadura, e o seu dano físico cai bastante.",
             h("e") and "Ele é fraco no early. Pressione cedo com o E na parede."]
    elif c == "Ornn":
        L = [h("t") and "Dano verdadeiro ou de %HP ignora a resistência que o Ornn acumula, e o matchup piora conforme o jogo avança.",
             rng and "O W (Bellows Breath) dá escudo e deixa o alvo frágil. Troque com W e use a pilastra do Q para se proteger.",
             h("j") and "Troque curto com Q e E na pilastra. Não fique em all-in longo.",
             h("e") and "Nenhum dos dois pune cedo. Você ganha nos itens melhorados e no R para o time.",
             (not h("t")) and "Lane estável: farme, pegue os upgrades de itens grátis e seja o engage do time no meio do jogo."]
    elif c == "Volibear":
        L = [rng and "Ele te kita. Use Phase Rush para grudar e só entre com o Q depois que ele gastar o dash ou o escape.",
             h("e") and "Ele é fraco no early. No nível 2 ou 3, Q e W costumam vencer a troca, e dá para jogar de Ignite.",
             (h("d") and not h("r")) and "Ele tem mobilidade. Guarde o Q para quando ele vier até você.",
             h("t") and "Ele derrete tanques. Priorize vida e dano em vez de só resistência.",
             (h("a") or h("s")) and "Contra tanque ou sustain, o Voli perde força no late. Ganhe vantagem cedo e vá para o mapa."]
    else:
        L = [h("c") and "O W (Feral Scream) silencia e corta o combo e as dashes dele.",
             rng and "Você vai tomar poke. Use Phase Rush, zoneie com o Q e farme com a passiva para manter a vida.",
             h("t") and "Dano verdadeiro ou de %HP faz a sua vida acumulada valer menos. Não monte só vida.",
             h("a") and "Ele empilha armadura, mas o seu dano é mágico, então isso não te afeta.",
             h("j") and "Ele tem all-in forte. Use o Q para afastar e evite troca longa antes de ter itens."]
    return [x for x in L if x]


def _heuristica(cand, inimigo):
    c, e = info(cand), info(inimigo)
    ct, et = c["tags"], e["tags"]
    kc, ke = norm(cand), norm(inimigo)
    if kc in POOL_N and ke in NOTA_N and c["name"] in ("Poppy", "Ornn", "Volibear", "Cho'Gath"):
        i = ["Poppy", "Ornn", "Volibear", "Cho'Gath"].index(c["name"])
        mot = _porque_pool(c["name"], e) or ["Matchup sem grandes vantagens mecânicas: ganha quem farmar melhor e usar melhor o teleporte."]
        return float(NOTA_N[ke][i]), mot
    v, mot = 0.0, []
    if kc in COUNTER_N.get(ke, ()):
        v += 0.8; mot.append(f"Counter conhecido de {e['name']}.")
    if "x" in ct and "d" in et:
        v += 1.2; mot.append(f"{c['name']} anula dashes, e {e['name']} depende delas.")
    if "m" in ct and "c" in et:
        v += 1.0; mot.append(f"O silêncio de {c['name']} corta o combo de {e['name']}.")
    if "t" in et and "f" in ct:
        v -= 1.0; mot.append(f"{e['name']} dá dano verdadeiro ou de %HP, o que é ruim para tanques.")
    if "t" in ct and "f" in et:
        v += 0.8; mot.append(f"Seu dano verdadeiro ou de %HP é bom contra um tanque como {e['name']}.")
    if "r" in et and "r" not in ct:
        if "d" in ct:
            v -= 0.4; mot.append(f"{e['name']} é range, mas você tem como encurtar a distância.")
        else:
            v -= 1.0; mot.append(f"{e['name']} é range e vai te dar poke e kitar, e você não tem como encurtar a distância.")
    if "r" in ct and "r" not in et:
        if "d" in et:
            v += 0.3; mot.append("Você é range, mas ele tem dashes para te alcançar.")
        else:
            v += 0.7; mot.append("Você é range contra um melee sem mobilidade e controla a lane com poke.")
    if "a" in et and c["dmg"] == "AD" and "t" not in ct:
        v -= 0.8; mot.append(f"{e['name']} acumula armadura, o que reduz muito o seu dano físico.")
    if "e" in et and ("l" in ct or "j" in ct):
        v += 0.8; mot.append(f"{e['name']} é fraco no early, e você consegue punir.")
    if "e" in ct and "l" in et:
        v -= 0.6; mot.append(f"Você escala, e {e['name']} é forte no early: jogue seguro até ter itens.")
    if not mot:
        mot.append("Matchup sem grandes vantagens claras: ganha quem farmar e usar melhor o mapa.")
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
            mot = [f"No {fonte_stats().split(',')[0]}: {v / j:.0%} de vitória em {j} jogos contra {info(inimigo)['name']} (Diamante+)."] + mot
    return max(-2.0, min(2.0, h)), mot, dados


# ---------------------------------------------------------------- recomendação

def recomendar(estado, top_n=8):
    """estado: aliados, inimigos, banidos, inimigo_top (opcional), dono (set de nomes normalizados, opcional),
    maestria (dict nome->pontos, opcional)."""
    aliados = estado.get("aliados", [])
    inimigos = estado.get("inimigos", [])
    rival = estado.get("inimigo_top") or inimigo_top(inimigos)
    a, i, precisa = analisar_times(aliados, inimigos)
    indisponivel = {norm(x) for x in aliados + inimigos + estado.get("banidos", [])}
    dono = estado.get("dono")
    maestria = {norm(k): v for k, v in (estado.get("maestria") or {}).items()}
    cands = list(dict.fromkeys(POOL + TOPS))
    res = []
    for c in cands:
        k = norm(c)
        if k in indisponivel:
            continue
        if dono is not None and k not in dono and k not in POOL_N:
            continue
        ci = info(c)
        mot, dados = [], None
        if rival:
            base, mot, dados = matchup(c, rival)
        else:
            base = 0.6 if "b" in ci["tags"] else 0.0
            if base: mot.append("Pick seguro para escolher sem saber o adversário (blind).")
        extra = 0.0
        st = _st(c)
        if st and st["jogos"] >= 30:
            wr = _enc(st["jogos"], st["vitorias"], k=60)
            b = max(-0.3, min(0.3, (wr - 0.5) * 10))
            extra += b
            if abs(b) >= 0.1:
                mot.append(f"Está {'forte' if b > 0 else 'fraco'} no patch: {st['vitorias'] / st['jogos']:.1%} de vitória no top em {st['jogos']} jogos.")
        share = _top_share(c)
        if share is not None:
            if share < 0.05:
                extra -= 0.4; mot.append("Quase ninguém joga ele no top neste patch.")
        elif ci["roles"][:1] != ["t"]:
            extra -= 0.4; mot.append("É mais comum em outra rota: pick fora do padrão no top.")
        if "ap" in precisa and ci["dmg"] in ("AP", "MX"):
            extra += 0.6 if ci["dmg"] == "AP" else 0.3
            mot.append("Seu time está com pouco dano mágico, e este campeão equilibra.")
        if "ad" in precisa and ci["dmg"] in ("AD", "MX"):
            extra += 0.4; mot.append("Seu time está com pouco dano físico.")
        if "front" in precisa and "f" in ci["tags"]:
            extra += 0.6; mot.append("Seu time não tem frontline, e você seria o tanque.")
        if "engage" in precisa and "g" in ci["tags"]:
            extra += 0.4; mot.append("Seu time não tem engage, e você dá iniciação.")
        if i["dash"] >= 3 and "x" in ci["tags"]:
            extra += 0.4; mot.append("O time inimigo tem muitas dashes, e a Poppy anula todas.")
        fam = 0.0
        if k in POOL_N:
            fam += 0.5; mot.append("Está na sua pool: você joga melhor com ele.")
        pts = maestria.get(k, 0)
        if pts > 20000:
            fam += min(0.4, math.log10(pts / 20000 + 1) * 0.4)
        nota = base + extra + min(fam, 0.8)
        res.append({"campeao": ci["name"], "nota": round(nota, 2), "matchup": base, "dados": dados,
                    "rotulo": rotulo(base) if rival else ("Blind seguro" if base else "Sem rival definido"),
                    "motivos": mot, "pool": k in POOL_N})
    res.sort(key=lambda r: (-r["nota"], not r["pool"]))
    notas_time = []
    if "ap" in precisa: notas_time.append("Seu time está quase todo AD: dano mágico no top ajuda.")
    if "ad" in precisa: notas_time.append("Seu time está quase todo AP: dano físico no top ajuda.")
    if "front" in precisa: notas_time.append("Ninguém no seu time é tanque até agora.")
    if "engage" in precisa: notas_time.append("Falta engage no seu time.")
    return {"rival": rival, "lista": res[:top_n], "time": notas_time, "perfil_inimigo": i}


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
                extra = f" Contra {info(rival)['name']}, {nome_runa(ks_bom)} venceu {v / j:.0%} em {j} jogos."
            else:
                ks_bom = None
    if ks_bom:
        usaveis = [p for p in usaveis if p["perks"][0] == ks_bom]
    melhor = max(usaveis, key=lambda p: _enc(p["jogos"], p["vitorias"], k=30))
    mot = (f"Página com melhor resultado entre as mais usadas no {fonte_stats().split(',')[0]}: "
           f"{melhor['vitorias'] / melhor['jogos']:.0%} de vitória em {melhor['jogos']} jogos." + extra)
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
                       "Phase Rush te dá velocidade para alcançar um campeão que kita, o que Grasp não faz.")
    if nome == "Poppy":
        sec = ("Inspiração", ["Biscuit Delivery", "Cosmic Insight"]) if rng else ("Precisão", ["Triumph", "Legend: Alacrity"])
        return _pagina("Grasp of the Undying", "Determinação", tanque, sec[0], sec[1],
                       ["Força adaptativa", "Força adaptativa", f3],
                       "Grasp recompensa as trocas curtas da Poppy. " + ("Biscoitos e Second Wind ajudam a aguentar o poke." if rng else "Triumph dá sobrevivência nas lutas."))
    if nome == "Volibear":
        return _pagina("Grasp of the Undying", "Determinação", tanque, "Precisão", ["Triumph", "Legend: Alacrity"],
                       ["Velocidade de ataque", "Força adaptativa", f3], "Grasp dá trocas fortes no early, e Alacrity acelera a passiva.")
    if "f" in c["tags"] or nome in ("Ornn", "Cho'Gath"):
        return _pagina("Grasp of the Undying", "Determinação", tanque, "Inspiração", ["Biscuit Delivery", "Cosmic Insight"],
                       ["Aceleração de habilidade", "Força adaptativa", f3],
                       "Grasp e Demolish combinam com trocas curtas e pressão de torre. Inspiração dá sustain e recarga.")
    if "r" in c["tags"] and c["dmg"] == "AP":
        return _pagina("Arcane Comet", "Feitiçaria", ["Manaflow Band", "Transcendence", "Scorch"], "Determinação",
                       ["Second Wind", "Unflinching"], ["Aceleração de habilidade", "Força adaptativa", f3],
                       "Comet recompensa o poke de longe. Second Wind te mantém na lane. (Página genérica: rode o coletor para usar a do patch.)")
    if "r" in c["tags"]:
        return _pagina("Press the Attack", "Precisão", ["Triumph", "Legend: Alacrity", "Last Stand"], "Determinação",
                       ["Second Wind", "Overgrowth"], ["Velocidade de ataque", "Força adaptativa", f3],
                       "PTA ganha trocas de ataque básico na lane. (Página genérica: rode o coletor para usar a do patch.)")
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
            f"Dupla mais usada no patch: {f['jogos'] / st['jogos']:.0%} dos jogos, {f['vitorias'] / f['jogos']:.0%} de vitória."
    c = info(campeao); e = info(rival) if rival else {"tags": set()}
    if ("l" in c["tags"] or c["name"] == "Volibear") and "e" in e["tags"]:
        return [4, 14], "Flash + Incendiar", f"{rival} é fraco no early: Incendiar ajuda a transformar vantagem em abate."
    return [4, 12], "Flash + Teleporte", "Teleporte deixa você jogar no mapa e voltar para a lane sem perder farm."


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
        botas, mb = _it("Mercury's Treads"), "time inimigo com muito dano mágico ou CC"
    elif i["ad"] / tot >= 0.6:
        botas, mb = _it("Plated Steelcaps"), "time inimigo quase todo AD"
    elif usa_dados and st.get("botas"):
        b = st["botas"][0]
        botas, mb = PATCH.itens.get(b["id"], {}).get("nome", str(b["id"])), "a mais usada no patch"
    else:
        botas, mb = _it("Plated Steelcaps") + " ou " + _it("Mercury's Treads"), "decida pelo maior dano inimigo"
    linhas.append(("Botas", f"{botas} ({mb})"))

    if usa_dados:
        tops = st["itens"][:4]
        txt = " → ".join(f"{PATCH.itens.get(x['id'], {}).get('nome', x['id'])} ({x['jogos'] / st['jogos']:.0%})" for x in tops)
        linhas.append(("Núcleo do patch", txt + "  (% = em quantos jogos aparece)"))
    else:
        primeiro = _it("Hollow Radiance") if i["ap"] > i["ad"] else _it("Sunfire Aegis")
        if c["name"] in BUILDS:
            nucleo = [primeiro if x == "@PRIMEIRO" else _it(x) for x in BUILDS[c["name"]]]
        elif "f" in c["tags"]:
            nucleo = [primeiro, _it("Unending Despair"), _it("Jak'Sho, The Protean")]
        elif c["dmg"] == "AP":
            nucleo = [_it("Liandry's Torment") + " ou " + _it("Riftmaker"), _it("Zhonya's Hourglass"), "(rode o coletor para ver o núcleo do patch)"]
        else:
            nucleo = [f"{_it('Black Cleaver')} ou {_it('Trinity Force')}", _it("Sterak's Gage"), "(rode o coletor para ver o núcleo do patch)"]
        linhas.append(("Núcleo", " → ".join(nucleo)))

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
