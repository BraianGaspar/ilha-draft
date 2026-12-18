# -*- coding: utf-8 -*-
"""IlhaDraft: lê a seleção de campeões do client e recomenda pick, runas, feitiços e build para o top.

Uso:  python app.py          (conecta no client do LoL)
      python app.py --demo   (simula uma seleção de campeões, sem precisar do client)
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import coletor
import icones
import motor
import patch as ddragon
from lcu import FASES_EM_JOGO, LCU, PaginasCheias, ler_partida, ler_sessao

# no .exe (PyInstaller) os arquivos ficam ao lado do executável
AQUI = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(AQUI, "config.json")
ESTATS = os.path.join(AQUI, "estatisticas.json")
LOG_ERROS = os.path.join(AQUI, "dados_coletados", "erros.log")
_ULTIMOS_ERROS = {}


def registrar_erro(onde, exc=None):
    """Grava o erro em dados_coletados/erros.log pra dar pra mandar quando algo der errado.
    O mesmo erro no mesmo lugar só entra de novo depois de 10 min (o loop do client roda a cada 1,5 s).
    O arquivo passa de 300 KB, vira erros.log.1 e começa outro."""
    import traceback
    try:
        exc = exc or sys.exc_info()[1]
        txt = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)) if exc else "(sem detalhes)\n"
        chave = (onde, txt[-300:])
        if time.time() - _ULTIMOS_ERROS.get(chave, 0) < 600:
            return
        _ULTIMOS_ERROS[chave] = time.time()
        os.makedirs(os.path.dirname(LOG_ERROS), exist_ok=True)
        if os.path.exists(LOG_ERROS) and os.path.getsize(LOG_ERROS) > 300_000:
            os.replace(LOG_ERROS, LOG_ERROS + ".1")
        with open(LOG_ERROS, "a", encoding="utf-8") as f:
            f.write(f"--- {time.strftime('%d/%m/%Y %H:%M:%S')} · {onde} · patch {getattr(motor.PATCH, 'versao', '?')}\n{txt}\n")
        if not getattr(sys, "frozen", False):
            sys.stderr.write(f"[erro em {onde}]\n{txt}")
    except Exception:
        pass
NOME_POS = {"top": "top", "jungle": "selva", "middle": "meio", "bottom": "atirador", "utility": "suporte"}

COR = {"bg": "#101216", "sup": "#191c22", "sup2": "#23272f", "linha": "#262a32", "txt": "#eceae4",
       "mut": "#8b8f98", "ouro": "#d6b46a", "link": "#9fb4d8",
       "bom": "#5bd68b", "med": "#e8c15a", "ruim": "#f07167", "ap": "#8fa3ff", "ad": "#f2a15f",
       # cartões: cada assunto num cartão (card) com borda fina; dentro dele, blocos em tile e tile2
       "card": "#181b21", "borda": "#23272e", "tile": "#20242b", "tile2": "#2a2f38"}
F, FB, FX = "Segoe UI", "Segoe UI Semibold", "Segoe UI Black"
# gráficos: azul (você / na frente) e vermelho (atrás) validados contra o fundo escuro pela skill de dataviz;
# a referência do elo fica em cinza tracejado e o zero num cinza neutro
VIZ = {"voce": "#338ced", "neg": "#eb6263", "ref": "#8b8f98", "zero": "#3a3d45", "grade": "#23272f"}
# layout: margem da janela, espaço entre cartões/colunas e a largura (em px a 100%) a partir da qual vira duas colunas
M, G, LARGA = 16, 12, 720
NOTAS = os.path.join(AQUI, "anotacoes.json")


def ler_notas():
    """Suas anotações por rival: {nome do rival: [{texto, quando, campeao}]}. Ficam só no seu computador."""
    try:
        return json.load(open(NOTAS, encoding="utf-8"))
    except Exception:
        return {}


def salvar_notas(d):
    try:
        json.dump(d, open(NOTAS, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    except OSError:
        pass

STATUS = {"carregando": ("carregando", COR["mut"]),
          "procurando": ("procurando o LoL", COR["med"]),
          "conectado": ("LoL aberto", COR["bom"]),
          "draft": ("na seleção", COR["bom"]),
          "partida": ("em partida", COR["ap"])}
SECAO_BUILD = {"Início": "Começa com", "Botas": "Botas", "Núcleo do patch": "Itens principais",
               "Núcleo": "Itens principais", "Contra o rival": "O que mais ganha contra ele",
               "Situacional": "Se o jogo pedir"}


def ler_config():
    try:
        return json.load(open(CONFIG, encoding="utf-8"))
    except Exception:
        return {"pasta_league": "", "sempre_no_topo": True}


def veredito(nota, rival, rotulo=""):
    """Traduz a nota do matchup para uma frase simples e uma cor."""
    if not rival:
        cor = {"Bom no blind": COR["bom"], "Dá pra dar blind": COR["med"], "Arriscado no blind": COR["ruim"]}.get(rotulo)
        return (rotulo, cor) if cor else ("Rival ainda não apareceu", COR["mut"])
    if nota >= 1.5: return "Lane fácil", COR["bom"]
    if nota >= 0.5: return "Vantagem sua", COR["bom"]
    if nota > -0.5: return "Lane parelha", COR["med"]
    if nota > -1.5: return "Lane chata, joga com calma", COR["ruim"]
    return "Lane muito difícil", COR["ruim"]


# ------------------------------------------------------------------ modo demonstração
class DemoLCU:
    """Finge ser o client: mostra um draft acontecendo aos poucos."""
    demo = True
    conectado = True

    def __init__(self):
        self.ids = {i + 1: c["name"] for i, c in enumerate(motor.CH.values())}
        if motor.PATCH:
            self.ids = {i: c["nome"] for i, c in motor.PATCH.campeoes.items()}
        self.rev = {v: k for k, v in self.ids.items()}
        self.t0 = time.time()
        self.porta = "demo"
        self.etapas = [
            (["Lee Sin"], [], ["Fiora", "Vayne"], None),
            (["Lee Sin", "Ahri"], ["Viego", "Kai'Sa"], ["Fiora", "Vayne"], None),
            (["Lee Sin", "Ahri", "Jinx"], ["Viego", "Kai'Sa", "Leona", "Irelia"], ["Fiora", "Vayne"], None),
            (["Lee Sin", "Ahri", "Jinx", "Thresh"], ["Viego", "Kai'Sa", "Leona", "Irelia", "Syndra"], ["Fiora", "Vayne"], "Poppy"),
        ]

    def conectar(self): return True
    def campeoes(self): return self.ids
    def meus_campeoes(self): return None
    def maestria(self): return {self.rev["Volibear"]: 850000, self.rev["Poppy"]: 240000}

    def _em_jogo(self):
        return time.time() - self.t0 > 30

    def fase(self):
        return "InProgress" if self._em_jogo() else "ChampSelect"

    def meu_puuid(self):
        return "eu"

    def partida(self):
        al, ini, _, meu = self.etapas[-1]
        pos = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]
        return {"gameData": {
            "teamOne": [{"puuid": "eu", "championId": self.rev[meu], "selectedPosition": "TOP"}]
            + [{"puuid": f"a{n}", "championId": self.rev[c], "selectedPosition": pos[n + 1]} for n, c in enumerate(al)],
            "teamTwo": [{"puuid": f"i{n}", "championId": self.rev[c],
                         "selectedPosition": {"Irelia": "TOP", "Viego": "JUNGLE", "Syndra": "MIDDLE", "Kai'Sa": "BOTTOM"}.get(c, "UTILITY")}
                        for n, c in enumerate(ini)]}}

    def ao_vivo(self, pat):
        """Partida simulada: a cada 8 s passam ~4 min de jogo e os inimigos compram itens."""
        if not pat or not self._em_jogo():
            return None
        seg = time.time() - self.t0 - 30
        k = int(seg / 8)
        compras = {
            "Poppy": ["Doran's Shield", "Sunfire Aegis", "Plated Steelcaps", "Unending Despair"],
            "Irelia": ["Doran's Blade", "Sterak's Gage", "Death's Dance"],
            "Syndra": ["Doran's Ring", "Zhonya's Hourglass", "Banshee's Veil", "Morellonomicon"],
            "Kai'Sa": ["Doran's Blade", "Mortal Reminder", "Infinity Edge"],
            "Viego": ["Black Cleaver"], "Leona": ["Locket of the Iron Solari"]}
        ids = lambda c: [i for i in (pat.item_id_por_en.get(n) for n in compras.get(c, [])[:k + 1]) if i]
        pos = {"Irelia": "TOP", "Viego": "JUNGLE", "Syndra": "MIDDLE", "Kai'Sa": "BOTTOM", "Leona": "UTILITY"}
        abates = {"Syndra": min(k * 2, 9), "Kai'Sa": k}
        aliados = {"Lee Sin": ["Black Cleaver"], "Ahri": ["Luden's Companion"], "Jinx": ["Infinity Edge"], "Thresh": []}
        return {"meu": {"campeao": "Poppy", "posicao": "TOP", "itens": ids("Poppy"), "abates": k, "mortes": 1, "nivel": 6 + k,
                        "assist": 2 * k, "cs": int(seg * 2.4), "keystone": 8437},
                "inimigos": [{"campeao": c, "posicao": pos[c], "itens": ids(c), "abates": abates.get(c, 1), "mortes": 2,
                              "assist": k, "cs": int(seg * (0.6 if c in ("Leona", "Viego") else 2.2)), "nivel": 6 + k,
                              "keystone": {"Irelia": 8010, "Syndra": 8229, "Leona": 8439}.get(c)} for c in pos],
                "aliados": [{"campeao": c, "posicao": "", "abates": 2 + (c == "Jinx") * k, "mortes": 2, "nivel": 6 + k,
                             "assist": k, "cs": int(seg * (0.6 if c in ("Thresh", "Lee Sin") else 2.3)),
                             "itens": [i for i in (pat.item_id_por_en.get(n) for n in it[:k]) if i]} for c, it in aliados.items()],
                "ouro": (seg * 61) % 2600, "tempo": 240 + seg * 30}

    def sessao(self):
        if self._em_jogo():
            return None
        i = min(int((time.time() - self.t0) / 6), len(self.etapas) - 1)
        al, ini, ban, meu = self.etapas[i]
        return {"localPlayerCellId": 0,
                "myTeam": [{"cellId": 0, "championId": self.rev.get(meu, 0), "assignedPosition": "top", "spell2Id": 4}]
                + [{"cellId": n + 1, "championId": self.rev[c], "assignedPosition": ["jungle", "middle", "bottom", "utility"][n]}
                   for n, c in enumerate(al)],
                "theirTeam": [{"cellId": 5 + n, "championId": self.rev[c]} for n, c in enumerate(ini)],
                "actions": [[{"type": "ban", "completed": True, "championId": self.rev[b]} for b in ban]]}

    def aplicar_runas(self, *a, **k): time.sleep(.6)
    def aplicar_feiticos(self, *a): time.sleep(.6)
    def exportar_build(self, *a): time.sleep(.6)


# ------------------------------------------------------------------ trabalho em segundo plano
def carregar_stats():
    try:
        return json.load(open(ESTATS, encoding="utf-8"))
    except Exception:
        return None


def trabalhador(lcu, fila, parar):
    nomes, dono, maes = {}, None, {}
    fila.put(("status", "carregando"))
    pat = ddragon.carregar()
    stats = carregar_stats()
    motor.configurar(pat, stats if pat else None)
    fila.put(("patch", None))
    conta_t, conta, em_jogo = 0, None, False
    while not parar.is_set():
        try:
            if not lcu.conectado or not nomes:
                if not lcu.conectado:
                    fila.put(("status", "procurando"))
                if lcu.conectado or lcu.conectar():
                    try:
                        nomes = {i: c["nome"] for i, c in pat.campeoes.items()} if pat and not getattr(lcu, "demo", False) else {}
                        try:
                            for i, n in lcu.campeoes().items():
                                nomes.setdefault(i, n)
                        except Exception:
                            if not nomes:
                                raise
                        d = lcu.meus_campeoes()
                        dono = None if d is None else {motor.norm(nomes[i]) for i in d if i in nomes}
                        maes = {nomes[i]: p for i, p in lcu.maestria().items() if i in nomes}
                    except Exception:
                        registrar_erro("campeões e maestria do client")
                        lcu.porta = None
                        parar.wait(3)
                        continue
                    fila.put(("extra", (dono, maes)))
                    if not getattr(lcu, "demo", False):
                        try:
                            fila.put(("riot_id", lcu.meu_riot_id()))
                        except Exception:
                            pass
                    continue
                parar.wait(4)
                continue
            if not getattr(lcu, "demo", False) and time.time() - conta_t > 30:
                conta_t = time.time()        # trocou de conta sem fechar o client? o app acompanha
                try:
                    rid = lcu.meu_riot_id()
                    if rid and conta and rid != conta:
                        nomes = {}               # conta nova: relê campeões e maestria dela
                    conta = rid or conta
                    fila.put(("riot_id", rid))
                except Exception:
                    pass
            try:
                s = lcu.sessao()
            except Exception:
                lcu.porta = None
                continue
            if s is None:
                partida = jogo = None
                agora_em_jogo = lcu.fase() in FASES_EM_JOGO
                if em_jogo and not agora_em_jogo and not getattr(lcu, "demo", False):
                    coletor.pedir_sincronia()    # a partida acabou: o coletor busca ela pra revisão
                    fila.put(("fim_partida", time.time()))
                em_jogo = agora_em_jogo
                if agora_em_jogo:
                    try:
                        partida = ler_partida(lcu.partida(), nomes, lcu.meu_puuid())
                    except Exception:
                        registrar_erro("partida pelo client")
                        partida = None
                    jogo = lcu.ao_vivo(motor.PATCH)
                    if jogo:
                        partida = partida or {"aliados": [a["campeao"] for a in jogo.get("aliados", [])],
                                              "inimigos": [e["campeao"] for e in jogo["inimigos"]],
                                              "banidos": [], "meu": jogo["meu"]["campeao"], "posicao": "",
                                              "flash_segundo": False, "em_partida": True}
                        top = next((e["campeao"] for e in jogo["inimigos"] if e["posicao"] == "TOP"), None)
                        if top:
                            partida["rival_top"] = top
                fila.put(("status", "partida" if partida else "conectado"))
                fila.put(("sessao", partida))
                fila.put(("ao_vivo", jogo))
            else:
                fila.put(("status", "draft"))
                fila.put(("sessao", ler_sessao(s, nomes)))
            parar.wait(1.5)
        except Exception:
            # nada que venha do client pode travar a leitura: registra e tenta de novo
            registrar_erro("leitura do client")
            parar.wait(3)


# ------------------------------------------------------------------ peças da interface
def _clarear(cor, f=0.15):
    r, g, b = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(int(x + (255 - x) * f) for x in (r, g, b))


class Botao(tk.Label):
    """Botão liso (o do Tk é pequeno e cinza)."""
    def __init__(self, pai, texto, comando, cor=None, cor_txt="#14110a", grande=True, **kw):
        cor = cor or COR["ouro"]
        super().__init__(pai, text=texto, bg=cor, fg=cor_txt, cursor="hand2",
                         font=(FB, 11 if grande else 10), padx=18 if grande else 12, pady=9 if grande else 5, **kw)
        self.cor, self.comando = cor, comando
        self.bind("<Enter>", lambda e: self.config(bg=_clarear(self.cor)))
        self.bind("<Leave>", lambda e: self.config(bg=self.cor))
        self.bind("<Button-1>", lambda e: self.comando and self.comando())


class Link(tk.Label):
    def __init__(self, pai, texto, comando, bg, **kw):
        super().__init__(pai, text=texto, bg=bg, fg=COR["link"], cursor="hand2", font=(F, 10), **kw)
        self.bind("<Button-1>", lambda e: comando(e))
        self.bind("<Enter>", lambda e: self.config(fg=COR["txt"]))
        self.bind("<Leave>", lambda e: self.config(fg=COR["link"]))


class Rolagem(tk.Frame):
    """Área com barra de rolagem (a roda do mouse funciona em qualquer lugar dela)."""
    def __init__(self, pai, bg):
        super().__init__(pai, bg=bg)
        self.cv = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview, style="Fina.Vertical.TScrollbar")
        self.dentro = tk.Frame(self.cv, bg=bg)
        self._id = self.cv.create_window(0, 0, window=self.dentro, anchor="nw")
        self.cv.configure(yscrollcommand=self.sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        self.sb.pack(side="right", fill="y")
        self.dentro.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self._id, width=e.width))
        self.bind_all("<MouseWheel>", self._roda, add="+")

    def _roda(self, e):
        w = e.widget
        while w is not None:
            if w is self:
                if self.dentro.winfo_height() > self.cv.winfo_height():
                    self.cv.yview_scroll(int(-e.delta / 120) * 3, "units")
                return
            w = getattr(w, "master", None)

    def largura(self):
        return max(self.cv.winfo_width(), 300)


def kda(j):
    return f"{j['abates']}/{j['mortes']}" + (f"/{j['assist']}" if "assist" in j else "")


def mil(v):
    """3150 -> '3,2k' (como o jogo mostra)."""
    return f"{v / 1000:.1f}k".replace(".", ",")


# ------------------------------------------------------------------ janela
ABAS_DRAFT = ["Pick", "Runas", "Itens", "Lane"]
ABAS_JOGO = ["Agora", "Itens", "Lane"]


class App:
    def __init__(self, raiz, lcu, demo=False):
        self.r, self.lcu, self.demo = raiz, lcu, demo
        self.cfg = ler_config()
        self.fila, self.parar = queue.Queue(), threading.Event()
        self.estado = "carregando"
        self.pronto = False         # patch carregado
        self.sessao = None
        self.dono, self.maes = None, {}
        self.res = None
        self.escolhido = None       # campeão em destaque
        self.manual = False         # usuário clicou em algum
        self.rival_forcado = None
        self.mais_motivos = False
        self.retorno = {}           # "runas"/"feiticos" -> (campeão, texto, cor)
        self.ao_vivo = None         # partida em andamento (ao_vivo.ler)
        self.analise = None         # motor.analise_ao_vivo
        self.foco_item = None       # None (automático), "lane" (itens pra ganhar do rival) ou "time"
        self.aba = {"draft": "Pick", "jogo": "Agora"}
        self.rev_idx = 0            # qual partida sua a revisão mostra (0 = a última)
        self.fim_partida = 0        # quando a última partida acabou (a revisão avisa enquanto ela não chega)
        self.compacto = False       # janela pequena durante a partida
        self._geo_normal = None
        self.notas = ler_notas()
        self._l_ouro = None
        self._fotos = {}
        self._wraps = []
        self._assin = None
        self._mtime = self._mtime_stats()
        self.janela_cfg = None
        self.coleta = None          # processo do coletor (só enquanto o app está aberto)
        self._montar()
        threading.Thread(target=trabalhador, args=(lcu, self.fila, self.parar), daemon=True).start()
        self.r.after(200, self._loop)
        self.r.after(5000, self._vigiar_stats)
        self.r.protocol("WM_DELETE_WINDOW", self._sair)

    # -------------------------------------------------------------- estrutura fixa
    def _montar(self):
        r = self.r
        r.title("IlhaDraft" + (" (demonstração)" if self.demo else ""))
        esc = r.winfo_fpixels("1i") / 96
        self._esc = esc
        r.geometry(self.cfg.get("geo") or f"{int(880 * esc)}x{int(800 * esc)}")
        r.minsize(int(420 * esc), int(560 * esc))
        r.configure(bg=COR["bg"])
        r.attributes("-topmost", bool(self.cfg.get("sempre_no_topo", True)))
        st = ttk.Style(r)
        try: st.theme_use("clam")
        except tk.TclError: pass
        st.configure("Fina.Vertical.TScrollbar", background=COR["linha"], troughcolor=COR["bg"], bordercolor=COR["bg"],
                     arrowcolor=COR["mut"], lightcolor=COR["linha"], darkcolor=COR["linha"], gripcount=0, arrowsize=10)
        st.map("Fina.Vertical.TScrollbar", background=[("active", COR["mut"])])

        topo = self.topo = tk.Frame(r, bg=COR["bg"]); topo.pack(fill="x", padx=20, pady=(14, 8))
        tk.Label(topo, text="IlhaDraft", bg=COR["bg"], fg=COR["txt"], font=(FX, 17)).pack(side="left")
        if self.demo:
            tk.Label(topo, text="demo", bg=COR["sup2"], fg=COR["mut"], font=(FB, 8), padx=6).pack(side="left", padx=8, pady=(4, 0))
        eng = tk.Label(topo, text="⚙", bg=COR["bg"], fg=COR["mut"], font=(F, 15), cursor="hand2")
        eng.pack(side="right")
        eng.bind("<Button-1>", self._abrir_config)
        eng.bind("<Enter>", lambda e: eng.config(fg=COR["txt"]))
        eng.bind("<Leave>", lambda e: eng.config(fg=COR["mut"]))
        self.ponto = tk.Canvas(topo, width=10, height=10, bg=COR["bg"], highlightthickness=0)
        self.l_status = tk.Label(topo, text="", bg=COR["bg"], fg=COR["mut"], font=(F, 10))
        self.l_status.pack(side="right", padx=(4, 14))
        self.ponto.pack(side="right")

        self.barra_abas = tk.Frame(r, bg=COR["bg"])
        self.barra_abas.pack(fill="x", padx=20)
        self.sep = tk.Frame(r, bg=COR["linha"], height=1); self.sep.pack(fill="x")

        self.corpo = Rolagem(r, COR["bg"]); self.corpo.pack(fill="both", expand=True)
        self.corpo.cv.bind("<Configure>", self._ao_redimensionar, add="+")
        self._mostrar_status()
        self._render(forcar=True)

    def _ao_redimensionar(self, e):
        if self.compacto:
            for lb, folga in self._wraps:
                try: lb.config(wraplength=max(e.width - folga, 150))
                except tk.TclError: pass
            return
        if abs(e.width - getattr(self, "_w_render", e.width)) < 6:
            return
        # a largura mudou: refaz a tela (as colunas e as quebras de linha dependem dela), com uma folguinha
        if getattr(self, "_redim", None):
            self.r.after_cancel(self._redim)
        self._redim = self.r.after(120, lambda: self._render(forcar=True))

    def _mostrar_status(self):
        txt, cor = STATUS[self.estado]
        self.l_status.config(text=txt)
        self.ponto.delete("all"); self.ponto.create_oval(1, 1, 9, 9, fill=cor, outline=cor)

    def _modo(self):
        if self.sessao is None:
            return None
        return "jogo" if self.sessao.get("em_partida") else "draft"

    def _desenhar_abas(self):
        for w in self.barra_abas.winfo_children():
            w.destroy()
        modo = self._modo()
        if not modo:
            return
        for nome in (ABAS_JOGO if modo == "jogo" else ABAS_DRAFT):
            ativa = nome == self.aba[modo]
            f = tk.Frame(self.barra_abas, bg=COR["bg"], cursor="hand2"); f.pack(side="left", padx=(0, 18))
            lb = tk.Label(f, text=nome, bg=COR["bg"], fg=COR["txt"] if ativa else COR["mut"], font=(FB if ativa else F, 11),
                          cursor="hand2")
            lb.pack(pady=(2, 6))
            tk.Frame(f, bg=COR["ouro"] if ativa else COR["bg"], height=2).pack(fill="x")
            for w in (f, lb):
                w.bind("<Button-1>", lambda e, n=nome, m=modo: self._trocar_aba(m, n))

    def _trocar_aba(self, modo, nome):
        self.aba[modo] = nome
        self._render()
        self.corpo.cv.yview_moveto(0)

    # -------------------------------------------------------------- laço de eventos
    def _loop(self):
        # um erro aqui não pode parar a janela: registra e segue no próximo ciclo
        try:
            self._passo()
        except Exception:
            registrar_erro("atualizar a janela")
        self.r.after(300, self._loop)

    def _passo(self):
        mudou = icone = False
        try:
            while True:
                tipo, dado = self.fila.get_nowait()
                if tipo == "status":
                    if dado != self.estado:
                        self.estado = dado; self._mostrar_status(); mudou = True
                elif tipo == "patch":
                    self.pronto = True; mudou = True
                    self._iniciar_coleta()
                elif tipo == "extra":
                    self.dono, self.maes = dado; mudou = True
                elif tipo == "riot_id":
                    # o coletor lê daqui para baixar o seu histórico (fica só no seu computador)
                    if dado and coletor.salvar_riot_id(dado) and motor.STATS:
                        motor.STATS["meu"] = None    # outra conta: some o histórico da anterior até chegar o novo
                        self.rev_idx = 0; mudou = True
                elif tipo == "fim_partida":
                    self.fim_partida = dado; self.rev_idx = 0; mudou = True
                elif tipo == "sessao":
                    if dado != self.sessao:
                        if dado is None:  # o draft (ou a partida) acabou: a próxima começa do zero
                            self.manual, self.rival_forcado, self.retorno = False, None, {}
                            self.foco_item = None
                            self.aba = {"draft": "Pick", "jogo": "Agora"}
                        comecou = bool(dado and dado.get("em_partida")) and not (self.sessao or {}).get("em_partida")
                        self.sessao = dado; mudou = True
                        if comecou and self.cfg.get("compacto_auto", True):
                            self._entrar_compacto(render=False)
                elif tipo == "ao_vivo":
                    self.ao_vivo = dado
                    self._analisar()
                    if dado and self._l_ouro is not None:
                        try: self._l_ouro.config(text=self._txt_ouro())
                        except tk.TclError: self._l_ouro = None
                    mudou = True
                elif tipo == "acao":
                    qual, camp, txt, cor = dado
                    self.retorno[qual] = (camp, txt, cor); mudou = True
                elif tipo == "paginas_cheias":
                    self._paginas_cheias(*dado)
                elif tipo == "icone":
                    icone = True
                elif tipo == "chave":
                    self._resultado_chave(*dado)
        except queue.Empty:
            pass
        if mudou or icone:
            self._recalcular()
            self._render(forcar=icone)

    def _mtime_stats(self):
        try: return os.path.getmtime(ESTATS)
        except OSError: return None

    def _vigiar_stats(self):
        """Quando o coletor termina, as estatísticas novas entram sem precisar reabrir o programa."""
        m = self._mtime_stats()
        if m != self._mtime and self.pronto and motor.PATCH:
            self._mtime = m
            motor.configurar(motor.PATCH, carregar_stats())
            self._recalcular(); self._render(forcar=True)
            self._atualizar_cfg()
        self.r.after(5000, self._vigiar_stats)

    def _recalcular(self):
        s = self.sessao
        if s is None:
            self.res = None
            return
        est = {"aliados": s["aliados"], "inimigos": s["inimigos"], "banidos": s["banidos"],
               "inimigo_top": self.rival_forcado or s.get("rival_top"), "dono": self.dono, "maestria": self.maes}
        self.res = motor.recomendar(est, top_n=10)

    def _destaque(self):
        s, res = self.sessao or {}, self.res or {}
        if s.get("meu"):
            return s["meu"], "Você tá de"
        if self.manual and self.escolhido:
            return self.escolhido, "Olhando"
        if res.get("lista"):
            return res["lista"][0]["campeao"], "Pega"
        return None, ""

    # -------------------------------------------------------------- desenho
    def _analisar(self):
        d = self.ao_vivo
        self.analise = motor.analise_ao_vivo(d["meu"]["campeao"], d, (self.res or {}).get("rival"),
                                             foco=self.foco_item) if d else None

    def _mudar_foco(self, foco):
        self.foco_item = foco
        self._analisar()
        self._render(forcar=True)

    def _segmentado(self, pai, opcoes, atual, ao_escolher, bg):
        """Botões lado a lado, um só aceso (o atual). opcoes: [(valor, texto)]."""
        f = tk.Frame(pai, bg=COR["borda"], padx=1, pady=1)
        for valor, txt in opcoes:
            aceso = valor == atual
            b = tk.Label(f, text=txt, bg=COR["tile2"] if aceso else bg, fg=COR["txt"] if aceso else COR["mut"],
                         font=(FB if aceso else F, 9), padx=10, pady=3, cursor="hand2")
            b.pack(side="left", padx=(0 if valor == opcoes[0][0] else 1, 0))
            b.bind("<Button-1>", lambda e, v=valor: ao_escolher(v))
        return f

    def _assin_vivo(self):
        a, j = self.analise, self.ao_vivo or {}
        gente = ([j["meu"]] if j.get("meu") else []) + j.get("aliados", []) + j.get("inimigos", [])
        placar = tuple((x["campeao"], x["abates"], x["mortes"], x.get("assist"), x.get("cs", 0) // 10, x.get("nivel"),
                        tuple(x["itens"])) for x in gente)
        if not a:
            return placar
        return (placar, a["item"], a["agora"], a["porque"], round(a["share_ap"] * 50), a["situacao"], self.foco_item,
                (a.get("runa_rival") or {}).get("id"),
                tuple(a.get("opcoes") or []), tuple(d["id"] for d in a.get("combina") or []),
                a["dica_ouro"][:14] if a["agora"] else "")

    def _render(self, forcar=False):
        c, _ = self._destaque()
        assin = (self.estado, self.pronto, json.dumps(self.sessao, sort_keys=True), c, self.rival_forcado,
                 self.mais_motivos, tuple(sorted(self.retorno.items())), motor.fonte_stats(), json.dumps(self.aba),
                 tuple(x["campeao"] for x in (self.res or {}).get("lista", [])), self._assin_vivo(), self.compacto,
                 self.rev_idx, json.dumps(self.notas, sort_keys=True), self.fim_partida,
                 bool((motor.STATS or {}).get("meu")))
        if assin == self._assin and not forcar:
            return
        self._assin = assin
        topo = self.corpo.cv.yview()[0]
        for w in self.corpo.dentro.winfo_children():
            w.destroy()
        self._wraps = []
        self._l_ouro = None
        modo = self._modo()
        if self.compacto and modo != "jogo":
            self._sair_compacto(render=False)
        if self.compacto:
            self._tela_compacta()
        else:
            self._desenhar_abas()
            self._preparar_layout()
            if not modo:
                self._tela_espera()
            else:
                self._tela(modo)
        self.corpo.dentro.update_idletasks()
        self.corpo.cv.configure(scrollregion=self.corpo.cv.bbox("all"))
        self.corpo.cv.yview_moveto(topo)

    def _preparar_layout(self):
        """Monta a área da tela: uma faixa em cima (topo), duas colunas (esq e dir) quando a janela é larga
        ou uma só quando é estreita, e uma faixa embaixo (base). Cada seção vira um cartão numa delas."""
        d = self.corpo.dentro
        W = self.corpo.largura()
        self._w_render = W
        self._duas = W >= LARGA * self._esc
        larg = W - 2 * M
        topo = tk.Frame(d, bg=COR["bg"]); topo.pack(fill="x", padx=M)
        grade = tk.Frame(d, bg=COR["bg"]); grade.pack(fill="x", padx=M)
        base = tk.Frame(d, bg=COR["bg"]); base.pack(fill="x", padx=M, pady=(0, 20))
        topo._lw = base._lw = larg
        if self._duas:
            cw = (larg - G) // 2
            for k in (0, 1):
                grade.columnconfigure(k, weight=1, uniform="col")
            esq = tk.Frame(grade, bg=COR["bg"]); esq.grid(row=0, column=0, sticky="new", padx=(0, G // 2))
            dir_ = tk.Frame(grade, bg=COR["bg"]); dir_.grid(row=0, column=1, sticky="new", padx=(G - G // 2, 0))
            esq._lw = dir_._lw = cw
        else:
            esq = dir_ = tk.Frame(grade, bg=COR["bg"]); esq.pack(fill="x")
            esq._lw = larg
        self._col = {"topo": topo, "esq": esq, "dir": dir_, "base": base}
        self._na = "esq"

    def _coluna(self, nome):
        """As próximas seções vão para essa coluna (numa janela estreita, esq e dir são a mesma)."""
        self._na = nome

    def _secao(self, titulo=None, topo=None, col=None, meta=None, cartao=True):
        """Um cartão: título pequeno (e um detalhe à direita, se tiver) e o conteúdo embaixo.
        cartao=False: bloco sem fundo, para texto solto."""
        pai = self._col[col or self._na]
        if not cartao:
            f = tk.Frame(pai, bg=COR["bg"]); f.pack(fill="x", pady=(G, 0))
            f._larg = pai._lw
            return f
        f = tk.Frame(pai, bg=COR["card"], padx=16, pady=14, highlightthickness=1,
                     highlightbackground=COR["borda"], highlightcolor=COR["borda"])
        f.pack(fill="x", pady=(G, 0))
        f._larg = pai._lw - 34
        if titulo or meta:
            cab = tk.Frame(f, bg=COR["card"]); cab.pack(fill="x", pady=(0, 10))
            if meta:
                tk.Label(cab, text=meta, bg=COR["card"], fg=COR["mut"], font=(F, 9)).pack(side="right", anchor="n")
            if titulo:
                tk.Label(cab, text=titulo.upper(), bg=COR["card"], fg=COR["mut"], font=(FB, 9), justify="left",
                         anchor="w", wraplength=max(f._larg - (110 if meta else 0), 120)).pack(side="left", anchor="w")
        return f

    def _caixa(self, pai, **kw):
        """Bloco destacado dentro de um cartão."""
        c = tk.Frame(pai, bg=COR["tile"], padx=12, pady=10, **kw)
        c.pack(fill="x")
        return c

    def _larg_de(self, w):
        """Largura útil do cartão (ou da faixa) onde o widget está."""
        while w is not None:
            l = getattr(w, "_larg", None)
            if l:
                return l
            w = getattr(w, "master", None)
        return self.corpo.largura() - 2 * M

    def _wrap(self, w, folga):
        """Largura da quebra de linha: folga 80 = texto direto no cartão; maior = tem ícone ou marcador do lado."""
        return max(self._larg_de(w) - (folga - 56), 120)

    def _texto(self, pai, txt, cor=None, fonte=(F, 10), folga=80, **kw):
        lb = tk.Label(pai, text=txt, bg=pai["bg"], fg=cor or COR["txt"], font=fonte, justify="left", anchor="w",
                      wraplength=self._wrap(pai, folga), **kw)
        self._wraps.append((lb, folga))
        return lb

    def _foto(self, arq, tam):
        k = (arq, tam)
        if k not in self._fotos:
            try:
                img = tk.PhotoImage(file=arq)
                f = max(1, round(img.width() / tam))
                self._fotos[k] = img.subsample(f) if f > 1 else img
            except tk.TclError:
                self._fotos[k] = None
        return self._fotos[k]

    def _baixou(self):
        self.fila.put(("icone", None))

    def _icone(self, pai, tipo, chave, nome, tam, borda=None):
        arq = icones.caminho(motor.PATCH, tipo, chave, self._baixou)
        img = self._foto(arq, tam) if arq else None
        bg = pai["bg"]
        caixa = tk.Frame(pai, bg=borda or bg, padx=2 if borda else 0, pady=2 if borda else 0)
        if img:
            # caixa do tamanho pedido: ícones de tamanhos diferentes (runas) ficam alinhados
            dentro = tk.Frame(caixa, bg=bg, width=tam, height=tam); dentro.pack()
            dentro.pack_propagate(False)
            tk.Label(dentro, image=img, bg=bg, bd=0).place(relx=.5, rely=.5, anchor="center")
        else:
            cv = tk.Canvas(caixa, width=tam, height=tam, bg=COR["sup2"], highlightthickness=0)
            cv.create_text(tam / 2, tam / 2, text=(nome or "?")[:1].upper(), fill=COR["mut"], font=(FB, max(int(tam * .38), 8)))
            cv.pack()
        return caixa

    def _campeao(self, pai, nome, tam, borda=None):
        return self._icone(pai, "campeao", icones.alias_campeao(motor.PATCH, nome), nome, tam, borda)

    def _wr(self, par):
        j, v = par
        return f"{v / j:.0%}".replace("%", "%"), j

    # -------------------------------------------------------------- tela: esperando
    # -------------------------------------------------------------- janela pequena (partida)
    def _entrar_compacto(self, render=True):
        if self.compacto:
            return
        self.compacto = True
        self._geo_normal = self.r.geometry()
        for w in (self.topo, self.barra_abas, self.sep):
            w.pack_forget()
        esc = self.r.winfo_fpixels("1i") / 96
        self.r.minsize(int(260 * esc), int(130 * esc))
        self.r.geometry(self.cfg.get("geo_compacto") or f"{int(340 * esc)}x{int(196 * esc)}")
        self.r.attributes("-topmost", True)
        if render:
            self._render(forcar=True)

    def _sair_compacto(self, render=True):
        if not self.compacto:
            return
        self.cfg["geo_compacto"] = self.r.geometry(); self._salvar_cfg()
        self.compacto = False
        self.topo.pack(fill="x", padx=20, pady=(14, 8), before=self.corpo)
        self.barra_abas.pack(fill="x", padx=20, before=self.corpo)
        self.sep.pack(fill="x", before=self.corpo)
        esc = self.r.winfo_fpixels("1i") / 96
        self.r.minsize(int(420 * esc), int(560 * esc))
        if self._geo_normal:
            self.r.geometry(self._geo_normal)
        self.r.attributes("-topmost", bool(self.cfg.get("sempre_no_topo", True)))
        if render:
            self._render(forcar=True)

    def _tela_compacta(self):
        """Só o essencial pra deixar aberto jogando: o próximo item, o que dá pra comprar agora e o ouro."""
        a, d = self.analise, self.corpo.dentro
        it = motor.PATCH.itens if motor.PATCH else {}
        f = tk.Frame(d, bg=COR["bg"]); f.pack(fill="x", padx=14, pady=(12, 0))
        if a and a.get("item"):
            l = tk.Frame(f, bg=COR["bg"]); l.pack(fill="x")
            self._icone(l, "item", a["item"], it[a["item"]]["nome"], 44, borda=COR["ouro"]).pack(side="left", padx=(0, 10), anchor="n")
            col = tk.Frame(l, bg=COR["bg"]); col.pack(side="left", fill="x", expand=True)
            agora = a["agora"] == a["item"]
            tk.Label(col, text="COMPRA AGORA" if agora else "PRÓXIMO ITEM", bg=COR["bg"],
                     fg=COR["bom"] if agora else COR["mut"], font=(FB, 8)).pack(anchor="w")
            tk.Label(col, text=it[a["item"]]["nome"], bg=COR["bg"], fg=COR["txt"], font=(FB, 12), anchor="w",
                     justify="left").pack(anchor="w")
            if a["agora"] and not agora:
                l2 = tk.Frame(f, bg=COR["bg"]); l2.pack(fill="x", pady=(8, 0))
                self._icone(l2, "item", a["agora"], it[a["agora"]]["nome"], 22).pack(side="left", padx=(0, 8))
                lb = tk.Label(l2, text=f"Já dá: {it[a['agora']]['nome']}", bg=COR["bg"], fg=COR["txt"], font=(F, 9),
                              anchor="w", justify="left", wraplength=max(self.corpo.largura() - 70, 150))
                self._wraps.append((lb, 70)); lb.pack(side="left", fill="x")
            elif not agora and a.get("dica_ouro"):
                lb = tk.Label(f, text=a["dica_ouro"], bg=COR["bg"], fg=COR["mut"], font=(F, 9), anchor="w", justify="left",
                              wraplength=max(self.corpo.largura() - 30, 150))
                self._wraps.append((lb, 30)); lb.pack(anchor="w", pady=(8, 0))
        else:
            tk.Label(f, text="Esperando a partida carregar…" if not a else a["porque"], bg=COR["bg"], fg=COR["mut"],
                     font=(F, 10), wraplength=max(self.corpo.largura() - 30, 150), justify="left").pack(anchor="w")
        base = tk.Frame(d, bg=COR["bg"]); base.pack(fill="x", padx=14, pady=(10, 8))
        self._l_ouro = tk.Label(base, text=self._txt_ouro(), bg=COR["bg"], fg=COR["mut"], font=(F, 9))
        self._l_ouro.pack(side="left")
        if a and a.get("situacao") in ("frente", "atras"):
            tk.Label(base, text=" · na frente" if a["situacao"] == "frente" else " · atrás",
                     bg=COR["bg"], fg=COR["bom"] if a["situacao"] == "frente" else COR["ruim"], font=(FB, 9)).pack(side="left")
        Link(base, "abrir tudo", lambda e: self._sair_compacto(), COR["bg"]).pack(side="right")

    def _tela_espera(self):
        conectado = self.estado in ("conectado", "draft", "partida")
        tem_hist = bool(((motor.STATS or {}).get("meu") or {}).get("recentes"))
        t = self._col["topo"]
        titulo = "Tudo pronto. Entra numa fila." if conectado else "Abre o LoL e faz login."
        tk.Label(t, text=titulo, bg=COR["bg"], fg=COR["txt"], font=(FX, 18), justify="left").pack(anchor="w", pady=(20, 2))
        self._texto(t, "Quando a seleção de campeões começar, essa janela mostra quem pegar, as runas e a build. "
                       "Na partida ela vira uma janelinha com o próximo item.", COR["mut"], (F, 10)).pack(anchor="w")
        if not (conectado and tem_hist):
            passos = [("Abrir o LoL", conectado), ("Entrar numa fila", False), ("Escolher o campeão com a dica daqui", False)]
            s = self._secao(col="topo")
            atual = next((i for i, (_, feito) in enumerate(passos) if not feito), None)
            for i, (txt, feito) in enumerate(passos):
                l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x", pady=3)
                marca = "✓" if feito else str(i + 1)
                cor = COR["bom"] if feito else COR["txt"] if i == atual else COR["mut"]
                tk.Label(l, text=marca, bg=COR["card"], fg=cor, font=(FB, 12), width=2).pack(side="left")
                tk.Label(l, text=txt, bg=COR["card"], fg=cor, font=(FB if i == atual else F, 11)).pack(side="left", padx=(6, 0))
        if self.estado == "procurando":
            self._texto(t, "Se o LoL já tá aberto e não aparece aqui, fecha e abre o IlhaDraft de novo.",
                        COR["mut"], (F, 9)).pack(anchor="w", pady=(10, 0))
        if not self.pronto:
            return
        # com revisão: ela à esquerda e o resto à direita; sem revisão, o progresso e a pool sobem pra esquerda
        self._coluna("esq")
        tem_rev = self._revisao()
        if tem_rev:
            self._coluna("dir")
        self._progresso()
        if motor.STATS:
            self._pool_no_patch()
        self._coluna("dir")
        if motor.STATS:
            self._bans([], "Bans pra próxima")
        self._historico()
        fs = motor.fonte_stats()
        if fs:
            self._texto(self._col["base"], f"Números: {fs}, Diamante pra cima.", COR["mut"], (F, 8)).pack(anchor="w", pady=(20, 0))
        else:
            s = self._secao("Dados")
            self._texto(s, "Ainda sem partidas baixadas. As dicas funcionam, mas com partidas reais do patch "
                           "os números ficam bem mais certos.", COR["mut"]).pack(anchor="w")
            if not coletor.chave_api():
                Botao(s, "Colocar a chave da Riot", self._abrir_config, grande=False).pack(anchor="w", pady=(10, 0))
            elif self._coletando():
                self._texto(s, "Baixando agora em segundo plano. Os primeiros números chegam em uns 20 minutos.",
                            COR["bom"]).pack(anchor="w", pady=(6, 0))

    def _revisao(self):
        """A sua última partida (setas pras anteriores) comparada com quem joga o mesmo campeão em Diamante+.
        Devolve True se desenhou a revisão."""
        m = (motor.STATS or {}).get("meu") or {}
        rec = m.get("recentes") or []
        chegando = (time.time() - self.fim_partida < 900 and
                    not any(r.get("inicio", 0) + r.get("duracao", 0) > self.fim_partida - 600 for r in rec[:1]))
        if chegando:
            s = self._secao("Partida que acabou")
            self._texto(s, "Puxando ela da Riot. Costuma levar de 1 a 5 minutos, a tela muda sozinha.",
                        COR["mut"]).pack(anchor="w")
        if not rec:
            if coletor.chave_api() and coletor.riot_id_config():
                s = self._secao("Suas partidas")
                self._texto(s, "Baixando o seu histórico. Aparece aqui em uns minutos.", COR["mut"]).pack(anchor="w")
            return False
        self.rev_idx = max(0, min(self.rev_idx, len(rec) - 1))
        jogo = rec[self.rev_idx]
        r = motor.revisao(jogo)
        quando = time.strftime("%d/%m %H:%M", time.localtime(jogo.get("inicio", 0)))
        box = self._secao("Sua última partida" if self.rev_idx == 0 else f"Partida de {quando}",
                          meta=f"{self.rev_idx + 1} de {len(rec)}" if len(rec) > 1 else None)
        cor_r = COR["bom"] if r["venceu"] else COR["ruim"]
        cab = tk.Frame(box, bg=COR["card"]); cab.pack(fill="x")
        self._campeao(cab, r["campeao"], 48, borda=cor_r).pack(side="left", padx=(0, 12))
        col = tk.Frame(cab, bg=COR["card"]); col.pack(side="left", fill="x", expand=True)
        tk.Label(col, text=r["titulo"], bg=COR["card"], fg=cor_r, font=(FB, 12), anchor="w", justify="left",
                 wraplength=self._wrap(box, 140)).pack(anchor="w")
        tk.Label(col, text=f"{r['kda']} · {jogo.get('cs', 0)} de CS · {int(jogo.get('duracao', 0)) // 60} min · {quando}",
                 bg=COR["card"], fg=COR["mut"], font=(F, 9)).pack(anchor="w")
        if len(rec) > 1:
            nav = tk.Frame(box, bg=COR["card"]); nav.pack(fill="x", pady=(8, 0))
            if self.rev_idx + 1 < len(rec):
                Link(nav, "‹ anterior", lambda e: self._mudar_rev(1), COR["card"]).pack(side="left")
            if self.rev_idx > 0:
                Link(nav, "próxima ›", lambda e: self._mudar_rev(-1), COR["card"]).pack(side="right")

        # os números de relance, depois o porquê
        if r["tabela"]:
            g = tk.Frame(box, bg=COR["card"]); g.pack(fill="x", pady=(12, 0))
            n = len(r["tabela"][:4])
            larg = (self._larg_de(box) - 6 * (n - 1)) // n
            for k, (rot, seu, ref_) in enumerate(r["tabela"][:4]):
                g.columnconfigure(k, weight=1, uniform="t")
                t = tk.Frame(g, bg=COR["tile"], padx=10, pady=8)
                t.grid(row=0, column=k, sticky="nsew", padx=(0 if k == 0 else 6, 0))
                tk.Label(t, text=str(seu), bg=COR["tile"], fg=COR["txt"], font=(FX, 14)).pack(anchor="w")
                tk.Label(t, text=rot.replace("Mortes antes dos 14", "mortes até 14").replace("Primeiro item", "1º item")
                         .lower(), bg=COR["tile"], fg=COR["mut"], font=(F, 8),
                         anchor="w", justify="left", wraplength=max(larg - 20, 50)).pack(anchor="w")
                ref_t = None if ref_ is None else (f"{ref_:.0f}" if isinstance(ref_, float) and ref_ >= 10 else
                                                   f"{ref_:.1f}" if isinstance(ref_, float) else str(ref_))
                if ref_t:
                    tk.Label(t, text=f"elo {ref_t}", bg=COR["tile"], fg=COR["mut"], font=(F, 8)).pack(anchor="w")
        if r["linhas"]:
            lista = tk.Frame(box, bg=COR["card"]); lista.pack(fill="x", pady=(10, 0))
            for tom, txt in r["linhas"]:
                l = tk.Frame(lista, bg=COR["card"]); l.pack(fill="x", pady=(6, 0))
                tk.Label(l, text="●", bg=COR["card"], fg=COR.get(tom, COR["mut"]), font=(F, 8)).pack(
                    side="left", anchor="n", padx=(0, 8), pady=(3, 0))
                self._texto(l, txt, COR["txt"], (F, 10), folga=104).pack(side="left", fill="x")

        cv = jogo.get("curva")
        ref = (motor._linha_st(r["campeao"]).get("curva") or {}) if r["campeao"] else {}
        if cv and len(cv.get("cs", [])) >= 3:
            box = self._secao("Como foi a lane")
            tk.Label(box, text="CS por minuto", bg=COR["card"], fg=COR["txt"], font=(FB, 9)).pack(anchor="w", pady=(0, 2))
            g = self._grafico_cs(box, cv["cs"], ref.get("cs"))
            if g:
                g.pack(fill="x")
            if r["rival"] and any(v is not None for v in cv.get("ouro_rv", [])):
                dif = [o - rv_ for o, rv_ in zip(cv["ouro"], cv["ouro_rv"]) if rv_ is not None]
                tk.Label(box, text=f"Ouro contra {r['rival']}", bg=COR["card"], fg=COR["txt"],
                         font=(FB, 9)).pack(anchor="w", pady=(14, 2))
                res = self._grafico_ouro(box, dif, r["rival"])
                if res:
                    res[0].pack(fill="x")
            self._texto(box, "Passa o mouse pra ver cada minuto.", COR["mut"], (F, 8)).pack(anchor="w", pady=(4, 0))

        hs = motor.habilidades(r["campeao"]) if r["campeao"] else []
        if jogo.get("ordem"):
            box = self._secao("Habilidades")
            l = tk.Frame(box, bg=COR["card"]); l.pack(fill="x")
            c1 = tk.Frame(l, bg=COR["card"]); c1.pack(side="left")
            tk.Label(c1, text="Você maximizou", bg=COR["card"], fg=COR["mut"], font=(F, 9)).pack(anchor="w", pady=(0, 4))
            self._ordem_hab(c1, r["campeao"], jogo["ordem"], 28).pack(anchor="w")
            if hs and hs[0][0] != jogo["ordem"]:
                c2 = tk.Frame(l, bg=COR["card"]); c2.pack(side="left", padx=(28, 0))
                tk.Label(c2, text="O que mais ganha", bg=COR["card"], fg=COR["mut"], font=(F, 9)).pack(anchor="w", pady=(0, 4))
                self._ordem_hab(c2, r["campeao"], hs[0][0], 28).pack(anchor="w")

        if r["rival"]:
            box = self._secao(f"Anotação contra {r['rival']}")
            self._mostrar_notas(box, r["rival"], titulo=False)
            self._campo_nota(box, r["rival"], r["campeao"])
        return True

    def _progresso(self):
        """Rumo ao Mestre: elo, PdL que faltam, gráfico, vitórias e derrotas por semana e o campeão que mais rende."""
        p = motor.progresso()
        if not p:
            return
        s = self._secao("Rumo ao Mestre")
        l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x")
        tk.Label(l, text=p["elo"], bg=COR["card"], fg=COR["txt"], font=(FX, 16)).pack(side="left")
        tk.Label(l, text=f"  {p['pdl']} PdL", bg=COR["card"], fg=COR["mut"], font=(FB, 11)).pack(side="left", pady=(4, 0))
        if p["faltam"]:
            self._texto(s, f"Faltam {p['faltam']} PdL pro Mestre: umas {p['vitorias_liquidas']} vitórias a mais que derrotas.",
                        COR["txt"], (F, 10)).pack(anchor="w", pady=(4, 0))
        else:
            self._texto(s, "Você chegou no Mestre.", COR["bom"], (FB, 10)).pack(anchor="w", pady=(4, 0))
        g = self._grafico_pdl(s, p)
        if g:
            g.pack(fill="x", pady=(10, 0))
        if p["semanas"]:
            t = tk.Frame(s, bg=COR["card"]); t.pack(fill="x", pady=(10, 0))
            sems = list(p["semanas"].items())[-4:]
            for k, (sem, (v, d_)) in enumerate(sems):
                t.columnconfigure(k, weight=1, uniform="s")
                c = tk.Frame(t, bg=COR["tile"], padx=10, pady=6)
                c.grid(row=0, column=k, sticky="nsew", padx=(0 if k == 0 else 6, 0))
                tk.Label(c, text=f"semana {sem.split('-')[1]}", bg=COR["tile"], fg=COR["mut"], font=(F, 8)).pack(anchor="w")
                cor = COR["bom"] if v > d_ else COR["ruim"] if d_ > v else COR["txt"]
                tk.Label(c, text=f"{v}V {d_}D", bg=COR["tile"], fg=cor, font=(FB, 10)).pack(anchor="w")
        if p["melhor"]:
            nome, j, v = p["melhor"]
            l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x", pady=(12, 0))
            self._campeao(l, nome, 30).pack(side="left", padx=(0, 10))
            self._texto(l, f"Quem mais rende pra você: {nome}, {v}V {j - v}D na solo.", COR["txt"], (F, 10),
                        folga=126).pack(side="left", fill="x")

    def _pool_no_patch(self):
        pool = motor.forca_pool()
        if not any(j for _, j, _, _ in pool):
            return
        s = self._secao("Sua pool no patch", meta=motor.STATS.get("patch", ""))
        g = tk.Frame(s, bg=COR["card"]); g.pack(fill="x")
        for i, (nome, j, v, pick) in enumerate(pool):
            g.columnconfigure(i, weight=1, uniform="p")
            t = tk.Frame(g, bg=COR["tile"], padx=6, pady=10)
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
            self._campeao(t, nome, 36, borda=COR["ouro"] if i == 0 and j >= 15 else None).pack()
            tk.Label(t, text=nome, bg=COR["tile"], fg=COR["txt"], font=(FB, 9)).pack(pady=(6, 0))
            if j:
                txt, cor = self._wr_txt(j, v)
                tk.Label(t, text=txt, bg=COR["tile"], fg=cor, font=(FB, 11)).pack()
                tk.Label(t, text=f"{j} jogos", bg=COR["tile"], fg=COR["mut"], font=(F, 8)).pack()
            else:
                tk.Label(t, text="sem jogos", bg=COR["tile"], fg=COR["mut"], font=(F, 8)).pack()

    def _historico(self):
        m = (motor.STATS or {}).get("meu") or {}
        rec = m.get("recentes") or []
        pad = motor.padroes()
        if pad:
            s = self._secao(f"Nos seus últimos {min(len(rec), 10)} jogos")
            for tom, txt in pad:
                l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x", pady=3)
                tk.Label(l, text="●", bg=COR["card"], fg=COR.get(tom, COR["mut"]), font=(F, 8)).pack(
                    side="left", anchor="n", padx=(0, 8), pady=(3, 0))
                self._texto(l, txt, COR["txt"], (F, 10), folga=104).pack(side="left", fill="x")
        camp = sorted((m.get("campeoes") or {}).items(), key=lambda kv: -kv[1][0])[:5]
        if camp and motor.PATCH:
            s = self._secao("Seus campeões", meta=f"{m['vitorias']}V {m['jogos'] - m['vitorias']}D nas ranqueadas")
            linha = tk.Frame(s, bg=COR["card"]); linha.pack(fill="x")
            k = 0
            for cid, (j, v) in camp:
                nome = motor.PATCH.nome(int(cid))
                if not nome:
                    continue
                linha.columnconfigure(k, weight=1, uniform="c")
                f = tk.Frame(linha, bg=COR["tile"], padx=6, pady=8)
                f.grid(row=0, column=k, sticky="nsew", padx=(0 if k == 0 else 6, 0))
                self._campeao(f, nome, 32).pack()
                cor = COR["bom"] if v / j >= 0.52 else COR["ruim"] if v / j <= 0.48 else COR["txt"]
                tk.Label(f, text=f"{v}V {j - v}D", bg=COR["tile"], fg=cor, font=(FB, 9)).pack(pady=(4, 0))
                k += 1

    def _mudar_rev(self, passo):
        self.rev_idx += passo
        self._render(forcar=True)

    # -------------------------------------------------------------- tela: draft e partida
    def _tela(self, modo):
        s, res = self.sessao, self.res or {"rival": None, "lista": [], "time": []}
        rv = res["rival"]
        c, chamada = self._destaque()
        if s.get("posicao") and s["posicao"] != "top":
            t = self._col["topo"]
            f = tk.Frame(t, bg=COR["med"], padx=12, pady=8); f.pack(fill="x", pady=(G, 0))
            f._larg = t._lw - 24
            self._texto(f, f"Você caiu de {NOME_POS.get(s['posicao'], s['posicao'])}. As dicas daqui são pro top.",
                        "#1a1505", (FB, 10)).pack(anchor="w")
        aba = self.aba[modo]
        self._coluna("esq")
        if not c:
            self._linha_rival(rv)
            return
        if modo == "jogo":
            if aba == "Agora":
                self._aba_agora(c, rv)
            elif aba == "Itens":
                self._aba_itens(c, rv, res)
            else:
                self._aba_lane(rv, res, modo)
        else:
            if aba == "Pick":
                self._aba_pick(c, rv, res, chamada)
            elif aba == "Runas":
                self._aba_runas(c, rv)
            elif aba == "Itens":
                self._aba_itens(c, rv, res)
            else:
                self._aba_lane(rv, res, modo)
        self._rodape()

    def _linha_rival(self, rv):
        sess = self.sessao or {}
        duv = (self.res or {}).get("duvida") or []
        if duv and not self.rival_forcado and not sess.get("rival_top"):
            # não dá pra saber pelo draft: pergunta em vez de chutar
            s = self._secao("Quem é o top deles?", meta="toca pra confirmar")
            self._texto(s, "Os dois jogam de top nesse patch. Enquanto você não confirma, a dica vale pros dois.",
                        COR["mut"], (F, 9)).pack(anchor="w", pady=(0, 10))
            g = tk.Frame(s, bg=COR["card"]); g.pack(fill="x")
            for k, (nome, p) in enumerate(duv):
                g.columnconfigure(k, weight=1, uniform="d")
                t = tk.Frame(g, bg=COR["tile"], padx=10, pady=10, cursor="hand2", highlightthickness=1,
                             highlightbackground=COR["borda"], highlightcolor=COR["borda"])
                t.grid(row=0, column=k, sticky="nsew", padx=(0 if k == 0 else 8, 0))
                lin = tk.Frame(t, bg=COR["tile"]); lin.pack(anchor="w")
                self._campeao(lin, nome, 40).pack(side="left", padx=(0, 10))
                col = tk.Frame(lin, bg=COR["tile"]); col.pack(side="left")
                tk.Label(col, text=nome, bg=COR["tile"], fg=COR["txt"], font=(FB, 11)).pack(anchor="w")
                tk.Label(col, text=f"{p:.0%} de chance", bg=COR["tile"], fg=COR["mut"], font=(F, 9)).pack(anchor="w")
                self._clicavel(t, lambda n=nome: self._rival(n))
                self._hover(t)
            Link(s, "não é nenhum dos dois", self._menu_rival, COR["card"]).pack(anchor="w", pady=(10, 0))
            return
        s = self._secao("Contra")
        l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x")
        if rv:
            self._campeao(l, rv, 36).pack(side="left", padx=(0, 12))
            tk.Label(l, text=rv, bg=COR["card"], fg=COR["txt"], font=(FB, 13)).pack(side="left")
            certo = self.rival_forcado or (sess.get("rival_top") and rv == sess["rival_top"])
            if not certo:
                tk.Label(l, text="provável", bg=COR["tile"], fg=COR["mut"], font=(F, 8), padx=6, pady=1).pack(
                    side="left", padx=10, pady=(3, 0))
        else:
            tk.Label(l, text="Top deles ainda não escolheu", bg=COR["card"], fg=COR["txt"], font=(FB, 12)).pack(side="left")
        Link(l, "trocar" if rv else "já sei quem é", self._menu_rival, COR["card"]).pack(side="right")
        prov = (self.res or {}).get("blind") or []
        if not rv and prov:
            self._texto(s, "Blind: o pick tem que aguentar os tops mais jogados agora.", COR["mut"], (F, 9)).pack(
                anchor="w", pady=(10, 6))
            g = tk.Frame(s, bg=COR["card"]); g.pack(anchor="w")
            for nome, p in prov[:6]:
                f = tk.Frame(g, bg=COR["card"]); f.pack(side="left", padx=(0, 10))
                self._campeao(f, nome, 30).pack()
                tk.Label(f, text=f"{p:.0%}", bg=COR["card"], fg=COR["mut"], font=(F, 8)).pack()
                self._clicavel(f, lambda n=nome: self._rival(n))   # tocar = é esse o top deles

    def _aba_pick(self, c, rv, res, chamada):
        self._coluna("esq")
        self._linha_rival(rv)
        item = next((x for x in res.get("lista", []) if x["campeao"] == motor.info(c)["name"]), None)
        if item:
            nota_mu, motivos, rotulo = item["matchup"], item["motivos"], item["rotulo"]
        elif rv:
            nota_mu, motivos, _ = motor.matchup(c, rv); rotulo = ""
        else:
            nota_mu, motivos, rotulo = 0, [], ""
        frase, cor_v = veredito(nota_mu, rv, rotulo)
        duv = (res.get("duvida") or []) if not self.rival_forcado and not (self.sessao or {}).get("rival_top") else []
        if duv and rv:
            frase = ("Bom contra os dois" if nota_mu >= 0.5 else "Dá pra jogar contra os dois" if nota_mu > -0.5
                     else "Arriscado contra um deles")
        nome = motor.info(c)["name"]

        # o cartão principal: quem pegar, o veredito e os números
        s = self._secao(chamada)
        l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x")
        self._campeao(l, c, 84, borda=cor_v).pack(side="left", padx=(0, 16))
        col = tk.Frame(l, bg=COR["card"]); col.pack(side="left", fill="x", expand=True)
        tk.Label(col, text=nome, bg=COR["card"], fg=COR["txt"], font=(FX, 24)).pack(anchor="w")
        tk.Label(col, text=frase, bg=COR["card"], fg=cor_v, font=(FB, 12), justify="left", anchor="w",
                 wraplength=self._wrap(s, 160)).pack(anchor="w")
        extra = []
        if motor.norm(c) in motor.POOL_N:
            extra.append("da sua pool")
        pts = (self.maes or {}).get(nome)
        if pts and pts >= 20000:
            extra.append(f"{pts / 1000:.0f} mil de maestria")
        if extra:
            tk.Label(col, text=" · ".join(extra), bg=COR["card"], fg=COR["mut"], font=(F, 9)).pack(anchor="w", pady=(2, 0))
        num = motor.numeros(c, rv)
        meu = num.get("meu") or {}
        blocos = []
        if num["mu"]:
            blocos.append((num["mu"], f"contra {rv}", False))
        if num["geral"]:
            blocos.append((num["geral"], "no top, geral", False))
        if meu.get("mu"):
            blocos.append((meu["mu"], f"você contra {rv}", True))
        elif meu.get("camp"):
            blocos.append((meu["camp"], f"você de {nome}", True))
        self._numeros(s, blocos)
        Botao(s, "Ver runas de " + nome, lambda: self._trocar_aba("draft", "Runas"), cor=COR["tile2"], cor_txt=COR["txt"],
              grande=False).pack(anchor="w", pady=(14, 0))

        if motivos:
            s = self._secao("Por quê")
            mostrar = motivos if self.mais_motivos else motivos[:3]
            for m in mostrar:
                lm = tk.Frame(s, bg=COR["card"]); lm.pack(fill="x", pady=3)
                tk.Label(lm, text="—", bg=COR["card"], fg=COR["mut"], font=(F, 10)).pack(side="left", anchor="n", padx=(0, 8))
                self._texto(lm, m, folga=110).pack(side="left", fill="x")
            if len(motivos) > 3:
                resto = len(motivos) - 3
                Link(s, "menos" if self.mais_motivos else f"mais {resto} motivo{'s' if resto > 1 else ''}",
                     self._alternar_motivos, COR["card"]).pack(anchor="w", pady=(6, 0))

        self._coluna("dir")
        s0 = self.sessao or {}
        if not s0.get("meu") and not s0.get("em_partida"):
            self._bans(s0.get("aliados", []) + s0.get("inimigos", []) + s0.get("banidos", []))
        self._mostrar_notas(None, rv)
        outros = [x for x in res.get("lista", []) if x["campeao"] != nome][:4]
        if outros:
            s = self._secao("Também dá")
            grade = tk.Frame(s, bg=COR["card"]); grade.pack(fill="x")
            for i, x in enumerate(outros):
                grade.columnconfigure(i, weight=1, uniform="o")
                _, cx = veredito(x["matchup"], rv, x["rotulo"])
                t = tk.Frame(grade, bg=COR["tile"], padx=4, pady=10, cursor="hand2")
                t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
                self._campeao(t, x["campeao"], 40).pack()
                tk.Label(t, text=x["campeao"], bg=COR["tile"], fg=COR["txt"], font=(FB, 9)).pack(pady=(6, 0))
                n = motor.numeros(x["campeao"], rv)["mu"]
                sub = f"{n[1] / n[0]:.0%} em {n[0]}" if n else ("pool" if x["pool"] else " ")
                tk.Label(t, text=sub, bg=COR["tile"], fg=cx if n else COR["mut"], font=(F, 8)).pack()
                self._clicavel(t, lambda nn=x["campeao"]: self._ver(nn))
            Link(s, "ver outro campeão", self._menu_outro, COR["card"]).pack(anchor="w", pady=(10, 0))

    def _numeros(self, pai, itens):
        """Blocos de número lado a lado e do mesmo tamanho. itens: [(par (jogos, vitórias), legenda, recorde)].
        recorde=True mostra 'XV YD' (o seu histórico, com poucos jogos)."""
        if not itens:
            return
        g = tk.Frame(pai, bg=pai["bg"]); g.pack(fill="x", pady=(14, 0))
        larg = (self._larg_de(pai) - 8 * (len(itens) - 1)) // len(itens)
        for k, (par, legenda, recorde) in enumerate(itens):
            j, v = par
            wr = v / j
            cor = COR["bom"] if wr >= 0.52 else COR["ruim"] if wr <= 0.48 else COR["txt"]
            g.columnconfigure(k, weight=1, uniform="n")
            f = tk.Frame(g, bg=COR["tile"], padx=12, pady=8)
            f.grid(row=0, column=k, sticky="nsew", padx=(0 if k == 0 else 8, 0))
            tk.Label(f, text=f"{v}V {j - v}D" if recorde else f"{wr:.0%}", bg=COR["tile"], fg=cor, font=(FX, 15)).pack(anchor="w")
            tk.Label(f, text=legenda if recorde else f"{legenda} · {j} jogos", bg=COR["tile"], fg=COR["mut"],
                     font=(F, 9), justify="left", anchor="w", wraplength=max(larg - 26, 60)).pack(anchor="w")

    def _aba_runas(self, c, rv):
        nome = motor.info(c)["name"]
        rn = motor.runas(c, rv)
        self._coluna("esq")
        s = self._secao("Runas", meta=nome)
        l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x")
        self._icone(l, "runa", rn["selectedPerkIds"][0], rn["ks"], 56).pack(side="left", padx=(0, 14))
        col = tk.Frame(l, bg=COR["card"]); col.pack(side="left", fill="x")
        tk.Label(col, text=rn["ks"], bg=COR["card"], fg=COR["txt"], font=(FB, 14), justify="left", anchor="w",
                 wraplength=self._wrap(s, 150)).pack(anchor="w")
        tk.Label(col, text=f"{rn['arvore']} + {rn['sec_arvore']}", bg=COR["card"], fg=COR["mut"], font=(F, 10)).pack(anchor="w")
        g = tk.Frame(s, bg=COR["tile"], padx=12, pady=8); g.pack(fill="x", pady=(14, 0))
        for rid, n in zip(rn["selectedPerkIds"][1:6], rn["menores"] + rn["sec"]):
            linha = tk.Frame(g, bg=COR["tile"]); linha.pack(fill="x", pady=2)
            self._icone(linha, "runa", rid, n, 28).pack(side="left", padx=(0, 10))
            tk.Label(linha, text=n, bg=COR["tile"], fg=COR["txt"], font=(F, 10)).pack(side="left")
        self._texto(g, "Fragmentos: " + " · ".join(rn["frag"]), COR["mut"], (F, 9), folga=104).pack(anchor="w", pady=(6, 0))
        self._texto(s, rn["motivo"], COR["txt"], (F, 10)).pack(anchor="w", pady=(12, 0))
        lb = tk.Frame(s, bg=COR["card"]); lb.pack(fill="x", pady=(14, 0))
        Botao(lb, "Colocar runas", self._runas).pack(side="left")
        self._retorno(lb, "runas", c)

        self._coluna("dir")
        par, txt, motivo = motor.feiticos(c, rv)
        s = self._secao("Feitiços")
        l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x")
        for fid, n in zip(par, txt.split(" + ")):
            self._icone(l, "feitico", fid, n, 36).pack(side="left", padx=(0, 6))
        tk.Label(l, text=txt, bg=COR["card"], fg=COR["txt"], font=(FB, 12)).pack(side="left", padx=(8, 0))
        self._texto(s, motivo, COR["txt"], (F, 10)).pack(anchor="w", pady=(10, 0))
        lb = tk.Frame(s, bg=COR["card"]); lb.pack(fill="x", pady=(14, 0))
        Botao(lb, "Colocar feitiços", self._feiticos, cor=COR["tile2"], cor_txt=COR["txt"]).pack(side="left")
        self._retorno(lb, "feiticos", c)

        hs = motor.habilidades(nome)
        if hs:
            s = self._secao("Habilidades")
            for k, (ordem, j, v) in enumerate(hs[:2]):
                l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x", pady=(0, 10))
                self._ordem_hab(l, nome, ordem, 32 if k == 0 else 24).pack(side="left")
                col = tk.Frame(l, bg=COR["card"]); col.pack(side="left", padx=(14, 0))
                txt, cor = self._wr_txt(j, v)
                tk.Label(col, text=txt, bg=COR["card"], fg=cor, font=(FB, 12 if k == 0 else 10)).pack(anchor="w")
                tk.Label(col, text=("o que mais ganha" if k == 0 else "outra opção") + f" · {j} jogos", bg=COR["card"],
                         fg=COR["mut"], font=(F, 8)).pack(anchor="w")
            self._texto(s, "A ultimate sobe sempre que dá (6, 11 e 16).", COR["mut"], (F, 9)).pack(anchor="w")

    # -------------------------------------------------------------- habilidades
    def _ordem_hab(self, pai, campeao, ordem, tam=28):
        """Os ícones de Q, W e E na ordem de maximizar, com a tecla embaixo de cada um."""
        habs = {h["tecla"]: h for h in (icones.habilidades(motor.PATCH, campeao, self._baixou) or [])}
        bg = pai["bg"]
        l = tk.Frame(pai, bg=bg)
        for n, t in enumerate(ordem):
            if n:
                tk.Label(l, text="›", bg=bg, fg=COR["mut"], font=(FB, 12)).pack(side="left", padx=4)
            c = tk.Frame(l, bg=bg); c.pack(side="left")
            h = habs.get(t)
            self._icone(c, "habilidade", h["img"] if h else None, t, tam).pack()
            tk.Label(c, text=t, bg=bg, fg=COR["txt"], font=(FB, 8)).pack()
        return l

    # -------------------------------------------------------------- gráficos (Canvas)
    def _canvas(self, pai, altura, desenhar, dica):
        """Canvas que se redesenha na largura disponível. desenhar(cv, w, h) desenha e devolve uma função
        x -> índice; dica(i) dá o texto da linha de foco (passar o mouse mostra o valor do minuto)."""
        cv = tk.Canvas(pai, height=altura, bg=pai["bg"], highlightthickness=0)
        estado = {}

        def redesenhar(_e=None):
            w = max(cv.winfo_width(), 200)
            cv.delete("all")
            estado["x"] = desenhar(cv, w, altura)

        def mover(e):
            cv.delete("foco")
            f = estado.get("x")
            if not f:
                return
            i, x = f(e.x)
            if i is None:
                return
            cv.create_line(x, 4, x, altura - 18, fill=COR["mut"], dash=(2, 3), tags="foco")
            t = dica(i)
            ancora = "nw" if x < cv.winfo_width() * 0.6 else "ne"
            cv.create_text(x + (6 if ancora == "nw" else -6), 4, text=t, anchor=ancora, fill=COR["txt"],
                           font=(FB, 8), tags="foco")

        cv.bind("<Configure>", redesenhar)
        cv.bind("<Motion>", mover)
        cv.bind("<Leave>", lambda e: cv.delete("foco"))
        return cv

    def _eixo_minutos(self, cv, x0, x1, h, n):
        for m in range(0, n, 5):
            x = x0 + (x1 - x0) * m / max(n - 1, 1)
            cv.create_text(x, h - 4, text=f"{m}", anchor="s", fill=COR["mut"], font=(F, 7))

    def _grafico_cs(self, pai, seu, elo):
        """CS por minuto: você (azul) contra a mediana do elo (cinza tracejado), com o nome no fim de cada linha."""
        n = len(seu)
        if n < 3:
            return None
        elo = (elo or [])[:n]

        def desenhar(cv, w, h):
            x0, x1, y0, y1 = 28, w - 64, 8, h - 18
            topo = max(seu + [v for v in elo if v is not None] + [10]) * 1.1
            X = lambda i: x0 + (x1 - x0) * i / (n - 1)
            Y = lambda v: y1 - (y1 - y0) * v / topo
            for k in range(0, int(topo) + 1, max(int(topo / 3 // 10 * 10), 10)):
                cv.create_line(x0, Y(k), x1, Y(k), fill=VIZ["grade"])
                cv.create_text(x0 - 4, Y(k), text=str(k), anchor="e", fill=COR["mut"], font=(F, 7))
            self._eixo_minutos(cv, x0, x1, h, n)
            fins = []
            if len([v for v in elo if v is not None]) >= 3:
                pts = [c for i, v in enumerate(elo) if v is not None for c in (X(i), Y(v))]
                cv.create_line(*pts, fill=VIZ["ref"], width=2, dash=(5, 3))
                fins.append((Y(elo[-1]), "elo", VIZ["ref"], elo[-1]))
            cv.create_line(*[c for i, v in enumerate(seu) for c in (X(i), Y(v))], fill=VIZ["voce"], width=2)
            fins.append((Y(seu[-1]), "você", VIZ["voce"], seu[-1]))
            if len(fins) == 2 and abs(fins[0][0] - fins[1][0]) < 13:     # nomes não se sobrepõem
                meio = (fins[0][0] + fins[1][0]) / 2
                a, b = sorted(fins, key=lambda f: f[0])
                fins = [(meio - 7, *a[1:]), (meio + 7, *b[1:])]
            for y, nome, cor, v in fins:
                cv.create_line(x1 + 6, y, x1 + 14, y, fill=cor, width=2)
                cv.create_text(x1 + 18, y, text=f"{nome} {v:.0f}", anchor="w", fill=COR["txt"], font=(F, 8))
            return lambda ex: (lambda i: (i, X(i)))(max(0, min(n - 1, round((ex - x0) / (x1 - x0) * (n - 1)))))

        def dica(i):
            e = elo[i] if i < len(elo) and elo[i] is not None else None
            return f"min {i} · você {seu[i]}" + (f" · elo {e:.0f}" if e is not None else "")
        return self._canvas(pai, 118, desenhar, dica)

    def _grafico_ouro(self, pai, dif, rival):
        """Diferença de ouro contra o rival minuto a minuto: barras pra cima (azul) na frente, pra baixo (vermelho)
        atrás. Marca o minuto em que a lane virou de vez."""
        n = len(dif)
        if n < 3:
            return None
        # "virou": o último minuto em que o sinal trocou de verdade (sair do zero no começo não conta),
        # e só se no fim a diferença for de 300+ de ouro
        virou, antes = None, 0
        for i, v in enumerate(dif):
            if abs(v) < 100:
                continue
            sinal = 1 if v > 0 else -1
            if antes and sinal != antes:
                virou = i
            antes = sinal
        if virou is not None and abs(dif[-1]) < 300:
            virou = None

        def desenhar(cv, w, h):
            x0, x1, y0, y1 = 40, w - 10, 14, h - 18
            m = max(max(abs(v) for v in dif), 300)
            meio = (y0 + y1) / 2
            Y = lambda v: meio - (y1 - y0) / 2 * v / m
            passo = (x1 - x0) / n
            cv.create_line(x0, meio, x1, meio, fill=VIZ["zero"], width=1)
            for v, t in ((m, f"+{m / 1000:.1f}k"), (-m, f"-{m / 1000:.1f}k")):
                cv.create_text(x0 - 4, Y(v), text=t, anchor="e", fill=COR["mut"], font=(F, 7))
            for i, v in enumerate(dif):
                if not v:
                    continue
                xa, xb = x0 + i * passo + 1, x0 + (i + 1) * passo - 1      # 2 px de espaço entre as barras
                cv.create_rectangle(xa, min(meio, Y(v)), xb, max(meio, Y(v)), fill=VIZ["voce"] if v > 0 else VIZ["neg"],
                                    outline="")
            if virou is not None:
                xv = x0 + virou * passo
                cv.create_line(xv, y0 - 4, xv, y1, fill=COR["txt"], dash=(2, 2))
                cv.create_text(xv + 4, y0 - 6, text=f"virou aos {virou} min", anchor="nw", fill=COR["txt"], font=(FB, 8))
            self._eixo_minutos(cv, x0 + passo / 2, x1 - passo / 2, h, n)
            return lambda ex: (lambda i: (i, x0 + (i + 0.5) * passo))(max(0, min(n - 1, int((ex - x0) / passo))))

        def dica(i):
            v = dif[i]
            return f"min {i} · " + (f"{v:+d} de ouro" if v else "parelho") + f" contra {rival}"
        return self._canvas(pai, 104, desenhar, dica), virou

    def _grafico_pdl(self, pai, prog):
        """PdL ao longo do tempo, com a linha do Mestre no alto."""
        pts = [(t, v) for t, v in prog["historico"] if v is not None]
        if len(pts) < 2:
            return None
        base = min(min(v for _, v in pts), prog["inicio_diamante"])
        topo = max(max(v for _, v in pts), prog["mestre"]) + 20

        def desenhar(cv, w, h):
            x0, x1, y0, y1 = 34, w - 54, 8, h - 8
            t0, t1 = pts[0][0], max(pts[-1][0], pts[0][0] + 1)
            X = lambda t: x0 + (x1 - x0) * (t - t0) / (t1 - t0)
            Y = lambda v: y1 - (y1 - y0) * (v - base) / (topo - base)
            for k in range(int(base // 100 * 100), int(topo), 100):
                if k < base:
                    continue
                cv.create_line(x0, Y(k), x1, Y(k), fill=VIZ["grade"])
                tier = motor.TIERS[min(k // 400, len(motor.TIERS) - 1)]
                rot = "Mestre" if k >= prog["mestre"] else f"{motor.TIER_PT[tier][0]}{motor.DIVS[(k % 400) // 100]}"
                cv.create_text(x0 - 4, Y(k), text=rot, anchor="e", fill=COR["mut"], font=(F, 7))
            cv.create_line(x0, Y(prog["mestre"]), x1, Y(prog["mestre"]), fill=COR["ouro"], dash=(4, 3))
            cv.create_line(*[c for t, v in pts for c in (X(t), Y(v))], fill=VIZ["voce"], width=2)
            ult = pts[-1]
            cv.create_oval(X(ult[0]) - 4, Y(ult[1]) - 4, X(ult[0]) + 4, Y(ult[1]) + 4, fill=VIZ["voce"], outline=pai["bg"], width=2)
            cv.create_text(x1 + 8, Y(ult[1]), text="agora", anchor="w", fill=COR["txt"], font=(F, 8))
            xs = [X(t) for t, _ in pts]
            return lambda ex: (lambda i: (i, xs[i]))(min(range(len(xs)), key=lambda k: abs(xs[k] - ex)))

        def dica(i):
            t, v = pts[i]
            return time.strftime("%d/%m", time.localtime(t)) + " · " + motor.elo_de(v)
        return self._canvas(pai, 120, desenhar, dica)

    # -------------------------------------------------------------- anotações por rival
    def _notas_de(self, rival):
        return self.notas.get(motor.info(rival)["name"], []) if rival else []

    def _mostrar_notas(self, pai, rival, titulo=True):
        notas = self._notas_de(rival)
        if not notas:
            return
        s = self._secao(f"Sua anotação contra {rival}") if titulo else pai
        for k, n in reversed(list(enumerate(notas))[-3:]):
            box = tk.Frame(s, bg=COR["tile"], padx=12, pady=8); box.pack(fill="x", pady=(0, 6))
            topo = tk.Frame(box, bg=COR["tile"]); topo.pack(fill="x")
            tk.Label(topo, text=time.strftime("%d/%m", time.localtime(n["quando"])) + (f" · de {n['campeao']}" if n.get("campeao") else ""),
                     bg=COR["tile"], fg=COR["mut"], font=(F, 8)).pack(side="left")
            Link(topo, "apagar", lambda e, k=k: self._apagar_nota(rival, k), COR["tile"]).pack(side="right")
            self._texto(box, n["texto"], COR["txt"], (F, 10), folga=104).pack(anchor="w", pady=(2, 0))

    def _campo_nota(self, pai, rival, campeao):
        """Campo pra escrever o que aprendeu contra o rival. Aparece no draft na próxima vez contra ele."""
        l = tk.Frame(pai, bg=pai["bg"]); l.pack(fill="x", pady=(4, 0))
        tk.Label(l, text=f"O que você aprendeu contra {rival}?", bg=pai["bg"], fg=COR["mut"], font=(F, 9)).pack(anchor="w")
        linha = tk.Frame(l, bg=pai["bg"]); linha.pack(fill="x", pady=(6, 0))
        e = tk.Entry(linha, bg=COR["tile2"], fg=COR["txt"], insertbackground=COR["txt"], relief="flat", font=(F, 10))
        e.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

        def salvar(_e=None):
            t = e.get().strip()
            if not t:
                return
            self.notas.setdefault(motor.info(rival)["name"], []).append(
                {"texto": t, "quando": int(time.time()), "campeao": campeao})
            salvar_notas(self.notas)
            self._render(forcar=True)
        e.bind("<Return>", salvar)
        Botao(linha, "Salvar", salvar, grande=False).pack(side="right")

    def _apagar_nota(self, rival, k):
        nome = motor.info(rival)["name"]
        if nome in self.notas and 0 <= k < len(self.notas[nome]):
            self.notas[nome].pop(k)
            if not self.notas[nome]:
                del self.notas[nome]
            salvar_notas(self.notas)
            self._render(forcar=True)

    # -------------------------------------------------------------- ban
    def _bans(self, indisponiveis, titulo="Bane"):
        bans = motor.sugerir_bans(indisponiveis, 3)
        if not bans:
            return
        s = self._secao(titulo)
        g = tk.Frame(s, bg=COR["card"]); g.pack(fill="x")
        larg = max((self._larg_de(s) - 12) // 3, 80)
        for i, (nome, _, mot) in enumerate(bans):
            g.columnconfigure(i, weight=1, uniform="b")
            t = tk.Frame(g, bg=COR["tile"], padx=6, pady=10)
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
            self._campeao(t, nome, 40).pack()
            tk.Label(t, text=nome, bg=COR["tile"], fg=COR["txt"], font=(FB, 10)).pack(pady=(6, 2))
            tk.Label(t, text=mot[0], bg=COR["tile"], fg=COR["mut"], font=(F, 8), wraplength=larg - 14,
                     justify="center").pack()

    def _wr_txt(self, j, v):
        """Winrate com cor. Com menos de 15 jogos fica cinza: ainda é sorte, não tendência."""
        wr = v / j
        if j < 15:
            return f"{wr:.0%}", COR["mut"]
        return f"{wr:.0%}", COR["bom"] if wr >= 0.52 else COR["ruim"] if wr <= 0.48 else COR["txt"]

    def _tabela_de_itens(self, pai, linhas, tenho, com_uso=True):
        """linhas: [(id, jogos, vitórias, % dos jogos ou None)] -> tabela com ícone, nome, quantos usam e quanto ganham."""
        bg = pai["bg"]
        g = tk.Frame(pai, bg=bg); g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        for col, t in ((2, "usam" if com_uso else ""), (3, "ganham")):
            if t:
                tk.Label(g, text=t, bg=bg, fg=COR["mut"], font=(F, 8)).grid(row=0, column=col, sticky="e", padx=(10, 0))
        it = motor.PATCH.itens
        larg_nome = max(self._larg_de(pai) - (150 if com_uso else 110), 100)
        for r, (iid, j, v, uso) in enumerate(linhas, start=1):
            self._icone(g, "item", iid, it[iid]["nome"], 28).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 10))
            nome = it[iid]["nome"] + ("  ✓ você tem" if iid in tenho else "")
            tk.Label(g, text=nome, bg=bg, fg=COR["bom"] if iid in tenho else COR["txt"], font=(F, 10),
                     anchor="w", justify="left", wraplength=larg_nome).grid(row=r, column=1, sticky="w")
            if com_uso and uso is not None:
                tk.Label(g, text=f"{uso:.0%}", bg=bg, fg=COR["mut"], font=(F, 10)).grid(row=r, column=2, sticky="e", padx=(10, 0))
            txt, cor = self._wr_txt(j, v)
            l = tk.Frame(g, bg=bg); l.grid(row=r, column=3, sticky="e", padx=(10, 0))
            tk.Label(l, text=txt, bg=bg, fg=cor, font=(FB, 10)).pack(side="left")
            tk.Label(l, text=f" ({j})", bg=bg, fg=COR["mut"], font=(F, 9)).pack(side="left")

    def _combina(self, titulo, lista, enxuto=False):
        """Itens que combinam com a build e com a runa: ícone, nome, o porquê e quanto ganha quem faz os dois juntos.
        enxuto=True (aba Agora, jogando): uma linha por item, sem caixa."""
        if not lista:
            return
        it = motor.PATCH.itens
        s = self._secao(titulo)
        if enxuto:
            for k, d in enumerate(lista):
                l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x", pady=(0 if k == 0 else 10, 0))
                self._icone(l, "item", d["id"], it[d["id"]]["nome"], 32).pack(side="left", padx=(0, 12), anchor="n")
                col = tk.Frame(l, bg=COR["card"]); col.pack(side="left", fill="x", expand=True)
                tk.Label(col, text=it[d["id"]]["nome"], bg=COR["card"], fg=COR["txt"], font=(FB, 10)).pack(anchor="w")
                self._texto(col, d["motivos"][0], COR["mut"], (F, 9), folga=124).pack(anchor="w")
            return
        for k, d in enumerate(lista):
            box = self._caixa(s); box.pack_configure(pady=(0 if k == 0 else 6, 0))
            l = tk.Frame(box, bg=COR["tile"]); l.pack(fill="x")
            self._icone(l, "item", d["id"], it[d["id"]]["nome"], 36).pack(side="left", padx=(0, 12), anchor="n")
            col = tk.Frame(l, bg=COR["tile"]); col.pack(side="left", fill="x", expand=True)
            tk.Label(col, text=it[d["id"]]["nome"], bg=COR["tile"], fg=COR["txt"], font=(FB, 11), anchor="w").pack(anchor="w")
            if d.get("par"):
                j, v, b = d["par"]
                txt, cor = self._wr_txt(j, v)
                ln = tk.Frame(col, bg=COR["tile"]); ln.pack(anchor="w", pady=(1, 0))
                tk.Label(ln, text=txt, bg=COR["tile"], fg=cor, font=(FB, 9)).pack(side="left")
                tk.Label(ln, text=f" de vitória fazendo os dois ({j} jogos)", bg=COR["tile"], fg=COR["mut"],
                         font=(F, 9)).pack(side="left")
            for m in d["motivos"][:2]:
                self._texto(col, m, COR["mut"], (F, 9), folga=160).pack(anchor="w", pady=(3, 0))

    def _aba_itens(self, c, rv, res):
        perfil = res.get("perfil_inimigo") or motor.analisar_times([], [])[1]
        nome = motor.info(c)["name"]
        vivo = self.ao_vivo if (self.sessao or {}).get("em_partida") else None
        tenho = set((vivo or {}).get("meu", {}).get("itens", []))
        linhas = dict(motor.build(c, perfil, rv))
        tab = motor.tabela_itens(c, rv)
        self._coluna("esq")
        if vivo and tenho:
            s = self._secao("Você tem", meta=nome)
            l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x")
            for iid in sorted((i for i in tenho if motor.item_visivel(i)), key=lambda i: -motor.PATCH.itens[i]["preco"]):
                self._icone(l, "item", iid, motor.PATCH.itens[iid]["nome"], 32).pack(side="left", padx=(0, 4))
        s = self._secao("Começa com", meta=None if vivo else nome)
        self._linha_icones(s, linhas.get("Início", ""))
        ordem = motor.ordem_itens(c, rv)
        if ordem and (ordem["seq"] or ordem["contra"]):
            it = motor.PATCH.itens
            s = self._secao("Ordem que mais ganha")
            for ids, j, v in ordem["seq"][:2]:
                l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x", pady=3)
                for n, iid in enumerate(ids):
                    if n:
                        tk.Label(l, text="›", bg=COR["card"], fg=COR["mut"], font=(FB, 12)).pack(side="left", padx=4)
                    self._icone(l, "item", iid, it[iid]["nome"], 30).pack(side="left")
                txt, cor = self._wr_txt(j, v)
                tk.Label(l, text=f"  {txt}", bg=COR["card"], fg=cor, font=(FB, 10)).pack(side="left")
                tk.Label(l, text=f" ({j})", bg=COR["card"], fg=COR["mut"], font=(F, 9)).pack(side="left")
            if ordem["contra"]:
                l = tk.Frame(s, bg=COR["tile"], padx=10, pady=6); l.pack(fill="x", pady=(8, 0))
                tk.Label(l, text=f"1º item contra {rv}", bg=COR["tile"], fg=COR["mut"], font=(F, 9)).pack(side="left", padx=(0, 8))
                for iid, j, v in ordem["contra"][:2]:
                    self._icone(l, "item", iid, it[iid]["nome"], 24).pack(side="left", padx=(0, 4))
                    txt, cor = self._wr_txt(j, v)
                    tk.Label(l, text=f"{txt} ({j})", bg=COR["tile"], fg=cor, font=(FB, 9)).pack(side="left", padx=(0, 10))
        if tab and tab["nucleo"]:
            s = self._secao("Itens principais", meta=f"{tab['jogos']} jogos de {nome}")
            self._tabela_de_itens(s, tab["nucleo"], tenho)
            if tab["botas"]:
                tk.Frame(s, bg=COR["borda"], height=1).pack(fill="x", pady=(10, 8))
                tk.Label(s, text="Botas", bg=COR["card"], fg=COR["txt"], font=(FB, 9)).pack(anchor="w", pady=(0, 2))
                self._tabela_de_itens(s, tab["botas"], tenho)
            self._texto(s, "usam = em quantos jogos o item aparece · ganham = vitória com ele "
                           "(entre parênteses, os jogos; em cinza, menos de 15 jogos)",
                        COR["mut"], (F, 8)).pack(anchor="w", pady=(10, 0))
        else:
            for k in ("Botas", "Núcleo"):
                if k in linhas:
                    s = self._secao(SECAO_BUILD.get(k, k))
                    self._linha_icones(s, linhas[k])

        self._coluna("dir")
        if tab and tab.get("contra"):
            s = self._secao(f"Contra {rv}", meta="o que o pessoal fez")
            self._tabela_de_itens(s, [(i, j, v, None) for i, j, v in tab["contra"]], tenho, com_uso=False)
        if vivo:
            a = self.analise or {}
            base = list(tenho) + ([a["item"]] if a.get("item") else [])
            ks = vivo["meu"].get("keystone")
            lista = motor.sinergias(c, base, ks, 4, excluir={a.get("item")})
            self._combina("Combina com o que você tá fazendo", lista)
        else:
            nuc = [x[0] for x in (tab or {}).get("nucleo", [])] or motor._nucleo_ids(c, perfil, rv)
            pag = motor.runas(c, rv)
            ks = pag["selectedPerkIds"][0] if pag else None
            if nuc:
                nome1 = motor.PATCH.itens[nuc[0]]["nome"]
                lista = motor.sinergias(c, nuc[:1], ks, 4)
                self._combina(f"Depois de {nome1}" + (f", com {pag['ks']}" if pag else ""), lista)
        if "Situacional" in linhas:
            s = self._secao("Se o jogo pedir")
            self._linha_icones(s, linhas["Situacional"])
        if not vivo:
            s = self._secao("Levar pro jogo")
            self._texto(s, "Manda essa build pra loja do LoL, nos itens recomendados do campeão.", COR["mut"],
                        (F, 9)).pack(anchor="w", pady=(0, 10))
            lb = tk.Frame(s, bg=COR["card"]); lb.pack(fill="x")
            Botao(lb, "Mandar build pro LoL", lambda: self._exportar(c, rv, perfil)).pack(side="left")
            self._retorno(lb, "build", c)

    def _linha_icones(self, s, texto):
        ids = icones.itens_no_texto(motor.PATCH, texto)
        if ids:
            linha = tk.Frame(s, bg=s["bg"]); linha.pack(fill="x")
            for iid in ids[:6]:
                self._icone(linha, "item", iid, motor.PATCH.itens[iid]["nome"], 32).pack(side="left", padx=(0, 4))
        self._texto(s, texto, COR["mut"] if ids else COR["txt"], (F, 9 if ids else 10)).pack(anchor="w", pady=(8 if ids else 0, 0))

    def _aba_lane(self, rv, res, modo):
        s = self.sessao or {}
        self._coluna("esq")
        if rv:
            sec = self._secao(f"Lane contra {rv}")
            dica = motor.dica(rv)
            self._texto(sec, dica or "Sem anotação pra esse matchup ainda. Dá pra escrever a sua em dados.py → DICAS.",
                        COR["txt"] if dica else COR["mut"], (F, 10)).pack(anchor="w")
        vivo = self.ao_vivo if modo == "jogo" else None
        if vivo:
            meu = [vivo["meu"]["campeao"]] + [x["campeao"] for x in vivo.get("aliados", [])]
            inimigos = [x["campeao"] for x in vivo["inimigos"]]
        else:
            meu = ([s["meu"]] if s.get("meu") else []) + s.get("aliados", [])
            inimigos = s.get("inimigos", [])
        eu_c = vivo["meu"]["campeao"] if vivo else s.get("meu") or self._destaque()[0]
        fases, dados_mu, notas_pico = motor.picos(eu_c, rv) if rv and eu_c else ([], None, [])
        if fases:
            sec = self._secao("Quando trocar", meta=f"{dados_mu['jogos']} partidas" if dados_mu else None)
            nomes_q = {"voce": ("você", COR["bom"]), "ele": (rv, COR["ruim"]), "parelho": ("parelho", COR["mut"])}
            for k, (fase, quando, quem, frase) in enumerate(fases):
                l = tk.Frame(sec, bg=COR["tile"], padx=12, pady=8); l.pack(fill="x", pady=(0 if k == 0 else 6, 0))
                topo = tk.Frame(l, bg=COR["tile"]); topo.pack(fill="x")
                tk.Label(topo, text=fase, bg=COR["tile"], fg=COR["txt"], font=(FB, 10)).pack(side="left")
                tk.Label(topo, text=f"  {quando}", bg=COR["tile"], fg=COR["mut"], font=(F, 8)).pack(side="left", pady=(2, 0))
                q, cor = nomes_q[quem]
                tk.Label(topo, text=q, bg=COR["tile"], fg=cor, font=(FB, 9)).pack(side="right")
                self._texto(l, frase, COR["txt"], (F, 9), folga=104).pack(anchor="w", pady=(3, 0))
            for n in notas_pico:
                self._texto(sec, n, COR["mut"], (F, 9)).pack(anchor="w", pady=(8, 0))
        if vivo:
            jg_meu = next((x["campeao"] for x in vivo.get("aliados", []) if x.get("posicao") == "JUNGLE"), None)
            jg_deles = next((x["campeao"] for x in vivo["inimigos"] if x.get("posicao") == "JUNGLE"), None)
            eu = vivo["meu"]["campeao"]
        else:
            pos = s.get("pos_aliados") or {}
            jg_meu = next((n for n, p in pos.items() if p == "JUNGLE"), None) or motor.jungler(s.get("aliados", []))
            jg_deles = motor.jungler([x for x in inimigos if x != rv])
            eu = s.get("meu")
        frases = motor.jungle(eu, jg_meu, jg_deles, rv)
        if frases:
            sec = self._secao("Jungle")
            for k, (tom, f) in enumerate(frases):
                l = tk.Frame(sec, bg=COR["card"]); l.pack(fill="x", pady=(0 if k == 0 else 10, 0))
                nomej = jg_deles if f.startswith("Jungle deles") else jg_meu
                if nomej:
                    self._campeao(l, nomej, 30).pack(side="left", padx=(0, 10), anchor="n")
                tk.Label(l, text="●", bg=COR["card"], fg=COR.get(tom, COR["mut"]), font=(F, 8)).pack(
                    side="left", anchor="n", padx=(0, 6), pady=(3, 0))
                self._texto(l, f, COR["txt"], (F, 10), folga=140).pack(side="left", fill="x")

        self._coluna("dir")
        if rv:
            self._mostrar_notas(None, rv)
        self._lista_time("Seu time", meu, motor.resumo_time(meu))
        self._lista_time("Time deles", inimigos, motor.resumo_time(inimigos))
        avisos = res.get("time", []) if not vivo else []
        if avisos:
            sec = self._secao("Composição")
            for n in avisos:
                l = tk.Frame(sec, bg=COR["card"]); l.pack(fill="x", pady=2)
                tk.Label(l, text="●", bg=COR["card"], fg=COR["med"], font=(F, 8)).pack(side="left", anchor="n", padx=(0, 8), pady=(3, 0))
                self._texto(l, n, COR["txt"], (F, 10), folga=104).pack(side="left", fill="x")

    def _lista_time(self, titulo, nomes, resumo):
        s = self._secao(titulo)
        if not nomes:
            tk.Label(s, text="ninguém escolheu ainda", bg=COR["card"], fg=COR["mut"], font=(F, 10)).pack(anchor="w")
            return
        for n in nomes:
            l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x", pady=2)
            self._campeao(l, n, 30).pack(side="left", padx=(0, 10))
            tk.Label(l, text=n, bg=COR["card"], fg=COR["txt"], font=(F, 10), anchor="w").pack(side="left")
            d = motor.info(n)["dmg"]
            tk.Label(l, text={"AP": "mágico", "AD": "físico"}.get(d, "misto"), bg=COR["card"],
                     fg={"AP": COR["ap"], "AD": COR["ad"]}.get(d, COR["mut"]), font=(F, 9)).pack(side="right")
        if resumo:
            self._texto(s, " · ".join(resumo), COR["mut"], (F, 9)).pack(anchor="w", pady=(8, 0))

    def _txt_ouro(self):
        j = self.ao_vivo or {}
        return f"{int(j.get('tempo', 0) // 60)} min · {j.get('ouro', 0):.0f} de ouro no bolso"

    def _aba_agora(self, c, rv):
        a, j = self.analise, self.ao_vivo
        if not j:
            s = self._secao(col="topo")
            self._texto(s, "Esperando a partida carregar…", COR["mut"]).pack(anchor="w")
            return
        s = self._secao(col="topo")
        cab = tk.Frame(s, bg=COR["card"]); cab.pack(fill="x")
        self._campeao(cab, c, 44).pack(side="left", padx=(0, 12))
        col = tk.Frame(cab, bg=COR["card"]); col.pack(side="left")
        tk.Label(col, text=f"{motor.info(c)['name']}" + (f" contra {rv}" if rv else ""), bg=COR["card"], fg=COR["txt"],
                 font=(FB, 13)).pack(anchor="w")
        self._l_ouro = tk.Label(col, text=self._txt_ouro(), bg=COR["card"], fg=COR["mut"], font=(F, 10))
        self._l_ouro.pack(anchor="w")
        Link(cab, "janela pequena", lambda e: self._entrar_compacto(), COR["card"]).pack(side="right", anchor="n")
        if not a:
            self._texto(s, "Sem os dados do patch (sem internet?), então não dá pra ler os itens agora.",
                        COR["mut"]).pack(anchor="w", pady=(10, 0))
            self._placar(j, None)
            return
        if a["texto_situacao"]:
            cor = {"frente": COR["bom"], "atras": COR["ruim"]}.get(a["situacao"], COR["txt"])
            self._texto(s, a["texto_situacao"], cor, (FB, 11)).pack(anchor="w", pady=(10, 0))
        rr = a.get("runa_rival")
        if rr:
            t = self._caixa(s); t.pack_configure(pady=(10, 0))
            l = tk.Frame(t, bg=COR["tile"]); l.pack(fill="x")
            self._icone(l, "runa", rr["id"], rr["nome"], 28).pack(side="left", padx=(0, 10), anchor="n")
            self._texto(l, rr["frase"], COR["txt"], (F, 10), folga=110).pack(side="left", fill="x")

        it = motor.PATCH.itens
        self._coluna("esq")
        s = self._secao("Compra agora" if a["agora"] == a["item"] and a["item"] else "Próximo item")
        if rv:
            # quem decide o item: o app, o rival de lane ou o time deles
            fl = tk.Frame(s, bg=COR["card"]); fl.pack(fill="x", pady=(0, 12))
            tk.Label(fl, text="Pensando em", bg=COR["card"], fg=COR["mut"], font=(F, 9)).pack(side="left", padx=(0, 8))
            self._segmentado(fl, [(None, "auto"), ("lane", rv), ("time", "time deles")], self.foco_item,
                             self._mudar_foco, COR["card"]).pack(side="left")
            dica_foco = {None: f"No auto, o item agora é pensado {'em ' + rv if a.get('foco') == 'lane' else 'no time deles'}.",
                         "lane": f"Itens pra ganhar de {rv}, no estilo da sua build.",
                         "time": "Itens contra quem tá forte no time deles."}[self.foco_item]
            tk.Label(s, text=dica_foco, bg=COR["card"], fg=COR["mut"], font=(F, 8)).pack(anchor="w", pady=(0, 12))
            fl.pack_configure(pady=(0, 4))
        if a["item"]:
            l = tk.Frame(s, bg=COR["card"]); l.pack(fill="x")
            self._icone(l, "item", a["item"], it[a["item"]]["nome"], 56, borda=COR["ouro"]).pack(side="left", padx=(0, 14), anchor="n")
            col = tk.Frame(l, bg=COR["card"]); col.pack(side="left", fill="x", expand=True)
            tk.Label(col, text=it[a["item"]]["nome"], bg=COR["card"], fg=COR["txt"], font=(FB, 14), justify="left",
                     anchor="w", wraplength=self._wrap(s, 150)).pack(anchor="w")
            num = a.get("numeros") or {}
            partes = []
            if num.get("geral"):
                jg, vg, uso = num["geral"]
                partes.append((self._wr_txt(jg, vg), f"com {motor.info(c)['name']} ({jg} jogos, {uso:.0%} usam)"
                                                     + (" · poucos jogos ainda" if jg < 15 else "")))
            if num.get("vs"):
                jv, vv = num["vs"]
                partes.append((self._wr_txt(jv, vv), f"contra {rv} ({jv} jogos)"))
            for (txt, cor), resto in partes:
                ln = tk.Frame(col, bg=COR["card"]); ln.pack(anchor="w", pady=(2, 0))
                tk.Label(ln, text=txt, bg=COR["card"], fg=cor, font=(FB, 10)).pack(side="left")
                tk.Label(ln, text=" " + resto, bg=COR["card"], fg=COR["mut"], font=(F, 9)).pack(side="left")
            self._texto(s, a["porque"], COR["txt"], (F, 10)).pack(anchor="w", pady=(12, 0))
            t = self._caixa(s); t.pack_configure(pady=(12, 0))
            l2 = tk.Frame(t, bg=COR["tile"]); l2.pack(fill="x")
            if a["agora"] and a["agora"] != a["item"]:
                self._icone(l2, "item", a["agora"], it[a["agora"]]["nome"], 28).pack(side="left", padx=(0, 10))
            cor = COR["bom"] if a["agora"] == a["item"] else COR["txt"]
            self._texto(l2, a["dica_ouro"], cor, (F, 10), folga=130).pack(side="left", fill="x")
            if a.get("opcoes"):
                tk.Label(s, text="TAMBÉM SERVE", bg=COR["card"], fg=COR["mut"], font=(FB, 8)).pack(anchor="w", pady=(14, 4))
                for iid in a["opcoes"]:
                    f = tk.Frame(s, bg=COR["card"]); f.pack(fill="x", pady=2)
                    self._icone(f, "item", iid, it[iid]["nome"], 26).pack(side="left", padx=(0, 10))
                    tk.Label(f, text=it[iid]["nome"], bg=COR["card"], fg=COR["txt"], font=(F, 10)).pack(side="left")
                    g = motor.stats_item(c, iid, rv)["geral"]
                    txt, cor = self._wr_txt(g[0], g[1]) if g else ("–", COR["mut"])
                    tk.Label(f, text=txt, bg=COR["card"], fg=cor, font=(FB, 9)).pack(side="right")
        else:
            self._texto(s, a["porque"], COR["bom"], (FB, 11)).pack(anchor="w")

        self._coluna("dir")
        s = self._secao("Dano deles")
        barra = tk.Canvas(s, height=10, bg=COR["card"], highlightthickness=0)
        barra.pack(fill="x")

        def desenhar(_e=None, b=barra, f=a["share_ap"]):
            w = b.winfo_width(); x = int(w * f)
            b.delete("all")
            b.create_rectangle(0, 0, x, 10, fill=COR["ap"], outline="")
            b.create_rectangle(x + 2, 0, w, 10, fill=COR["ad"], outline="")
        barra.bind("<Configure>", desenhar)
        leg = tk.Frame(s, bg=COR["card"]); leg.pack(fill="x", pady=(6, 0))
        tk.Label(leg, text=f"mágico {a['share_ap']:.0%}", bg=COR["card"], fg=COR["ap"], font=(FB, 9)).pack(side="left")
        tk.Label(leg, text=f"físico {1 - a['share_ap']:.0%}", bg=COR["card"], fg=COR["ad"], font=(FB, 9)).pack(side="right")
        self._texto(s, "Conta pelo nível e pelos itens de dano de cada um. Atualiza quando alguém compra.",
                    COR["mut"], (F, 8)).pack(anchor="w", pady=(6, 0))
        ks = a.get("keystone")
        self._combina("Combina com sua build" + (f" e com {motor.nome_runa(ks)}" if ks else ""), a.get("combina"), enxuto=True)

        self._placar(j, a)

    def _placar(self, j, a):
        """Placar dos 10, como o TAB: nível, K/D/A, CS, ouro em itens e itens."""
        it = motor.PATCH.itens if motor.PATCH else {}
        perigo = a["pior"]["campeao"] if a else None
        nos = [j["meu"]] + j.get("aliados", [])
        eles = j["inimigos"]
        tot_nos, tot_eles = sum(motor._valor(x) for x in nos), sum(motor._valor(x) for x in eles)
        dif = tot_nos - tot_eles
        meta = (f"seu time {'+' if dif > 0 else ''}{mil(dif)} em itens" if abs(dif) >= 300 else "ouro parelho")
        s = self._secao("Placar", col="base", meta=meta)
        g = tk.Frame(s, bg=COR["card"]); g.pack(fill="x")
        g.columnconfigure(6, weight=1)
        r = 0
        for titulo, gente, tot in (("Seu time", nos, tot_nos), ("Deles", eles, tot_eles)):
            cab = tk.Frame(g, bg=COR["card"]); cab.grid(row=r, column=0, columnspan=7, sticky="we", pady=(12 if r else 0, 4))
            tk.Label(cab, text=titulo, bg=COR["card"], fg=COR["txt"], font=(FB, 10)).pack(side="left")
            tk.Label(cab, text=f"  {mil(tot)} em itens", bg=COR["card"], fg=COR["ouro"], font=(F, 9)).pack(side="left")
            r += 1
            for col, t in enumerate(["", "", "nv", "K/D/A", "CS", "itens", ""]):
                if t:
                    tk.Label(g, text=t, bg=COR["card"], fg=COR["mut"], font=(F, 8)).grid(row=r, column=col, sticky="w", padx=(0, 10))
            r += 1
            for x in sorted(gente, key=lambda x: -motor._valor(x)):
                eu = x is j["meu"]
                bg = COR["tile"] if eu else COR["card"]
                d = motor.info(x["campeao"])["dmg"]
                celulas = []
                ic = tk.Frame(g, bg=bg); ic.grid(row=r, column=0, sticky="nsw", pady=1)
                self._campeao(ic, x["campeao"], 24).pack(padx=(4, 8), pady=2)
                nome = x["campeao"] + ("  (você)" if eu else "")
                celulas.append(tk.Label(g, text=nome, bg=bg, fg={"AP": COR["ap"], "AD": COR["ad"]}.get(d, COR["txt"]),
                                        font=(FB if eu or x["campeao"] == perigo else F, 9), anchor="w"))
                celulas.append(tk.Label(g, text=str(x.get("nivel", "")), bg=bg, fg=COR["txt"], font=(F, 9)))
                celulas.append(tk.Label(g, text=kda(x), bg=bg, fg=COR["txt"], font=(F, 9)))
                celulas.append(tk.Label(g, text=str(x.get("cs", "")), bg=bg, fg=COR["txt"], font=(F, 9)))
                celulas.append(tk.Label(g, text=mil(motor._valor(x)), bg=bg, fg=COR["ouro"], font=(FB, 9)))
                for col, w in enumerate(celulas, start=1):
                    w.grid(row=r, column=col, sticky="nsew", padx=(0, 10), pady=1)
                its = tk.Frame(g, bg=bg); its.grid(row=r, column=6, sticky="nsew", pady=1)
                for iid in sorted((i for i in x["itens"] if motor.item_visivel(i)), key=lambda i: -it[i]["preco"])[:6]:
                    self._icone(its, "item", iid, it[iid]["nome"], 18).pack(side="left", padx=(0, 2), pady=4)
                r += 1
        if perigo:
            p = a["pior"]
            self._texto(s, f"Mais perigoso agora: {perigo} ({p['abates']}/{p['mortes']}, {mil(p['ouro'])} em itens, "
                           f"dano {'mágico' if p['magico'] else 'físico'}).", COR["mut"], (F, 9)).pack(anchor="w", pady=(10, 0))

    def _rodape(self):
        fs = motor.fonte_stats()
        self._texto(self._col["base"], (f"Números: {fs}, Diamante pra cima." if fs else
                                        "Sem partidas baixadas: os números aparecem depois que você baixar (⚙)."),
                    COR["mut"], (F, 8)).pack(anchor="w", pady=(20, 0))

    def _clicavel(self, w, fn):
        w.bind("<Button-1>", lambda e: fn())
        for f in w.winfo_children():
            f.configure(cursor="hand2")
            self._clicavel(f, fn)

    def _retorno(self, pai, qual, c):
        camp, txt, cor = self.retorno.get(qual, (None, "", None))
        if camp == c and txt:
            lb = tk.Label(pai, text=txt, bg=pai["bg"], fg=cor, font=(FB, 10), justify="left",
                          wraplength=max(self._larg_de(pai) - 180, 120))
            lb.pack(side="left", padx=12)

    # -------------------------------------------------------------- menus e cliques
    def _alternar_motivos(self, _e=None):
        self.mais_motivos = not self.mais_motivos
        self._render()

    def _ver(self, campeao):
        self.escolhido, self.manual, self.mais_motivos = motor.info(campeao)["name"], True, False
        self.aba["draft"] = "Pick"
        self._render()
        self.corpo.cv.yview_moveto(0)

    def _menu_rival(self, e=None):
        inimigos = (self.sessao or {}).get("inimigos", [])
        cands = dict(motor.candidatos_top(inimigos))
        destaque = [(n, f"{cands[n]:.0%} de top" if n in cands else "") for n in inimigos]
        self._seletor("Quem é o top deles?", motor.TOPS, self._rival, destaque, "Do time deles",
                      ("Deixar automático", lambda: self._rival(None)) if self.rival_forcado else None)

    def _rival(self, nome):
        self.rival_forcado = nome
        self._recalcular(); self._render()

    def _menu_outro(self, e=None):
        res = self.res or {}
        destaque = [(x["campeao"], "pool" if x["pool"] else "") for x in res.get("lista", [])[:8]]
        self._seletor("Ver outro campeão", sorted(x["name"] for x in motor.CH.values()), self._ver, destaque,
                      "Os que mais encaixam agora")

    def _hover(self, w, cor=None):
        """Borda clareia quando o mouse passa por cima de um bloco clicável."""
        cor = cor or COR["borda"]
        def entra(_e):
            try: w.configure(highlightbackground=COR["mut"])
            except tk.TclError: pass
        def sai(e):
            try:
                dentro = w.winfo_containing(e.x_root, e.y_root)   # passar pro ícone ou pro nome não é sair
                while dentro is not None:
                    if dentro is w:
                        return
                    dentro = dentro.master
                w.configure(highlightbackground=cor)
            except (tk.TclError, KeyError): pass
        w.bind("<Enter>", entra, add="+")
        w.bind("<Leave>", sai, add="+")

    def _seletor(self, titulo, nomes, ao_escolher, destaque=(), titulo_destaque="", extra=None):
        """Janela de escolher campeão: busca em cima (é só digitar), os campeões que importam agora em destaque
        e todos os outros em grade com ícone. Enter escolhe o primeiro que aparece; Esc fecha."""
        if getattr(self, "_janela_sel", None):
            try: self._janela_sel.destroy()
            except tk.TclError: pass
        esc = self._esc
        j = self._janela_sel = tk.Toplevel(self.r, bg=COR["bg"])
        j.title(titulo)
        j.transient(self.r)
        j.attributes("-topmost", True)
        W, H = int(560 * esc), int(620 * esc)
        x = self.r.winfo_rootx() + max((self.r.winfo_width() - W) // 2, 0)
        y = self.r.winfo_rooty() + 40
        j.geometry(f"{W}x{H}+{x}+{y}")
        j.minsize(int(380 * esc), int(400 * esc))

        def escolher(n):
            j.destroy(); self._janela_sel = None
            ao_escolher(n)

        topo = tk.Frame(j, bg=COR["bg"]); topo.pack(fill="x", padx=18, pady=(16, 0))
        tk.Label(topo, text=titulo, bg=COR["bg"], fg=COR["txt"], font=(FX, 16)).pack(side="left")
        fechar = Link(topo, "fechar", lambda e: j.destroy(), COR["bg"]); fechar.pack(side="right")
        busca = tk.Frame(j, bg=COR["tile2"], padx=10); busca.pack(fill="x", padx=18, pady=(12, 0))
        tk.Label(busca, text="⌕", bg=COR["tile2"], fg=COR["mut"], font=(F, 13)).pack(side="left")
        e = tk.Entry(busca, bg=COR["tile2"], fg=COR["txt"], insertbackground=COR["txt"], relief="flat", font=(F, 12))
        e.pack(side="left", fill="x", expand=True, ipady=8, padx=(6, 0))
        dica = tk.Label(busca, text="digita o nome", bg=COR["tile2"], fg=COR["mut"], font=(F, 9))
        dica.place(in_=e, x=2, rely=0.5, anchor="w")

        if destaque:
            d = tk.Frame(j, bg=COR["bg"]); d.pack(fill="x", padx=18, pady=(14, 0))
            tk.Label(d, text=titulo_destaque.upper(), bg=COR["bg"], fg=COR["mut"], font=(FB, 9)).pack(anchor="w", pady=(0, 8))
            g = tk.Frame(d, bg=COR["bg"]); g.pack(fill="x")
            por_linha = 5
            for k, (n, sub_) in enumerate(destaque):
                g.columnconfigure(k % por_linha, weight=1, uniform="dd")
                t = tk.Frame(g, bg=COR["card"], padx=4, pady=8, cursor="hand2", highlightthickness=1,
                             highlightbackground=COR["borda"])
                t.grid(row=k // por_linha, column=k % por_linha, sticky="nsew", padx=(0 if k % por_linha == 0 else 6, 0),
                       pady=(0 if k < por_linha else 6, 0))
                self._campeao(t, n, 44).pack()
                tk.Label(t, text=n, bg=COR["card"], fg=COR["txt"], font=(FB, 9)).pack(pady=(4, 0))
                tk.Label(t, text=sub_ or " ", bg=COR["card"], fg=COR["mut"], font=(F, 8)).pack()
                self._clicavel(t, lambda n=n: escolher(n))
                self._hover(t)
        if extra:
            Botao(j, extra[0], lambda: (j.destroy(), extra[1]()), cor=COR["tile2"], cor_txt=COR["txt"],
                  grande=False).pack(anchor="w", padx=18, pady=(12, 0))

        tk.Label(j, text="TODOS", bg=COR["bg"], fg=COR["mut"], font=(FB, 9)).pack(anchor="w", padx=18, pady=(14, 6))
        area = Rolagem(j, COR["bg"]); area.pack(fill="both", expand=True, padx=(18, 0), pady=(0, 14))
        nomes = sorted(set(n for n in nomes if n))
        estado = {"lista": nomes, "job": None}

        def desenhar():
            for w in area.dentro.winfo_children():
                w.destroy()
            q = motor.norm(e.get())
            lista = [n for n in nomes if q in motor.norm(n)] if q else nomes
            lista.sort(key=lambda n: (not motor.norm(n).startswith(q), n))
            estado["lista"] = lista
            if not lista:
                tk.Label(area.dentro, text="Nenhum campeão com esse nome.", bg=COR["bg"], fg=COR["mut"],
                         font=(F, 10)).pack(anchor="w", pady=10)
            cols = max(int((area.cv.winfo_width() or W - 40) // int(96 * esc)), 3)
            g = tk.Frame(area.dentro, bg=COR["bg"]); g.pack(fill="x", padx=(0, 14))
            for k in range(cols):
                g.columnconfigure(k, weight=1, uniform="g")
            for k, n in enumerate(lista):
                t = tk.Frame(g, bg=COR["bg"], pady=6, cursor="hand2", highlightthickness=1, highlightbackground=COR["bg"])
                t.grid(row=k // cols, column=k % cols, sticky="nsew")
                self._campeao(t, n, 40).pack()
                tk.Label(t, text=n, bg=COR["bg"], fg=COR["txt"] if k or not q else COR["ouro"], font=(F, 9)).pack(pady=(4, 0))
                self._clicavel(t, lambda n=n: escolher(n))
                self._hover(t, COR["bg"])
            area.cv.yview_moveto(0)

        def digitou(_e=None):
            dica.place_forget() if e.get() else dica.place(in_=e, x=2, rely=0.5, anchor="w")
            if estado["job"]:
                j.after_cancel(estado["job"])
            estado["job"] = j.after(90, desenhar)

        e.bind("<KeyRelease>", digitou)
        e.bind("<Return>", lambda _e: estado["lista"] and escolher(estado["lista"][0]))
        j.bind("<Escape>", lambda _e: j.destroy())
        dica.bind("<Button-1>", lambda _e: e.focus_set())
        j.after(30, desenhar)
        e.focus_set()

    # -------------------------------------------------------------- ações no client
    def _em_fundo(self, qual, c, fn, ok, cheias=None):
        if not self.lcu.conectado:
            self.retorno[qual] = (c, "O LoL não tá aberto.", COR["ruim"]); self._render(); return
        self.retorno[qual] = (c, "Colocando…", COR["mut"]); self._render()

        def run():
            try:
                fn(); self.fila.put(("acao", (qual, c, ok, COR["bom"])))
            except PaginasCheias as e:
                self.fila.put(("acao", (qual, c, "", COR["mut"])))
                self.fila.put(("paginas_cheias", (c, e.atual)))
            except Exception as e:
                self.fila.put(("acao", (qual, c, "Não rolou: " + str(e)[:120], COR["ruim"])))
        threading.Thread(target=run, daemon=True).start()

    def _blocos_build(self, c, rv, perfil):
        """A build em blocos para o conjunto de itens do client."""
        linhas = dict(motor.build(c, perfil, rv))
        ids = lambda txt: icones.itens_no_texto(motor.PATCH, txt or "")
        tab = motor.tabela_itens(c, rv) or {}
        ordem = motor.ordem_itens(c, rv) or {}
        nucleo = [x[0] for x in tab.get("nucleo", [])] or motor._nucleo_ids(c, perfil, rv)
        botas = [x[0] for x in tab.get("botas", [])] or ids(linhas.get("Botas"))
        pag = motor.runas(c, rv)
        comb = [d["id"] for d in motor.sinergias(c, nucleo[:1], pag["selectedPerkIds"][0] if pag else None, 4)]
        contra = [x[0] for x in ordem.get("contra", [])] + [x[0] for x in tab.get("contra", [])]
        blocos = [("Começa com", ids(linhas.get("Início"))),
                  (f"Primeiro item contra {rv}" if rv and contra else "Primeiro item",
                   list(dict.fromkeys(contra or [x[0] for x in ordem.get("primeiro", [])] or nucleo[:1]))[:3]),
                  ("Núcleo", nucleo[:5]), ("Botas", botas[:3]), ("Combina com a build", comb),
                  ("Se o jogo pedir", ids(linhas.get("Situacional")))]
        return [(n, list(dict.fromkeys(i for i in l if i in motor.PATCH.itens))) for n, l in blocos]

    def _exportar(self, c, rv, perfil):
        nome = motor.info(c)["name"]
        cid = motor.PATCH.id(nome) if motor.PATCH else None
        if not cid:
            self.retorno["build"] = (c, "Sem os dados do patch, não dá.", COR["ruim"]); self._render(); return
        blocos = self._blocos_build(c, rv, perfil)
        titulo = f"IlhaDraft · {nome}" + (f" vs {rv}" if rv else "")
        self._em_fundo("build", c, lambda: self.lcu.exportar_build(cid, titulo, blocos),
                       "Pronto. Na loja do jogo, procura por IlhaDraft.")

    def _pagina_runas(self, c):
        rn = motor.runas(c, (self.res or {}).get("rival"))
        return (f"IlhaDraft: {motor.info(c)['name']}", rn["primaryStyleId"], rn["subStyleId"], rn["selectedPerkIds"])

    def _runas(self):
        c, _ = self._destaque()
        if not c: return
        args = self._pagina_runas(c)
        self._em_fundo("runas", c, lambda: self.lcu.aplicar_runas(*args), "Pronto, tá no client.")

    def _paginas_cheias(self, c, atual):
        if not atual:
            self.retorno["runas"] = (c, "Suas páginas tão cheias. Apaga uma no client e clica de novo.", COR["ruim"])
            self._render(); return
        ok = messagebox.askyesno(
            "Páginas de runas cheias",
            f"Todas as suas páginas de runas estão em uso.\n\n"
            f"Posso usar a página \"{atual.get('name', '?')}\" (a selecionada agora) pro IlhaDraft? "
            f"Ela vai ser trocada pelas runas recomendadas e daqui pra frente o IlhaDraft usa sempre ela.",
            parent=self.r)
        if not ok:
            self.retorno["runas"] = (c, "Beleza, não mexi em nada.", COR["mut"]); self._render(); return
        args = self._pagina_runas(c)
        self._em_fundo("runas", c, lambda: self.lcu.aplicar_runas(*args, substituir=atual["id"]), "Pronto, tá no client.")

    def _feiticos(self):
        c, _ = self._destaque()
        if not c: return
        par, _txt, _ = motor.feiticos(c, (self.res or {}).get("rival"))
        a, b = par
        if (self.sessao or {}).get("flash_segundo") and a == 4:
            a, b = b, a
        self._em_fundo("feiticos", c, lambda: self.lcu.aplicar_feiticos(a, b), "Pronto, trocados.")

    # -------------------------------------------------------------- configurações
    def _abrir_config(self, *_):
        if self.janela_cfg and self.janela_cfg.winfo_exists():
            self.janela_cfg.lift(); return
        j = self.janela_cfg = tk.Toplevel(self.r)
        j.title("Configurações"); j.configure(bg=COR["bg"]); j.transient(self.r)
        j.attributes("-topmost", True)
        esc = self.r.winfo_fpixels("1i") / 96
        j.geometry(f"{int(440 * esc)}x{int(560 * esc)}+{self.r.winfo_x() + 20}+{self.r.winfo_y() + 60}")
        tk.Label(j, text="Configurações", bg=COR["bg"], fg=COR["txt"], font=(FX, 16)).pack(anchor="w", padx=20, pady=(16, 6))
        largura = int(390 * esc)

        def secao(titulo):
            f = tk.Frame(j, bg=COR["bg"]); f.pack(fill="x", padx=20, pady=(16, 0))
            tk.Label(f, text=titulo.upper(), bg=COR["bg"], fg=COR["mut"], font=(FB, 9)).pack(anchor="w", pady=(0, 6))
            return f

        def txt(pai, t, cor=COR["mut"], tam=9):
            tk.Label(pai, text=t, bg=COR["bg"], fg=cor, font=(F, tam), justify="left", wraplength=largura).pack(anchor="w", pady=(2, 0))

        c = secao("Chave da Riot")
        txt(c, "Só serve pra baixar partidas. Cola a chave (começa com RGAPI-) e salva.")
        self.v_chave = tk.StringVar()
        e = tk.Entry(c, textvariable=self.v_chave, show="•", bg=COR["sup"], fg=COR["txt"], insertbackground=COR["txt"],
                     relief="flat", font=(F, 11), highlightthickness=1, highlightbackground=COR["linha"], highlightcolor=COR["ouro"])
        e.pack(fill="x", pady=(8, 8), ipady=6)
        lb = tk.Frame(c, bg=COR["bg"]); lb.pack(fill="x")
        Botao(lb, "Colar", self._colar_chave, cor=COR["sup2"], cor_txt=COR["txt"], grande=False).pack(side="left")
        Botao(lb, "Salvar", self._salvar_chave, grande=False).pack(side="left", padx=8)
        self.l_chave = tk.Label(c, text="", bg=COR["bg"], fg=COR["mut"], font=(FB, 10), justify="left", wraplength=largura)
        self.l_chave.pack(anchor="w", pady=(8, 0))

        c = secao("Partidas")
        self.l_dados = tk.Label(c, text="", bg=COR["bg"], fg=COR["txt"], font=(F, 10), justify="left", wraplength=largura)
        self.l_dados.pack(anchor="w")
        self.v_coleta = tk.BooleanVar(value=bool(self.cfg.get("coletar_com_app", True)))
        tk.Checkbutton(c, text="Baixar partidas enquanto o IlhaDraft estiver aberto", variable=self.v_coleta,
                       command=self._alternar_coleta, bg=COR["bg"], fg=COR["txt"], selectcolor=COR["sup"],
                       activebackground=COR["bg"], activeforeground=COR["txt"], font=(F, 10), bd=0,
                       highlightthickness=0).pack(anchor="w", pady=(8, 0))
        txt(c, "Roda escondido e com prioridade baixa, pra não pesar no jogo. Fechou o IlhaDraft, parou. "
               "Os números se atualizam a cada 20 minutos.")
        self.l_coletar = tk.Label(c, text="", bg=COR["bg"], fg=COR["mut"], font=(FB, 10), justify="left", wraplength=largura)
        self.l_coletar.pack(anchor="w", pady=(6, 0))

        c = secao("Janela")
        self.v_topo = tk.BooleanVar(value=bool(self.cfg.get("sempre_no_topo", True)))
        tk.Checkbutton(c, text="Ficar sempre por cima do LoL", variable=self.v_topo, command=self._topo,
                       bg=COR["bg"], fg=COR["txt"], selectcolor=COR["sup"], activebackground=COR["bg"],
                       activeforeground=COR["txt"], font=(F, 10), bd=0, highlightthickness=0).pack(anchor="w")
        self.v_mini = tk.BooleanVar(value=bool(self.cfg.get("compacto_auto", True)))
        tk.Checkbutton(c, text="Virar uma janela pequena quando a partida começar", variable=self.v_mini,
                       command=self._alternar_mini, bg=COR["bg"], fg=COR["txt"], selectcolor=COR["sup"],
                       activebackground=COR["bg"], activeforeground=COR["txt"], font=(F, 10), bd=0,
                       highlightthickness=0).pack(anchor="w", pady=(4, 0))

        c = secao("Se algo der errado")
        txt(c, "Os erros ficam guardados em dados_coletados\\erros.log, ao lado do programa. "
               "Manda esse arquivo junto com o que aconteceu.")
        lg = tk.Frame(c, bg=COR["bg"]); lg.pack(fill="x", pady=(8, 0))
        Botao(lg, "Abrir a pasta", self._abrir_pasta_log, cor=COR["sup2"], cor_txt=COR["txt"], grande=False).pack(side="left")
        n = 0
        try:
            with open(LOG_ERROS, encoding="utf-8") as f:
                n = sum(1 for l in f if l.startswith("--- "))
        except OSError:
            pass
        tk.Label(lg, text=f"{n} erro{'s' * (n != 1)} guardado{'s' * (n != 1)}" if n else "Nenhum erro até agora.",
                 bg=COR["bg"], fg=COR["med"] if n else COR["mut"], font=(F, 9)).pack(side="left", padx=10)
        self._atualizar_cfg()

    def _abrir_pasta_log(self):
        pasta = os.path.dirname(LOG_ERROS)
        os.makedirs(pasta, exist_ok=True)
        try:
            os.startfile(pasta)
        except Exception:
            registrar_erro("abrir a pasta do log")

    def _alternar_mini(self):
        self.cfg["compacto_auto"] = self.v_mini.get()
        self._salvar_cfg()

    def _atualizar_cfg(self):
        if not (self.janela_cfg and self.janela_cfg.winfo_exists()):
            return
        k = coletor.chave_api()
        if not self.l_chave.cget("text"):
            self.l_chave.config(text=f"Chave salva (termina em …{k[-4:]})" if k else "Nenhuma chave salva.",
                                fg=COR["bom"] if k else COR["mut"])
        fs = motor.fonte_stats()
        gerado = (motor.STATS or {}).get("gerado_em")
        self.l_dados.config(text=(f"Usando {fs} (atualizado {gerado})." if fs else "Nenhuma partida baixada ainda."),
                            fg=COR["bom"] if fs else COR["txt"])
        if self._coletando():
            self.l_coletar.config(text="Baixando agora, em segundo plano.", fg=COR["bom"])
        elif self.cfg.get("coletar_com_app", True) and not k:
            self.l_coletar.config(text="Parado: falta a chave.", fg=COR["med"])
        else:
            self.l_coletar.config(text="Parado.", fg=COR["mut"])

    def _colar_chave(self):
        try:
            self.v_chave.set(self.r.clipboard_get().strip())
        except tk.TclError:
            self.l_chave.config(text="Não tem nada copiado.", fg=COR["ruim"])

    def _salvar_chave(self):
        m = re.search(coletor._PADRAO_CHAVE, self.v_chave.get())
        if not m:
            self.l_chave.config(text="Isso não parece uma chave. Ela começa com RGAPI-.", fg=COR["ruim"])
            return
        k = m.group(0)
        self.l_chave.config(text="Testando com a Riot…", fg=COR["mut"])
        threading.Thread(target=lambda: self.fila.put(("chave", (k, coletor.chave_valida(k)))), daemon=True).start()

    def _resultado_chave(self, k, ok):
        if not (self.janela_cfg and self.janela_cfg.winfo_exists()):
            return
        if not ok:
            self.l_chave.config(text="A Riot recusou essa chave. Confere se copiou ela inteira.", fg=COR["ruim"])
            return
        try:
            coletor.salvar_chave(k)
        except OSError as e:
            self.l_chave.config(text=f"Não consegui salvar: {e}", fg=COR["ruim"]); return
        self.v_chave.set("")
        self.l_chave.config(text=f"Chave salva e aceita (termina em …{k[-4:]})", fg=COR["bom"])
        self._iniciar_coleta()
        self._atualizar_cfg()

    # -------------------------------------------------------------- coleta em segundo plano
    def _coletando(self):
        return self.coleta is not None and self.coleta.poll() is None

    def _iniciar_coleta(self):
        """Roda o coletor enquanto o app está aberto: sem janela, com prioridade baixa no processador.
        Ele recebe o PID do app e para sozinho se o app fechar (até se travar)."""
        if self.demo or self._coletando() or not self.cfg.get("coletar_com_app", True) or not coletor.chave_api():
            return False
        if getattr(sys, "frozen", False):
            exe = os.path.join(AQUI, "IlhaDraft-Coletor.exe")
            if not os.path.isfile(exe):
                return False
            cmd = [exe]
        else:
            py = sys.executable
            if py.lower().endswith("pythonw.exe"):
                py = py[:-len("pythonw.exe")] + "python.exe"
            cmd = [py, os.path.join(AQUI, "coletor.py")]
        cmd += ["--minutos", "100000", "--analisar-a-cada", "20", "--pai", str(os.getpid()), "--sem-portal",
                "--servidores", self.cfg.get("servidores", coletor.SERVIDORES)]
        try:
            os.makedirs(os.path.join(AQUI, "dados_coletados"), exist_ok=True)
            log = open(os.path.join(AQUI, "dados_coletados", "coleta.log"), "w", encoding="utf-8")
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
            self.coleta = subprocess.Popen(cmd, cwd=AQUI, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                           env=env, creationflags=0x08000000 | 0x00004000)  # sem janela, abaixo do normal
            return True
        except OSError:
            self.coleta = None
            return False

    def _parar_coleta(self):
        if self._coletando():
            self.coleta.terminate()
        self.coleta = None

    def _alternar_coleta(self):
        self.cfg["coletar_com_app"] = self.v_coleta.get()
        self._salvar_cfg()
        if self.v_coleta.get():
            if not coletor.chave_api():
                self.l_coletar.config(text="Salva a chave primeiro (logo acima).", fg=COR["ruim"]); return
            self._iniciar_coleta()
        else:
            self._parar_coleta()
        self._atualizar_cfg()

    def _salvar_cfg(self):
        try: json.dump(self.cfg, open(CONFIG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        except Exception: pass

    def _topo(self):
        self.r.attributes("-topmost", self.v_topo.get())
        self.cfg["sempre_no_topo"] = self.v_topo.get()
        self._salvar_cfg()

    def _sair(self):
        # guarda o tamanho e a posição da janela normal pra abrir igual da próxima vez
        self.cfg["geo"] = self._geo_normal if self.compacto and self._geo_normal else self.r.geometry()
        self._salvar_cfg()
        self._parar_coleta()
        self.parar.set(); self.r.destroy()


def main():
    if os.name == "nt":
        try:  # texto nítido em telas com zoom (125%, 150%…)
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    demo = "--demo" in sys.argv
    cfg = ler_config()
    lcu = DemoLCU() if demo else LCU(cfg.get("pasta_league", ""))
    sys.excepthook = lambda t, v, tb: registrar_erro("geral", v)
    threading.excepthook = lambda a: registrar_erro(f"thread {a.thread.name if a.thread else '?'}", a.exc_value)
    raiz = tk.Tk()
    raiz.report_callback_exception = lambda t, v, tb: registrar_erro("janela", v)
    App(raiz, lcu, demo)
    raiz.mainloop()


if __name__ == "__main__":
    main()
