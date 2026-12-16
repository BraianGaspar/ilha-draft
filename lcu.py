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
import time
import uuid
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


class ErroLCU(Exception):
    """Erro do client com a mensagem dele (em vez de só 'HTTP Error 400')."""


class PaginasCheias(ErroLCU):
    """Todas as páginas de runas estão em uso e nenhuma é do IlhaDraft."""
    def __init__(self, atual):
        super().__init__("Suas páginas de runas estão cheias.")
        self.atual = atual  # página selecionada agora (dict do client) ou None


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
        try:
            with urllib.request.urlopen(r, context=_CTX, timeout=5) as resp:
                txt = resp.read().decode() or "null"
                return json.loads(txt)
        except urllib.error.HTTPError as e:
            if e.code == 404 and metodo == "GET":
                raise
            try:
                msg = json.loads(e.read().decode() or "{}").get("message") or ""
            except Exception:
                msg = ""
            raise ErroLCU(f"o client respondeu {e.code}" + (f": {msg}" if msg else "")) from None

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

    def fase(self):
        """Fase do client: 'Lobby', 'ChampSelect', 'InProgress', 'EndOfGame'… (é o client que responde, não o jogo)."""
        try:
            return self.get("/lol-gameflow/v1/gameflow-phase")
        except Exception:
            return None

    def partida(self):
        """Dados que o client guarda da partida em andamento (campeões de cada time)."""
        return self.get("/lol-gameflow/v1/session")

    def ao_vivo(self, pat):
        """Itens, abates e ouro da partida, pela API oficial do jogo (Live Client Data, porta 2999)."""
        import ao_vivo
        return ao_vivo.ler(pat)

    def _eu(self):
        """A conta logada, lida de novo a cada 30 s: se você deslogar e entrar em outra, o app acompanha."""
        if getattr(self, "_eu_t", 0) < time.time() - 30 or getattr(self, "_eu_porta", None) != self.porta:
            self._eu_cache = self.get("/lol-summoner/v1/current-summoner") or {}
            self._eu_t, self._eu_porta = time.time(), self.porta
        return self._eu_cache

    def meu_puuid(self):
        return self._eu().get("puuid")

    def meu_riot_id(self):
        """Nome#tag da sua conta. O puuid do client não serve na API pública (cada chave recebe o puuid
        criptografado de um jeito), então o coletor acha o puuid certo pelo Riot ID."""
        eu = self._eu()
        if eu.get("gameName") and eu.get("tagLine"):
            return f"{eu['gameName']}#{eu['tagLine']}"
        return None

    # ---------------------------------------------------------- escrita (só quando você clica)
    def aplicar_runas(self, nome, primaria, secundaria, perks, substituir=None):
        """Cria a página do IlhaDraft (apagando a anterior dele) e deixa ela selecionada.
        Com as páginas cheias, levanta PaginasCheias; chame de novo com substituir=<id> para usar aquela página."""
        corpo = {"name": nome, "primaryStyleId": primaria, "subStyleId": secundaria,
                 "selectedPerkIds": list(perks), "current": True}
        try:  # confere só as runas: os fragmentos (5xxx) nem sempre aparecem nessa lista
            validas = {p["id"] for p in self.get("/lol-perks/v1/perks")}
            faltando = [p for p in perks if p >= 8000 and p not in validas]
            if validas and faltando:
                raise ErroLCU(f"o patch mudou e estas runas não existem mais: {faltando}. Monte a página na mão.")
        except ErroLCU:
            raise
        except Exception:
            pass
        paginas = [p for p in (self.get("/lol-perks/v1/pages") or []) if isinstance(p, dict)]
        minhas = [p for p in paginas if str(p.get("name", "")).startswith(("IlhaDraft", "Conselheiro")) and p.get("isEditable")]
        alvo = substituir or (minhas[0]["id"] if minhas else None)
        if alvo is None:
            editaveis = [p for p in paginas if p.get("isEditable") and p.get("isDeletable", True)]
            try:
                livres = (self.get("/lol-perks/v1/inventory") or {}).get("ownedPageCount")
            except Exception:
                livres = None
            if livres is not None and len(editaveis) >= livres:
                atual = next((p for p in paginas if p.get("current") and p.get("isEditable")), None)
                raise PaginasCheias(atual)
        if alvo is not None:
            self.req("DELETE", f"/lol-perks/v1/pages/{alvo}")
        try:
            self.req("POST", "/lol-perks/v1/pages", corpo)
        except ErroLCU as e:
            if alvo is None and "max" in str(e).lower():
                raise PaginasCheias(next((p for p in paginas if p.get("current") and p.get("isEditable")), None))
            raise

    def aplicar_feiticos(self, a, b):
        if self.sessao() is None:
            raise ErroLCU("só dá para trocar feitiço durante a seleção de campeões")
        self.req("PATCH", "/lol-champ-select/v1/session/my-selection", {"spell1Id": a, "spell2Id": b})

    def exportar_build(self, campeao_id, titulo, blocos):
        """Grava a build como conjunto de itens do client (aparece na loja do jogo, na aba de itens recomendados).
        Troca só o conjunto do IlhaDraft desse campeão; os outros conjuntos ficam como estão.
        blocos: [(nome, [ids de item])]."""
        eu = self.req("GET", "/lol-summoner/v1/current-summoner") or {}
        sid = eu.get("summonerId")
        if not sid:
            raise ErroLCU("não deu pra ler a sua conta no client")
        atual = self.req("GET", f"/lol-item-sets/v1/item-sets/{sid}/sets") or {}
        nossos = lambda x: str(x.get("title", "")).startswith("IlhaDraft") and x.get("associatedChampions") == [campeao_id]
        conjuntos = [x for x in atual.get("itemSets") or [] if not nossos(x)]
        conjuntos.append({
            "title": titulo, "associatedChampions": [campeao_id], "associatedMaps": [11],
            "blocks": [{"type": nome, "items": [{"id": str(i), "count": 1} for i in ids]} for nome, ids in blocos if ids],
            "map": "any", "mode": "any", "preferredItemSlots": [], "sortrank": 0, "startedFrom": "blank",
            "type": "custom", "uid": str(uuid.uuid4())})
        self.req("PUT", f"/lol-item-sets/v1/item-sets/{sid}/sets",
                 {"accountId": atual.get("accountId", eu.get("accountId")), "itemSets": conjuntos,
                  "timestamp": int(time.time() * 1000)})


def ler_sessao(s, nomes):
    """Converte a sessão do client em listas de nomes."""
    nome = lambda i: nomes.get(i) if i and i > 0 else None
    eu_cell = s.get("localPlayerCellId")
    eu, aliados, inimigos, banidos, pos_aliados = None, [], [], [], {}
    for p in s.get("myTeam", []):
        cid = p.get("championId") or p.get("championPickIntent")
        if p.get("cellId") == eu_cell:
            eu = p
            continue
        if nome(cid):
            aliados.append(nome(cid))
            if p.get("assignedPosition"):   # só existe na fila com rotas (o seu time; o deles fica escondido)
                pos_aliados[nome(cid)] = p["assignedPosition"].upper()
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
            "meu": meu, "posicao": pos, "flash_segundo": flash_segundo, "pos_aliados": pos_aliados}


FASES_EM_JOGO = ("GameStart", "InProgress", "Reconnect")


def ler_partida(g, nomes, puuid):
    """Converte a sessão do gameflow (partida em andamento) no mesmo formato de ler_sessao.
    Usa só os ids dos campeões e as rotas: nenhum nome de jogador é lido."""
    gd = (g or {}).get("gameData") or {}
    t1, t2 = gd.get("teamOne") or [], gd.get("teamTwo") or []
    tem = lambda t: any(p.get("puuid") == puuid for p in t)
    if puuid and tem(t1):
        meu_t, outro = t1, t2
    elif puuid and tem(t2):
        meu_t, outro = t2, t1
    else:
        return None
    nome = lambda i: nomes.get(i) if i and i > 0 else None
    sel = {p.get("puuid"): p.get("championId") for p in gd.get("playerChampionSelections") or []}
    cid = lambda p: p.get("championId") or sel.get(p.get("puuid"))
    eu = next(p for p in meu_t if p.get("puuid") == puuid)
    rival = next((nome(cid(p)) for p in outro if str(p.get("selectedPosition", "")).upper() == "TOP"), None)
    pos = str(eu.get("selectedPosition") or "").lower()
    return {"aliados": [n for n in (nome(cid(p)) for p in meu_t if p is not eu) if n],
            "inimigos": [n for n in (nome(cid(p)) for p in outro) if n],
            "banidos": [], "meu": nome(cid(eu)),
            "posicao": pos if pos in ("top", "jungle", "middle", "bottom", "utility") else "",
            "flash_segundo": False, "em_partida": True, "rival_top": rival}
