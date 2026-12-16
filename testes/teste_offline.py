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
                                            ("Heartsteel", 3000, []), ("Thornmail", 2450, []),
                                            ("Plated Steelcaps", 1200, ["Boots"]), ("Mercury's Treads", 1250, ["Boots"]),
                                            ("Doran's Shield", 450, []), ("Health Potion", 50, ["Consumable"]),
                                            ("Jak'Sho, The Protean", 3200, [])]):
        itens[str(3000 + i)] = {"name": nome, "gold": {"total": ouro, "purchasable": True}, "tags": tags, "maps": {"11": True}}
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

    print("OK: todos os testes passaram.")
    print("Top 5 contra Irelia (dados simulados):", [(x["campeao"], x["nota"]) for x in rec["lista"][:5]])
    return tmp


if __name__ == "__main__":
    main()
