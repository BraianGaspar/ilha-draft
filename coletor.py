# -*- coding: utf-8 -*-
"""Coletor de partidas: baixa ranqueadas solo/duo (Diamante+) do patch atual pela API oficial da Riot
e gera estatisticas.json com winrate de matchups, runas, itens e feitiços dos campeões no top.

Uso:
    python coletor.py                 coleta por 60 minutos e gera as estatísticas
    python coletor.py --minutos 180   coleta por mais tempo
    python coletor.py --so-analisar   só recalcula estatisticas.json com o que já foi coletado

A chave da API vai no arquivo chave.txt (ou na variável de ambiente RIOT_API_KEY).
Pegue a sua em https://developer.riotgames.com (a chave de desenvolvimento vence a cada 24 h).
"""
import argparse
import collections
import json
import os
import random
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import patch as ddragon

# no .exe (PyInstaller) os arquivos ficam ao lado do executável
AQUI = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
PASTA = os.path.join(AQUI, "dados_coletados")
BANCO = os.path.join(PASTA, "partidas.db")
SAIDA = os.path.join(AQUI, "estatisticas.json")
REGIAO = {"br1": "americas", "na1": "americas", "la1": "americas", "la2": "americas",
          "euw1": "europe", "eun1": "europe", "tr1": "europe", "ru": "europe",
          "kr": "asia", "jp1": "asia"}
FILA_SOLO = 420


def chave_api():
    k = os.environ.get("RIOT_API_KEY", "").strip()
    f = os.path.join(AQUI, "chave.txt")
    if not k and os.path.isfile(f):
        k = open(f, encoding="utf-8").read().strip()
    return k


# ------------------------------------------------------------------ API
class Limitador:
    """Respeita os limites da chave de desenvolvimento: 20 por segundo e 100 a cada 2 minutos."""
    def __init__(self, janelas=((20, 1), (100, 120))):
        self.janelas = janelas
        self.hist = collections.deque()

    def esperar(self):
        while True:
            agora = time.time()
            while self.hist and agora - self.hist[0] > max(j for _, j in self.janelas):
                self.hist.popleft()
            espera = 0
            for limite, seg in self.janelas:
                dentro = [t for t in self.hist if agora - t < seg]
                if len(dentro) >= limite:
                    espera = max(espera, seg - (agora - dentro[0]) + 0.05)
            if espera <= 0:
                self.hist.append(agora)
                return
            time.sleep(espera)


class Riot:
    def __init__(self, chave, plataforma="br1"):
        self.chave, self.plat = chave, plataforma
        self.reg = REGIAO.get(plataforma, "americas")
        self.lim = Limitador()

    def get(self, host, caminho, params=None):
        url = f"https://{host}.api.riotgames.com{caminho}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        for tentativa in range(5):
            self.lim.esperar()
            req = urllib.request.Request(url, headers={"X-Riot-Token": self.chave})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    time.sleep(int(e.headers.get("Retry-After", "10")) + 1)
                    continue
                if e.code in (500, 502, 503, 504):
                    time.sleep(3 * (tentativa + 1))
                    continue
                if e.code in (401, 403):
                    raise SystemExit("A chave da API foi recusada (401/403). Gere uma nova em "
                                     "https://developer.riotgames.com e cole no chave.txt.")
                if e.code == 404:
                    return None
                raise
            except urllib.error.URLError:
                time.sleep(5)
        return None

    def jogadores(self, elo_min="DIAMOND"):
        """puuids dos jogadores do elo escolhido para cima."""
        fila = "RANKED_SOLO_5x5"
        out = []
        for liga in ("challengerleagues", "grandmasterleagues", "masterleagues"):
            d = self.get(self.plat, f"/lol/league/v4/{liga}/by-queue/{fila}") or {}
            out += [e["puuid"] for e in d.get("entries", []) if e.get("puuid")]
        if elo_min in ("DIAMOND", "EMERALD"):
            tiers = ["DIAMOND"] + (["EMERALD"] if elo_min == "EMERALD" else [])
            for tier in tiers:
                for div in ("I", "II", "III", "IV"):
                    for pag in range(1, 4):
                        d = self.get(self.plat, f"/lol/league/v4/entries/{fila}/{tier}/{div}", {"page": pag}) or []
                        if not d:
                            break
                        out += [e["puuid"] for e in d if e.get("puuid")]
        return list(dict.fromkeys(out))

    def partidas_de(self, puuid, desde, n=20):
        return self.get(self.reg, f"/lol/match/v5/matches/by-puuid/{puuid}/ids",
                        {"queue": FILA_SOLO, "type": "ranked", "startTime": int(desde), "count": n}) or []

    def partida(self, mid):
        return self.get(self.reg, f"/lol/match/v5/matches/{mid}")


# ------------------------------------------------------------------ banco
def abrir_banco(caminho=BANCO):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    db = sqlite3.connect(caminho)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS partida (id TEXT PRIMARY KEY, versao TEXT, inicio INTEGER);
    CREATE TABLE IF NOT EXISTS participante (
        partida TEXT, campeao INTEGER, posicao TEXT, time INTEGER, vitoria INTEGER,
        estilo1 INTEGER, estilo2 INTEGER, perks TEXT, itens TEXT, f1 INTEGER, f2 INTEGER);
    CREATE INDEX IF NOT EXISTS ix_part ON participante(partida);
    CREATE TABLE IF NOT EXISTS jogador (puuid TEXT PRIMARY KEY, visto INTEGER);
    """)
    return db


def salvar_partida(db, m):
    info = m.get("info") or {}
    mid = (m.get("metadata") or {}).get("matchId")
    if not mid or info.get("queueId") != FILA_SOLO:
        return False
    ps = info.get("participants") or []
    if len(ps) != 10 or any(not p.get("teamPosition") for p in ps):
        return False
    if info.get("gameDuration", 0) < 900:  # remake ou FF cedo demais
        return False
    db.execute("INSERT OR IGNORE INTO partida VALUES (?,?,?)",
               (mid, ddragon.curto(info.get("gameVersion", "")), info.get("gameStartTimestamp", 0) // 1000))
    for p in ps:
        est = (p.get("perks") or {}).get("styles") or [{}, {}]
        sp = (p.get("perks") or {}).get("statPerks") or {}
        perks = [s.get("perk") for s in est[0].get("selections", [])] + \
                [s.get("perk") for s in (est[1] if len(est) > 1 else {}).get("selections", [])] + \
                [sp.get("offense"), sp.get("flex"), sp.get("defense")]
        itens = [p.get(f"item{i}", 0) for i in range(7)]
        db.execute("INSERT INTO participante VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (mid, p["championId"], p["teamPosition"], p["teamId"], int(bool(p["win"])),
                    est[0].get("style"), (est[1] if len(est) > 1 else {}).get("style"),
                    json.dumps(perks), json.dumps([i for i in itens if i]), p.get("summoner1Id"), p.get("summoner2Id")))
    return True


# ------------------------------------------------------------------ coleta
def coletar(riot, db, pat, minutos=60, dias=14, elo="DIAMOND", log=print):
    fim = time.time() + minutos * 60
    log("Buscando a lista de jogadores…")
    jogadores = riot.jogadores(elo)
    random.shuffle(jogadores)
    log(f"{len(jogadores)} jogadores encontrados. Coletando partidas do patch {pat.curto if pat else '?'} por {minutos} min…")
    desde = time.time() - dias * 86400
    vistos = {r[0] for r in db.execute("SELECT id FROM partida")}
    novas = 0
    for puuid in jogadores:
        if time.time() > fim:
            break
        r = db.execute("SELECT visto FROM jogador WHERE puuid=?", (puuid,)).fetchone()
        if r and time.time() - r[0] < 12 * 3600:
            continue
        ids = riot.partidas_de(puuid, desde)
        db.execute("INSERT OR REPLACE INTO jogador VALUES (?,?)", (puuid, int(time.time())))
        for mid in ids:
            if time.time() > fim:
                break
            if mid in vistos:
                continue
            vistos.add(mid)
            m = riot.partida(mid)
            if not m:
                continue
            if pat and not str(m.get("info", {}).get("gameVersion", "")).startswith(pat.curto + "."):
                # partida de outro patch: guarda mesmo assim (serve se o patch atual tiver poucos jogos)
                pass
            if salvar_partida(db, m):
                novas += 1
                if novas % 25 == 0:
                    db.commit()
                    log(f"  {novas} partidas novas ({len(vistos)} no total)")
        db.commit()
    log(f"Coleta encerrada: {novas} partidas novas.")
    return novas


# ------------------------------------------------------------------ análise
def _top(cont, n, minimo=1):
    return [x for x in sorted(cont.values(), key=lambda d: -d["jogos"]) if x["jogos"] >= minimo][:n]


def analisar(db, pat, minimo_patch=3000, saida=SAIDA, log=print):
    """Gera estatisticas.json. Usa só o patch atual; se ele tiver poucas partidas, inclui o patch anterior."""
    por_versao = dict(db.execute("SELECT versao, COUNT(*) FROM partida GROUP BY versao").fetchall())
    versoes = sorted(por_versao, key=lambda v: [int(x) if x.isdigit() else 0 for x in v.split(".")], reverse=True)
    if pat and pat.curto in por_versao:
        versoes = [v for v in versoes if [int(x) for x in v.split(".") if x.isdigit()] <= [int(x) for x in pat.curto.split(".")]]
    usar, total = [], 0
    for v in versoes:
        usar.append(v); total += por_versao[v]
        if total >= minimo_patch or len(usar) >= 2:
            break
    if not usar:
        log("Nenhuma partida coletada ainda.")
        return None
    q = ",".join("?" * len(usar))
    linhas = db.execute(f"""SELECT p.partida, p.campeao, p.posicao, p.time, p.vitoria, p.estilo1, p.estilo2, p.perks,
                            p.itens, p.f1, p.f2 FROM participante p JOIN partida m ON m.id = p.partida
                            WHERE m.versao IN ({q})""", usar).fetchall()
    partidas = collections.defaultdict(list)
    for l in linhas:
        partidas[l[0]].append(l)
    posicoes = collections.defaultdict(collections.Counter)
    top = {}
    itens_info = pat.itens if pat else {}

    def campeao(cid):
        if cid not in top:
            top[cid] = {"jogos": 0, "vitorias": 0, "vs": {}, "runas": {}, "ks_vs": {}, "itens": {}, "botas": {}, "feiticos": {}}
        return top[cid]

    def soma(d, chave, vit, extra=None):
        x = d.setdefault(chave, {"jogos": 0, "vitorias": 0, **(extra or {})})
        x["jogos"] += 1; x["vitorias"] += vit

    for mid, ps in partidas.items():
        tops = {p[3]: p for p in ps if p[2] == "TOP"}
        for p in ps:
            posicoes[p[1]][p[2]] += 1
        if len(tops) != 2:
            continue
        for time_, p in tops.items():
            rival = next(o for t, o in tops.items() if t != time_)
            c = campeao(p[1]); v = p[4]
            c["jogos"] += 1; c["vitorias"] += v
            soma(c["vs"], str(rival[1]), v)
            perks = json.loads(p[7])
            if len(perks) == 9 and all(perks):
                soma(c["runas"], f"{p[5]}-{p[6]}-" + ".".join(map(str, perks)), v,
                     {"estilo1": p[5], "estilo2": p[6], "perks": perks})
                soma(c["ks_vs"].setdefault(str(rival[1]), {}), str(perks[0]), v)
            for it in set(json.loads(p[8])):
                inf = itens_info.get(it)
                if inf and inf["lendario"]:
                    soma(c["itens"], str(it), v, {"id": it})
                elif inf and inf["bota"]:
                    soma(c["botas"], str(it), v, {"id": it})
            par = sorted([p[9], p[10]])
            soma(c["feiticos"], f"{par[0]}-{par[1]}", v, {"par": par})

    saida_top = {}
    for cid, c in top.items():
        if c["jogos"] < 5:
            continue
        saida_top[str(cid)] = {
            "jogos": c["jogos"], "vitorias": c["vitorias"],
            "vs": {k: [x["jogos"], x["vitorias"]] for k, x in c["vs"].items()},
            "runas": _top(c["runas"], 6, 3),
            "ks_vs": {k: {ks: [x["jogos"], x["vitorias"]] for ks, x in d.items()} for k, d in c["ks_vs"].items()},
            "itens": _top(c["itens"], 10, 2), "botas": _top(c["botas"], 3, 2), "feiticos": _top(c["feiticos"], 3, 2),
        }
    res = {"patch": usar[0], "patches_usados": usar, "partidas": len(partidas),
           "gerado_em": time.strftime("%Y-%m-%d %H:%M"),
           "posicoes": {str(k): dict(v) for k, v in posicoes.items()}, "top": saida_top}
    with open(saida, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
    log(f"estatisticas.json gerado: {len(partidas)} partidas (patch {', '.join(usar)}), {len(saida_top)} campeões no top.")
    return res


def main():
    ap = argparse.ArgumentParser(description="Coleta partidas e gera estatísticas do top.")
    ap.add_argument("--minutos", type=int, default=60)
    ap.add_argument("--dias", type=int, default=14, help="quantos dias para trás buscar partidas")
    ap.add_argument("--elo", default="DIAMOND", choices=["MASTER", "DIAMOND", "EMERALD"])
    ap.add_argument("--servidor", default="br1")
    ap.add_argument("--so-analisar", action="store_true")
    a = ap.parse_args()
    pat = ddragon.carregar()
    print(f"Patch atual: {pat.versao if pat else 'desconhecido (sem internet?)'}")
    db = abrir_banco()
    if not a.so_analisar:
        k = chave_api()
        if not k:
            sys.exit("Falta a chave da API. Crie o arquivo chave.txt com a sua chave de https://developer.riotgames.com")
        try:
            coletar(Riot(k, a.servidor), db, pat, a.minutos, a.dias, a.elo)
        except KeyboardInterrupt:
            print("Interrompido. Gerando estatísticas com o que já foi coletado…")
            db.commit()
    analisar(db, pat)


if __name__ == "__main__":
    main()
