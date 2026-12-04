import os
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# Configuración de la página
st.set_page_config(page_title="Tablero Comercial Autociel", layout="wide")

# ==============================================================================
# URLs DE CONEXIÓN A GOOGLE SHEETS
# ==============================================================================
# 1. Suscripciones y Objetivos
URL_DATOS_SUSC = "https://docs.google.com/spreadsheets/d/1Juea0cEn3t7Emdtx0HexD7IpemaPNkHi2XoBTJ2mexc/export?format=csv&gid=2059629715"
URL_OBJETIVOS = "https://docs.google.com/spreadsheets/d/1Juea0cEn3t7Emdtx0HexD7IpemaPNkHi2XoBTJ2mexc/export?format=csv&gid=1392546647"

# 2. Pedidos (Status) y Patentamientos (Planning)
ID_PLANILLA_STATUS = "1ebc3X1sEHvKL003Tq3hSTTcVmKfgFpjIUSx53JjutPE"
GID_STATUS_PEUGEOT = "533036020"
GID_STATUS_CITROEN = "1779651149"
GID_PLANNING = "581271700"

URL_STATUS_PEUGEOT = f"https://docs.google.com/spreadsheets/d/{ID_PLANILLA_STATUS}/export?format=csv&gid={GID_STATUS_PEUGEOT}"
URL_STATUS_CITROEN = f"https://docs.google.com/spreadsheets/d/{ID_PLANILLA_STATUS}/export?format=csv&gid={GID_STATUS_CITROEN}"
URL_PLANNING = f"https://docs.google.com/spreadsheets/d/{ID_PLANILLA_STATUS}/export?format=csv&gid={GID_PLANNING}"

# ==============================================================================
# FUNCIONES AUXILIARES Y DE CARGA
# ==============================================================================
MESES_MAP = {
    "enero": "01", "febrero": "02", "marzo": "03", "abril": "04",
    "mayo": "05", "junio": "06", "julio": "07", "agosto": "08",
    "septiembre": "09", "setiembre": "09", "octubre": "10",
    "noviembre": "11", "diciembre": "12"
}

MESES_ABREV = {
    "ene": "01", "feb": "02", "mar": "03", "abr": "04",
    "may": "05", "jun": "06", "jul": "07", "ago": "08",
    "sep": "09", "oct": "10", "nov": "11", "dic": "12"
}

NOMBRES_MESES = {
    "01": "Enero", "02": "Febrero", "03": "Marzo", "04": "Abril",
    "05": "Mayo", "06": "Junio", "07": "Julio", "08": "Agosto",
    "09": "Septiembre", "10": "Octubre", "11": "Noviembre", "12": "Diciembre"
}


def parsear_fecha_es(serie):
    s = serie.astype(str).str.lower().str.strip()
    for letra, num in MESES_ABREV.items():
        s = s.str.replace(letra, num, regex=False)
    return pd.to_datetime(s, errors="coerce", dayfirst=True)


def normalizar_canal(serie):
    s = serie.fillna("Sin Especificar").astype(str).str.strip()
    reemplazos = {
        "plan de ahorro": "Plan de Ahorro",
        "plan ahorro previo": "Plan Ahorro Previo",
        "tradicional": "Tradicional",
        "mayorista": "Mayorista",
        "autopatentado": "Autopatentado",
        "ventas directas concesionario": "Ventas Directas Concesionario",
        "consignacion": "Consignación"
    }
    return s.apply(lambda x: reemplazos.get(x.lower(), x if x != "" else "Sin Especificar"))


@st.cache_data(ttl=60)
def cargar_csv(url):
    df = pd.read_csv(url)
    df.columns = df.columns.str.strip()
    return df


@st.cache_data(ttl=60)
def cargar_objetivos(url):
    vacio = pd.DataFrame(columns=["Periodo", "Marca", "Objetivo"])
    objetivos = {"suscripciones": vacio, "pedidos": vacio, "patentamientos": vacio}
    try:
        df_raw = pd.read_csv(url, header=None)
        fila_header = df_raw[df_raw.apply(lambda x: x.astype(str).str.contains('AÑO', case=False).any(), axis=1)].index[0]

        df_raw.columns = df_raw.iloc[fila_header].astype(str).str.strip().str.upper()
        df_raw = df_raw.iloc[fila_header + 1:].copy()

        def normalizar_mes(val):
            s = str(val).strip().lower()
            if s in MESES_MAP:
                return MESES_MAP[s]
            num = pd.to_numeric(s, errors="coerce")
            if pd.notna(num):
                return str(int(num)).zfill(2)
            return None

        df_raw["AÑO"] = pd.to_numeric(df_raw["AÑO"], errors="coerce")
        df_raw["MES"] = df_raw["MES"].apply(normalizar_mes)
        df_raw = df_raw.dropna(subset=["AÑO", "MES"])
        df_raw["Periodo"] = df_raw["AÑO"].astype(int).astype(str) + "-" + df_raw["MES"]

        def extraer_bloque(cols_bloque):
            if not cols_bloque:
                return vacio
            sub = df_raw[["Periodo"] + cols_bloque].melt(
                id_vars=["Periodo"], value_vars=cols_bloque,
                var_name="Col", value_name="Objetivo"
            )
            sub["Marca"] = sub["Col"].apply(lambda c: "CITROËN" if "CITR" in str(c) else "PEUGEOT")
            sub["Objetivo"] = pd.to_numeric(sub["Objetivo"], errors="coerce").fillna(0)
            return sub[["Periodo", "Marca", "Objetivo"]]

        cols_todas_marcas = [c for c in df_raw.columns if "PEUGEOT" in str(c) or "CITR" in str(c)]
        cols_pedidos = [c for c in cols_todas_marcas if "PEDIDO" in str(c)]
        cols_patentes = [c for c in cols_todas_marcas if "PATENT" in str(c)]
        cols_susc = [c for c in cols_todas_marcas if "SUSCRIP" in str(c)]
        if not cols_susc:
            cols_susc = [c for c in cols_todas_marcas if c not in cols_pedidos and c not in cols_patentes]

        objetivos["suscripciones"] = extraer_bloque(cols_susc)
        objetivos["pedidos"] = extraer_bloque(cols_pedidos)
        objetivos["patentamientos"] = extraer_bloque(cols_patentes)
        return objetivos, ""
    except Exception as e:
        return objetivos, str(e)


@st.cache_data(ttl=60)
def cargar_status_unificado():
    dfs = []
    avisos = []
    try:
        df_p = cargar_csv(URL_STATUS_PEUGEOT)
        df_p["Marca"] = "PEUGEOT"
        dfs.append(df_p)
    except Exception as e:
        avisos.append(f"No se pudo leer STATUS_Peugeott: {e}")

    try:
        df_c = cargar_csv(URL_STATUS_CITROEN)
        df_c["Marca"] = "CITROËN"
        dfs.append(df_c)
    except Exception as e:
        avisos.append(f"No se pudo leer STATUS_CITROEN: {e}")

    if not dfs:
        return pd.DataFrame(), avisos

    df_st = pd.concat(dfs, ignore_index=True)
    df_st.columns = df_st.columns.str.strip()

    if "Canal Vta." in df_st.columns:
        df_st["Canal_Limpio"] = normalizar_canal(df_st["Canal Vta."])
    else:
        df_st["Canal_Limpio"] = "Sin Especificar"

    def clasificar_estado(val):
        s = str(val).strip().lower()
        if "document" in s and "print" in s:
            return "Documents Print"
        if "accept" in s or "aceptad" in s:
            return "Aceptados Plan de Ahorro"
        return str(val).strip() if pd.notna(val) and str(val).strip() != "" else "Sin Estado"

    if "Estado" in df_st.columns:
        df_st["Estado_Limpio"] = df_st["Estado"].apply(clasificar_estado)
    else:
        df_st["Estado_Limpio"] = "Sin Estado"

    return df_st, avisos


@st.cache_data(ttl=60)
def cargar_planning():
    try:
        df_pl = cargar_csv(URL_PLANNING)
        if "Marca" in df_pl.columns:
            df_pl["Marca"] = df_pl["Marca"].astype(str).str.upper().str.strip()
            df_pl["Marca"] = df_pl["Marca"].replace({"CITROEN": "CITROËN"})
        else:
            df_pl["Marca"] = "SIN MARCA"

        if "Canal de Venta" in df_pl.columns:
            df_pl["Canal_Limpio"] = normalizar_canal(df_pl["Canal de Venta"])
        else:
            df_pl["Canal_Limpio"] = "Sin Especificar"

        if "Fecha de Patentamiento" in df_pl.columns:
            df_pl["Fecha_Pat_Real"] = parsear_fecha_es(df_pl["Fecha de Patentamiento"])
        else:
            df_pl["Fecha_Pat_Real"] = pd.NaT

        return df_pl, ""
    except Exception as e:
        return pd.DataFrame(), str(e)


def grafico_cumplimiento_marca(df_agrupado, col_periodo, df_obj_bloque, mostrar_obj=True):
    df_m = df_agrupado.copy()
    df_m["Color_Base"] = df_m["Marca"].map({"PEUGEOT": "rgba(46, 134, 193, 1)", "CITROËN": "rgba(231, 76, 60, 1)"}).fillna("rgba(127, 140, 141, 1)")
    df_m["Color_Faltante"] = df_m["Marca"].map({"PEUGEOT": "rgba(46, 134, 193, 0.25)", "CITROËN": "rgba(231, 76, 60, 0.25)"}).fillna("rgba(127, 140, 141, 0.25)")

    fig = go.Figure()
    eje_x = [df_m[col_periodo], df_m["Marca"]]

    if mostrar_obj:
        if not df_obj_bloque.empty:
            df_m = df_m.merge(df_obj_bloque, on=[col_periodo, "Marca"], how="left")
            df_m["Objetivo"] = df_m["Objetivo"].fillna(0)
        else:
            df_m["Objetivo"] = 0

        df_m["Base"] = df_m.apply(lambda r: min(r["Cantidad"], r["Objetivo"]) if r["Objetivo"] > 0 else r["Cantidad"], axis=1)
        df_m["Faltante"] = df_m.apply(lambda r: max(0, r["Objetivo"] - r["Cantidad"]) if r["Objetivo"] > 0 else 0, axis=1)
        df_m["Excedente"] = df_m.apply(lambda r: max(0, r["Cantidad"] - r["Objetivo"]) if r["Objetivo"] > 0 else 0, axis=1)

        def etiqueta(row):
            if row["Cantidad"] == 0:
                return ""
            if row["Objetivo"] > 0:
                pct = (row["Cantidad"] / row["Objetivo"]) * 100
                return f"{int(row['Cantidad'])} ({pct:.0f}%)"
            return str(int(row["Cantidad"]))

        df_m["Etiqueta"] = df_m.apply(etiqueta, axis=1)

        fig.add_trace(go.Bar(
            x=eje_x, y=df_m["Base"], name="Realizado",
            marker_color=df_m["Color_Base"], text=df_m["Etiqueta"],
            textposition="inside", insidetextanchor="middle",
            insidetextfont=dict(color="white", size=13, weight="bold"),
            showlegend=False, hoverinfo="y+name"
        ))
        fig.add_trace(go.Bar(
            x=eje_x, y=df_m["Faltante"], name="Faltante",
            marker_color=df_m["Color_Faltante"],
            marker_line=dict(color=df_m["Color_Base"], width=1.5),
            text=[""] * len(df_m), showlegend=False, hoverinfo="y+name"
        ))
        fig.add_trace(go.Bar(
            x=eje_x, y=df_m["Excedente"], name="Sobre Ejecución",
            marker_color=df_m["Color_Base"], text=[""] * len(df_m),
            showlegend=False, hoverinfo="y+name"
        ))

        df_obj_val = df_m[df_m["Objetivo"] > 0]
        if not df_obj_val.empty:
            meses_m = df_m[col_periodo].nunique()
            size_l = 45 if meses_m <= 3 else (28 if meses_m <= 6 else (20 if meses_m <= 9 else 15))
            fig.add_trace(go.Scatter(
                x=[df_obj_val[col_periodo], df_obj_val["Marca"]],
                y=df_obj_val["Objetivo"], mode="markers", name="Objetivo",
                marker=dict(symbol="line-ew", size=size_l, line=dict(color="black", width=4)),
                hoverinfo="skip", showlegend=False
            ))

        fig.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(128,128,128,1)", name="Realizado"))
        fig.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(128,128,128,0.25)", marker_line=dict(color="rgba(128,128,128,1)", width=1.5), name="Faltante a la Meta"))
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(symbol="line-ew", size=15, line=dict(color="black", width=3)), name="Objetivo"))

        fig.update_layout(
            barmode="stack", margin=dict(t=40),
            legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="right", x=1, title=""),
            xaxis=dict(title=""), uniformtext_minsize=12, uniformtext_mode='show'
        )
    else:
        fig.add_trace(go.Bar(
            x=eje_x, y=df_m["Cantidad"], name="Realizado",
            marker_color=df_m["Color_Base"], text=df_m["Cantidad"].astype(str),
            textposition="auto", insidetextanchor="middle",
            insidetextfont=dict(color="white", size=13, weight="bold"),
            outsidetextfont=dict(color="black", size=12, weight="bold"),
            showlegend=False, hoverinfo="y+name"
        ))
        fig.update_layout(margin=dict(t=40), showlegend=False, xaxis=dict(title=""))

    return fig


# ==============================================================================
# ENCABEZADO GLOBAL Y CARGA BASE
# ==============================================================================
col_titulo, col_logo = st.columns([2, 1])

with col_titulo:
    st.title("📊 Tablero Comercial Autociel")

with col_logo:
    if os.path.exists("Logo de Autociel.jpeg"):
        st.image("Logo de Autociel.jpeg", width=430)

objetivos_dict, error_obj = cargar_objetivos(URL_OBJETIVOS)
if error_obj:
    st.warning(f"⚠️ No se pudieron cargar los objetivos. Error detectado: {error_obj}")

df_status_global, avisos_status = cargar_status_unificado()
df_planning_global, error_planning = cargar_planning()

tab_susc, tab_ped, tab_pat = st.tabs([
    "📊 Suscripciones",
    "📦 Pedidos",
    "🚗 Patentamientos"
])

# ==============================================================================
# PESTAÑA 1: SUSCRIPCIONES
# ==============================================================================
with tab_susc:
    try:
        df = cargar_csv(URL_DATOS_SUSC)
        df_objetivos_susc = objetivos_dict["suscripciones"].rename(columns={"Periodo": "Mes_Ingreso"})

        df["Marca"] = df["Marca"].astype(str).str.upper().str.strip().replace({"CITROEN": "CITROËN"})
        df = df[df["ESTADO"].astype(str).str.lower().str.strip().isin(["aceptado", "aceptada"])]

        df = df[df["Fecha  de Ingreso en CISA"].notna()]
        filtro_textos_invalidos = ["pendiente", "renunciado", "none", "nan", ""]
        df = df[~df["Fecha  de Ingreso en CISA"].astype(str).str.lower().str.strip().isin(filtro_textos_invalidos)]

        df["Fecha_Real"] = parsear_fecha_es(df["Fecha  de Ingreso en CISA"])
        df = df.dropna(subset=["Fecha_Real"])

        df["Año"] = df["Fecha_Real"].dt.year.astype(str)
        df["Mes"] = df["Fecha_Real"].dt.month.astype(str).str.zfill(2)
        df["Mes_Ingreso"] = df["Fecha_Real"].dt.strftime("%Y-%m")

        reemplazos_vendedores = {
            "P. PORTAL": "PORTAL", "P.PORTAL": "PORTAL", "PABLO PORTAL": "PORTAL", "M. PORTAL": "PORTAL",
            "LUIS JAVIER": "JAVIER LUIS", "LUIS": "JAVIER LUIS",
            "CALVO": "CALVÓ", "CALVÓ BRENDA": "CALVÓ",
            "CHANGO": "CHANGO CAR", "2CHANGO CAR": "CHANGO CAR",
            "MARIQUE": "MANRIQUE",
            "ARENA": "AROZARENA",
            "AIMARETO": "AIMARETTO"
        }
        df["Vendedor_Limpio"] = df["Vendedor"].astype(str).str.upper().str.strip().replace(reemplazos_vendedores)

        if not df.empty:
            st.subheader("🔍 Filtros de Suscripciones")
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                años_sel = st.multiselect("📅 Seleccionar Año:", sorted(df["Año"].unique().tolist()), key="susc_anio")
            with col_f2:
                meses_sel = st.multiselect(
                    "📆 Seleccionar Mes:",
                    options=sorted(df["Mes"].unique().tolist()),
                    format_func=lambda m: NOMBRES_MESES.get(m, m),
                    key="susc_mes"
                )

            df_filtrado = df.copy()
            if años_sel:
                df_filtrado = df_filtrado[df_filtrado["Año"].isin(años_sel)]
            if meses_sel:
                df_filtrado = df_filtrado[df_filtrado["Mes"].isin(meses_sel)]

            st.success(f"✅ Mostrando {len(df_filtrado)} suscripciones aprobadas en el período seleccionado.")
            st.divider()

            vendedor_seleccionado = None
            if not df_filtrado.empty:
                col_graf1, col_graf2 = st.columns(2)

                with col_graf1:
                    st.markdown("### 🏢 Cumplimiento vs Meta")
                    mostrar_objetivos = st.toggle("🎯 Mostrar Objetivos / Metas", value=True, key="susc_obj")
                    df_marca = df_filtrado.groupby(["Mes_Ingreso", "Marca"]).size().reset_index(name="Cantidad")
                    fig_marca = grafico_cumplimiento_marca(df_marca, "Mes_Ingreso", df_objetivos_susc, mostrar_objetivos)
                    st.plotly_chart(fig_marca, use_container_width=True)

                with col_graf2:
                    st.markdown("### 🏆 Ranking de Ventas")
                    df_ranking = df_filtrado.groupby("Vendedor_Limpio").size().reset_index(name="Cantidad").sort_values(by="Cantidad", ascending=True)
                    df_ranking["Etiqueta_Barra"] = df_ranking["Vendedor_Limpio"] + " (" + df_ranking["Cantidad"].astype(str) + ")"

                    fig_ranking = px.bar(
                        df_ranking, x="Cantidad", y="Vendedor_Limpio", orientation='h',
                        text="Etiqueta_Barra", labels={"Cantidad": "Volumen Aprobado", "Vendedor_Limpio": ""},
                        color_discrete_sequence=["#27AE60"]
                    )
                    fig_ranking.update_traces(textposition='inside', insidetextanchor='middle', textfont=dict(color="white", size=14))
                    fig_ranking.update_yaxes(showticklabels=False)
                    fig_ranking.update_layout(margin=dict(t=30), clickmode='event+select')

                    seleccion = st.plotly_chart(fig_ranking, use_container_width=True, on_select="rerun")
                    if seleccion and seleccion.get("selection") and seleccion["selection"].get("points"):
                        vendedor_seleccionado = seleccion["selection"]["points"][0]["y"]

            st.divider()
            st.subheader("📋 Detalle de Suscripciones")
            df_tabla = df_filtrado.copy()
            if vendedor_seleccionado:
                df_tabla = df_tabla[df_tabla["Vendedor_Limpio"] == vendedor_seleccionado]
                st.info(f"🔎 Filtrando por vendedor: **{vendedor_seleccionado}**.")

            columnas_deseadas = [
                "Marca", "Tipo de Solicitud", "Vendedor_Limpio", "FECHA CONFIRMACION CLIENTE",
                "cliente", "localidad", "Fecha de TMK", "TMK", "Fecha  de Ingreso en CISA", "ESTADO"
            ]
            columnas_finales = [col for col in columnas_deseadas if col in df_tabla.columns]
            st.dataframe(df_tabla[columnas_finales].sort_values(by="Fecha  de Ingreso en CISA", ascending=False), use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"Error en la pestaña de Suscripciones: {e}")

# ==============================================================================
# PESTAÑA 2: PEDIDOS (FOCO EN PLAN DE AHORRO + RESTO DE CANALES)
# ==============================================================================
with tab_ped:
    for aviso in avisos_status:
        st.warning(f"⚠️ {aviso}")

    df_objetivos_ped = objetivos_dict["pedidos"].rename(columns={"Periodo": "Mes_Aprobacion"})

    if not df_status_global.empty and "Fecha Aprobacion" in df_status_global.columns:
        df_ped = df_status_global[df_status_global["Fecha Aprobacion"].notna()].copy()
        df_ped["Fecha_Real"] = parsear_fecha_es(df_ped["Fecha Aprobacion"])
        df_ped = df_ped.dropna(subset=["Fecha_Real"])

        df_ped["Año"] = df_ped["Fecha_Real"].dt.year.astype(str)
        df_ped["Mes"] = df_ped["Fecha_Real"].dt.month.astype(str).str.zfill(2)
        df_ped["Mes_Aprobacion"] = df_ped["Fecha_Real"].dt.strftime("%Y-%m")
        df_ped["Es_Plan_Ahorro"] = df_ped["Canal_Limpio"].str.lower().str.contains("plan|ppaa|ahorro", regex=True)

        st.subheader("🔍 Filtros de Pedidos")
        col_pf1, col_pf2, col_pf3 = st.columns(3)

        with col_pf1:
            ped_anios = st.multiselect("📅 Seleccionar Año (Aprobación):", sorted(df_ped["Año"].unique().tolist()), key="ped_anio")
        with col_pf2:
            ped_meses = st.multiselect(
                "📆 Seleccionar Mes (Aprobación):",
                options=sorted(df_ped["Mes"].unique().tolist()),
                format_func=lambda m: NOMBRES_MESES.get(m, m),
                key="ped_mes"
            )
        with col_pf3:
            ped_marcas = st.multiselect("🚘 Seleccionar Marca:", sorted(df_ped["Marca"].unique().tolist()), key="ped_marca")

        df_ped_filtrado = df_ped.copy()
        if ped_anios:
            df_ped_filtrado = df_ped_filtrado[df_ped_filtrado["Año"].isin(ped_anios)]
        if ped_meses:
            df_ped_filtrado = df_ped_filtrado[df_ped_filtrado["Mes"].isin(ped_meses)]
        if ped_marcas:
            df_ped_filtrado = df_ped_filtrado[df_ped_filtrado["Marca"].isin(ped_marcas)]

        st.divider()

        # ---------------- BLOQUE DESTACADO: PLAN DE AHORRO ----------------
        st.markdown("## 🎯 Pedidos Plan de Ahorro (Cumplimiento y Estado de Pago)")
        df_ppaa = df_ped_filtrado[df_ped_filtrado["Es_Plan_Ahorro"]].copy()

        total_ppaa = len(df_ppaa)
        cant_doc_print = len(df_ppaa[df_ppaa["Estado_Limpio"] == "Documents Print"])
        cant_aceptados = len(df_ppaa[df_ppaa["Estado_Limpio"] == "Aceptados Plan de Ahorro"])

        pct_doc = (cant_doc_print / total_ppaa * 100) if total_ppaa > 0 else 0
        pct_acep = (cant_aceptados / total_ppaa * 100) if total_ppaa > 0 else 0

        meta_periodo = 0
        if not df_objetivos_ped.empty and not df_ppaa.empty:
            periodos_activos = df_ppaa["Mes_Aprobacion"].unique().tolist()
            marcas_activas = df_ppaa["Marca"].unique().tolist()
            meta_periodo = int(df_objetivos_ped[
                (df_objetivos_ped["Mes_Aprobacion"].isin(periodos_activos)) &
                (df_objetivos_ped["Marca"].isin(marcas_activas))
            ]["Objetivo"].sum())

        kpi1, kpi2, kpi3, kpi4 = st.columns(4)
        kpi1.metric("📦 Total Pedidos PPAA", total_ppaa)
        kpi2.metric("✅ Documents Print (Pagados)", f"{cant_doc_print} ({pct_doc:.0f}%)")
        kpi3.metric("⏳ Aceptados PPAA (Pend. Pago)", f"{cant_aceptados} ({pct_acep:.0f}%)")
        if meta_periodo > 0:
            cumpl_total = (total_ppaa / meta_periodo) * 100
            kpi4.metric("🎯 Objetivo PPAA Período", meta_periodo, f"{cumpl_total:.0f}% cumplido")
        else:
            kpi4.metric("🎯 Objetivo PPAA Período", "Sin cargar")

        col_pgraf1, col_pgraf2 = st.columns([3, 2])

        with col_pgraf1:
            st.markdown("### 📊 Plan de Ahorro: Documents Print vs. Aceptados vs. Meta")
            if not df_ppaa.empty:
                grp_ppaa = df_ppaa.groupby(["Mes_Aprobacion", "Marca", "Estado_Limpio"]).size().unstack(fill_value=0).reset_index()
                if "Documents Print" not in grp_ppaa.columns:
                    grp_ppaa["Documents Print"] = 0
                if "Aceptados Plan de Ahorro" not in grp_ppaa.columns:
                    grp_ppaa["Aceptados Plan de Ahorro"] = 0

                grp_ppaa["Total_Aprobado"] = grp_ppaa["Documents Print"] + grp_ppaa["Aceptados Plan de Ahorro"]

                if not df_objetivos_ped.empty:
                    grp_ppaa = grp_ppaa.merge(df_objetivos_ped, on=["Mes_Aprobacion", "Marca"], how="left")
                    grp_ppaa["Objetivo"] = grp_ppaa["Objetivo"].fillna(0)
                else:
                    grp_ppaa["Objetivo"] = 0

                grp_ppaa["Faltante"] = grp_ppaa.apply(lambda r: max(0, r["Objetivo"] - r["Total_Aprobado"]) if r["Objetivo"] > 0 else 0, axis=1)

                grp_ppaa["Color_Solido"] = grp_ppaa["Marca"].map({"PEUGEOT": "rgba(46, 134, 193, 1)", "CITROËN": "rgba(231, 76, 60, 1)"})
                grp_ppaa["Color_Medio"] = grp_ppaa["Marca"].map({"PEUGEOT": "rgba(46, 134, 193, 0.52)", "CITROËN": "rgba(231, 76, 60, 0.52)"})
                grp_ppaa["Color_Claro"] = grp_ppaa["Marca"].map({"PEUGEOT": "rgba(46, 134, 193, 0.16)", "CITROËN": "rgba(231, 76, 60, 0.16)"})

                def etiqueta_total_ppaa(r):
                    if r["Total_Aprobado"] == 0:
                        return ""
                    if r["Objetivo"] > 0:
                        pct = (r["Total_Aprobado"] / r["Objetivo"]) * 100
                        return f"Total: {int(r['Total_Aprobado'])} ({pct:.0f}%)"
                    return f"Total: {int(r['Total_Aprobado'])}"

                grp_ppaa["Texto_Superior"] = grp_ppaa.apply(etiqueta_total_ppaa, axis=1)

                fig_ppaa = go.Figure()
                eje_x_ped = [grp_ppaa["Mes_Aprobacion"], grp_ppaa["Marca"]]

                fig_ppaa.add_trace(go.Bar(
                    x=eje_x_ped, y=grp_ppaa["Documents Print"], name="Documents Print",
                    marker_color=grp_ppaa["Color_Solido"],
                    text=grp_ppaa["Documents Print"].apply(lambda v: str(int(v)) if v > 0 else ""),
                    textposition="inside", insidetextanchor="middle",
                    insidetextfont=dict(color="white", size=12, weight="bold"),
                    showlegend=False
                ))

                fig_ppaa.add_trace(go.Bar(
                    x=eje_x_ped, y=grp_ppaa["Aceptados Plan de Ahorro"], name="Aceptados PPAA",
                    marker_color=grp_ppaa["Color_Medio"],
                    text=grp_ppaa["Aceptados Plan de Ahorro"].apply(lambda v: str(int(v)) if v > 0 else ""),
                    textposition="inside", insidetextanchor="middle",
                    insidetextfont=dict(color="white", size=12, weight="bold"),
                    showlegend=False
                ))

                fig_ppaa.add_trace(go.Bar(
                    x=eje_x_ped, y=grp_ppaa["Faltante"], name="Faltante a Meta",
                    marker_color=grp_ppaa["Color_Claro"],
                    marker_line=dict(color=grp_ppaa["Color_Solido"], width=1.2),
                    text=grp_ppaa["Texto_Superior"], textposition="outside",
                    outsidetextfont=dict(color="black", size=11, weight="bold"),
                    showlegend=False
                ))

                df_obj_ped_val = grp_ppaa[grp_ppaa["Objetivo"] > 0]
                if not df_obj_ped_val.empty:
                    meses_m = grp_ppaa["Mes_Aprobacion"].nunique()
                    size_l = 42 if meses_m <= 3 else (26 if meses_m <= 6 else 18)
                    fig_ppaa.add_trace(go.Scatter(
                        x=[df_obj_ped_val["Mes_Aprobacion"], df_obj_ped_val["Marca"]],
                        y=df_obj_ped_val["Objetivo"], mode="markers", name="Objetivo",
                        marker=dict(symbol="line-ew", size=size_l, line=dict(color="black", width=4)),
                        hoverinfo="skip", showlegend=False
                    ))

                fig_ppaa.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(100,100,100,1)", name="Documents Print"))
                fig_ppaa.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(100,100,100,0.52)", name="Aceptados PPAA (Pend. Pago)"))
                fig_ppaa.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(100,100,100,0.16)", marker_line=dict(color="rgba(100,100,100,1)", width=1.2), name="Faltante a la Meta"))
                fig_ppaa.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(symbol="line-ew", size=15, line=dict(color="black", width=3)), name="Objetivo"))

                fig_ppaa.update_layout(
                    barmode="stack", margin=dict(t=45),
                    legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="right", x=1, title=""),
                    xaxis=dict(title="")
                )
                st.plotly_chart(fig_ppaa, use_container_width=True)
            else:
                st.warning("No hay pedidos de Plan de Ahorro en el período seleccionado.")

        with col_pgraf2:
            st.markdown("### 🌐 Pedidos por Canal de Venta")
            df_canales = df_ped_filtrado.groupby(["Canal_Limpio", "Marca"]).size().reset_index(name="Cantidad")
            if not df_canales.empty:
                fig_canales = px.bar(
                    df_canales, x="Cantidad", y="Canal_Limpio", color="Marca",
                    orientation="h", text="Cantidad",
                    color_discrete_map={"PEUGEOT": "#2E86C1", "CITROËN": "#E74C3C"},
                    labels={"Cantidad": "Pedidos Aprobados", "Canal_Limpio": ""}
                )
                fig_canales.update_traces(textposition="inside", textfont=dict(color="white", weight="bold"))
                fig_canales.update_layout(barmode="stack", margin=dict(t=45), legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="right", x=1, title=""))
                st.plotly_chart(fig_canales, use_container_width=True)

        st.divider()

        # ---------------- TABLA DE DETALLE DE PEDIDOS ----------------
        st.subheader("📋 Detalle de Pedidos")
        col_t1, col_t2 = st.columns([1, 2])
        with col_t1:
            solo_pendientes_pago = st.toggle("⏳ Ver solo Aceptados PPAA (Pendientes de pago)", value=False)
        with col_t2:
            canales_disp = sorted(df_ped_filtrado["Canal_Limpio"].unique().tolist())
            canales_sel = st.multiselect("Filtrar por Canal de Venta:", canales_disp, key="ped_canal_tabla")

        df_tabla_ped = df_ped_filtrado.copy()
        if solo_pendientes_pago:
            df_tabla_ped = df_tabla_ped[(df_tabla_ped["Es_Plan_Ahorro"]) & (df_tabla_ped["Estado_Limpio"] == "Aceptados Plan de Ahorro")]
        if canales_sel:
            df_tabla_ped = df_tabla_ped[df_tabla_ped["Canal_Limpio"].isin(canales_sel)]

        cols_ped_deseadas = [
            "Marca", "Canal_Limpio", "Estado_Limpio", "Fecha Aprobacion",
            "cliente de planning", "Modelo", "VIN", "Grupo", "Orden"
        ]
        cols_ped_finales = [c for c in cols_ped_deseadas if c in df_tabla_ped.columns]
        st.dataframe(df_tabla_ped.sort_values(by="Fecha_Real", ascending=False)[cols_ped_finales], use_container_width=True, hide_index=True)

# ==============================================================================
# PESTAÑA 3: PATENTAMIENTOS (PLANNING REALIZADOS + VIN EN ESPERA EN STATUS)
# ==============================================================================
with tab_pat:
    if error_planning:
        st.error(f"Error al cargar la hoja Planning: {error_planning}")

    df_objetivos_pat = objetivos_dict["patentamientos"].rename(columns={"Periodo": "Mes_Patentamiento"})

    # 1. Preparar datos de patentamientos realizados (Planning con Fecha de Patentamiento)
    df_pat = pd.DataFrame()
    chasis_patentados = set()

    if not df_planning_global.empty:
        if "Chasis" in df_planning_global.columns:
            df_con_pat = df_planning_global[df_planning_global["Fecha_Pat_Real"].notna()]
            chasis_patentados = set(df_con_pat["Chasis"].dropna().astype(str).str.upper().str.strip())

        df_pat = df_planning_global[df_planning_global["Fecha_Pat_Real"].notna()].copy()
        df_pat["Año"] = df_pat["Fecha_Pat_Real"].dt.year.astype(str)
        df_pat["Mes"] = df_pat["Fecha_Pat_Real"].dt.month.astype(str).str.zfill(2)
        df_pat["Mes_Patentamiento"] = df_pat["Fecha_Pat_Real"].dt.strftime("%Y-%m")

    # 2. Preparar cartera en espera de patentar (Status con VIN asignado y aún no patentado en Planning)
    df_espera = pd.DataFrame()
    if not df_status_global.empty and "VIN" in df_status_global.columns:
        df_espera = df_status_global.copy()
        df_espera["VIN_Limpio"] = df_espera["VIN"].fillna("").astype(str).str.upper().str.strip()
        df_espera = df_espera[
            (~df_espera["VIN_Limpio"].isin(["", "NAN", "NONE", "0", "-"])) &
            (df_espera["VIN_Limpio"].str.len() >= 6)
        ]
        # Excluir los que ya figuran con Fecha de Patentamiento en Planning
        if chasis_patentados:
            df_espera = df_espera[~df_espera["VIN_Limpio"].isin(chasis_patentados)]
        # Si Status tiene columna Patente o Fecha Patentamiento cargada, excluirlos también
        for col_check in ["Patente", "Fecha Patentamiento", "Fecha de Patentamiento"]:
            if col_check in df_espera.columns:
                df_espera = df_espera[df_espera[col_check].isna() | (df_espera[col_check].astype(str).str.strip().isin(["", "nan", "None"]))]

    if not df_pat.empty:
        st.subheader("🔍 Filtros de Patentamientos Realizados")
        col_patf1, col_patf2, col_patf3 = st.columns(3)

        with col_patf1:
            pat_anios = st.multiselect("📅 Seleccionar Año:", sorted(df_pat["Año"].unique().tolist()), key="pat_anio")
        with col_patf2:
            pat_meses = st.multiselect(
                "📆 Seleccionar Mes:",
                options=sorted(df_pat["Mes"].unique().tolist()),
                format_func=lambda m: NOMBRES_MESES.get(m, m),
                key="pat_mes"
            )
        with col_patf3:
            pat_marcas = st.multiselect("🚘 Seleccionar Marca:", sorted(df_pat["Marca"].unique().tolist()), key="pat_marca")

        df_pat_filtrado = df_pat.copy()
        if pat_anios:
            df_pat_filtrado = df_pat_filtrado[df_pat_filtrado["Año"].isin(pat_anios)]
        if pat_meses:
            df_pat_filtrado = df_pat_filtrado[df_pat_filtrado["Mes"].isin(pat_meses)]
        if pat_marcas:
            df_pat_filtrado = df_pat_filtrado[df_pat_filtrado["Marca"].isin(pat_marcas)]

        st.divider()

        # ---------------- KPIs PRINCIPALES ----------------
        total_pat = len(df_pat_filtrado)
        cant_pat_ppaa = len(df_pat_filtrado[df_pat_filtrado["Canal_Limpio"].str.lower().str.contains("plan|ppaa|ahorro", regex=True)])
        pct_pat_ppaa = (cant_pat_ppaa / total_pat * 100) if total_pat > 0 else 0

        meta_pat_periodo = 0
        if not df_objetivos_pat.empty and not df_pat_filtrado.empty:
            periodos_pat = df_pat_filtrado["Mes_Patentamiento"].unique().tolist()
            marcas_pat = df_pat_filtrado["Marca"].unique().tolist()
            meta_pat_periodo = int(df_objetivos_pat[
                (df_objetivos_pat["Mes_Patentamiento"].isin(periodos_pat)) &
                (df_objetivos_pat["Marca"].isin(marcas_pat))
            ]["Objetivo"].sum())

        pk1, pk2, pk3, pk4 = st.columns(4)
        pk1.metric("🚗 Total Patentados (Período)", total_pat)
        if meta_pat_periodo > 0:
            cumpl_pat = (total_pat / meta_pat_periodo) * 100
            pk2.metric("🎯 Objetivo Patentamientos", meta_pat_periodo, f"{cumpl_pat:.0f}% cumplido")
        else:
            pk2.metric("🎯 Objetivo Patentamientos", "Sin cargar")
        pk3.metric("📋 Canal Plan de Ahorro", f"{cant_pat_ppaa} ({pct_pat_ppaa:.0f}%)")
        pk4.metric("⏳ En Espera de Patentar (Con VIN)", len(df_espera))

        # ---------------- GRÁFICOS DE PATENTAMIENTOS REALIZADOS ----------------
        col_patg1, col_patg2 = st.columns([3, 2])

        with col_patg1:
            st.markdown("### 🏢 Patentamientos Realizados vs. Meta")
            mostrar_obj_pat = st.toggle("🎯 Mostrar Objetivos / Metas", value=True, key="pat_obj")

            df_pat_marca = df_pat_filtrado[df_pat_filtrado["Marca"].isin(["PEUGEOT", "CITROËN"])].groupby(["Mes_Patentamiento", "Marca"]).size().reset_index(name="Cantidad")
            if not df_pat_marca.empty:
                fig_pat_marca = grafico_cumplimiento_marca(df_pat_marca, "Mes_Patentamiento", df_objetivos_pat, mostrar_obj_pat)
                st.plotly_chart(fig_pat_marca, use_container_width=True)
            else:
                st.info("No hay registros de Peugeot o Citroën para el filtro seleccionado.")

        with col_patg2:
            st.markdown("### 🌐 Patentamientos por Canal de Venta")
            df_pat_canal = df_pat_filtrado.groupby(["Canal_Limpio", "Marca"]).size().reset_index(name="Cantidad")
            if not df_pat_canal.empty:
                fig_pat_canal = px.bar(
                    df_pat_canal, x="Cantidad", y="Canal_Limpio", color="Marca",
                    orientation="h", text="Cantidad",
                    color_discrete_map={"PEUGEOT": "#2E86C1", "CITROËN": "#E74C3C"},
                    labels={"Cantidad": "Unidades Patentadas", "Canal_Limpio": ""}
                )
                fig_pat_canal.update_traces(textposition="inside", textfont=dict(color="white", weight="bold"))
                fig_pat_canal.update_layout(barmode="stack", margin=dict(t=45), legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="right", x=1, title=""))
                st.plotly_chart(fig_pat_canal, use_container_width=True)

        st.divider()

        # ---------------- TABLA 1: PATENTAMIENTOS REALIZADOS ----------------
        st.subheader("📋 Detalle de Unidades Patentadas (Planning)")
        canales_pat_disp = sorted(df_pat_filtrado["Canal_Limpio"].unique().tolist())
        canales_pat_sel = st.multiselect("Filtrar por Canal de Venta:", canales_pat_disp, key="pat_canal_tabla")

        df_tabla_pat = df_pat_filtrado.copy()
        if canales_pat_sel:
            df_tabla_pat = df_tabla_pat[df_tabla_pat["Canal_Limpio"].isin(canales_pat_sel)]

        cols_pat_deseadas = [
            "Marca", "Canal_Limpio", "Fecha de Patentamiento", "Patente",
            "Cliente", "Modelo", "Chasis", "Vendedor", "Estado Administrativo", "Ubicación"
        ]
        cols_pat_finales = [c for c in cols_pat_deseadas if c in df_tabla_pat.columns]
        st.dataframe(df_tabla_pat.sort_values(by="Fecha_Pat_Real", ascending=False)[cols_pat_finales], use_container_width=True, hide_index=True)

    st.divider()

    # ---------------- BLOQUE 2: UNIDADES CON VIN EN ESPERA DE PATENTAR ----------------
    st.markdown("## ⏳ Unidades con VIN Asignado en Espera de Patentar (Status)")
    if not df_espera.empty:
        cant_esp_peu = len(df_espera[df_espera["Marca"] == "PEUGEOT"])
        cant_esp_cit = len(df_espera[df_espera["Marca"] == "CITROËN"])

        ek1, ek2, ek3 = st.columns(3)
        ek1.metric("🚘 Total Unidades con VIN sin Patentar", len(df_espera))
        ek2.metric("🔵 Peugeot en Espera", cant_esp_peu)
        ek3.metric("🔴 Citroën en Espera", cant_esp_cit)

        col_ef1, col_ef2 = st.columns(2)
        with col_ef1:
            esp_marca_sel = st.multiselect("Filtrar Espera por Marca:", sorted(df_espera["Marca"].unique().tolist()), key="esp_marca")
        with col_ef2:
            esp_canal_sel = st.multiselect("Filtrar Espera por Canal:", sorted(df_espera["Canal_Limpio"].unique().tolist()), key="esp_canal")

        df_espera_tabla = df_espera.copy()
        if esp_marca_sel:
            df_espera_tabla = df_espera_tabla[df_espera_tabla["Marca"].isin(esp_marca_sel)]
        if esp_canal_sel:
            df_espera_tabla = df_espera_tabla[df_espera_tabla["Canal_Limpio"].isin(esp_canal_sel)]

        cols_esp_deseadas = [
            "Marca", "Canal_Limpio", "Estado_Limpio", "VIN",
            "cliente de planning", "Modelo", "Color",
            "Fecha Asignacion", "Fecha Factura", "Fecha Despacho"
        ]
        cols_esp_finales = [c for c in cols_esp_deseadas if c in df_espera_tabla.columns]
        st.dataframe(df_espera_tabla[cols_esp_finales], use_container_width=True, hide_index=True)
    else:
        st.success("✅ No hay unidades con VIN pendientes de patentar registradas en Status.")
