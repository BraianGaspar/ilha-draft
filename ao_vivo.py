# -*- coding: utf-8 -*-
"""Leitura da partida em andamento pela Live Client Data API, a API oficial da Riot que o próprio jogo abre em
https://127.0.0.1:2999 enquanto a partida roda (a mesma usada por Blitz, Porofessor e outros apps).

Só lê: campeões, itens, abates, nível, o seu ouro e o tempo de jogo, coisas que você já vê no jogo (TAB).
Nada é escrito no jogo e nenhum nome de jogador sai deste módulo (o nome só é usado para achar você na lista).
"""
import json
import ssl
import urllib.request

URL = "https://127.0.0.1:2999/liveclientdata/allgamedata"

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE  # certificado próprio da Riot, só em 127.0.0.1


def ler(pat, timeout=2):
    """Estado da partida, ou None se não há partida (ou ela ainda está carregando)."""
    try:
        with urllib.request.urlopen(URL, context=_CTX, timeout=timeout) as r:
            return converter(json.loads(r.read().decode("utf-8")), pat)
    except Exception:
        return None


def converter(d, pat):
    ativo = (d or {}).get("activePlayer") or {}
    lista = d.get("allPlayers") or []
    meu_id = ativo.get("riotId") or ativo.get("summonerName") or ""
    eu = next((p for p in lista if meu_id and meu_id in (p.get("riotId"), p.get("summonerName"))), None)
    if not eu and meu_id:
        nome_jogo = meu_id.split("#")[0]
        eu = next((p for p in lista if p.get("riotIdGameName") == nome_jogo), None)
    if not eu:
        return None

    def campeao(p):
        bruto = p.get("rawChampionName") or ""          # ex.: game_character_displayname_Chogath
        alias = bruto.rsplit("_", 1)[-1] if bruto else ""
        cid = (pat.id(alias) or pat.id(p.get("championName"))) if pat else None
        return pat.nome(cid) if cid else p.get("championName") or alias

    def itens(p):
        return [int(i["itemID"]) for i in p.get("items") or [] if i.get("itemID")]

    def jogador(p):
        sc = p.get("scores") or {}
        # a runa principal de cada um: o jogo mostra ela no TAB, então pode
        ks = ((p.get("runes") or {}).get("keystone") or {}).get("id")
        return {"campeao": campeao(p), "posicao": str(p.get("position") or "").upper(), "itens": itens(p),
                "abates": sc.get("kills", 0), "mortes": sc.get("deaths", 0), "assist": sc.get("assists", 0),
                "cs": sc.get("creepScore", 0), "nivel": p.get("level", 1), "keystone": int(ks) if ks else None}

    meu = jogador(eu)
    # a sua runa principal (o jogo só manda a página inteira do próprio jogador)
    ks = ((ativo.get("fullRunes") or {}).get("keystone") or {}).get("id")
    meu["keystone"] = int(ks) if ks else meu["keystone"]
    return {"meu": meu,
            "inimigos": [jogador(p) for p in lista if p.get("team") != eu.get("team")],
            "aliados": [jogador(p) for p in lista if p.get("team") == eu.get("team") and p is not eu],
            "ouro": float(ativo.get("currentGold") or 0),
            "tempo": float((d.get("gameData") or {}).get("gameTime") or 0)}
