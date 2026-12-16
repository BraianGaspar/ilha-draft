# -*- coding: utf-8 -*-
"""Dados oficiais do patch atual via Data Dragon (Riot): versão, todos os campeões, runas e itens.

Fica em cache na pasta cache/ e só baixa de novo quando sai um patch novo.
"""
import json
import os
import sys
import urllib.request

DDRAGON = "https://ddragon.leagueoflegends.com"
# A Cloudflare na frente dos servidores da Riot recusa o "Python-urllib" padrão (erro 403, código 1010).
# Por isso toda requisição se identifica com um nome de cliente genérico.
CLIENTE = {"User-Agent": "IlhaDraft/1.0"}
# no .exe (PyInstaller) os arquivos ficam ao lado do executável
AQUI = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(AQUI, "cache")


def _baixar(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=CLIENTE), timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def versao_atual(online=True):
    if online:
        try:
            return _baixar(f"{DDRAGON}/api/versions.json")[0]
        except Exception:
            pass
    vers = sorted((d for d in os.listdir(CACHE) if os.path.isdir(os.path.join(CACHE, d))),
                  key=lambda v: [int(x) if x.isdigit() else 0 for x in v.split(".")]) if os.path.isdir(CACHE) else []
    return vers[-1] if vers else None


def _arquivo(versao, lang, nome, online):
    pasta = os.path.join(CACHE, versao, lang)
    f = os.path.join(pasta, nome)
    if os.path.isfile(f):
        return json.load(open(f, encoding="utf-8"))
    if not online:
        raise FileNotFoundError(f)
    dados = _baixar(f"{DDRAGON}/cdn/{versao}/data/{lang}/{nome}")
    os.makedirs(pasta, exist_ok=True)
    json.dump(dados, open(f, "w", encoding="utf-8"), ensure_ascii=False)
    return dados


def curto(versao):
    """'16.24.1' -> '16.24' (é assim que as partidas registram o patch)."""
    return ".".join(str(versao).split(".")[:2])


class Patch:
    def __init__(self, versao, online=True):
        self.versao = versao
        self.curto = curto(versao)
        en = _arquivo(versao, "en_US", "champion.json", online)["data"]
        try:
            pt = _arquivo(versao, "pt_BR", "champion.json", online)["data"]
        except Exception:
            pt = en
        # campeões por id numérico (o mesmo id que o client e a API usam)
        self.campeoes = {}
        for alias, c in en.items():
            cid = int(c["key"])
            info, st = c.get("info", {}), c.get("stats", {})
            atk, mag = info.get("attack", 5), info.get("magic", 5)
            dmg = "AP" if mag >= atk + 3 else "AD" if atk >= mag + 3 else "MX"
            self.campeoes[cid] = {
                "alias": alias, "nome": c["name"], "nome_pt": pt.get(alias, c)["name"],
                "classes": c.get("tags", []), "range": st.get("attackrange", 125) >= 325, "dmg": dmg,
            }
        self.id_por_nome = {}
        for cid, c in self.campeoes.items():
            for n in (c["nome"], c["nome_pt"], c["alias"]):
                self.id_por_nome[_norm(n)] = cid

        # runas: id -> nome em português
        self.runas, self.estilos, self.icone_runa = {}, {}, {}
        for lang in ("en_US", "pt_BR"):
            try:
                for est in _arquivo(versao, lang, "runesReforged.json", online):
                    self.estilos[est["id"]] = est["name"]
                    if est.get("icon"):
                        self.icone_runa[est["id"]] = est["icon"]
                    for slot in est["slots"]:
                        for r in slot["runes"]:
                            self.runas[r["id"]] = r["name"]
                            if r.get("icon"):
                                self.icone_runa[r["id"]] = r["icon"]
            except Exception:
                pass
        self.fragmentos = {5008: "Força Adaptativa", 5005: "Velocidade de Ataque", 5007: "Aceleração de Habilidade",
                           5010: "Velocidade de Movimento", 5001: "Vida Escalável", 5011: "Vida", 5013: "Tenacidade e Resist. a Lentidão",
                           5002: "Armadura", 5003: "Resistência Mágica"}

        # itens: id -> nome PT, e se é lendário ou bota
        ien = _arquivo(versao, "en_US", "item.json", online)["data"]
        try:
            ipt = _arquivo(versao, "pt_BR", "item.json", online)["data"]
        except Exception:
            ipt = ien
        self.itens, self.item_pt_por_en, self.item_id_por_en = {}, {}, {}
        for iid, it in ien.items():
            g = it.get("gold", {})
            tags = it.get("tags", [])
            sr = it.get("maps", {}).get("11", True)
            nome_pt = ipt.get(iid, it)["name"]
            self.itens[int(iid)] = {
                "nome": nome_pt, "nome_en": it["name"],
                "lendario": sr and g.get("purchasable", True) and g.get("total", 0) >= 2200 and not it.get("into")
                            and "Consumable" not in tags and "Boots" not in tags,
                "bota": sr and "Boots" in tags and g.get("total", 0) > 300,
                "tags": tags, "preco": g.get("total", 0),
                "de": [int(x) for x in it.get("from", []) if str(x).isdigit()],
                "stats": {k: v for k, v in (it.get("stats") or {}).items() if v},
            }
            self.item_pt_por_en[it["name"]] = nome_pt
            # o mesmo nome pode existir em outros modos (ids maiores): fica o menor id de Summoner's Rift
            if sr and g.get("purchasable", True) and int(iid) < self.item_id_por_en.get(it["name"], 10 ** 9):
                self.item_id_por_en[it["name"]] = int(iid)

    def nome(self, cid):
        c = self.campeoes.get(cid)
        return c["nome"] if c else None

    def id(self, nome):
        return self.id_por_nome.get(_norm(nome))

    def item_pt(self, nome_en):
        return self.item_pt_por_en.get(nome_en, nome_en)


def _norm(s):
    import re
    return re.sub(r"[^a-z]", "", (s or "").lower())


def carregar(online=True):
    """Retorna o Patch atual, ou None se não houver internet nem cache."""
    v = versao_atual(online)
    if not v:
        return None
    try:
        return Patch(v, online)
    except Exception:
        if online:
            return carregar(online=False)
        return None
