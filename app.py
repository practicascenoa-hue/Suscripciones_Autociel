import os
import unicodedata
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


def normalizar_texto_clave(val):
    if pd.isna(val):
        return ""
    s = str(val).strip().upper()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return " ".join(s.split())


def buscar_columna(df, candidatas):
    mapa = {normalizar_texto_clave(col): col for col in df.columns}
    for cand in candidatas:
        clave = normalizar_texto_clave(cand)
        if clave in mapa:
            return mapa[clave]
    return None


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

        # Normalizar Patente
        if "Patente" in df_pl.columns:
            pat_s = df_pl["Patente"].fillna("").astype(str).str.upper().str.strip()
            df_pl["Patente_Limpia"] = pat_s.apply(
                lambda x: "" if x in ["", "NAN", "NONE", "0", "-", "SIN PATENTE"] else x
            )
        else:
            df_pl["Patente_Limpia"] = ""

        # Detectar Fecha de Hand Over (FECHA DE H.O.)
        col_ho = buscar_columna(df_pl, ["FECHA DE H.O.", "Fecha de Hand over", "Fecha Hand Over", "Fecha Entrega"])
        if col_ho:
            ho_s = df_pl[col_ho].fillna("").astype(str).str.lower().str.strip()
            df_pl["Tiene_HO"] = ~ho_s.isin(["", "nan", "none", "0", "-", "pendiente"])
        else:
            df_pl["Tiene_HO"] = False

        # Consolidar textos operativos (Estado, Estado Administrativo, Ubicación, Detalles del vehículo)
        col_est = buscar_columna(df_pl, ["Estado"])
        col_est_adm = buscar_columna(df_pl, ["Estado Administrativo"])
        col_ubi = buscar_columna(df_pl, ["Ubicación", "Ubicacion"])
        col_det = buscar_columna(df_pl, ["Detalles del vehiculo", "Detalles del vehículo", "Detalle del vehiculo"])

        df_pl["Ubicacion_Limpia"] = (
            df_pl[col_ubi].fillna("Sin Ubicación").astype(str).str.strip().replace({"": "Sin Ubicación"})
            if col_ubi else "Sin Ubicación"
        )
        df_pl["Estado_Adm_Limpio"] = (
            df_pl[col_est_adm].fillna("").astype(str).str.strip()
            if col_est_adm else ""
        )
        df_pl["Detalles_Limpio"] = (
            df_pl[col_det].fillna("").astype(str).str.strip()
            if col_det else ""
        )

        texto_operativo = pd.Series("", index=df_pl.index)
        for c in [col_est, col_est_adm, col_ubi, col_det]:
            if c:
                texto_operativo = texto_operativo + " " + df_pl[c].fillna("").astype(str)
        df_pl["Texto_Operativo_Norm"] = texto_operativo.apply(normalizar_texto_clave)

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
# PESTAÑA 3: PATENTAMIENTOS (CUMPLIMIENTO + STOCK FÍSICO + PENDIENTES EN 2 ETAPAS)
# ==============================================================================
with tab_pat:
    if error_planning:
        st.error(f"Error al cargar la hoja Planning: {error_planning}")

    df_objetivos_pat = objetivos_dict["patentamientos"].rename(columns={"Periodo": "Mes_Patentamiento"})

    df_pat = pd.DataFrame()
    df_stock_fisico = pd.DataFrame()
    df_falta_planning = pd.DataFrame()
    df_inconsistencias = pd.DataFrame()

    chasis_todos_planning = set()
    clientes_planning_sin_chasis = set()

    if not df_planning_global.empty:
        # Normalizar Chasis y Cliente de Planning
        if "Chasis" in df_planning_global.columns:
            chasis_pl_s = df_planning_global["Chasis"].fillna("").astype(str).str.upper().str.strip()
        else:
            chasis_pl_s = pd.Series("", index=df_planning_global.index)

        if "Cliente" in df_planning_global.columns:
            cliente_pl_norm = df_planning_global["Cliente"].apply(normalizar_texto_clave)
        else:
            cliente_pl_norm = pd.Series("", index=df_planning_global.index)

        chasis_todos_planning = set(chasis_pl_s[chasis_pl_s.str.len() >= 6])

        # Clientes genéricos de concesionaria que compran múltiples unidades (no usar para cruce por nombre)
        genericos_concesionaria = {
            "", "CIEL", "CIEL SA", "CIEL S A", "AUTOCIEL", "CIEL SA AUTOCIEL",
            "AUTOPATENTADO", "AUTOPATENTADO CIEL", "STOCK", "MAYORISTA"
        }
        clientes_sin_chasis_s = cliente_pl_norm[(chasis_pl_s.str.len() < 6) & (~cliente_pl_norm.isin(genericos_concesionaria))]
        clientes_planning_sin_chasis = set(clientes_sin_chasis_s)

        # Control de calidad: filas con Patente o "listo para entrega" sin fecha válida
        cond_inconsistente = (
            df_planning_global["Fecha_Pat_Real"].isna() &
            (
                (df_planning_global["Patente_Limpia"] != "") |
                df_planning_global["Texto_Operativo_Norm"].str.contains("LISTO PARA ENTREGA|OK DOCUMENT", regex=True)
            )
        )
        df_inconsistencias = df_planning_global[cond_inconsistente].copy()

        # 1. Patentamientos Realizados (con Fecha de Patentamiento válida)
        df_pat = df_planning_global[df_planning_global["Fecha_Pat_Real"].notna()].copy()
        df_pat["Año"] = df_pat["Fecha_Pat_Real"].dt.year.astype(str)
        df_pat["Mes"] = df_pat["Fecha_Pat_Real"].dt.month.astype(str).str.zfill(2)
        df_pat["Mes_Patentamiento"] = df_pat["Fecha_Pat_Real"].dt.strftime("%Y-%m")

        # Condición común de salida/baja en Planning
        ya_salio_o_baja = (
            df_planning_global["Tiene_HO"] |
            df_planning_global["Texto_Operativo_Norm"].str.contains("ENTREGAD|REVENTA|ANULAD|BAJA", regex=True)
        )

        # 2. Stock Físico de Patentados en Concesionaria (foto actual)
        es_patentado_actual = (
            df_planning_global["Fecha_Pat_Real"].notna() |
            (df_planning_global["Patente_Limpia"] != "")
        )
        df_stock_fisico = df_planning_global[es_patentado_actual & (~ya_salio_o_baja)].copy()

        # 3. Falta Patentar — En Gestoría (cargados en Planning sin patente ni fecha)
        tiene_identificador = (chasis_pl_s.str.len() >= 6) | (cliente_pl_norm != "")
        sin_patentar_aun = (
            df_planning_global["Fecha_Pat_Real"].isna() &
            (df_planning_global["Patente_Limpia"] == "")
        )
        df_falta_planning = df_planning_global[sin_patentar_aun & tiene_identificador & (~ya_salio_o_baja)].copy()

    # 4. Falta Patentar — Cargados en Status (con VIN asignado, aún sin ingreso a Planning)
    df_falta_status = pd.DataFrame()
    if not df_status_global.empty and "VIN" in df_status_global.columns:
        df_falta_status = df_status_global.copy()
        df_falta_status["VIN_Limpio"] = df_falta_status["VIN"].fillna("").astype(str).str.upper().str.strip()
        df_falta_status = df_falta_status[
            (~df_falta_status["VIN_Limpio"].isin(["", "NAN", "NONE", "0", "-"])) &
            (df_falta_status["VIN_Limpio"].str.len() >= 6)
        ]

        # Excluir si en Status ya tiene patente o fecha de patentamiento cargada
        for col_check in ["Patente", "Fecha Patentamiento", "Fecha de Patentamiento"]:
            if col_check in df_falta_status.columns:
                df_falta_status = df_falta_status[
                    df_falta_status[col_check].isna() | (df_falta_status[col_check].astype(str).str.strip().isin(["", "nan", "None"]))
                ]

        if "Estado" in df_falta_status.columns:
            df_falta_status = df_falta_status[
                ~df_falta_status["Estado"].fillna("").astype(str).str.lower().str.contains("anulad|baja|renunci", regex=True)
            ]

        # Cruce 1: Excluir VIN que ya existe en Planning
        if chasis_todos_planning:
            df_falta_status = df_falta_status[~df_falta_status["VIN_Limpio"].isin(chasis_todos_planning)]

        # Cruce 2: Excluir cliente si ya fue cargado en Planning sin chasis aún
        if clientes_planning_sin_chasis and "cliente de planning" in df_falta_status.columns:
            cli_st_norm = df_falta_status["cliente de planning"].apply(normalizar_texto_clave)
            df_falta_status = df_falta_status[~cli_st_norm.isin(clientes_planning_sin_chasis)]

    # ---------------- FILTROS DEL PERÍODO (SOLO PARA PATENTADOS REALIZADOS) ----------------
    df_pat_filtrado = df_pat.copy()
    if not df_pat.empty:
        st.subheader("🔍 Filtros de Patentamientos Realizados (Período)")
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

        if pat_anios:
            df_pat_filtrado = df_pat_filtrado[df_pat_filtrado["Año"].isin(pat_anios)]
        if pat_meses:
            df_pat_filtrado = df_pat_filtrado[df_pat_filtrado["Mes"].isin(pat_meses)]
        if pat_marcas:
            df_pat_filtrado = df_pat_filtrado[df_pat_filtrado["Marca"].isin(pat_marcas)]

        st.divider()

    # ---------------- FRANJA SUPERIOR DE RESUMEN (4 KPIs) ----------------
    total_pat = len(df_pat_filtrado)
    meta_pat_periodo = 0
    if not df_objetivos_pat.empty and not df_pat_filtrado.empty:
        periodos_pat = df_pat_filtrado["Mes_Patentamiento"].unique().tolist()
        marcas_pat = df_pat_filtrado["Marca"].unique().tolist()
        meta_pat_periodo = int(df_objetivos_pat[
            (df_objetivos_pat["Mes_Patentamiento"].isin(periodos_pat)) &
            (df_objetivos_pat["Marca"].isin(marcas_pat))
        ]["Objetivo"].sum())

    total_pendientes = len(df_falta_planning) + len(df_falta_status)

    pk1, pk2, pk3, pk4 = st.columns(4)
    pk1.metric("🚗 Patentados (Período)", total_pat)
    if meta_pat_periodo > 0:
        cumpl_pat = (total_pat / meta_pat_periodo) * 100
        pk2.metric("🎯 Objetivo Patentamientos", meta_pat_periodo, f"{cumpl_pat:.0f}% cumplido")
    else:
        pk2.metric("🎯 Objetivo Patentamientos", "Sin cargar")
    pk3.metric("🏢 Stock Físico Patentados", len(df_stock_fisico), "En concesionaria hoy")
    pk4.metric(
        "⏳ Pendiente de Patentar",
        total_pendientes,
        f"{len(df_falta_planning)} en Planning | {len(df_falta_status)} en Status"
    )

    if not df_inconsistencias.empty:
        with st.expander(f"⚠️ Control de carga: {len(df_inconsistencias)} fila(s) en Planning con patente o 'listo para entrega' sin fecha válida"):
            cols_inc = [c for c in ["Marca", "Cliente", "Patente", "Fecha de Patentamiento", "Estado Administrativo"] if c in df_inconsistencias.columns]
            st.dataframe(df_inconsistencias[cols_inc], use_container_width=True, hide_index=True)

    # ==========================================================================
    # BLOQUE 1: CUMPLIMIENTO MENSUAL Y PATENTADOS REALIZADOS
    # ==========================================================================
    if not df_pat_filtrado.empty:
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

        st.subheader("📋 Detalle de Unidades Patentadas (Período Seleccionado)")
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

    # ==========================================================================
    # BLOQUE 2: STOCK FÍSICO DE PATENTADOS EN CONCESIONARIA (FOTO AL DÍA)
    # ==========================================================================
    st.markdown("## 🏢 Stock Físico de Patentados en Concesionaria (Sin Entregar)")
    if not df_stock_fisico.empty:
        sf_peu = len(df_stock_fisico[df_stock_fisico["Marca"] == "PEUGEOT"])
        sf_cit = len(df_stock_fisico[df_stock_fisico["Marca"] == "CITROËN"])

        sfk1, sfk2, sfk3 = st.columns(3)
        sfk1.metric("🚘 Total Patentados en Poder de Concesionaria", len(df_stock_fisico))
        sfk2.metric("🔵 Peugeot Patentados sin Entregar", sf_peu)
        sfk3.metric("🔴 Citroën Patentados sin Entregar", sf_cit)

        col_sff1, col_sff2, col_sff3 = st.columns(3)
        with col_sff1:
            sf_marca_sel = st.multiselect("Filtrar Stock por Marca:", sorted(df_stock_fisico["Marca"].unique().tolist()), key="sf_marca")
        with col_sff2:
            sf_canal_sel = st.multiselect("Filtrar Stock por Canal:", sorted(df_stock_fisico["Canal_Limpio"].unique().tolist()), key="sf_canal")
        with col_sff3:
            sf_ubi_sel = st.multiselect("Filtrar Stock por Ubicación:", sorted(df_stock_fisico["Ubicacion_Limpia"].unique().tolist()), key="sf_ubi")

        df_sf_tabla = df_stock_fisico.copy()
        if sf_marca_sel:
            df_sf_tabla = df_sf_tabla[df_sf_tabla["Marca"].isin(sf_marca_sel)]
        if sf_canal_sel:
            df_sf_tabla = df_sf_tabla[df_sf_tabla["Canal_Limpio"].isin(sf_canal_sel)]
        if sf_ubi_sel:
            df_sf_tabla = df_sf_tabla[df_sf_tabla["Ubicacion_Limpia"].isin(sf_ubi_sel)]

        col_det_real = buscar_columna(df_sf_tabla, ["Detalles del vehiculo", "Detalles del vehículo", "Detalle del vehiculo"])
        cols_sf_deseadas = [
            "Marca", "Canal_Limpio", "Patente", "Fecha de Patentamiento",
            "Cliente", "Modelo", "Chasis", "Estado", "Estado Administrativo",
            "Ubicación", col_det_real, "Vendedor"
        ]
        cols_sf_finales = [c for c in cols_sf_deseadas if c and c in df_sf_tabla.columns]
        st.dataframe(df_sf_tabla.sort_values(by="Fecha_Pat_Real", ascending=False)[cols_sf_finales], use_container_width=True, hide_index=True)
    else:
        st.success("✅ No hay unidades ya patentadas pendientes de entrega en la concesionaria.")

    st.divider()

    # ==========================================================================
    # BLOQUE 3: PENDIENTES DE PATENTAR EN DOS ETAPAS (SIN DUPLICADOS)
    # ==========================================================================
    st.markdown("## ⏳ Unidades Pendientes de Patentar")

    # ---------------- ETAPA 1: EN GESTORÍA (CARGADOS EN PLANNING) ----------------
    st.markdown("### 📋 1. En Gestoría — Cargados en Planning (Sin Patente)")
    if not df_falta_planning.empty:
        fp_peu = len(df_falta_planning[df_falta_planning["Marca"] == "PEUGEOT"])
        fp_cit = len(df_falta_planning[df_falta_planning["Marca"] == "CITROËN"])

        fpk1, fpk2, fpk3 = st.columns(3)
        fpk1.metric("📋 Total en Planning sin Patentar", len(df_falta_planning))
        fpk2.metric("🔵 Peugeot (Planning)", fp_peu)
        fpk3.metric("🔴 Citroën (Planning)", fp_cit)

        col_fpf1, col_fpf2 = st.columns(2)
        with col_fpf1:
            fp_marca_sel = st.multiselect("Filtrar Planning por Marca:", sorted(df_falta_planning["Marca"].unique().tolist()), key="fp_marca")
        with col_fpf2:
            fp_canal_sel = st.multiselect("Filtrar Planning por Canal:", sorted(df_falta_planning["Canal_Limpio"].unique().tolist()), key="fp_canal")

        df_fp_tabla = df_falta_planning.copy()
        if fp_marca_sel:
            df_fp_tabla = df_fp_tabla[df_fp_tabla["Marca"].isin(fp_marca_sel)]
        if fp_canal_sel:
            df_fp_tabla = df_fp_tabla[df_fp_tabla["Canal_Limpio"].isin(fp_canal_sel)]

        col_det_fp = buscar_columna(df_fp_tabla, ["Detalles del vehiculo", "Detalles del vehículo", "Detalle del vehiculo"])
        cols_fp_deseadas = [
            "Marca", "Canal_Limpio", "Cliente", "Modelo", "Chasis",
            "Estado", "Estado Administrativo", "Ubicación", col_det_fp, "Vendedor"
        ]
        cols_fp_finales = [c for c in cols_fp_deseadas if c and c in df_fp_tabla.columns]
        st.dataframe(df_fp_tabla[cols_fp_finales], use_container_width=True, hide_index=True)
    else:
        st.success("✅ No hay unidades pendientes de patentar dentro de la hoja Planning.")

    st.divider()

    # ---------------- ETAPA 2: CARGADOS EN STATUS (SIN INGRESO A PLANNING) ----------------
    st.markdown("### 🏭 2. Previos a Planning — Cargados en Status (Con VIN Asignado)")
    if not df_falta_status.empty:
        fs_peu = len(df_falta_status[df_falta_status["Marca"] == "PEUGEOT"])
        fs_cit = len(df_falta_status[df_falta_status["Marca"] == "CITROËN"])

        fsk1, fsk2, fsk3 = st.columns(3)
        fsk1.metric("🏭 Total en Status (Sin ingreso a Planning)", len(df_falta_status))
        fsk2.metric("🔵 Peugeot (Status)", fs_peu)
        fsk3.metric("🔴 Citroën (Status)", fs_cit)

        col_fsf1, col_fsf2 = st.columns(2)
        with col_fsf1:
            fs_marca_sel = st.multiselect("Filtrar Status por Marca:", sorted(df_falta_status["Marca"].unique().tolist()), key="fs_marca")
        with col_fsf2:
            fs_canal_sel = st.multiselect("Filtrar Status por Canal:", sorted(df_falta_status["Canal_Limpio"].unique().tolist()), key="fs_canal")

        df_fs_tabla = df_falta_status.copy()
        if fs_marca_sel:
            df_fs_tabla = df_fs_tabla[df_fs_tabla["Marca"].isin(fs_marca_sel)]
        if fs_canal_sel:
            df_fs_tabla = df_fs_tabla[df_fs_tabla["Canal_Limpio"].isin(fs_canal_sel)]

        cols_fs_deseadas = [
            "Marca", "Canal_Limpio", "Estado_Limpio", "VIN",
            "cliente de planning", "Modelo", "Color",
            "Fecha Asignacion", "Fecha Factura", "Fecha Despacho"
        ]
        cols_fs_finales = [c for c in cols_fs_deseadas if c in df_fs_tabla.columns]
        st.dataframe(df_fs_tabla[cols_fs_finales], use_container_width=True, hide_index=True)
    else:
        st.success("✅ No hay unidades con VIN en Status pendientes de ingresar a Planning.")
