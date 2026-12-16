# -*- coding: utf-8 -*-
"""Conselheiro Top: lê a seleção de campeões do client e recomenda pick, runas, feitiços e build para o top.

Uso:  python app.py          (conecta no client do LoL)
      python app.py --demo   (simula uma seleção de campeões, sem precisar do client)
"""
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

import motor
import patch as ddragon
from lcu import LCU, ler_sessao

# no .exe (PyInstaller) os arquivos ficam ao lado do executável
AQUI = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(AQUI, "config.json")
ESTATS = os.path.join(AQUI, "estatisticas.json")
NOME_POS = {"top": "top", "jungle": "selva", "middle": "meio", "bottom": "atirador", "utility": "suporte"}

COR = {"bg": "#14161b", "card": "#1d2027", "linha": "#2d323c", "txt": "#eceef2", "mut": "#9aa1ad",
       "acc": "#4fd1ff", "bom": "#5fd68a", "med": "#e7c14a", "ruim": "#ff7a6b"}


def ler_config():
    try:
        return json.load(open(CONFIG, encoding="utf-8"))
    except Exception:
        return {"pasta_league": "", "sempre_no_topo": True}


# ------------------------------------------------------------------ modo demonstração
class DemoLCU:
    demo = True
    """Finge ser o client: mostra um draft acontecendo aos poucos."""
    def __init__(self):
        self.ids = {i + 1: c["name"] for i, c in enumerate(motor.CH.values())}
        if motor.PATCH:
            self.ids = {i: c["nome"] for i, c in motor.PATCH.campeoes.items()}
        self.rev = {v: k for k, v in self.ids.items()}
        self.t0 = time.time()
        self.porta = "demo"
        etapas = [
            (["Lee Sin"], [], ["Fiora", "Vayne"], None),
            (["Lee Sin", "Ahri"], ["Viego", "Kai'Sa"], ["Fiora", "Vayne"], None),
            (["Lee Sin", "Ahri", "Jinx"], ["Viego", "Kai'Sa", "Leona", "Irelia"], ["Fiora", "Vayne"], None),
            (["Lee Sin", "Ahri", "Jinx", "Thresh"], ["Viego", "Kai'Sa", "Leona", "Irelia", "Syndra"], ["Fiora", "Vayne"], "Poppy"),
        ]
        self.etapas = etapas

    conectado = True

    def conectar(self): return True
    def campeoes(self): return self.ids
    def meus_campeoes(self): return None
    def maestria(self): return {self.rev["Volibear"]: 850000, self.rev["Poppy"]: 240000}

    def sessao(self):
        i = min(int((time.time() - self.t0) / 6), len(self.etapas) - 1)
        al, ini, ban, meu = self.etapas[i]
        return {"localPlayerCellId": 0,
                "myTeam": [{"cellId": 0, "championId": self.rev.get(meu, 0), "assignedPosition": "top", "spell2Id": 4}]
                + [{"cellId": n + 1, "championId": self.rev[c]} for n, c in enumerate(al)],
                "theirTeam": [{"cellId": 5 + n, "championId": self.rev[c]} for n, c in enumerate(ini)],
                "actions": [[{"type": "ban", "completed": True, "championId": self.rev[b]} for b in ban]]}

    def aplicar_runas(self, *a): time.sleep(.3)
    def aplicar_feiticos(self, *a): time.sleep(.3)


# ------------------------------------------------------------------ trabalho em segundo plano
def carregar_dados(fila):
    fila.put(("status", "Carregando o patch atual…"))
    pat = ddragon.carregar()
    stats = None
    try:
        stats = json.load(open(ESTATS, encoding="utf-8"))
    except Exception:
        pass
    motor.configurar(pat, stats if pat else None)
    if pat:
        txt = f"Patch {pat.versao} · {len(pat.campeoes)} campeões"
    else:
        txt = "Sem dados do patch (sem internet?): usando só a base de conhecimento"
    if stats and pat:
        txt += f"  ·  Estatísticas: {motor.fonte_stats()} (gerado {stats.get('gerado_em', '?')})"
        if stats.get("patch") != pat.curto:
            txt += "  ·  desatualizadas: rode coletar.bat"
    elif pat:
        txt += "  ·  Sem estatísticas de partidas: rode coletar.bat"
    fila.put(("patch", txt))
    return pat


def trabalhador(lcu, fila, parar):
    nomes, dono, maes = {}, None, {}
    pat = carregar_dados(fila)
    while not parar.is_set():
        if not lcu.conectado or not nomes:
            if not lcu.conectado:
                fila.put(("status", "Procurando o client do LoL… (abra o client e faça login)"))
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
                    lcu.porta = None
                    parar.wait(3)
                    continue
                fila.put(("extra", (dono, maes)))
                continue
            parar.wait(4)
            continue
        try:
            s = lcu.sessao()
        except Exception:
            lcu.porta = None
            continue
        if s is None:
            fila.put(("status", "Conectado. Esperando a seleção de campeões…"))
            fila.put(("sessao", None))
        else:
            fila.put(("status", "Na seleção de campeões"))
            fila.put(("sessao", ler_sessao(s, nomes)))
        parar.wait(1.5)


# ------------------------------------------------------------------ janela
class App:
    def __init__(self, raiz, lcu, demo=False):
        self.r, self.lcu, self.demo = raiz, lcu, demo
        self.cfg = ler_config()
        self.fila, self.parar = queue.Queue(), threading.Event()
        self.sessao = None
        self.ultimo = None
        self.dono, self.maes = None, {}
        self.res = None
        self.escolhido = None      # campeão em detalhe
        self.manual = False        # usuário clicou em algum
        self._montar()
        threading.Thread(target=trabalhador, args=(lcu, self.fila, self.parar), daemon=True).start()
        self.r.after(200, self._loop)
        self.r.protocol("WM_DELETE_WINDOW", self._sair)

    def _montar(self):
        r = self.r
        r.title("Conselheiro Top" + (" (demonstração)" if self.demo else ""))
        r.geometry("1000x680")
        r.minsize(820, 560)
        r.configure(bg=COR["bg"])
        r.attributes("-topmost", bool(self.cfg.get("sempre_no_topo", True)))
        st = ttk.Style(r)
        try: st.theme_use("clam")
        except tk.TclError: pass
        f = ("Segoe UI", 10)
        st.configure(".", background=COR["bg"], foreground=COR["txt"], font=f, fieldbackground=COR["card"])
        st.configure("Card.TFrame", background=COR["card"])
        st.configure("T.TLabel", font=("Segoe UI Semibold", 18), foreground=COR["txt"])
        st.configure("M.TLabel", foreground=COR["mut"])
        st.configure("C.TLabel", background=COR["card"])
        st.configure("CM.TLabel", background=COR["card"], foreground=COR["mut"])
        st.configure("TButton", background=COR["acc"], foreground="#061018", font=("Segoe UI Semibold", 10), padding=8, borderwidth=0)
        st.map("TButton", background=[("active", "#8fe3ff"), ("disabled", COR["linha"])])
        st.configure("TCheckbutton", background=COR["bg"], foreground=COR["mut"])
        st.configure("Treeview", background=COR["card"], fieldbackground=COR["card"], foreground=COR["txt"],
                     rowheight=30, borderwidth=0, font=f)
        st.configure("Treeview.Heading", background=COR["linha"], foreground=COR["txt"], font=("Segoe UI Semibold", 10))
        st.map("Treeview", background=[("selected", "#24506a")])
        st.configure("TCombobox", fieldbackground=COR["linha"], background=COR["linha"], foreground=COR["txt"],
                     arrowcolor=COR["txt"], bordercolor=COR["linha"], padding=4)
        st.map("TCombobox", fieldbackground=[("readonly", COR["linha"])], foreground=[("readonly", COR["txt"])],
           selectbackground=[("readonly", COR["linha"])], selectforeground=[("readonly", COR["txt"])])
        r.option_add("*TCombobox*Listbox.background", COR["card"])
        r.option_add("*TCombobox*Listbox.foreground", COR["txt"])

        top = ttk.Frame(r); top.pack(fill="x", padx=16, pady=(12, 4))
        ttk.Label(top, text="Conselheiro Top", style="T.TLabel").pack(side="left")
        self.v_topo = tk.BooleanVar(value=bool(self.cfg.get("sempre_no_topo", True)))
        ttk.Checkbutton(top, text="Sempre na frente", variable=self.v_topo, command=self._topo).pack(side="right")
        self.l_status = ttk.Label(top, text="Iniciando…", style="M.TLabel"); self.l_status.pack(side="right", padx=16)
        self.l_patch = ttk.Label(r, text="", style="M.TLabel", wraplength=960, justify="left")
        self.l_patch.pack(fill="x", padx=16)

        info = ttk.Frame(r, style="Card.TFrame", padding=12); info.pack(fill="x", padx=16, pady=6)
        ttk.Label(info, text="Rival no top:", style="C.TLabel", font=("Segoe UI Semibold", 10)).grid(row=0, column=0, sticky="w")
        self.v_rival = tk.StringVar(value="(automático)")
        self.cb_rival = ttk.Combobox(info, textvariable=self.v_rival, width=22, state="readonly")
        self.cb_rival.grid(row=0, column=1, sticky="w", padx=8)
        self.cb_rival.bind("<<ComboboxSelected>>", lambda e: self._recalcular(forcar=True))
        self.l_rival = ttk.Label(info, text="", style="CM.TLabel"); self.l_rival.grid(row=0, column=2, sticky="w")
        self.l_times = ttk.Label(info, text="", style="CM.TLabel", wraplength=920, justify="left")
        self.l_times.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))

        corpo = ttk.Frame(r); corpo.pack(fill="both", expand=True, padx=16, pady=6)
        corpo.columnconfigure(0, weight=2, minsize=330); corpo.columnconfigure(1, weight=3); corpo.rowconfigure(0, weight=1)

        esq = ttk.Frame(corpo, style="Card.TFrame", padding=10); esq.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        ttk.Label(esq, text="Melhores picks agora", style="C.TLabel", font=("Segoe UI Semibold", 12)).pack(anchor="w", pady=(0, 6))
        self.tv = ttk.Treeview(esq, columns=("nota", "mu"), show="tree headings", selectmode="browse")
        self.tv.heading("#0", text="Campeão"); self.tv.heading("nota", text="Nota"); self.tv.heading("mu", text="Matchup")
        self.tv.column("#0", width=130, minwidth=110); self.tv.column("nota", width=50, minwidth=45, anchor="center"); self.tv.column("mu", width=120, minwidth=100)
        self.tv.tag_configure("pool", foreground=COR["acc"])
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<<TreeviewSelect>>", self._clicou)
        linha = ttk.Frame(esq, style="Card.TFrame"); linha.pack(fill="x", pady=(8, 0))
        ttk.Label(linha, text="Ver outro:", style="CM.TLabel").pack(side="left")
        self.v_outro = tk.StringVar()
        cb = ttk.Combobox(linha, textvariable=self.v_outro, values=sorted(c["name"] for c in motor.CH.values()), width=18)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self._ver(self.v_outro.get(), manual=True))
        cb.bind("<Return>", lambda e: self._ver(self.v_outro.get(), manual=True))

        dir_ = ttk.Frame(corpo, style="Card.TFrame", padding=10); dir_.grid(row=0, column=1, sticky="nsew")
        self.tx = tk.Text(dir_, bg=COR["card"], fg=COR["txt"], relief="flat", wrap="word", font=("Segoe UI", 10),
                          padx=6, pady=4, highlightthickness=0, cursor="arrow")
        bt = ttk.Frame(dir_, style="Card.TFrame"); bt.pack(side="bottom", fill="x", pady=(8, 0))
        sb = ttk.Scrollbar(dir_, orient="vertical", command=self.tx.yview); sb.pack(side="right", fill="y")
        self.tx.configure(yscrollcommand=sb.set)
        self.tx.pack(fill="both", expand=True)
        for nome, cfg in {"h1": dict(font=("Segoe UI Semibold", 18), foreground=COR["txt"]),
                          "h2": dict(font=("Segoe UI Semibold", 11), foreground=COR["acc"], spacing1=10),
                          "bom": dict(foreground=COR["bom"], font=("Segoe UI Semibold", 10)),
                          "med": dict(foreground=COR["med"], font=("Segoe UI Semibold", 10)),
                          "ruim": dict(foreground=COR["ruim"], font=("Segoe UI Semibold", 10)),
                          "mut": dict(foreground=COR["mut"]), "b": dict(font=("Segoe UI Semibold", 10))}.items():
            self.tx.tag_configure(nome, **cfg)
        self.b_runa = ttk.Button(bt, text="Importar runas para o client", command=self._runas)
        self.b_runa.pack(side="left")
        self.b_feit = ttk.Button(bt, text="Colocar feitiços", command=self._feiticos)
        self.b_feit.pack(side="left", padx=8)
        self.l_acao = ttk.Label(bt, text="", style="CM.TLabel"); self.l_acao.pack(side="left", padx=6)

        self._escrever_vazio()

    # -------------------------------------------------------------- loop
    def _loop(self):
        try:
            while True:
                tipo, dado = self.fila.get_nowait()
                if tipo == "status":
                    self.l_status.config(text=dado)
                elif tipo == "patch":
                    self.l_patch.config(text=dado)
                    self._recalcular()
                elif tipo == "extra":
                    self.dono, self.maes = dado
                elif tipo == "sessao":
                    if dado != self.sessao:
                        novo = (dado or {}).get("inimigos") != (self.sessao or {}).get("inimigos") if self.sessao else True
                        self.sessao = dado
                        if dado is None:
                            self.manual = False
                        self._recalcular(novo_draft=novo)
                elif tipo == "acao":
                    self.l_acao.config(text=dado)
        except queue.Empty:
            pass
        self.r.after(300, self._loop)

    def _recalcular(self, forcar=False, novo_draft=False):
        s = self.sessao
        if s is None and not forcar:
            self.tv.delete(*self.tv.get_children())
            self.l_times.config(text=""); self.l_rival.config(text="")
            self.cb_rival.config(values=["(automático)"]); self.v_rival.set("(automático)")
            self._escrever_vazio()
            return
        s = s or {"aliados": [], "inimigos": [], "banidos": [], "meu": None, "posicao": ""}
        escolha = self.v_rival.get()
        self.cb_rival.config(values=["(automático)"] + s["inimigos"] + ["—"] + sorted(motor.TOPS))
        rival_forcado = None if escolha in ("(automático)", "—") else escolha
        est = {"aliados": s["aliados"], "inimigos": s["inimigos"], "banidos": s["banidos"],
               "inimigo_top": rival_forcado, "dono": self.dono, "maestria": self.maes}
        self.res = motor.recomendar(est, top_n=10)
        rv = self.res["rival"]
        self.l_rival.config(text=("palpite: " + rv) if rv and not rival_forcado else
                            ("" if rv else "ainda não apareceu um top no time inimigo; recomendando picks seguros (blind)"))
        partes = []
        if s.get("posicao") and s["posicao"] != "top":
            partes.append(f"Atenção: sua rota é {NOME_POS.get(s['posicao'], s['posicao'])}; as recomendações são para o top.")
        partes.append("Seu time: " + (", ".join(s["aliados"]) or "—"))
        partes.append("Inimigos: " + (", ".join(s["inimigos"]) or "—"))
        if s["banidos"]: partes.append("Banidos: " + ", ".join(s["banidos"]))
        partes += self.res["time"]
        self.l_times.config(text="   ·   ".join(partes))

        self.tv.delete(*self.tv.get_children())
        for i, x in enumerate(self.res["lista"]):
            self.tv.insert("", "end", iid=x["campeao"], text=("★ " if x["pool"] else "   ") + x["campeao"],
                           values=(f"{x['nota']:+.1f}", x["rotulo"]), tags=("pool",) if x["pool"] else ())
        alvo = None
        if s.get("meu"):
            alvo = s["meu"]
        elif self.manual and self.escolhido:
            alvo = self.escolhido
        elif self.res["lista"]:
            alvo = self.res["lista"][0]["campeao"]
        if alvo:
            self._ver(alvo, manual=self.manual and not s.get("meu"))

    def _clicou(self, _e):
        sel = self.tv.selection()
        if sel and sel[0] != self.escolhido:
            self._ver(sel[0], manual=True)

    def _ver(self, campeao, manual=False):
        if not campeao or motor.info(campeao).get("desconhecido") and campeao not in motor.CH:
            pass
        self.manual = manual or self.manual
        self.escolhido = motor.info(campeao)["name"]
        if self.tv.exists(self.escolhido) and self.tv.selection() != (self.escolhido,):
            self.tv.selection_set(self.escolhido)
        self._detalhes()

    # -------------------------------------------------------------- painel de detalhes
    def _escrever_vazio(self):
        t = self.tx; t.config(state="normal"); t.delete("1.0", "end")
        t.insert("end", "Esperando a seleção de campeões\n", "h1")
        t.insert("end", "\nAbra o client do League of Legends e entre numa fila. Quando a seleção de campeões começar, "
                        "este painel mostra o melhor pick para o top contra o time inimigo, com runas, feitiços e build.\n\n", "mut")
        t.insert("end", "Dica: o campeão que você passar o mouse ou travar aparece aqui automaticamente.", "mut")
        t.config(state="disabled")

    def _detalhes(self):
        c = self.escolhido
        res = self.res or {"rival": None, "perfil_inimigo": motor.analisar_times([], [])[1]}
        rv = res["rival"]
        t = self.tx; t.config(state="normal"); t.delete("1.0", "end")
        t.insert("end", c + ("\n" if not rv else f"  vs {rv}\n"), "h1")
        if rv:
            nota, mot, _ = motor.matchup(c, rv)
            tag = "bom" if nota >= 0.5 else "med" if nota > -0.5 else "ruim"
            t.insert("end", motor.rotulo(nota) + "\n", tag)
        else:
            mot = []
            t.insert("end", "Rival de lane ainda desconhecido\n", "mut")
        item = next((x for x in (self.res or {}).get("lista", []) if x["campeao"] == c), None)
        motivos = item["motivos"] if item else mot
        if motivos:
            t.insert("end", "Por quê\n", "h2")
            for m in motivos:
                t.insert("end", "•  " + m + "\n")
        d = motor.dica(rv)
        if d:
            t.insert("end", "Plano de lane\n", "h2"); t.insert("end", d + "\n")
        rn = motor.runas(c, rv)
        t.insert("end", "Runas\n", "h2")
        t.insert("end", f"{rn['ks']}", "b"); t.insert("end", f"  ({rn['arvore']})\n")
        t.insert("end", "   " + " · ".join(rn["menores"]) + "\n")
        t.insert("end", f"Secundária: {rn['sec_arvore']}", "b"); t.insert("end", " — " + " · ".join(rn["sec"]) + "\n")
        t.insert("end", "Fragmentos: " + " · ".join(rn["frag"]) + "\n", "mut")
        t.insert("end", rn["motivo"] + "\n", "mut")
        _, ftxt, mf = motor.feiticos(c, rv)
        t.insert("end", "Feitiços\n", "h2"); t.insert("end", ftxt, "b"); t.insert("end", f"  ({mf})\n", "mut")
        t.insert("end", "Build\n", "h2")
        for k, v in motor.build(c, res["perfil_inimigo"], rv):
            t.insert("end", k + ": ", "b"); t.insert("end", v + "\n")
        fs = motor.fonte_stats()
        t.insert("end", "\n" + (f"Dados de partidas: {fs}, Diamante+. Matchups com poucos jogos usam também a base de conhecimento."
                                 if fs else "Sem estatísticas de partidas: notas, runas e build vêm da base de conhecimento. Rode coletar.bat para usar o patch atual."), "mut")
        t.config(state="disabled")

    # -------------------------------------------------------------- ações no client
    def _em_fundo(self, fn, ok, txt):
        if not self.lcu.conectado:
            self.l_acao.config(text="Client não conectado."); return
        self.l_acao.config(text=txt)
        def run():
            try:
                fn(); self.fila.put(("acao", ok))
            except Exception as e:
                self.fila.put(("acao", f"Não deu certo: {str(e)[:80]}"))
        threading.Thread(target=run, daemon=True).start()

    def _runas(self):
        if not self.escolhido: return
        c = self.escolhido; rn = motor.runas(c, (self.res or {}).get("rival"))
        self._em_fundo(lambda: self.lcu.aplicar_runas(f"Conselheiro: {c}", rn["primaryStyleId"], rn["subStyleId"], rn["selectedPerkIds"]),
                       f"Runas de {c} aplicadas.", "Aplicando runas…")

    def _feiticos(self):
        if not self.escolhido: return
        par, txt, _ = motor.feiticos(self.escolhido, (self.res or {}).get("rival"))
        a, b = par
        if (self.sessao or {}).get("flash_segundo") and a == 4:
            a, b = b, a
        self._em_fundo(lambda: self.lcu.aplicar_feiticos(a, b), f"{txt} colocados.", "Colocando feitiços…")

    def _topo(self):
        self.r.attributes("-topmost", self.v_topo.get())
        self.cfg["sempre_no_topo"] = self.v_topo.get()
        try: json.dump(self.cfg, open(CONFIG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        except Exception: pass

    def _sair(self):
        self.parar.set(); self.r.destroy()


def main():
    demo = "--demo" in sys.argv
    cfg = ler_config()
    lcu = DemoLCU() if demo else LCU(cfg.get("pasta_league", ""))
    raiz = tk.Tk()
    App(raiz, lcu, demo)
    raiz.mainloop()


if __name__ == "__main__":
    main()
