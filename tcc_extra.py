"""
Cálculos complementares para a revisão final do TCC (itens 15, 16 e 21 da lista de revisão).

Como usar:
    1. Salve este arquivo na mesma pasta do tcc_td.py.
    2. Confirme que a parte 1 e a parte 2 já foram rodadas (a base td.duckdb e a pasta
       resultados/ precisam existir).
    3. Rode:  python tcc_extra.py

O script só lê a base local; não altera a base nem os resultados já gerados.
A saída aparece na tela e é gravada em resultados/extra_revisao.txt.
"""

import sys

import duckdb
import pandas as pd

import tcc_td as td

CAT_OUTROS = "OUTROS"        # rótulo normalizado da categoria residual de profissão
CAT_ESTUDANTE = "ESTUDANTE"  # rótulo normalizado de estudante
UF_ALVO = "TO"               # unidade da federação conferida no item 16

br, pct, gini, hhi = td.br, td.pct, td.gini, td.hhi


def main():
    if not td.DB.exists():
        sys.exit("Base local não encontrada. Rode antes: python tcc_td.py parte1")
    log = td.Log(td.RES / "extra_revisao.txt")
    log(f"CÁLCULOS COMPLEMENTARES | posição da base {td.DATA_EXTRACAO} | recorte {td.ANO_INI}-{td.ANO_FIM}")

    con = duckdb.connect(str(td.DB), read_only=True)
    df = con.execute(f"""
        SELECT ano_adesao AS ano, uf, profissao,
               CASE WHEN idade_ext IS NULL THEN -1
                    WHEN idade_ext - ({td.ANO_EXT} - ano_adesao) < 18 THEN 1 ELSE 0 END AS menor,
               count(*) AS n
        FROM investidores
        WHERE ano_adesao BETWEEN {td.ANO_INI} AND {td.ANO_FIM}
        GROUP BY ALL
    """).df()
    rot_prof = con.execute(f"""
        SELECT profissao, mode(profissao_rotulo) AS rot FROM investidores
        WHERE ano_adesao BETWEEN {td.ANO_INI} AND {td.ANO_FIM} GROUP BY 1
    """).df()
    uf_mes = con.execute(f"""
        SELECT ano_adesao AS ano, month(data_adesao) AS mes, count(*) AS n FROM investidores
        WHERE uf = '{UF_ALVO}' AND ano_adesao BETWEEN {td.ANO_FIM - 1} AND {td.ANO_FIM} GROUP BY ALL
    """).df()
    uf_idade = con.execute(f"""
        SELECT ano_adesao AS ano, idade_ext - ({td.ANO_EXT} - ano_adesao) AS idade_adesao, count(*) AS n
        FROM investidores
        WHERE idade_ext IS NOT NULL AND ano_adesao BETWEEN {td.ANO_FIM - 1} AND {td.ANO_FIM}
              AND uf = '{UF_ALVO}'
        GROUP BY ALL
    """).df()
    con.close()
    anos = list(range(td.ANO_INI, td.ANO_FIM + 1))
    rotulo = {td.norm(p): (str(r).capitalize() if str(r).isupper() else str(r))
              for p, r in rot_prof.itertuples(index=False) if p}
    rot = lambda k: rotulo.get(k, k.capitalize())

    # ------------------------------------------------------------------
    # Profissão: mesmas regras da parte 2 (exclui profissão não informada)
    # ------------------------------------------------------------------
    pr = df.copy()
    pr["profissao"] = pr["profissao"].fillna("").map(td.norm)
    pr = pr[~pr["profissao"].isin(td.PROF_NAO_INFORMADA)]
    cats = sorted(pr["profissao"].unique())
    if CAT_OUTROS not in cats or CAT_ESTUDANTE not in cats:
        parecidas = [c for c in cats if "OUTRO" in c or "ESTUD" in c]
        log("Não encontrei as categorias esperadas. Categorias parecidas: " + "; ".join(parecidas))
        sys.exit("Ajuste CAT_OUTROS e CAT_ESTUDANTE no início do script e rode de novo.")
    sem_outros = [c for c in cats if c != CAT_OUTROS]

    def matriz(base):
        m = base.pivot_table(index="ano", columns="profissao", values="n", aggfunc="sum")
        return m.reindex(index=anos, columns=cats).fillna(0)

    f_pr = matriz(pr)
    e_pr = f_pr.cumsum()
    log(f"\nCategorias de profissão: {len(cats)} (a parte 2 deve ter registrado o mesmo número)")

    # Item 15, ponto 3: dez profissões mais frequentes sem a categoria Outros
    log("\n" + "=" * 70)
    log("ITEM 15, PONTO 3: dez profissões mais frequentes na base acumulada, sem 'Outros'")
    log("=" * 70)
    log("Denominador A = base com profissão identificada (sem 'Outros').")
    log("Denominador B = base com profissão informada (com 'Outros'), para comparar com o Gráfico 6.")
    for a in [2005, 2010, 2015, 2020, td.ANO_FIM]:
        tot = e_pr.loc[a]
        sem = tot[sem_outros]
        top = sem.sort_values(ascending=False).head(10)
        log(f"\n{a}: 'Outros' = {pct(tot[CAT_OUTROS] / tot.sum())} da base com profissão informada")
        log(f"  10 maiores sem 'Outros': {pct(top.sum() / sem.sum())} (denominador A) | "
            f"{pct(top.sum() / tot.sum())} (denominador B)")
        log("  " + "; ".join(f"{rot(k)} {pct(v / sem.sum())}" for k, v in top.items()))

    # Item 15, ponto 4: Gini e HHI dos ingressantes com e sem Outros
    log("\n" + "=" * 70)
    log("ITEM 15, PONTO 4: ingressantes, Gini e HHI com e sem 'Outros'")
    log("=" * 70)
    tot_menor = df[df["menor"] >= 0].groupby(["ano", "menor"])["n"].sum().unstack().reindex(anos).fillna(0)
    log("ano | Gini com | Gini sem Outros | HHI com | HHI sem Outros | % Outros | % Estudante | % menores")
    for a in range(2015, td.ANO_FIM + 1):
        r = f_pr.loc[a]
        menores = tot_menor.loc[a].get(1, 0) / tot_menor.loc[a].sum() if tot_menor.loc[a].sum() else float("nan")
        log(f"{a} | {br(gini(r), 3)} | {br(gini(r[sem_outros]), 3)} | {br(hhi(r))} | {br(hhi(r[sem_outros]))} | "
            f"{pct(r[CAT_OUTROS] / r.sum())} | {pct(r[CAT_ESTUDANTE] / r.sum())} | {pct(menores)}")

    f_ad = matriz(pr[pr["menor"] == 0])
    log("\nSó ingressantes adultos (18 anos ou mais na adesão), para testar o efeito dos menores:")
    log("ano | Gini com | Gini sem Outros")
    for a in [2019, 2021, 2023, 2024, td.ANO_FIM]:
        r = f_ad.loc[a]
        log(f"{a} | {br(gini(r), 3)} | {br(gini(r[sem_outros]), 3)}")

    log("\nProfissão declarada pelos ingressantes menores de 18 anos (cinco mais frequentes):")
    m = pr[pr["menor"] == 1]
    for a in [2022, 2023, 2024, td.ANO_FIM]:
        g = m[m["ano"] == a].groupby("profissao")["n"].sum().sort_values(ascending=False)
        if g.sum() == 0:
            log(f"{a}: nenhum menor com profissão informada")
            continue
        log(f"{a}: {br(g.sum())} menores | " + "; ".join(f"{rot(k)} {pct(v / g.sum())}" for k, v in g.head(5).items()))

    # ------------------------------------------------------------------
    # Item 16: unidade da federação destacada no Gráfico 8 (b)
    # ------------------------------------------------------------------
    log("\n" + "=" * 70)
    log(f"ITEM 16: {UF_ALVO} no índice de representatividade dos ingressantes")
    log("=" * 70)
    arq_pop = td.RES / "ibge_pop_long.csv"
    if not arq_pop.exists():
        log("ibge_pop_long.csv não encontrado; rode a parte 1 para gerar.")
    else:
        pop = pd.read_csv(arq_pop)
        pop18 = pop[(pop.sexo == "T") & (pop.idade >= 18)].groupby(["ano", "uf"])["pop"].sum().unstack()
        sh_pop = pop18.div(pop18.sum(axis=1), axis=0).reindex(columns=td.UFS)
        u = df[df["uf"].isin(td.UFS)]
        f_uf = u.pivot_table(index="ano", columns="uf", values="n", aggfunc="sum").reindex(index=anos, columns=td.UFS).fillna(0)
        sh = f_uf.div(f_uf.sum(axis=1), axis=0)
        ir = sh / sh_pop.loc[anos]
        log(f"ano | ingressantes {UF_ALVO} | % dos ingressantes do país | % da população adulta | índice")
        for a in range(2019, td.ANO_FIM + 1):
            log(f"{a} | {br(f_uf.loc[a, UF_ALVO]):>10} | {pct(sh.loc[a, UF_ALVO], 2)} | "
                f"{pct(sh_pop.loc[a, UF_ALVO], 2)} | {br(ir.loc[a, UF_ALVO], 2)}")
        maiores = ir.loc[td.ANO_FIM].sort_values(ascending=False).head(5)
        log(f"Cinco maiores índices entre os ingressantes de {td.ANO_FIM}: "
            + "; ".join(f"{k} {br(v, 2)}" for k, v in maiores.items()))

        def perfil(base_idade, base_prof, titulo):
            t = base_idade[base_idade["menor"] >= 0]
            menores = t[t["menor"] == 1]["n"].sum() / t["n"].sum() if t["n"].sum() else float("nan")
            p = base_prof.groupby("profissao")["n"].sum().sort_values(ascending=False)
            log(f"{titulo}: menores {pct(menores)} | Estudante {pct(p.get(CAT_ESTUDANTE, 0) / p.sum())} | "
                f"três profissões mais frequentes: " + "; ".join(f"{rot(k)} {pct(v / p.sum())}" for k, v in p.head(3).items()))

        perfil(df[(df["uf"] == UF_ALVO) & (df["ano"] == td.ANO_FIM)], pr[(pr["uf"] == UF_ALVO) & (pr["ano"] == td.ANO_FIM)],
               f"Ingressantes de {UF_ALVO} em {td.ANO_FIM}")
        perfil(df[(df["uf"] == UF_ALVO) & (df["ano"] == td.ANO_FIM - 1)], pr[(pr["uf"] == UF_ALVO) & (pr["ano"] == td.ANO_FIM - 1)],
               f"Ingressantes de {UF_ALVO} em {td.ANO_FIM - 1}")
        perfil(df[df["ano"] == td.ANO_FIM], pr[pr["ano"] == td.ANO_FIM], f"Ingressantes do país em {td.ANO_FIM}")

        log(f"\nAdesões de {UF_ALVO} por mês (para ver se a alta se concentra em poucos meses):")
        m_uf = uf_mes.pivot_table(index="mes", columns="ano", values="n", aggfunc="sum").reindex(range(1, 13)).fillna(0)
        for a in m_uf.columns:
            log(f"{a}: " + " | ".join(f"{int(mes):02d}: {br(v)}" for mes, v in m_uf[a].items()))

        log(f"\nComposição etária dos ingressantes de {UF_ALVO} (idade na adesão):")
        uf_idade["faixa"] = uf_idade["idade_adesao"].map(td.faixa)
        c_uf = uf_idade.pivot_table(index="ano", columns="faixa", values="n", aggfunc="sum")
        c_uf = c_uf.reindex(columns=[f[2] for f in td.FAIXAS]).fillna(0)
        for a in c_uf.index:
            r = c_uf.loc[a] / c_uf.loc[a].sum()
            log(f"{a}: " + " | ".join(f"{td.ROTULO_FAIXA[k]} {pct(v)}" for k, v in r.items()))

    # ------------------------------------------------------------------
    # Item 21: HHI da população por faixa etária (referência da seção 3.6.3)
    # ------------------------------------------------------------------
    log("\n" + "=" * 70)
    log("ITEM 21: Gini e HHI da população adulta por faixa etária")
    log("=" * 70)
    arq_id = td.RES / "t432_concentracao_idade.csv"
    if not arq_id.exists():
        log("t432_concentracao_idade.csv não encontrado; rode a parte 2 para gerar.")
    else:
        t = pd.read_csv(arq_id, sep=";", decimal=",", encoding="utf-8-sig").set_index("ano")
        log("ano | Gini pop | HHI pop | HHI ingressantes")
        for a in [td.ANO_INI, 2014, td.ANO_FIM]:
            log(f"{a} | {br(t.loc[a, 'gini_pop'], 3)} | {br(t.loc[a, 'hhi_pop'])} | {br(t.loc[a, 'hhi_fluxo'])}")

    log("\nFim. Envie resultados/extra_revisao.txt.")


if __name__ == "__main__":
    main()