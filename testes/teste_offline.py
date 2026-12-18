# -*- coding: utf-8 -*-
"""Teste sem internet: cria um patch falso e partidas simuladas e confere o fluxo inteiro
(patch -> coletor/análise -> motor). Rode com:  python testes/teste_offline.py
"""
import json
import os
import random
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import coletor  # noqa: E402
import motor  # noqa: E402
import patch  # noqa: E402

VERSAO = "16.24.1"
IDS = {"Poppy": 78, "Ornn": 516, "Volibear": 106, "Cho'Gath": 31, "Irelia": 39, "Darius": 122, "Fiora": 114,
       "Garen": 86, "Teemo": 17, "Malphite": 54, "Sion": 14, "Lee Sin": 64, "Ahri": 103, "Jinx": 222,
       "Thresh": 412, "Viego": 234, "Syndra": 134, "Kai'Sa": 145, "Leona": 89, "Vayne": 67, "Zaahen": 904}


def criar_patch_falso(pasta):
    champs = {}
    for nome, cid in IDS.items():
        inf = motor.info(nome)
        alias = motor.norm(nome).capitalize()
        classes = ["Fighter"] if nome == "Zaahen" else (["Tank"] if "f" in inf["tags"] else ["Fighter"])
        champs[alias] = {"key": str(cid), "name": nome, "tags": classes,
                         "info": {"attack": 8 if inf["dmg"] == "AD" else 3, "magic": 8 if inf["dmg"] == "AP" else 3},
                         "stats": {"attackrange": 550 if "r" in inf["tags"] else 125}}
    runas = [{"id": sid, "name": nome, "slots": [{"runes": [{"id": rid, "name": f"{rn} (PT)"} for rn, rid in motor.P.items()]}]}
             for nome, sid in motor.R.items()]
    itens = {}
    for i, (nome, ouro, tags) in enumerate([("Sunfire Aegis", 2700, []), ("Unending Despair", 2800, []),
                                            ("Heartsteel", 3000, []), ("Thornmail", 2450, ["Armor", "Health"]),
                                            ("Plated Steelcaps", 1200, ["Boots"]), ("Mercury's Treads", 1250, ["Boots"]),
                                            ("Doran's Shield", 450, []), ("Health Potion", 50, ["Consumable"]),
                                            ("Jak'Sho, The Protean", 3200, []),
                                            ("Zhonya's Hourglass", 3250, ["SpellDamage", "Armor"]),   # 3009
                                            ("Kaenic Rookern", 2900, ["Health", "SpellBlock"]),       # 3010
                                            ("Negatron Cloak", 850, ["SpellBlock"]),                  # 3011
                                            ("Maw of Malmortius", 3100, ["Damage", "SpellBlock"]),    # 3012
                                            ("Black Cleaver", 3000, ["Damage", "Health"])]):           # 3013
        itens[str(3000 + i)] = {"name": nome, "gold": {"total": ouro, "purchasable": True}, "tags": tags, "maps": {"11": True}}
    itens["3010"]["from"] = ["3011"]
    itens["3003"]["stats"] = {"FlatHPPoolMod": 350, "FlatArmorMod": 60}
    itens["3010"]["stats"] = {"FlatHPPoolMod": 400, "FlatSpellBlockMod": 80}
    itens["3012"]["stats"] = {"FlatPhysicalDamageMod": 60, "FlatSpellBlockMod": 50}
    itens["3013"]["stats"] = {"FlatPhysicalDamageMod": 40, "FlatHPPoolMod": 400}
    for lang in ("en_US", "pt_BR"):
        d = os.path.join(pasta, VERSAO, lang)
        os.makedirs(d, exist_ok=True)
        json.dump({"data": champs}, open(os.path.join(d, "champion.json"), "w"))
        json.dump(runas, open(os.path.join(d, "runesReforged.json"), "w"))
        json.dump({"data": itens}, open(os.path.join(d, "item.json"), "w"))


def partida(n, top_azul, top_verm, vence_azul, resto, ks_azul=8437):
    pos = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]
    ps = []
    for t, (topc, win) in enumerate([(top_azul, vence_azul), (top_verm, not vence_azul)]):
        champs = [topc] + resto[t]
        for p, c in zip(pos, champs):
            ks = ks_azul if (t == 0 and p == "TOP") else 8437
            ps.append({"championId": IDS[c], "teamPosition": p, "teamId": 100 + 100 * t, "win": win,
                       "perks": {"styles": [{"style": 8400, "selections": [{"perk": ks}, {"perk": 8446}, {"perk": 8473}, {"perk": 8451}]},
                                            {"style": 8300, "selections": [{"perk": 8345}, {"perk": 8347}]}],
                                 "statPerks": {"offense": 5008, "flex": 5008, "defense": 5011}},
                       "item0": 3000, "item1": 3001, "item2": 3004, "item3": 3002 if win else 0,
                       "summoner1Id": 12, "summoner2Id": 4})
    return {"metadata": {"matchId": f"BR1_{n}"},
            "info": {"queueId": 420, "gameVersion": VERSAO.rsplit(".", 1)[0] + ".700.1234", "gameDuration": 1800,
                     "gameStartTimestamp": 1765000000000, "participants": ps}}


def main():
    random.seed(1)
    tmp = tempfile.mkdtemp()
    patch.CACHE = os.path.join(tmp, "cache")
    criar_patch_falso(patch.CACHE)
    pat = patch.carregar(online=False)
    assert pat and pat.versao == VERSAO and pat.curto == "16.24", pat
    assert pat.id("Cho'Gath") == 31 and pat.itens[3000]["lendario"] and pat.itens[3004]["bota"]
    assert not pat.itens[3006]["lendario"], "Doran's não é lendário"

    db = coletor.abrir_banco(os.path.join(tmp, "p.db"))
    resto = [["Lee Sin", "Ahri", "Jinx", "Thresh"], ["Viego", "Syndra", "Kai'Sa", "Leona"]]
    n = 0
    # Poppy contra Irelia: 70% de vitória em 60 jogos (deve subir para muito favorável)
    for _ in range(60):
        n += 1; coletor.salvar_partida(db, partida(n, "Poppy", "Irelia", random.random() < 0.7, resto))
    # Ornn contra Irelia: 35% em 50 jogos (deve cair, apesar da base dar 0)
    for _ in range(50):
        n += 1; coletor.salvar_partida(db, partida(n, "Ornn", "Irelia", random.random() < 0.35, resto))
    # Volibear contra Irelia com Phase Rush (8230) vencendo mais que Grasp
    for i in range(60):
        ks = 8230 if i % 2 else 8437
        vence = (i // 2) % 10 < (6 if ks == 8230 else 4)   # Phase Rush 60%, Grasp 40%
        n += 1; coletor.salvar_partida(db, partida(n, "Volibear", "Irelia", vence, resto, ks))
    # campeão novo (não está na base): Zaahen no top contra vários
    for _ in range(40):
        n += 1; coletor.salvar_partida(db, partida(n, "Zaahen", random.choice(["Darius", "Garen", "Irelia"]), random.random() < 0.55, resto))
    # partida inválida (remake) não pode entrar
    ruim = partida(9999, "Garen", "Darius", True, resto); ruim["info"]["gameDuration"] = 200
    assert not coletor.salvar_partida(db, ruim)
    db.commit()

    st = coletor.analisar(db, pat, saida=os.path.join(tmp, "estatisticas.json"), log=lambda *_: None)
    assert st["partidas"] == n and st["patch"] == "16.24"
    assert st["top"]["78"]["vs"]["39"][0] == 60

    motor.configurar(pat, st)
    assert "Zaahen" in motor.TOPS, "campeão novo do patch deve entrar como opção"
    assert motor.inimigo_top(["Viego", "Syndra", "Irelia", "Kai'Sa", "Leona"]) == "Irelia"

    nota_poppy, mot, dados = motor.matchup("Poppy", "Irelia")
    nota_ornn, mot_o, _ = motor.matchup("Ornn", "Irelia")
    assert dados == tuple(st["top"]["78"]["vs"]["39"])
    assert "jogos" in mot[0], mot
    assert nota_ornn < 0, f"Ornn deveria cair com 35%: {nota_ornn}"

    # itens por matchup: nas partidas simuladas, Heartsteel (3002) só aparece nas vitórias
    assert "39" in st["top"]["78"]["itens_vs"]
    contra = motor.itens_contra("Poppy", "Irelia")
    assert contra and contra[0][0] == 3002, contra
    num = motor.numeros("Poppy", "Irelia")
    assert num["mu"] == tuple(st["top"]["78"]["vs"]["39"]) and num["geral"][0] == 60, num
    assert motor.numeros("Poppy", "Teemo")["mu"] is None
    assert any(k == "Contra o rival" for k, _ in motor.build("Poppy", motor.analisar_times([], ["Irelia"])[1], "Irelia"))
    assert "tanque: ninguém" in motor.resumo_time(["Jinx", "Ahri"])
    assert motor.resumo_time([]) == []

    rn = motor.runas("Volibear", "Irelia")
    assert rn["fonte"] == "dados" and rn["selectedPerkIds"][0] == 8230, rn
    assert len(rn["selectedPerkIds"]) == 9

    par, txt, _ = motor.feiticos("Poppy", "Irelia")
    assert par[0] == 4 and txt == "Flash + Teleporte", (par, txt)

    _, i, _ = motor.analisar_times(resto[0], resto[1])
    b = dict(motor.build("Poppy", i, "Irelia"))
    assert "Núcleo do patch" in b and "Sunfire Aegis" in b["Núcleo do patch"], b

    rec = motor.recomendar({"aliados": resto[0], "inimigos": ["Viego", "Syndra", "Irelia", "Kai'Sa", "Leona"],
                            "banidos": ["Fiora"]})
    nomes = [x["campeao"] for x in rec["lista"]]
    assert rec["rival"] == "Irelia" and nomes[0] == "Poppy", nomes
    assert "Fiora" not in nomes and "Irelia" not in nomes

    # sem estatísticas e sem patch o motor continua funcionando
    motor.configurar(None, None)
    rec2 = motor.recomendar({"aliados": ["Lee Sin"], "inimigos": ["Darius"]})
    assert rec2["rival"] == "Darius" and rec2["lista"]
    assert motor.runas("Poppy", "Darius")["fonte"] == "base"

    # captura da chave: detecta a chave copiada, valida e salva
    import builtins
    salvo = os.path.join(tmp, "chave.txt")
    copias = iter(["texto qualquer", "RGAPI-12345678-abcd-abcd-abcd-1234567890ab"])
    coletor._area_de_transferencia = lambda: next(copias, "RGAPI-12345678-abcd-abcd-abcd-1234567890ab")
    coletor.chave_valida = lambda k, p="br1": True
    coletor._abrir_portal = lambda: None
    coletor.AQUI = tmp
    coletor.time.sleep = lambda s: None
    _print = builtins.print; builtins.print = lambda *a, **k: None
    try:
        k = coletor.pedir_chave_nova(espera=5)
    finally:
        builtins.print = _print
    assert k.startswith("RGAPI-") and open(salvo).read() == k
    coletor.salvar_chave("  RGAPI-00000000-abcd-abcd-abcd-1234567890ab \n")
    assert open(salvo).read() == "RGAPI-00000000-abcd-abcd-abcd-1234567890ab"

    # ícones: acha os itens citados na build (o nome mais longo ganha) e monta as URLs do Data Dragon
    import icones  # noqa: E402
    ids = icones.itens_no_texto(pat, "Doran's Shield + Health Potion")
    assert ids == [3006, 3007], ids
    assert icones.itens_no_texto(pat, "Sunfire Aegis → Thornmail → nada") == [3000, 3003]
    assert icones.alias_campeao(pat, "Cho'Gath") == "Chogath"
    assert icones.url(pat, "campeao", "Poppy").endswith(f"/cdn/{VERSAO}/img/champion/Poppy.png")
    assert icones.url(pat, "feitico", 4).endswith("/img/spell/SummonerFlash.png")
    assert icones.url(pat, "runa", 999999) is None
    assert icones.caminho(None, "campeao", "Poppy") is None

    # partida em andamento: monta o estado pelo gameflow do client (só campeões e rotas)
    import lcu  # noqa: E402
    nomes_id = {v: k for k, v in IDS.items()}
    g = {"gameData": {
        "teamOne": [{"puuid": "x1", "championId": 39, "selectedPosition": "TOP", "summonerName": "NaoPodeAparecer"},
                    {"puuid": "x2", "championId": 234, "selectedPosition": "JUNGLE"}],
        "teamTwo": [{"puuid": "eu", "championId": 0, "selectedPosition": "TOP"},
                    {"puuid": "a2", "championId": 64, "selectedPosition": "JUNGLE"}],
        "playerChampionSelections": [{"puuid": "eu", "championId": 78}]}}
    p = lcu.ler_partida(g, nomes_id, "eu")
    assert p["meu"] == "Poppy" and p["rival_top"] == "Irelia" and p["em_partida"], p
    assert p["aliados"] == ["Lee Sin"] and p["inimigos"] == ["Irelia", "Viego"] and p["posicao"] == "top", p
    assert "NaoPodeAparecer" not in json.dumps(p), "nome de jogador não pode vazar"
    assert lcu.ler_partida(g, nomes_id, "outro") is None
    g["gameData"]["teamTwo"][0]["selectedPosition"] = "NONE"
    assert lcu.ler_partida(g, nomes_id, "eu")["posicao"] == ""

    # partida ao vivo (Live Client Data): acha você pelo Riot ID e não devolve nomes de jogadores
    import ao_vivo  # noqa: E402
    motor.configurar(pat, None)
    bruto = {"activePlayer": {"riotId": "Eu#BR1", "currentGold": 900},
             "gameData": {"gameTime": 900},
             "allPlayers": [
                 {"riotId": "Eu#BR1", "rawChampionName": "game_character_displayname_Poppy", "championName": "Poppy",
                  "team": "ORDER", "position": "TOP", "level": 9, "items": [{"itemID": 3000}, {"itemID": 3004}],
                  "scores": {"kills": 2, "deaths": 1}},
                 {"riotId": "Segredo#BR1", "rawChampionName": "game_character_displayname_Syndra", "championName": "Syndra",
                  "team": "CHAOS", "position": "MIDDLE", "level": 10, "items": [{"itemID": 3009}, {"itemID": 3009}],
                  "scores": {"kills": 6, "deaths": 0}},
                 {"riotId": "Outro#BR1", "rawChampionName": "game_character_displayname_Ahri", "championName": "Ahri",
                  "team": "CHAOS", "position": "TOP", "level": 9, "items": [{"itemID": 3009}], "scores": {"kills": 1, "deaths": 1}}]}
    j = ao_vivo.converter(bruto, pat)
    assert j["meu"]["campeao"] == "Poppy" and [e["campeao"] for e in j["inimigos"]] == ["Syndra", "Ahri"], j
    assert "Segredo" not in json.dumps(j), "nome de jogador não pode vazar"
    assert ao_vivo.converter({"activePlayer": {"riotId": "Ninguem#1"}, "allPlayers": bruto["allPlayers"]}, pat) is None
    an = motor.analise_ao_vivo("Poppy", j)
    assert an["share_ap"] > 0.8, an
    assert an["item"] == 3010, f"time AP: Poppy (tanque, já com Sunfire e botas) deve ir de Kaenic Rookern: {an}"
    assert an["agora"] == 3011, f"com 900 de ouro, a parte que dá para comprar é a Capa Negatron: {an}"
    assert an["pior"]["campeao"] == "Syndra" and an["situacao"] in ("frente", "parelho", "atras")
    j["ouro"] = 5000
    assert motor.analise_ao_vivo("Poppy", j)["agora"] == 3010
    assert motor.analise_ao_vivo("Poppy", None) is None

    # na frente na lane: o próximo item mira o inimigo mais forte (Syndra, mágica), não o rival
    j["ouro"] = 0
    j["meu"]["itens"] = [3000, 3004, 3001]; j["meu"]["abates"] = 6; j["meu"]["nivel"] = 12
    j["inimigos"] = [{"campeao": "Irelia", "posicao": "TOP", "itens": [], "abates": 0, "mortes": 5, "nivel": 8},
                     {"campeao": "Syndra", "posicao": "MIDDLE", "itens": [3009, 3009], "abates": 9, "mortes": 0, "nivel": 13}]
    an = motor.analise_ao_vivo("Poppy", j)
    assert an["situacao"] == "frente" and an["item"] == 3010 and "Syndra" in an["porque"], an

    # item começado: já tem a Capa Negatron (componente do Rookern) -> fecha o Rookern
    j2 = json.loads(json.dumps(j)); j2["meu"]["itens"] = [3000, 3004, 3011]; j2["meu"]["abates"] = 0; j2["meu"]["nivel"] = 8
    an = motor.analise_ao_vivo("Poppy", j2)
    assert an["item"] == 3010 and "Fecha" in an["porque"], an
    # muita armadura e nenhuma resistência mágica contra time meio mágico -> resistência mágica
    j3 = json.loads(json.dumps(j)); j3["meu"]["itens"] = [3000, 3004, 3003]; j3["meu"]["abates"] = 0; j3["meu"]["nivel"] = 8
    j3["inimigos"] = [{"campeao": "Irelia", "posicao": "TOP", "itens": [3002, 3001], "abates": 1, "mortes": 1, "nivel": 8},
                      {"campeao": "Syndra", "posicao": "MIDDLE", "itens": [], "abates": 1, "mortes": 1, "nivel": 8}]
    j3["tempo"] = 1200
    an = motor.analise_ao_vivo("Poppy", j3)
    assert an["item"] == 3010 and "resistência mágica" in an["porque"], an
    # primeiro item é pra lane: time deles mágico, mas o rival (Irelia) é físico -> nada de item de resistência mágica
    j5 = json.loads(json.dumps(j)); j5["meu"]["itens"] = [3006]; j5["meu"]["abates"] = 0; j5["meu"]["nivel"] = 6
    j5["tempo"] = 420
    j5["inimigos"] = [{"campeao": "Irelia", "posicao": "TOP", "itens": [], "abates": 1, "mortes": 1, "nivel": 6},
                      {"campeao": "Syndra", "posicao": "MIDDLE", "itens": [3009], "abates": 3, "mortes": 0, "nivel": 7},
                      {"campeao": "Ahri", "posicao": "JUNGLE", "itens": [3009], "abates": 2, "mortes": 0, "nivel": 6}]
    an = motor.analise_ao_vivo("Poppy", j5)
    assert an["share_ap"] > 0.6 and an["item"] == 3000 and "Irelia" in an["porque"] and "lane" in an["porque"], an
    # amassando a lane e ninguém deles forte: sem item de defesa, segue a build
    j6 = json.loads(json.dumps(j5)); j6["tempo"] = 1300
    j6["meu"]["itens"] = [3000, 3004]; j6["meu"]["abates"] = 8; j6["meu"]["mortes"] = 0; j6["meu"]["nivel"] = 14
    for e in j6["inimigos"]:
        e["abates"], e["mortes"], e["nivel"] = 1, 4, 10
    an = motor.analise_ao_vivo("Poppy", j6)
    assert an["amassando"] and an["item"] not in (3010, 3003) and "amassando" in an["porque"], an
    # amassando, mas a Syndra tá forte: aí sim defesa contra ela
    j6["inimigos"][1].update(abates=9, mortes=0, itens=[3009, 3009], nivel=15)
    an = motor.analise_ao_vivo("Poppy", j6)
    assert an["item"] == 3010 and "Syndra" in an["porque"], an
    # lutador (já com Cutelo Negro) precisando de resistência mágica: item de lutador, não Rookern de tanque
    j7 = json.loads(json.dumps(j6)); j7["meu"]["itens"] = [3013, 3004]
    an = motor.analise_ao_vivo("Poppy", j7)
    assert an["estilo"] == "ad" and an["item"] == 3012, an
    # foco no rival pedido pelo jogador: ignora a Syndra forte e mira a Irelia
    an = motor.analise_ao_vivo("Poppy", j7, foco="lane")
    assert an["foco"] == "lane" and "Irelia" in an["porque"] and an["item"] != 3010, an
    # foco no time no primeiro item: o primeiro item deixa de ser pensado na lane
    an = motor.analise_ao_vivo("Poppy", j5, foco="time")
    assert an["foco"] == "time" and "lane" not in an["porque"], an
    motor.configurar(pat, st); assert motor.tabela_itens("Poppy", "Irelia")["nucleo"]; motor.configurar(pat, None)

    # sinergia: itens feitos juntos (Heartsteel só sai junto com Sunfire nas vitórias) e a runa principal
    assert st["top"]["78"]["pares"]["3000-3002"][0] >= 8 and "8437" in st["top"]["78"]["itens_ks"]
    motor.configurar(pat, st)
    sy = motor.sinergias("Poppy", [3000], 8437, n=5)
    ids = [d["id"] for d in sy]
    assert ids and ids[0] == 3002 and sy[0]["par"][2] == 3000 and "Sunfire" in sy[0]["motivos"][0], sy
    assert 3000 not in ids
    assert any("vida" in m and "Pra runa" in m for d in sy if d["id"] in (3003, 3010) for m in d["motivos"]), sy
    assert motor.estilo_build("Poppy", []) == "tanque" and motor.estilo_build("Poppy", [3009]) == "ap"
    j4 = json.loads(json.dumps(j2)); j4["meu"]["keystone"] = 8437
    an = motor.analise_ao_vivo("Poppy", j4)
    assert "combina" in an and an["keystone"] == 8437 and all(d["id"] != an["item"] for d in an["combina"]), an
    motor.configurar(pat, None)
    assert motor.sinergias("Poppy", [3000], 8437) is not None   # sem estatísticas também funciona
    bruto["activePlayer"]["fullRunes"] = {"keystone": {"id": 8437}}
    assert ao_vivo.converter(bruto, pat)["meu"]["keystone"] == 8437
    # runa do rival: o jogo manda a runa principal de todo mundo (é a que aparece no TAB)
    bruto["allPlayers"][2]["runes"] = {"keystone": {"id": 8010}}
    j8 = ao_vivo.converter(bruto, pat)
    assert j8["inimigos"][1]["keystone"] == 8010 and j8["meu"]["keystone"] == 8437, j8
    an = motor.analise_ao_vivo("Poppy", j8, "Ahri")
    rr = an["runa_rival"]
    assert rr and rr["id"] == 8010 and rr["frase"].startswith("Ahri tá de") and "troca" in rr["frase"], rr
    assert motor.aviso_runa("Ahri", 99999) is None and motor.aviso_runa(None, 8010) is None

    # runas no client: simula as respostas do LCU
    class FakeLCU(lcu.LCU):
        def __init__(self, paginas, dono=3):
            super().__init__(); self.porta = "1"; self.paginas, self.dono, self.log = paginas, dono, []
        def req(self, metodo, caminho, corpo=None):
            self.log.append((metodo, caminho))
            if caminho == "/lol-perks/v1/perks": return [{"id": i} for i in (8437, 8446, 8444, 8451, 9111, 9104)]
            if caminho == "/lol-perks/v1/pages": return self.paginas if metodo == "GET" else {}
            if caminho == "/lol-perks/v1/inventory": return {"ownedPageCount": self.dono}
            return {}
    perks = [8437, 8446, 8444, 8451, 9111, 9104, 5008, 5008, 5011]     # fragmentos não estão na lista de perks
    cheio = [{"id": n, "name": f"Minha {n}", "isEditable": True, "current": n == 2} for n in (1, 2, 3)]
    f = FakeLCU(cheio)
    try:
        f.aplicar_runas("IlhaDraft: Poppy", 8400, 8000, perks); raise AssertionError("devia avisar que está cheio")
    except lcu.PaginasCheias as e:
        assert e.atual["id"] == 2
    f.aplicar_runas("IlhaDraft: Poppy", 8400, 8000, perks, substituir=2)
    assert ("DELETE", "/lol-perks/v1/pages/2") in f.log and ("POST", "/lol-perks/v1/pages") in f.log
    f = FakeLCU([{"id": 9, "name": "IlhaDraft: Ornn", "isEditable": True}] + cheio[:2])
    f.aplicar_runas("IlhaDraft: Poppy", 8400, 8000, perks)
    assert ("DELETE", "/lol-perks/v1/pages/9") in f.log and ("POST", "/lol-perks/v1/pages") in f.log, f.log
    try:
        FakeLCU([]).aplicar_runas("x", 8400, 8000, [8999] + perks[1:]); raise AssertionError("runa inexistente")
    except lcu.ErroLCU as e:
        assert "8999" in str(e)

    # ---- linha do tempo: CS, ouro, mortes, ordem de itens e de habilidades
    assert coletor.ordem_habilidades("QWEQQRQEQEREEWWRWW") == "QEW"
    assert coletor.ordem_habilidades("QWE") is None

    def linha_tempo(morre=False):
        frames = []
        for mi in range(16):
            pf = {str(k + 1): {"minionsKilled": 7 * mi + k, "jungleMinionsKilled": 0, "totalGold": 500 + 400 * mi + 10 * k}
                  for k in range(10)}
            frames.append({"timestamp": mi * 60000, "participantFrames": pf, "events": []})
        ev = frames[10]["events"]
        for k in range(10):
            pid = k + 1
            ev += [{"type": "ITEM_PURCHASED", "participantId": pid, "itemId": 3004, "timestamp": 400000},
                   {"type": "ITEM_PURCHASED", "participantId": pid, "itemId": 3001, "timestamp": 500000},
                   {"type": "ITEM_UNDO", "participantId": pid, "beforeId": 3001, "afterId": 0, "timestamp": 501000},
                   {"type": "ITEM_PURCHASED", "participantId": pid, "itemId": 3000, "timestamp": 600000},
                   {"type": "ITEM_PURCHASED", "participantId": pid, "itemId": 3001, "timestamp": 840000}]
            ev += [{"type": "SKILL_LEVEL_UP", "participantId": pid, "skillSlot": "QWER".index(h) + 1,
                    "levelUpType": "NORMAL", "timestamp": 1000 * n} for n, h in enumerate("QWEQQRQEQEREEWWRWW")]
        if morre:
            ev += [{"type": "CHAMPION_KILL", "victimId": 1, "killerId": 6, "timestamp": 300000}] * 2
        return {"info": {"frames": frames}}

    db2 = coletor.abrir_banco(os.path.join(tmp, "p2.db"))
    for k in range(12):
        m = partida(5000 + k, "Poppy", "Irelia", k % 3 != 0, resto)
        coletor.salvar_partida(db2, m)
        assert coletor.salvar_linha(db2, m, linha_tempo(morre=k % 3 == 0), pat) == 2
    for k in range(4):      # suas partidas (puuid EU), de Poppy contra Darius
        m = partida(6000 + k, "Poppy", "Darius", k != 0, resto)
        m["info"]["participants"][0]["puuid"] = "EU"
        assert coletor.salvar_linha(db2, m, linha_tempo(morre=True), pat, "EU") == 1
    db2.commit()
    r = next(x for x in coletor._linhas(db2, "meu=0 AND campeao=78"))
    assert r["cs10"] == 70 and r["dif10"] == -50 and r["rival"] == 39, r
    assert r["itens"] == [[3004, 400], [3000, 600], [3001, 840]] and r["t_lend1"] == 600 and r["ordem"] == "QEW", r
    coletor.MEU = os.path.join(tmp, "meu0.json"); coletor.salvar_puuid("EU")
    st2 = coletor.analisar(db2, pat, saida=os.path.join(tmp, "e2.json"), log=lambda *_: None)
    ln = st2["top"]["78"]["linha"]
    assert ln["jogos"] == 12 and ln["ref"]["cs10"] == 70 and ln["ref"]["t_lend1"] == 600, ln
    assert st2["meu"]["jogos"] == 4 and st2["meu"]["vs"]["78"]["122"] == [4, 3], st2["meu"]
    motor.configurar(pat, st2)
    o = motor.ordem_itens("Poppy", "Irelia")
    assert o["seq"][0][0] == [3004, 3000, 3001] and o["primeiro"][0][0] == 3000 and o["contra"][0][0] == 3000, o
    assert motor.habilidades("Poppy")[0][0] == "QEW"
    assert motor.meu_numeros("Poppy", "Darius")["mu"] == (4, 3)
    assert "Você nesse matchup: 3 vitórias e 1 derrota." in motor.matchup("Poppy", "Darius")[1]
    rv_ = motor.revisao(st2["meu"]["recentes"][0])
    assert any("Morreu 2 vezes" in t for _, t in rv_["linhas"]) and rv_["tabela"][0][0] == "CS aos 10", rv_
    assert motor.padroes()[0][0] == "ruim" and "14 min" in motor.padroes()[0][1]
    # curva minuto a minuto, picos de força, ban, pool e PdL
    assert r["curva"] and len(r["curva"]["cs"]) == 16 and r["curva"]["ouro_rv"][10] == 4550, r["curva"]
    assert ln["curva"]["cs"][10] == 70 and ln["curva_vs"]["39"]["ouro"][10] == -50, ln.get("curva_vs")
    fases, dmu, _ = motor.picos("Poppy", "Irelia")
    assert len(fases) == 3 and dmu["jogos"] == 12 and all(f[2] == "parelho" for f in fases), fases
    fases, dmu, notas = motor.picos("Darius", "Kayle")
    assert dmu is None and fases[0][2] == "voce" and fases[2][2] == "parelho" and notas, (fases, notas)
    assert motor.picos("Cho'Gath", "Jax")[0][2][2] == "ele"
    motor.configurar(pat, st)
    bans = motor.sugerir_bans(["Irelia"])
    assert bans and bans[0][0] == "Zaahen" and all(b[0] not in motor.POOL and b[0] != "Irelia" for b in bans), bans
    motor.configurar(pat, st2)
    assert [x[0] for x in motor.forca_pool()][0] == "Poppy"
    db2.execute("INSERT INTO pdl (quando, fila, tier, divisao, pdl, vitorias, derrotas, dono) VALUES (?,?,?,?,?,?,?,?)",
                (1765000000, "RANKED_SOLO_5x5", "DIAMOND", "II", 40, 50, 45, "EU"))
    db2.commit()
    # outra conta sua: o histórico de uma não mistura com o da outra
    m = partida(7000, "Ornn", "Darius", True, resto)
    m["info"]["participants"][0]["puuid"] = "OUTRA"
    assert coletor.salvar_linha(db2, m, linha_tempo(), pat, "OUTRA") == 1
    db2.commit()
    assert coletor.analisar_meu(db2, "OUTRA")["jogos"] == 1 and not coletor.analisar_meu(db2, "OUTRA")["pdl"]
    assert coletor.analisar_meu(db2)["jogos"] == 4
    # atualização rápida: só a parte "meu" do estatisticas.json
    e2 = os.path.join(tmp, "e2.json")
    assert coletor.atualizar_meu(db2, e2, "OUTRA") and json.load(open(e2, encoding="utf-8"))["meu"]["jogos"] == 1
    assert not coletor.atualizar_meu(db2, e2, "OUTRA")     # nada mudou: não regrava
    assert json.load(open(e2, encoding="utf-8"))["top"]["78"]["linha"]["jogos"] == 12
    coletor.PEDIDO = os.path.join(tmp, "sincronizar.txt")
    assert coletor._quando_pedido() == 0
    coletor.pedir_sincronia(); assert coletor._quando_pedido() > 0
    st3 = dict(st2, meu=coletor.analisar_meu(db2))
    motor.configurar(pat, st3)
    pg = motor.progresso()
    assert pg["faltam"] == 160 and pg["elo"] == "Diamante II" and pg["vitorias_liquidas"] == 8, pg
    assert motor.pdl_absoluto("MASTER", "I", 30) == motor.TIERS.index("MASTER") * 400 + 30
    motor.configurar(pat, st2)
    coletor.MEU = os.path.join(tmp, "meu.json")
    assert coletor.puuid_config() is None
    coletor.salvar_puuid("XYZ"); assert coletor.puuid_config() == "XYZ"
    assert coletor.salvar_riot_id("Fulano#BR1")        # conta nova: o puuid antigo some
    assert coletor.riot_id_config() == "Fulano#BR1" and coletor.puuid_config() is None

    class FakeConta:
        reg = "americas"
        def get(self, host, cam):
            assert cam == "/riot/account/v1/accounts/by-riot-id/Fulano/BR1", cam
            return {"puuid": "API-PUUID"}
    assert coletor.achar_puuid(FakeConta()) == "API-PUUID" and coletor.puuid_config() == "API-PUUID"
    assert not coletor.salvar_riot_id("Fulano#BR1")    # mesma conta: mantém
    assert coletor.puuid_config() == "API-PUUID"

    class TrocaNoMeio(FakeConta):     # trocou de conta enquanto o coletor buscava o puuid da anterior
        def get(self, host, cam):
            coletor.salvar_riot_id("Outro#BR1")
            return {"puuid": "PUUID-ANTIGO"}
    coletor.salvar_riot_id("Velho#BR1")
    coletor.achar_puuid(TrocaNoMeio())
    assert coletor.riot_id_config() == "Outro#BR1" and coletor.puuid_config() is None
    # abrir o banco de novo (outra thread, outra versão) não quebra a migração
    coletor.abrir_banco(os.path.join(tmp, "p2.db")).close()
    import icones
    assert icones.habilidades(None, "Poppy") is None
    # quem é o top deles: o time inteiro junto, e dúvida quando dois podem ser
    rotas_antes = motor._rotas
    tab_rotas = {"Nami": {"UTILITY": .98}, "Corki": {"MIDDLE": .6, "BOTTOM": .38},
                 "Irelia": {"TOP": .66, "MIDDLE": .32}, "Gwen": {"TOP": .64, "JUNGLE": .34}, "Darius": {"TOP": .97}}
    motor._rotas = lambda n: {r: tab_rotas.get(n, {}).get(r, 0.005) for r in motor.ROTAS}
    cand = dict(motor.candidatos_top(["Nami", "Corki", "Irelia", "Gwen"]))
    assert cand["Irelia"] > cand["Gwen"] > 0.2 and "Nami" not in cand, cand   # o 5º ainda pode ser o top
    assert [n for n, _ in motor.duvida_top(["Nami", "Corki", "Irelia", "Gwen"])] == sorted(cand, key=lambda n: -cand[n])[:2]
    assert motor.duvida_top(["Nami", "Corki", "Darius", "Gwen"]) == []        # Darius é top quase certo
    assert motor.inimigo_top(["Nami", "Corki", "Darius", "Gwen"]) == "Darius"
    # blind: o top deles ainda não escolheu -> o pick tem que aguentar os tops mais comuns (banido não conta)
    r = motor.recomendar({"aliados": ["Lee Sin"], "inimigos": ["Jinx"], "banidos": ["Darius"]})
    nomes_b = [n for n, _ in r["blind"]]
    assert r["rival"] is None and nomes_b and "Darius" not in nomes_b, r["blind"]
    assert abs(sum(p for _, p in r["blind"]) - 1) < 1e-6
    assert all(x["rotulo"] in ("Bom no blind", "Dá pra dar blind", "Arriscado no blind") for x in r["lista"]), r["lista"]
    assert any(m.startswith("Blind:") for m in r["lista"][0]["motivos"]), r["lista"][0]
    # o pior caso pesa: mesma média, mas quem perde feio pra um deles fica atrás
    nb, mb, pb = motor.nota_blind("Poppy", [("Irelia", 0.5), ("Darius", 0.5)])
    assert pb and pb[0] in ("Irelia", "Darius") and mb, (nb, mb, pb)
    r = motor.recomendar({"aliados": [], "inimigos": ["Nami", "Corki", "Irelia", "Gwen"]})
    assert r["duvida"] and any(m.startswith("Se for Gwen") for m in r["lista"][0]["motivos"]), r["lista"][0]["motivos"]
    r = motor.recomendar({"aliados": [], "inimigos": ["Nami", "Corki", "Irelia", "Gwen"], "inimigo_top": "Gwen"})
    assert r["rival"] == "Gwen" and not r["duvida"]                           # você confirmou: sem dúvida
    motor._rotas = rotas_antes
    # jungle
    assert motor.jungler(["Syndra", "Viego"]) == "Viego"
    fr = motor.jungle("Poppy", "Lee Sin", "Elise", "Irelia")
    assert fr[0][0] == "ruim" and fr[0][1].startswith("Jungle deles: Elise") and "Chama ele" in fr[1][1], fr
    motor.configurar(pat, None)
    assert motor.revisao({"campeao": 78, "rival": 122, "vitoria": 1, "cs10": 50})["linhas"]   # sem dados do elo
    assert lcu.ler_sessao({"localPlayerCellId": 0, "myTeam": [{"cellId": 0, "championId": 78},
                                                              {"cellId": 1, "championId": 64, "assignedPosition": "jungle"}],
                           "theirTeam": [], "actions": []}, {78: "Poppy", 64: "Lee Sin"})["pos_aliados"] == {"Lee Sin": "JUNGLE"}
    assert coletor.limitador("br1") is coletor.limitador("br1") and coletor.limitador("br1") is not coletor.limitador("kr")

    # build como conjunto de itens do client: troca só o do IlhaDraft desse campeão
    class FakeSets(lcu.LCU):
        def __init__(self):
            super().__init__(); self.porta = "1"; self.put = None
        def req(self, metodo, caminho, corpo=None):
            if caminho == "/lol-summoner/v1/current-summoner":
                return {"summonerId": 7, "accountId": 70}
            if metodo == "GET":
                return {"accountId": 70, "itemSets": [{"title": "Meu set", "associatedChampions": [78]},
                                                      {"title": "IlhaDraft · Poppy", "associatedChampions": [78]},
                                                      {"title": "IlhaDraft · Ornn", "associatedChampions": [516]}]}
            self.put = (metodo, caminho, corpo)
            return {}
    fs = FakeSets()
    fs.exportar_build(78, "IlhaDraft · Poppy vs Irelia", [("Núcleo", [3000, 3001]), ("Vazio", [])])
    assert fs.put[:2] == ("PUT", "/lol-item-sets/v1/item-sets/7/sets"), fs.put
    assert [x["title"] for x in fs.put[2]["itemSets"]] == ["Meu set", "IlhaDraft · Ornn", "IlhaDraft · Poppy vs Irelia"]
    assert fs.put[2]["itemSets"][-1]["blocks"] == [{"type": "Núcleo", "items": [{"id": "3000", "count": 1}, {"id": "3001", "count": 1}]}]

    # o coletor em segundo plano para quando o app fecha
    assert coletor.processo_vivo(os.getpid())
    assert not coletor.processo_vivo(4194300)

    # log de erros: grava, não repete o mesmo erro em seguida e nunca derruba o app
    import app  # noqa: E402
    app.LOG_ERROS = os.path.join(tempfile.mkdtemp(), "dados_coletados", "erros.log")
    try:
        raise ValueError("campo novo do client")
    except ValueError:
        app.registrar_erro("teste")
        app.registrar_erro("teste")
    txt = open(app.LOG_ERROS, encoding="utf-8").read()
    assert txt.count("--- ") == 1 and "campo novo do client" in txt and "· teste ·" in txt, txt
    app.registrar_erro("sem exceção")  # fora de um except: não quebra
    print("OK: todos os testes passaram.")
    print("Top 5 contra Irelia (dados simulados):", [(x["campeao"], x["nota"]) for x in rec["lista"][:5]])
    return tmp


if __name__ == "__main__":
    main()
