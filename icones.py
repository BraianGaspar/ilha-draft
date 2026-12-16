# -*- coding: utf-8 -*-
"""Imagens oficiais do Data Dragon (campeões, itens, feitiços e runas), com cache em cache/<versão>/img/.

Este módulo não usa Tkinter: só monta caminhos e baixa arquivos. A janela cria as imagens a partir do caminho.
Sem internet, `caminho()` devolve None e a janela mostra a inicial do nome no lugar da imagem.
"""
import json
import os
import threading
import urllib.request

import patch as ddragon

# id do feitiço (o mesmo do client) -> nome do arquivo no Data Dragon
FEITICOS = {1: "SummonerBoost", 3: "SummonerExhaust", 4: "SummonerFlash", 6: "SummonerHaste", 7: "SummonerHeal",
            11: "SummonerSmite", 12: "SummonerTeleport", 14: "SummonerDot", 21: "SummonerBarrier"}

_trava = threading.Lock()
_baixando = set()
_falhou = set()


def url(pat, tipo, chave):
    """tipo: campeao (chave = alias), item (id), feitico (id) ou runa (id)."""
    base = f"{ddragon.DDRAGON}/cdn"
    if tipo == "campeao":
        return f"{base}/{pat.versao}/img/champion/{chave}.png"
    if tipo == "item":
        return f"{base}/{pat.versao}/img/item/{chave}.png"
    if tipo == "feitico" and chave in FEITICOS:
        return f"{base}/{pat.versao}/img/spell/{FEITICOS[chave]}.png"
    if tipo == "habilidade":
        return f"{base}/{pat.versao}/img/spell/{chave}.png"
    if tipo == "runa" and chave in getattr(pat, "icone_runa", {}):
        return f"{base}/img/{pat.icone_runa[chave]}"
    return None


def arquivo(pat, tipo, chave):
    return os.path.join(ddragon.CACHE, pat.versao, "img", tipo, f"{chave}.png")


def caminho(pat, tipo, chave, ao_baixar=None):
    """Caminho do PNG em cache. Se ainda não existe, começa a baixar em segundo plano, chama ao_baixar()
    quando terminar e devolve None por enquanto."""
    if not pat or chave is None:
        return None
    f = arquivo(pat, tipo, chave)
    if os.path.isfile(f):
        return f
    u = url(pat, tipo, chave)
    with _trava:
        if not u or f in _baixando or f in _falhou:
            return None
        _baixando.add(f)

    _baixar_em_fundo(u, f, ao_baixar)
    return None


def _baixar_em_fundo(u, f, ao_baixar=None):
    def baixar():
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=ddragon.CLIENTE), timeout=15) as r:
                dados = r.read()
            os.makedirs(os.path.dirname(f), exist_ok=True)
            tmp = f + ".tmp"
            with open(tmp, "wb") as saida:
                saida.write(dados)
            os.replace(tmp, f)
            if ao_baixar:
                ao_baixar()
        except Exception:
            with _trava:
                _falhou.add(f)
        finally:
            with _trava:
                _baixando.discard(f)

    threading.Thread(target=baixar, daemon=True).start()


def habilidades(pat, nome, ao_baixar=None):
    """Q, W, E e R do campeão: [{tecla, nome, img}] (img é a chave do ícone, tipo 'habilidade').
    Vem do arquivo do campeão no Data Dragon; na primeira vez baixa em segundo plano e devolve None."""
    alias = alias_campeao(pat, nome)
    if not alias:
        return None
    f = os.path.join(ddragon.CACHE, pat.versao, "pt_BR", f"campeao_{alias}.json")
    if os.path.isfile(f):
        try:
            d = json.load(open(f, encoding="utf-8"))["data"][alias]
            return [{"tecla": "QWER"[i], "nome": sp.get("name", ""), "img": sp["image"]["full"].rsplit(".", 1)[0]}
                    for i, sp in enumerate(d.get("spells", [])[:4])]
        except Exception:
            return None
    with _trava:
        if f in _baixando or f in _falhou:
            return None
        _baixando.add(f)
    _baixar_em_fundo(f"{ddragon.DDRAGON}/cdn/{pat.versao}/data/pt_BR/champion/{alias}.json", f, ao_baixar)
    return None


def alias_campeao(pat, nome):
    cid = pat.id(nome) if pat else None
    return pat.campeoes[cid]["alias"] if cid in (pat.campeoes if pat else {}) else None


def itens_no_texto(pat, texto):
    """Acha os itens citados num texto da build (ex.: 'Escudo de Doran + Poção de Vida') e devolve os ids na ordem
    em que aparecem. Procura os nomes mais longos primeiro para 'Poção de Vida' não virar só 'Vida'."""
    if not pat or not texto:
        return []
    nomes = {}
    for iid, it in pat.itens.items():
        n = it["nome"]
        if len(n) >= 5 and (n not in nomes or iid < nomes[n]):
            nomes[n] = iid
    achados, livre = [], texto
    for n in sorted(nomes, key=len, reverse=True):
        p = livre.find(n)
        while p >= 0:
            achados.append((p, nomes[n]))
            livre = livre[:p] + "\0" * len(n) + livre[p + len(n):]
            p = livre.find(n)
    vistos, ordem = set(), []
    for _, iid in sorted(achados):
        if iid not in vistos:
            vistos.add(iid); ordem.append(iid)
    return ordem
