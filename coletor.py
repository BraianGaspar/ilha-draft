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
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import dados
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
SERVIDORES = "br1,kr,euw1"   # br1 e na1 dividem o mesmo limite (americas); kr e euw1 têm limites próprios


class ChaveInvalida(Exception):
    pass


def chave_api():
    k = os.environ.get("RIOT_API_KEY", "").strip()
    f = os.path.join(AQUI, "chave.txt")
    if not k and os.path.isfile(f):
        k = open(f, encoding="utf-8").read().strip()
    return k


def salvar_chave(k):
    """Grava a chave no chave.txt, ao lado do programa (o arquivo está no .gitignore)."""
    with open(os.path.join(AQUI, "chave.txt"), "w", encoding="utf-8") as f:
        f.write(k.strip())


# ------------------------------------------------------------------ API
class Limitador:
    """Respeita os limites da chave: 20 por segundo e 100 a cada 2 minutos. Os limites da Riot valem por
    servidor (br1, kr…) e por região (americas, asia…), então existe um limitador para cada host,
    dividido entre as threads que usam esse host."""
    def __init__(self, janelas=((20, 1), (100, 120))):
        self.janelas = janelas
        self.hist = collections.deque()
        self.trava = threading.Lock()

    def esperar(self):
        while True:
            with self.trava:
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


_LIMITES, _TRAVA = {}, threading.Lock()


def limitador(host):
    with _TRAVA:
        if host not in _LIMITES:
            _LIMITES[host] = Limitador()
        return _LIMITES[host]


class Riot:
    def __init__(self, chave, plataforma="br1"):
        self.chave, self.plat = chave, plataforma
        self.reg = REGIAO.get(plataforma, "americas")

    def get(self, host, caminho, params=None):
        url = f"https://{host}.api.riotgames.com{caminho}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        for tentativa in range(5):
            limitador(host).esperar()
            req = urllib.request.Request(url, headers={"X-Riot-Token": self.chave, **ddragon.CLIENTE})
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
                    raise ChaveInvalida()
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

    def linha_do_tempo(self, mid):
        """Minuto a minuto da partida: CS, ouro, mortes, compras e habilidades (uma requisição a mais)."""
        return self.get(self.reg, f"/lol/match/v5/matches/{mid}/timeline")

    def minhas_partidas(self, puuid, n=30):
        """Últimas ranqueadas do jogador (solo e flex)."""
        return self.get(self.reg, f"/lol/match/v5/matches/by-puuid/{puuid}/ids", {"type": "ranked", "count": n}) or []


# ------------------------------------------------------------------ chave da API
PORTAL = "https://developer.riotgames.com/"
_PADRAO_CHAVE = r"RGAPI-[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"


def chave_valida(chave, plataforma="br1"):
    """Testa a chave numa chamada leve (status do servidor)."""
    req = urllib.request.Request(f"https://{plataforma}.api.riotgames.com/lol/status/v4/platform-data",
                                 headers={"X-Riot-Token": chave, **ddragon.CLIENTE})
    try:
        with urllib.request.urlopen(req, timeout=15):
            return True
    except urllib.error.HTTPError as e:
        return e.code not in (401, 403)
    except urllib.error.URLError:
        return True  # sem internet agora: não dá para saber, segue em frente


def _abrir_portal():
    """Abre o portal da Riot no Microsoft Edge (onde você já está logado); se não der, no navegador padrão."""
    import webbrowser
    if os.name == "nt":
        try:
            os.startfile("microsoft-edge:" + PORTAL)
            return
        except Exception:
            pass
    webbrowser.open(PORTAL)


def _area_de_transferencia():
    try:
        import tkinter
        t = tkinter.Tk(); t.withdraw()
        try:
            return t.clipboard_get()
        finally:
            t.destroy()
    except Exception:
        return ""


def pedir_chave_nova(plataforma="br1", espera=300):
    """Abre o portal, espera você copiar a chave (Ctrl+C) e salva no chave.txt sozinho."""
    import re
    print()
    print("A chave da API está faltando ou venceu (a de desenvolvimento dura 24 h).")
    print("Abrindo o portal da Riot no Edge. Lá:")
    print("  1. Marque o captcha e clique em 'Regenerate API Key' (se a chave estiver vencida).")
    print("  2. Clique no botão de copiar ao lado da chave.")
    print("O programa detecta a chave copiada sozinho. Também dá para colar aqui e apertar Enter.\n")
    _abrir_portal()
    antes = _area_de_transferencia()
    fim = time.time() + espera
    while time.time() < fim:
        txt = _area_de_transferencia()
        m = re.search(_PADRAO_CHAVE, txt or "")
        if m and (txt != antes or chave_valida(m.group(0), plataforma)):
            k = m.group(0)
            if chave_valida(k, plataforma):
                salvar_chave(k)
                print("Chave nova detectada, testada e salva no chave.txt.")
                return k
            antes = txt
            print("A chave copiada foi recusada pela Riot. Gere outra e copie de novo.")
        if os.name == "nt":
            import msvcrt
            if msvcrt.kbhit():
                linha = input().strip()
                m = re.search(_PADRAO_CHAVE, linha)
                if m and chave_valida(m.group(0), plataforma):
                    salvar_chave(m.group(0))
                    print("Chave salva no chave.txt.")
                    return m.group(0)
                print("Isso não parece uma chave válida (começa com RGAPI-).")
        time.sleep(1)
    sys.exit("Tempo esgotado esperando a chave. Rode de novo quando tiver a chave em mãos.")


# ------------------------------------------------------------------ banco
def abrir_banco(caminho=BANCO):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    db = sqlite3.connect(caminho, timeout=60)   # várias threads (um servidor cada) gravam no mesmo banco
    try:
        db.execute("PRAGMA journal_mode=WAL")   # ler (a análise) não trava quem está gravando
    except sqlite3.OperationalError:
        pass
    db.executescript("""
    CREATE TABLE IF NOT EXISTS partida (id TEXT PRIMARY KEY, versao TEXT, inicio INTEGER);
    CREATE TABLE IF NOT EXISTS participante (
        partida TEXT, campeao INTEGER, posicao TEXT, time INTEGER, vitoria INTEGER,
        estilo1 INTEGER, estilo2 INTEGER, perks TEXT, itens TEXT, f1 INTEGER, f2 INTEGER);
    CREATE INDEX IF NOT EXISTS ix_part ON participante(partida);
    CREATE TABLE IF NOT EXISTS jogador (puuid TEXT PRIMARY KEY, visto INTEGER);
    CREATE TABLE IF NOT EXISTS linha (
        partida TEXT, campeao INTEGER, meu INTEGER, rival INTEGER, posicao TEXT, vitoria INTEGER, versao TEXT,
        inicio INTEGER, duracao INTEGER, fila INTEGER, k INTEGER, d INTEGER, a INTEGER, cs INTEGER,
        cs10 INTEGER, cs14 INTEGER, ouro10 INTEGER, ouro14 INTEGER, dif10 INTEGER, dif14 INTEGER,
        mortes14 INTEGER, abates14 INTEGER, t_lend1 INTEGER, itens TEXT, skills TEXT, ordem TEXT,
        PRIMARY KEY (partida, campeao, meu));
    CREATE TABLE IF NOT EXISTS pdl (quando INTEGER, fila TEXT, tier TEXT, divisao TEXT, pdl INTEGER,
        vitorias INTEGER, derrotas INTEGER);
    """)
    # bancos de versões anteriores: colunas novas (curva minuto a minuto; dono = de qual conta sua é a linha)
    cols = {r[1] for r in db.execute("PRAGMA table_info(linha)")}
    pdl_cols = {r[1] for r in db.execute("PRAGMA table_info(pdl)")}
    for tabela, col, tem in (("linha", "curva", cols), ("linha", "dono", cols), ("pdl", "dono", pdl_cols)):
        if col not in tem:
            try:
                db.execute(f"ALTER TABLE {tabela} ADD COLUMN {col} TEXT")
            except sqlite3.OperationalError:   # outra thread criou a coluna no mesmo instante
                pass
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


def ordem_habilidades(seq):
    """'QWEQQRQ…' -> a ordem em que Q, W e E chegam no máximo (ex.: 'QEW'). None com poucos níveis."""
    if len(seq) < 9:
        return None
    pontos, maximo = collections.Counter(), {}
    for n, h in enumerate(seq):
        pontos[h] += 1
        if h in "QWE" and pontos[h] == 5 and h not in maximo:
            maximo[h] = n
    return "".join(sorted("QWE", key=lambda h: (maximo.get(h, 99), -pontos[h])))


def _resumo(m, tl, i, rival_i, pat):
    """Resumo da partida de um participante (índice i) contra o rival de lane (rival_i), pela linha do tempo."""
    info = m["info"]
    ps = info["participants"]
    p = ps[i]
    pid = p.get("participantId", i + 1)
    rid = ps[rival_i].get("participantId", rival_i + 1) if rival_i is not None else None
    frames = ((tl or {}).get("info") or {}).get("frames") or []

    def quadro(minuto, quem):
        if quem is None or len(frames) <= minuto:
            return None
        return (frames[minuto].get("participantFrames") or {}).get(str(quem))

    def cs(q):
        return (q.get("minionsKilled", 0) + q.get("jungleMinionsKilled", 0)) if q else None

    out = {"curva": None}
    if frames:
        # minuto a minuto até os 20: CS, ouro e nível seus e do rival (gráfico da revisão e picos de força)
        curva = {"cs": [], "ouro": [], "nivel": [], "ouro_rv": [], "nivel_rv": []}
        for mnt in range(min(len(frames), 21)):
            eu, ele = quadro(mnt, pid), quadro(mnt, rid)
            curva["cs"].append(cs(eu) or 0)
            curva["ouro"].append((eu or {}).get("totalGold", 0))
            curva["nivel"].append((eu or {}).get("level", 1))
            curva["ouro_rv"].append(ele.get("totalGold", 0) if ele else None)
            curva["nivel_rv"].append(ele.get("level", 1) if ele else None)
        out["curva"] = curva
    for mnt in (10, 14):
        eu, ele = quadro(mnt, pid), quadro(mnt, rid)
        out[f"cs{mnt}"] = cs(eu)
        out[f"ouro{mnt}"] = eu.get("totalGold") if eu else None
        out[f"dif{mnt}"] = (eu.get("totalGold", 0) - ele.get("totalGold", 0)) if eu and ele else None
    mortes = abates = 0
    itens, skills = [], ""
    itinfo = pat.itens if pat else {}
    for f in frames:
        for ev in f.get("events") or []:
            t = ev.get("type")
            if t == "CHAMPION_KILL" and ev.get("timestamp", 0) < 14 * 60000:
                mortes += ev.get("victimId") == pid
                abates += ev.get("killerId") == pid
            elif ev.get("participantId") != pid:
                continue
            elif t == "ITEM_PURCHASED":
                x = itinfo.get(ev.get("itemId"))
                if x and (x["lendario"] or x["bota"]) and ev["itemId"] not in [a for a, _ in itens]:
                    itens.append([ev["itemId"], ev.get("timestamp", 0) // 1000])
            elif t == "ITEM_UNDO" and not ev.get("afterId"):
                ultimo = next((k for k in range(len(itens) - 1, -1, -1) if itens[k][0] == ev.get("beforeId")), None)
                if ultimo is not None:
                    itens.pop(ultimo)
            elif t == "SKILL_LEVEL_UP" and ev.get("levelUpType", "NORMAL") == "NORMAL" and 1 <= ev.get("skillSlot", 0) <= 4:
                skills += "QWER"[ev["skillSlot"] - 1]
    if not frames:
        mortes = abates = None
    lend1 = next((t for a, t in itens if itinfo[a]["lendario"]), None)
    out.update(mortes14=mortes, abates14=abates, t_lend1=lend1, itens=itens[:6], skills=skills[:18],
               ordem=ordem_habilidades(skills[:18]))
    return out


def salvar_linha(db, m, tl, pat, puuid=None):
    """Guarda o resumo da linha do tempo: dos dois tops (puuid=None) ou só do jogador dono do puuid (meu=1)."""
    info = (m or {}).get("info") or {}
    ps = info.get("participants") or []
    if len(ps) != 10:
        return 0
    mid = m["metadata"]["matchId"]
    if puuid:
        alvos = [k for k, p in enumerate(ps) if p.get("puuid") == puuid]
    else:
        alvos = [k for k, p in enumerate(ps) if p.get("teamPosition") == "TOP"]
    n = 0
    for k in alvos:
        p = ps[k]
        rv = next((j for j, o in enumerate(ps) if o.get("teamId") != p.get("teamId")
                   and o.get("teamPosition") == p.get("teamPosition") and p.get("teamPosition")), None)
        r = _resumo(m, tl, k, rv, pat)
        db.execute(f"INSERT OR REPLACE INTO linha ({', '.join(_COLS_LINHA)}) VALUES ({','.join('?' * len(_COLS_LINHA))})",
                   (mid, p["championId"], int(bool(puuid)), ps[rv]["championId"] if rv is not None else None,
                    p.get("teamPosition") or "", int(bool(p.get("win"))), ddragon.curto(info.get("gameVersion", "")),
                    info.get("gameStartTimestamp", 0) // 1000, info.get("gameDuration", 0), info.get("queueId"),
                    p.get("kills", 0), p.get("deaths", 0), p.get("assists", 0),
                    p.get("totalMinionsKilled", 0) + p.get("neutralMinionsKilled", 0),
                    r["cs10"], r["cs14"], r["ouro10"], r["ouro14"], r["dif10"], r["dif14"], r["mortes14"],
                    r["abates14"], r["t_lend1"], json.dumps(r["itens"]), r["skills"], r["ordem"],
                    json.dumps(r["curva"]) if r["curva"] else None, puuid))
        n += 1
    return n


MEU = os.path.join(PASTA, "meu.json")   # fora do git: a sua conta


def _meu():
    try:
        return json.load(open(MEU, encoding="utf-8")) or {}
    except Exception:
        return {}


def _gravar_meu(d):
    os.makedirs(PASTA, exist_ok=True)
    _gravar_json(MEU, d)


def riot_id_config():
    """O seu Riot ID (nome#tag), que o IlhaDraft grava em dados_coletados/meu.json quando o client está aberto."""
    return _meu().get("riot_id") or None


def salvar_riot_id(riot_id):
    """Grava o Riot ID; se a conta mudou, o puuid antigo vai embora e o coletor busca o novo. Devolve True se mudou."""
    if riot_id and riot_id != riot_id_config():
        _gravar_meu({"riot_id": riot_id})
        return True
    return False


def puuid_config():
    """O seu puuid do jeito que a sua chave da API entende (o do client não serve)."""
    return _meu().get("puuid") or None


def salvar_puuid(puuid):
    _gravar_meu(dict(_meu(), puuid=puuid))


PEDIDO = os.path.join(PASTA, "sincronizar.txt")


def pedir_sincronia():
    """O app chama quando uma partida sua acaba: o coletor busca ela assim que a Riot liberar."""
    os.makedirs(PASTA, exist_ok=True)
    with open(PEDIDO, "w", encoding="utf-8") as f:
        f.write(str(time.time()))


def _quando_pedido():
    try:
        return os.path.getmtime(PEDIDO)
    except OSError:
        return 0


def achar_puuid(riot):
    """Acha o seu puuid pelo Riot ID (account-v1) e guarda. Devolve None se não tem Riot ID ainda."""
    if puuid_config():
        return puuid_config()
    rid = riot_id_config()
    if not rid or "#" not in rid:
        return None
    from urllib.parse import quote
    nome, tag = rid.rsplit("#", 1)
    d = riot.get(riot.reg, f"/riot/account/v1/accounts/by-riot-id/{quote(nome)}/{quote(tag)}") or {}
    if d.get("puuid") and riot_id_config() == rid:   # se trocou de conta no meio, não grava o puuid da anterior
        _gravar_meu({"riot_id": rid, "puuid": d["puuid"]})
    return d.get("puuid")


def sincronizar_meu(riot, db, pat, puuid, n=30, log=print):
    """Baixa as suas últimas ranqueadas (com a linha do tempo) para o histórico pessoal e a revisão pós-jogo,
    e anota o seu elo e PdL (league-v4) para o progresso até o Mestre."""
    if not puuid:
        return 0
    for e in riot.get(riot.plat, f"/lol/league/v4/entries/by-puuid/{puuid}") or []:
        if e.get("queueType") in ("RANKED_SOLO_5x5", "RANKED_FLEX_SR"):
            ult = db.execute("SELECT tier, divisao, pdl, vitorias, derrotas FROM pdl WHERE fila=? AND dono=? "
                             "ORDER BY quando DESC LIMIT 1", (e["queueType"], puuid)).fetchone()
            novo = (e.get("tier"), e.get("rank"), e.get("leaguePoints"), e.get("wins"), e.get("losses"))
            if ult != novo:
                db.execute("INSERT INTO pdl (quando, fila, tier, divisao, pdl, vitorias, derrotas, dono) VALUES (?,?,?,?,?,?,?,?)",
                           (int(time.time()), e["queueType"], *novo, puuid))
                db.commit()
    ja = {r[0] for r in db.execute("SELECT partida FROM linha WHERE meu=1 AND dono=?", (puuid,))}
    novas = 0
    for mid in riot.minhas_partidas(puuid, n):
        if mid in ja:
            continue
        m = riot.partida(mid)
        if not m or ((m.get("info") or {}).get("gameDuration", 0) < 300):
            continue
        tl = riot.linha_do_tempo(mid)
        salvar_partida(db, m)            # se for solo de Diamante+, entra também na base geral
        novas += salvar_linha(db, m, tl, pat, puuid)
        db.commit()
    db.commit()
    if novas:
        log(f"Seu histórico: {novas} partidas novas.")
    return novas


# ------------------------------------------------------------------ coleta
def processo_vivo(pid):
    """O processo ainda está rodando? (Windows, sem precisar de permissão especial.)"""
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        cod = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(cod))
        return cod.value == 259                      # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


def coletar(riot, db, pat, minutos=60, dias=14, elo="DIAMOND", log=print, continuar=lambda: True, tl_frac=0.3):
    """Baixa partidas de Diamante+ de um servidor. Busca a linha do tempo de todas as partidas com
    um campeão da sua pool no top e de uma parte (tl_frac) das outras."""
    fim = time.time() + minutos * 60
    pool = {pat.id(c) for c in dados.POOL} if pat else set()
    log("Buscando a lista de jogadores…")
    jogadores = riot.jogadores(elo)
    random.shuffle(jogadores)
    quanto = "enquanto o IlhaDraft estiver aberto" if minutos > 10000 else f"por {minutos:.0f} min"
    log(f"{len(jogadores)} jogadores encontrados. Coletando partidas do patch {pat.curto if pat else '?'} {quanto}…")
    desde = time.time() - dias * 86400
    vistos = {r[0] for r in db.execute("SELECT id FROM partida")}
    novas = 0
    for puuid in jogadores:
        if time.time() > fim or not continuar():
            break
        r = db.execute("SELECT visto FROM jogador WHERE puuid=?", (puuid,)).fetchone()
        if r and time.time() - r[0] < 12 * 3600:
            continue
        ids = riot.partidas_de(puuid, desde)
        db.execute("INSERT OR REPLACE INTO jogador VALUES (?,?)", (puuid, int(time.time())))
        db.commit()   # nunca segura a trava do banco enquanto espera a rede (as outras threads gravam também)
        for mid in ids:
            if time.time() > fim or not continuar():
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
                db.commit()
                novas += 1
                tops = {p.get("championId") for p in m["info"]["participants"] if p.get("teamPosition") == "TOP"}
                if tops & pool or random.random() < tl_frac:
                    tl = riot.linha_do_tempo(mid)
                    if tl:
                        salvar_linha(db, m, tl, pat)
                        db.commit()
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
            top[cid] = {"jogos": 0, "vitorias": 0, "vs": {}, "runas": {}, "ks_vs": {}, "itens": {}, "itens_vs": {},
                        "botas": {}, "feiticos": {}, "pares": {}, "itens_ks": {}}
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
            lend = []
            for it in set(json.loads(p[8])):
                inf = itens_info.get(it)
                if inf and inf["lendario"]:
                    lend.append(it)
                    soma(c["itens"], str(it), v, {"id": it})
                    soma(c["itens_vs"].setdefault(str(rival[1]), {}), str(it), v)
                    if len(perks) == 9 and perks[0]:
                        soma(c["itens_ks"].setdefault(str(perks[0]), {}), str(it), v)
                elif inf and inf["bota"]:
                    soma(c["botas"], str(it), v, {"id": it})
            # itens feitos juntos na mesma partida (sinergia)
            lend.sort()
            for a_ in range(len(lend)):
                for b_ in range(a_ + 1, len(lend)):
                    soma(c["pares"], f"{lend[a_]}-{lend[b_]}", v)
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
            "itens": _top(c["itens"], 25, 2), "botas": _top(c["botas"], 4, 2), "feiticos": _top(c["feiticos"], 3, 2),
            # itens contra cada rival (só matchups com 10+ jogos e itens que aparecem em 3+)
            "itens_vs": {r: {i: [x["jogos"], x["vitorias"]] for i, x in d.items() if x["jogos"] >= 3}
                         for r, d in c["itens_vs"].items() if c["vs"][r]["jogos"] >= 10},
            # pares de itens lendários feitos na mesma partida e itens por runa principal (3+ jogos)
            "pares": {k: [x["jogos"], x["vitorias"]] for k, x in c["pares"].items() if x["jogos"] >= 3},
            "itens_ks": {ks: {i: [x["jogos"], x["vitorias"]] for i, x in d.items() if x["jogos"] >= 3}
                         for ks, d in c["itens_ks"].items()},
        }
    _analisar_linhas(db, usar, saida_top, itens_info)
    res = {"patch": usar[0], "patches_usados": usar, "partidas": len(partidas),
           "gerado_em": time.strftime("%Y-%m-%d %H:%M"),
           "posicoes": {str(k): dict(v) for k, v in posicoes.items()}, "top": saida_top,
           "meu": analisar_meu(db)}
    _gravar_json(saida, res)
    log(f"estatisticas.json gerado: {len(partidas)} partidas (patch {', '.join(usar)}), {len(saida_top)} campeões no top.")
    return res


def _gravar_json(caminho, dado):
    """Grava num arquivo ao lado e troca de uma vez: o app nunca lê um arquivo pela metade."""
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dado, f, ensure_ascii=False)
    for tentativa in range(20):
        try:
            os.replace(tmp, caminho)
            return
        except PermissionError:      # no Windows, falha se o app estiver lendo o arquivo nesse instante
            time.sleep(0.25)
    with open(caminho, "w", encoding="utf-8") as f:   # último recurso: grava por cima
        json.dump(dado, f, ensure_ascii=False)


def atualizar_meu(db, saida=SAIDA, puuid=None):
    """Troca só a parte do seu histórico no estatisticas.json, sem refazer a análise toda (leva menos de um segundo).
    Devolve True se mudou alguma coisa."""
    try:
        res = json.load(open(saida, encoding="utf-8"))
    except Exception:
        return False             # ainda não tem análise: a primeira já inclui o seu histórico
    meu = analisar_meu(db, puuid)
    if res.get("meu") == json.loads(json.dumps(meu)):
        return False
    res["meu"] = meu
    _gravar_json(saida, res)
    return True


_COLS_LINHA = ("partida", "campeao", "meu", "rival", "posicao", "vitoria", "versao", "inicio", "duracao", "fila",
               "k", "d", "a", "cs", "cs10", "cs14", "ouro10", "ouro14", "dif10", "dif14", "mortes14", "abates14",
               "t_lend1", "itens", "skills", "ordem", "curva", "dono")


def _linhas(db, onde, args=()):
    out = []
    for r in db.execute(f"SELECT {', '.join(_COLS_LINHA)} FROM linha WHERE {onde}", args):
        d = dict(zip(_COLS_LINHA, r))
        d["itens"] = json.loads(d["itens"] or "[]")
        d["curva"] = json.loads(d["curva"]) if d.get("curva") else None
        out.append(d)
    return out


def _mediana(v):
    v = [x for x in v if x is not None]
    return round(statistics.median(v), 1) if v else None


def _media(v):
    v = [x for x in v if x is not None]
    return round(sum(v) / len(v), 2) if v else None


def _analisar_linhas(db, usar, saida_top, itens_info):
    """Com a linha do tempo dos tops: primeiro item, ordem dos 3 primeiros, ordem de habilidades e as
    referências do elo (CS aos 10 e 14, mortes antes dos 14, quando sai o primeiro item)."""
    q = ",".join("?" * len(usar))
    por = collections.defaultdict(list)
    for d in _linhas(db, f"meu=0 AND posicao='TOP' AND versao IN ({q})", usar):
        por[str(d["campeao"])].append(d)
    for cid, ls in por.items():
        if cid not in saida_top:
            continue
        prim, seq, hab, prim_vs = {}, {}, {}, {}

        def soma(dic, chave, v, extra=None):
            x = dic.setdefault(chave, {"jogos": 0, "vitorias": 0, **(extra or {})})
            x["jogos"] += 1; x["vitorias"] += v

        for d in ls:
            v = d["vitoria"]
            lend = [a for a, _ in d["itens"] if (itens_info.get(a) or {}).get("lendario")]
            if lend:
                soma(prim, lend[0], v, {"id": lend[0]})
                if d["rival"]:
                    x = prim_vs.setdefault(str(d["rival"]), {}).setdefault(str(lend[0]), [0, 0])
                    x[0] += 1; x[1] += v
            tres = [a for a, _ in d["itens"]][:3]
            if len(tres) == 3:
                soma(seq, ">".join(map(str, tres)), v, {"ids": tres})
            if d["ordem"]:
                soma(hab, d["ordem"], v, {"ordem": d["ordem"]})
        # curva do elo (mediana por minuto) e, por matchup, a diferença média de ouro e de nível minuto a minuto
        curvas = [d["curva"] for d in ls if d.get("curva")]
        ref_curva = None
        if len(curvas) >= 10:
            n = min(21, max(len(c["cs"]) for c in curvas))
            ref_curva = {k: [_mediana(c[k][m] for c in curvas if len(c[k]) > m) for m in range(n)] for k in ("cs", "ouro")}
        por_rv = collections.defaultdict(list)
        for d in ls:
            if d.get("curva") and d["rival"]:
                por_rv[str(d["rival"])].append(d)
        curva_vs = {}
        for r, ds in por_rv.items():
            if len(ds) < 5:
                continue
            dif, niv = [], []
            for m in range(21):
                ok = [c["curva"] for c in ds if len(c["curva"]["ouro"]) > m and c["curva"]["ouro_rv"][m] is not None]
                if len(ok) < 5:
                    break
                dif.append(round(sum(c["ouro"][m] - c["ouro_rv"][m] for c in ok) / len(ok)))
                niv.append(round(sum(c["nivel"][m] - c["nivel_rv"][m] for c in ok) / len(ok), 2))
            if dif:
                curva_vs[r] = {"jogos": len(ds), "vitorias": sum(d["vitoria"] for d in ds), "ouro": dif, "nivel": niv}
        saida_top[cid]["linha"] = {
            "jogos": len(ls), "curva": ref_curva, "curva_vs": curva_vs,
            "primeiro": _top(prim, 5, 2), "seq": _top(seq, 5, 2), "skills": _top(hab, 3, 2),
            "primeiro_vs": {r: {i: x for i, x in dd.items() if x[0] >= 2} for r, dd in prim_vs.items()},
            "ref": {"cs10": _mediana(d["cs10"] for d in ls), "cs14": _mediana(d["cs14"] for d in ls),
                    "mortes14": _media(d["mortes14"] for d in ls), "t_lend1": _mediana(d["t_lend1"] for d in ls),
                    "jogos": len(ls)},
        }


def analisar_meu(db, puuid=None):
    """Seu histórico (todas as filas ranqueadas e patches) da conta logada: últimas partidas, winrate por campeão
    e matchup, vitórias e derrotas por semana e o histórico de PdL."""
    puuid = puuid or puuid_config()
    if not puuid:
        return None
    ls = _linhas(db, "meu=1 AND dono=?", (puuid,))
    if not ls and not db.execute("SELECT 1 FROM pdl WHERE dono=? LIMIT 1", (puuid,)).fetchone():
        return None
    ls.sort(key=lambda d: -d["inicio"])
    camp, vs = {}, {}
    for d in ls:
        x = camp.setdefault(str(d["campeao"]), [0, 0]); x[0] += 1; x[1] += d["vitoria"]
        if d["posicao"] == "TOP" and d["rival"]:
            y = vs.setdefault(str(d["campeao"]), {}).setdefault(str(d["rival"]), [0, 0]); y[0] += 1; y[1] += d["vitoria"]
    campos = ("partida", "campeao", "rival", "posicao", "vitoria", "inicio", "duracao", "fila", "k", "d", "a", "cs",
              "cs10", "cs14", "dif10", "dif14", "mortes14", "t_lend1", "itens", "ordem", "versao", "curva", "skills")
    # vitórias e derrotas por semana na solo/duo e o caminho do PdL
    semanas = {}
    for d in ls:
        if d["fila"] == 420:
            sem = time.strftime("%G-%V", time.localtime(d["inicio"]))
            x = semanas.setdefault(sem, [0, 0]); x[d["vitoria"] == 0] += 1
    pdl = [dict(zip(("quando", "tier", "divisao", "pdl", "vitorias", "derrotas"), r)) for r in db.execute(
        "SELECT quando, tier, divisao, pdl, vitorias, derrotas FROM pdl WHERE fila='RANKED_SOLO_5x5' AND dono=? "
        "ORDER BY quando", (puuid,))]
    solo = {}
    for d in ls:
        if d["fila"] == 420:
            x = solo.setdefault(str(d["campeao"]), [0, 0]); x[0] += 1; x[1] += d["vitoria"]
    return {"jogos": len(ls), "vitorias": sum(d["vitoria"] for d in ls), "campeoes": camp, "vs": vs, "solo": solo,
            "semanas": dict(sorted(semanas.items())[-8:]), "pdl": pdl[-60:],
            "recentes": [{k: d[k] for k in campos} for d in ls[:20]]}


def main():
    ap = argparse.ArgumentParser(description="Coleta partidas e gera estatísticas do top.")
    ap.add_argument("--minutos", type=int, default=60)
    ap.add_argument("--dias", type=int, default=14, help="quantos dias para trás buscar partidas")
    ap.add_argument("--elo", default="DIAMOND", choices=["MASTER", "DIAMOND", "EMERALD"])
    ap.add_argument("--servidor", default="br1", help="o seu servidor (o da chave e do seu histórico)")
    ap.add_argument("--servidores", default="", help=f"servidores de onde baixar partidas, separados por vírgula "
                                                     f"(padrão: o --servidor; o IlhaDraft usa {SERVIDORES})")
    ap.add_argument("--meu", default="", help="seu puuid da API (o IlhaDraft grava o seu Riot ID em dados_coletados/meu.json e o puuid é achado sozinho)")
    ap.add_argument("--linha-do-tempo", type=float, default=0.3, metavar="FRAÇÃO",
                    help="parte das partidas (fora da sua pool) que também baixa a linha do tempo")
    ap.add_argument("--so-analisar", action="store_true")
    ap.add_argument("--nova-chave", action="store_true", help="abre o portal da Riot para pegar uma chave nova")
    ap.add_argument("--analisar-a-cada", type=int, default=0, metavar="MIN",
                    help="gera estatisticas.json a cada MIN minutos durante a coleta (o IlhaDraft pega sozinho)")
    ap.add_argument("--pai", type=int, default=0, metavar="PID",
                    help="para sozinho quando esse processo (o IlhaDraft) fechar")
    ap.add_argument("--sem-portal", action="store_true",
                    help="se a chave falhar, só encerra (não abre o portal nem espera digitar)")
    ap.add_argument("--pausar", action="store_true", help="espera Enter no fim (usado quando o IlhaDraft abre o coletor)")
    a = ap.parse_args()
    if not sys.stdout.isatty():
        # rodando escondido pelo app, com a saída num arquivo: escreve linha a linha e em UTF-8
        # (no .exe as variáveis PYTHONUNBUFFERED/PYTHONIOENCODING são ignoradas)
        try:
            sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
        except Exception:
            pass
    try:
        _rodar(a)
    finally:
        if a.pausar:
            print("\nPronto! O IlhaDraft já está usando os dados novos. Aperte Enter para fechar esta janela.")
            try:
                input()
            except EOFError:
                pass


def _rodar(a):
    pat = ddragon.carregar()
    print(f"Patch atual: {pat.versao if pat else 'desconhecido (sem internet?)'}")
    db = abrir_banco()
    if not a.so_analisar:
        k = chave_api()
        if a.nova_chave or not k or not chave_valida(k, a.servidor):
            if a.sem_portal:
                print("Chave ausente ou recusada: encerrando.")
                return
            k = pedir_chave_nova(a.servidor)
        vivo = (lambda: processo_vivo(a.pai)) if a.pai else (lambda: True)
        parar = threading.Event()
        continuar = lambda: vivo() and not parar.is_set()
        fim = time.time() + a.minutos * 60
        recusada = []

        def servidor(plat):
            """Uma thread por servidor: cada um tem o próprio limite na API da Riot."""
            dbt = abrir_banco()
            fala = lambda m: print(f"[{plat}] {m}")
            while continuar() and time.time() < fim:
                novas = 1
                try:
                    novas = coletar(Riot(k, plat), dbt, pat, (fim - time.time()) / 60, a.dias, a.elo, log=fala,
                                    continuar=lambda: continuar() and time.time() < fim, tl_frac=a.linha_do_tempo)
                except ChaveInvalida:
                    recusada.append(plat); parar.set()
                except Exception as e:      # erro de rede ou resposta estranha: tenta de novo depois
                    fala(f"erro: {e}"); parar.wait(30)
                # todo mundo já visto nas últimas 12 h: espera antes de pedir a lista de novo
                parar.wait(600 if not novas else 5)
            dbt.commit(); dbt.close()

        servs = [x.strip() for x in (a.servidores or a.servidor).split(",") if x.strip() in REGIAO]
        ts = [threading.Thread(target=servidor, args=(x,), daemon=True) for x in servs]
        for t in ts:
            t.start()
        print(f"Baixando de {', '.join(servs)}.")
        conta = lambda: a.meu or riot_id_config() or puuid_config()
        agora = time.time()
        ultima_conta, pedido = conta(), _quando_pedido()
        prox_meu, prox_analise, tentativas = agora, agora, []
        try:
            while continuar() and time.time() < fim and any(t.is_alive() for t in ts):
                agora = time.time()
                if conta() != ultima_conta:      # entrou numa conta (ou trocou de conta): baixa o histórico já
                    ultima_conta, prox_meu = conta(), agora
                if _quando_pedido() != pedido:   # uma partida sua acabou: a Riot leva uns minutos pra liberar
                    pedido = _quando_pedido()
                    tentativas = [agora + s for s in (20, 60, 120, 240, 420, 600)]
                if tentativas and agora >= tentativas[0]:
                    tentativas.pop(0); prox_meu = agora
                if agora >= prox_meu:
                    try:
                        r = Riot(k, a.servidor)
                        p = a.meu or achar_puuid(r)
                        if sincronizar_meu(r, db, pat, p):
                            tentativas = []      # a partida chegou
                        if atualizar_meu(db, puuid=p):
                            print("Seu histórico atualizado.")
                    except ChaveInvalida:
                        recusada.append(a.servidor); parar.set(); break
                    except Exception as e:
                        print(f"Seu histórico: erro ({e}).")
                    prox_meu = time.time() + 180
                if agora >= prox_analise:
                    if a.analisar_a_cada > 0:
                        try:
                            analisar(db, pat)   # parcial: o app já usa enquanto a coleta continua
                        except Exception as e:  # uma análise que falha não pode derrubar a coleta
                            print(f"Análise: erro ({e}). Tento de novo na próxima.")
                        prox_analise = time.time() + a.analisar_a_cada * 60
                    else:
                        prox_analise = fim + 1
                parar.wait(2)
        except KeyboardInterrupt:
            print("Interrompido. Gerando estatísticas com o que já foi coletado…")
        parar.set()
        for t in ts:
            t.join(timeout=40)
        if recusada:
            print("A Riot recusou a chave: encerrando.")
    analisar(db, pat)


if __name__ == "__main__":
    main()
