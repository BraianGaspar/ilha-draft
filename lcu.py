# -*- coding: utf-8 -*-
"""Conexão com a API local do client do League of Legends (LCU).
Só lê a seleção de campeões e, quando você clica, grava a página de runas e os feitiços.
"""
import base64
import json
import os
import re
import ssl
import subprocess
import urllib.error
import urllib.request

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE  # o client usa certificado próprio, só em 127.0.0.1

PASTAS_PADRAO = [
    r"C:\Riot Games\League of Legends",
    r"D:\Riot Games\League of Legends",
    r"E:\Riot Games\League of Legends",
    r"C:\Program Files\Riot Games\League of Legends",
    r"C:\Program Files (x86)\Riot Games\League of Legends",
]


class LCU:
    def __init__(self, pasta_extra=""):
        self.pasta_extra = pasta_extra
        self.porta = None
        self.auth = None

    # ---------------------------------------------------------- conexão
    def _do_processo(self):
        if os.name != "nt":
            return None
        cmd = ["powershell", "-NoProfile", "-Command",
               "Get-CimInstance Win32_Process -Filter \"name='LeagueClientUx.exe'\" | "
               "Select-Object -ExpandProperty CommandLine"]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=10,
                                 creationflags=0x08000000).stdout
        except Exception:
            return None
        p = re.search(r"--app-port=(\d+)", out or "")
        t = re.search(r"--remoting-auth-token=([\w-]+)", out or "")
        if p and t:
            return p.group(1), t.group(1)
        return None

    def _do_lockfile(self):
        pastas = ([self.pasta_extra] if self.pasta_extra else []) + PASTAS_PADRAO
        for pasta in pastas:
            f = os.path.join(pasta, "lockfile")
            if os.path.isfile(f):
                try:
                    partes = open(f, encoding="utf-8").read().strip().split(":")
                    return partes[2], partes[3]
                except Exception:
                    pass
        return None

    def conectar(self):
        cred = self._do_lockfile() or self._do_processo()
        if not cred:
            self.porta = None
            return False
        self.porta = cred[0]
        self.auth = "Basic " + base64.b64encode(f"riot:{cred[1]}".encode()).decode()
        try:
            self.get("/lol-summoner/v1/current-summoner")
            return True
        except Exception:
            self.porta = None
            return False

    @property
    def conectado(self):
        return self.porta is not None

    # ---------------------------------------------------------- HTTP
    def req(self, metodo, caminho, corpo=None):
        url = f"https://127.0.0.1:{self.porta}{caminho}"
        dados = None if corpo is None else json.dumps(corpo).encode()
        r = urllib.request.Request(url, data=dados, method=metodo)
        r.add_header("Authorization", self.auth)
        r.add_header("Accept", "application/json")
        if dados is not None:
            r.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(r, context=_CTX, timeout=5) as resp:
            txt = resp.read().decode() or "null"
            return json.loads(txt)

    def get(self, c):
        return self.req("GET", c)

    # ---------------------------------------------------------- leitura
    def campeoes(self):
        """id -> nome"""
        lista = self.get("/lol-game-data/assets/v1/champion-summary.json")
        return {c["id"]: c["name"] for c in lista if c.get("id", -1) > 0}

    def meus_campeoes(self):
        try:
            lista = self.get("/lol-champions/v1/owned-champions-minimal")
            return {c["id"] for c in lista if c.get("ownership", {}).get("owned") or c.get("freeToPlay")}
        except Exception:
            return None

    def maestria(self):
        try:
            lista = self.get("/lol-champion-mastery/v1/local-player/champion-mastery")
            return {c["championId"]: c.get("championPoints", 0) for c in lista}
        except Exception:
            return {}

    def sessao(self):
        """Sessão da seleção de campeões, ou None fora dela."""
        try:
            return self.get("/lol-champ-select/v1/session")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    # ---------------------------------------------------------- escrita (só quando você clica)
    def aplicar_runas(self, nome, primaria, secundaria, perks):
        corpo = {"name": nome, "primaryStyleId": primaria, "subStyleId": secundaria,
                 "selectedPerkIds": perks, "current": True}
        try:
            validas = {p["id"] for p in self.get("/lol-perks/v1/perks")}
            faltando = [p for p in perks if p not in validas]
            if validas and faltando:
                raise RuntimeError(f"runas com ID desconhecido no patch atual: {faltando}. Monte a página na mão.")
        except RuntimeError:
            raise
        except Exception:
            pass
        paginas = self.get("/lol-perks/v1/pages") or []
        minha = next((p for p in paginas if str(p.get("name", "")).startswith(("IlhaDraft", "Conselheiro")) and p.get("isEditable")), None)
        if minha:
            corpo["id"] = minha["id"]
            self.req("PUT", f"/lol-perks/v1/pages/{minha['id']}", corpo)
            self.req("PUT", "/lol-perks/v1/currentpage", minha["id"])
        else:
            self.req("POST", "/lol-perks/v1/pages", corpo)

    def aplicar_feiticos(self, a, b):
        self.req("PATCH", "/lol-champ-select/v1/session/my-selection", {"spell1Id": a, "spell2Id": b})


def ler_sessao(s, nomes):
    """Converte a sessão do client em listas de nomes."""
    nome = lambda i: nomes.get(i) if i and i > 0 else None
    eu_cell = s.get("localPlayerCellId")
    eu, aliados, inimigos, banidos = None, [], [], []
    for p in s.get("myTeam", []):
        cid = p.get("championId") or p.get("championPickIntent")
        if p.get("cellId") == eu_cell:
            eu = p
            continue
        if nome(cid): aliados.append(nome(cid))
    for p in s.get("theirTeam", []):
        if nome(p.get("championId")): inimigos.append(nome(p["championId"]))
    for grupo in s.get("actions", []):
        for a in grupo:
            if a.get("type") == "ban" and a.get("completed") and nome(a.get("championId")):
                banidos.append(nome(a["championId"]))
    b = s.get("bans") or {}
    for i in (b.get("myTeamBans") or []) + (b.get("theirTeamBans") or []):
        if nome(i): banidos.append(nome(i))
    meu = None
    pos = ""
    flash_segundo = False
    if eu:
        meu = nome(eu.get("championId")) or nome(eu.get("championPickIntent"))
        pos = (eu.get("assignedPosition") or "").lower()
        flash_segundo = eu.get("spell2Id") == 4
    return {"aliados": aliados, "inimigos": inimigos, "banidos": list(dict.fromkeys(banidos)),
            "meu": meu, "posicao": pos, "flash_segundo": flash_segundo}
