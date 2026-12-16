# -*- coding: utf-8 -*-
"""Reporte automático de ENTRADAS y SALIDAS de un almacén (CSV -> estadísticas -> gráficos -> PDF/TXT).
Uso: python3 reporte_almacen.py [archivo_csv] [carpeta_salida]"""
import sys
from datetime import datetime
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # sin ventana: permite ejecutar sin pantalla
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak

CSV = sys.argv[1] if len(sys.argv) > 1 else "movimientos_almacen.csv"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "salida")
OUT.mkdir(parents=True, exist_ok=True)
AZUL, NARANJA = "#2874A6", "#E67E22"
soles = lambda v: f"S/ {v:,.2f}"

# 1. LECTURA: carga el CSV y calcula el valor (cantidad x costo) de cada movimiento
df = pd.read_csv(CSV, parse_dates=["fecha"])
df["tipo_movimiento"] = df["tipo_movimiento"].str.upper().str.strip()
df["valor"] = df["cantidad"] * df["costo_unitario"]
ent, sal = (df[df["tipo_movimiento"] == t] for t in ("ENTRADA", "SALIDA"))
print(f"[1/4] Leyendo datos: {CSV}\n      {len(df)} movimientos leídos")

# 2. ESTADÍSTICAS: totales, descriptivas de salidas y resumen por producto
dias = (df["fecha"].max() - df["fecha"].min()).days + 1
ini, fin = df["fecha"].min().date(), df["fecha"].max().date()
res = df.pivot_table(index=["codigo", "producto", "categoria"], columns="tipo_movimiento",
                     values="cantidad", aggfunc="sum", fill_value=0).reset_index()
res["stock_final"] = res["ENTRADA"] - res["SALIDA"]
res = res.merge(df.groupby("codigo")["costo_unitario"].mean().rename("costo_prom"), on="codigo")
res["valor_stock"] = res["stock_final"] * res["costo_prom"]
res["rotacion"] = res["SALIDA"] / res["stock_final"].replace(0, float("nan"))  # salidas / stock final
res = res.sort_values("SALIDA", ascending=False)
stock, v_stock = int(res["stock_final"].sum()), res["valor_stock"].sum()
cs = sal["cantidad"]
print("[2/4] Calculando estadísticas\n"
      f"      Entradas: {ent['cantidad'].sum():,} und | Salidas: {cs.sum():,} und | Stock final: {stock:,} und")

# 3. GRÁFICOS (PNG)
def guardar(fig, nombre):
    fig.tight_layout(); ruta = OUT / nombre; fig.savefig(ruta, dpi=150); plt.close(fig); return str(ruta)

fig, ax = plt.subplots(figsize=(8, 4))  # 3.1 entradas vs salidas por producto (valorizado)
x = range(len(res))
ax.bar([i - .2 for i in x], res["ENTRADA"] * res["costo_prom"], .4, label="Entradas", color=AZUL)
ax.bar([i + .2 for i in x], res["SALIDA"] * res["costo_prom"], .4, label="Salidas", color=NARANJA)
ax.set_xticks(list(x)); ax.set_xticklabels(res["codigo"]); ax.set_ylabel("Valor (S/)")
ax.set_title("Entradas y salidas por producto (valorizado)"); ax.legend(); ax.grid(axis="y", alpha=.3)
g_barras = guardar(fig, "grafico_entradas_salidas.png")

diario = df.pivot_table(index="fecha", columns="tipo_movimiento", values="valor", aggfunc="sum", fill_value=0)
sem = diario.reindex(pd.date_range(diario.index.min(), diario.index.max()), fill_value=0).resample("W").sum()
if df["fecha"].max().weekday() != 6:
    sem = sem.iloc[:-1]  # se descarta la última semana incompleta
fig, ax = plt.subplots(figsize=(8, 4))  # 3.2 evolución semanal
ax.plot(sem.index, sem["ENTRADA"], marker="o", color=AZUL, label="Entradas")
ax.plot(sem.index, sem["SALIDA"], marker="s", color=NARANJA, label="Salidas")
ax.set_ylabel("Valor por semana (S/)"); ax.set_title("Evolución semanal de movimientos")
ax.legend(); ax.grid(alpha=.3); fig.autofmt_xdate()
g_linea = guardar(fig, "grafico_evolucion_semanal.png")

cat = sal.groupby("categoria")["valor"].sum().sort_values()
fig, ax = plt.subplots(figsize=(8, 3.5))  # 3.3 salidas por categoría
ax.barh(cat.index, cat.values, color=AZUL)
ax.set_xlabel("Valor de salidas (S/)"); ax.set_title("Salidas por categoría"); ax.grid(axis="x", alpha=.3)
g_cat = guardar(fig, "grafico_categorias.png")
print("[3/4] Generando gráficos")

# 4. REPORTES
top, baja = res.iloc[0], res.sort_values("rotacion").iloc[0]
ahora = f"{datetime.now():%d/%m/%Y %H:%M}"

# 4.1 TXT
L = ["=" * 72, "REPORTE AUTOMÁTICO DE ENTRADAS Y SALIDAS DE ALMACÉN", f"Generado: {ahora}",
     f"Periodo : {ini} al {fin} ({dias} días)", "=" * 72, "\nRESUMEN GENERAL",
     f"  Movimientos totales : {len(df)} ({len(ent)} entradas, {len(sal)} salidas)",
     f"  Unidades ingresadas : {ent['cantidad'].sum():,}  ({soles(ent['valor'].sum())})",
     f"  Unidades despachadas: {cs.sum():,}  ({soles(sal['valor'].sum())})",
     f"  Stock final         : {stock:,} unidades ({soles(v_stock)})",
     "\nESTADÍSTICA DE SALIDAS (unidades por despacho)",
     f"  Media {cs.mean():.1f} | Mediana {cs.median():.1f} | Desv. est. {cs.std():.1f} | Mín {cs.min()} | Máx {cs.max()}",
     "\nDETALLE POR PRODUCTO", f"{'Cód':<6}{'Producto':<32}{'Entr.':>7}{'Sal.':>7}{'Stock':>7}{'Rot.':>6}"]
L += [f"{f.codigo:<6}{f.producto[:30]:<32}{f.ENTRADA:>7}{f.SALIDA:>7}{f.stock_final:>7}{f.rotacion:>6.1f}"
      for f in res.itertuples()]
L += [f"\nPRODUCTO CON MAYOR SALIDA: {top['producto']} ({top['SALIDA']:,} und)", "=" * 72]
(OUT / "reporte_almacen.txt").write_text("\n".join(L), encoding="utf-8")

# 4.2 PDF
def tabla(datos, anchos):
    t = Table(datos, colWidths=anchos, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(AZUL)),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
                           ("GRID", (0, 0), (-1, -1), .4, colors.grey),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EAF2F8")]),
                           ("ALIGN", (2, 1), (-1, -1), "RIGHT")]))
    return t

ss = getSampleStyleSheet()
h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=colors.HexColor(AZUL))
h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor(AZUL))
n = ss["BodyText"]
img = lambda r, h: Image(r, width=16 * cm, height=h * cm)
el = [Paragraph("Reporte de Entradas y Salidas de Almacén", h1),
      Paragraph(f"Periodo: {ini} al {fin} ({dias} días) &nbsp;|&nbsp; Generado automáticamente: {ahora}", n),
      Spacer(1, .4 * cm), Paragraph("1. Resumen general", h2),
      tabla([["Indicador", "Entradas", "Salidas"], ["N° de movimientos", len(ent), len(sal)],
             ["Unidades", f"{ent['cantidad'].sum():,}", f"{cs.sum():,}"],
             ["Valor", soles(ent["valor"].sum()), soles(sal["valor"].sum())],
             ["Cantidad media por movimiento", f"{ent['cantidad'].mean():.1f}", f"{cs.mean():.1f}"]],
            [7 * cm, 5 * cm, 5 * cm]),
      Spacer(1, .3 * cm),
      Paragraph(f"Stock final: <b>{stock:,}</b> unidades, valorizado en <b>{soles(v_stock)}</b>. En las salidas, "
                f"la mediana por despacho fue {cs.median():.1f} und, con desviación estándar de {cs.std():.1f}.", n),
      Paragraph("2. Entradas vs. salidas por producto", h2), img(g_barras, 8), PageBreak(),
      Paragraph("3. Evolución semanal", h2), img(g_linea, 8),
      Paragraph("4. Salidas por categoría", h2), img(g_cat, 7), PageBreak(),
      Paragraph("5. Detalle por producto", h2),
      tabla([["Cód.", "Producto", "Entr.", "Sal.", "Stock", "Rotación"]] +
            [[f.codigo, f.producto, f"{f.ENTRADA:,}", f"{f.SALIDA:,}", f"{f.stock_final:,}", f"{f.rotacion:.1f}"]
             for f in res.itertuples()],
            [1.4 * cm, 6.6 * cm, 2.2 * cm, 2.2 * cm, 2.2 * cm, 2.4 * cm]),
      Spacer(1, .4 * cm),
      Paragraph(f"<b>Mayor salida:</b> {top['producto']} ({top['SALIDA']:,} und). "
                f"<b>Menor rotación:</b> {baja['producto']} ({baja['rotacion']:.1f} veces).", n)]
SimpleDocTemplate(str(OUT / "reporte_almacen.pdf"), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                  topMargin=2 * cm, bottomMargin=2 * cm, title="Reporte de entradas y salidas de almacén").build(el)
print(f"[4/4] Creando reportes\nListo. Archivos en: {OUT.resolve()}")