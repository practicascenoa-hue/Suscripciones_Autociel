import os
import unicodedata
from datetime import datetime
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

# 2. Pedidos (Status), Stock Físico (STOCK WG) y Patentamientos (Planning)
ID_PLANILLA_STATUS = "1ebc3X1sEHvKL003Tq3hSTTcVmKfgFpjIUSx53JjutPE"
GID_STATUS_PEUGEOT = "533036020"
GID_STATUS_CITROEN = "1779651149"
GID_PLANNING = "581271700"
GID_STOCK_WG = "297136478"

URL_STATUS_PEUGEOT = f"https://docs.google.com/spreadsheets/d/{ID_PLANILLA_STATUS}/export?format=csv&gid={GID_STATUS_PEUGEOT}"
URL_STATUS_CITROEN = f"https://docs.google.com/spreadsheets/d/{ID_PLANILLA_STATUS}/export?format=csv&gid={GID_STATUS_CITROEN}"
URL_PLANNING = f"https://docs.google.com/spreadsheets/d/{ID_PLANILLA_STATUS}/export?format=csv&gid={GID_PLANNING}"
URL_STOCK_WG = f"https://docs.google.com/spreadsheets/d/{ID_PLANILLA_STATUS}/export?format=csv&gid={GID_STOCK_WG}"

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


def limpiar_vin(serie):
    s = serie.fillna("").astype(str).str.upper().str.strip()
    return s.apply(lambda x: "" if x in ["", "NAN", "NONE", "0", "-"] or len(x) < 6 else x)


def inferir_marca_por_vin(vin):
    v = str(vin).upper().strip()
    if v.startswith(("935", "8BC", "VF7")):
        return "CITROËN"
    if v.startswith(("8AD", "VF3", "8AE")):
        return "PEUGEOT"
    return "SIN MARCA"


def parsear_fecha_es(serie):
    s = serie.astype(str).str.lower().str.strip()
    for letra, num in MESES_ABREV.items():
        s = s.str.replace(letra, num, regex=False)
    return pd.to_datetime(s, errors="coerce", dayfirst=True)


def parsear_fecha_unica(val):
    if pd.isna(val):
        return pd.NaT
    s = str(val).lower().strip()
    if s in ["", "nan", "none", "0", "-", "pendiente", "no existe"]:
        return pd.NaT
    for letra, num in MESES_ABREV.items():
        s = s.replace(letra, num)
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


def evaluar_salida_o_baja(df, cols_estado_ubi):
    texto_comb = pd.Series("", index=df.index)
    for c in cols_estado_ubi:
        if c and c in df.columns:
            texto_comb = texto_comb + " " + df[c].fillna("").astype(str)

    texto_norm = texto_comb.apply(normalizar_texto_clave)
    texto_limpio = texto_norm.str.replace(r"\b(NO|SIN)\s+ENTREGAD\w*", "", regex=True)
    salio_texto = texto_limpio.str.contains("ENTREGAD|ANULAD|BAJA", regex=True)

    return salio_texto, texto_norm


def filtrar_busqueda_texto(df, texto_busqueda, columnas):
    q = normalizar_texto_clave(texto_busqueda)
    if not q or df.empty:
        return df
    mask = pd.Series(False, index=df.index)
    for col in columnas:
        if col in df.columns:
            serie_norm = df[col].fillna("").astype(str).apply(normalizar_texto_clave)
            mask = mask | serie_norm.str.contains(q, regex=False)
    return df[mask]


def grafico_barras_interactivo(df_datos, col_categoria, titulo="", ordenar_por_categoria=False):
    if df_datos.empty:
        return None
    grp = df_datos.groupby([col_categoria, "Marca"]).size().reset_index(name="Cantidad")
    if ordenar_por_categoria:
        orden_cats = sorted(grp[col_categoria].unique().tolist(), reverse=True)
    else:
        totales = grp.groupby(col_categoria)["Cantidad"].sum().sort_values(ascending=True)
        orden_cats = totales.index.tolist()

    fig = px.bar(
        grp,
        x="Cantidad",
        y=col_categoria,
        color="Marca",
        orientation="h",
        text="Cantidad",
        category_orders={col_categoria: orden_cats},
        color_discrete_map={"PEUGEOT": "#2E86C1", "CITROËN": "#E74C3C", "SIN MARCA": "#7F8C8D"},
        labels={"Cantidad": "Unidades", col_categoria: ""}
    )
    fig.update_traces(textposition="inside", textfont=dict(color="white", weight="bold"))
    altura_dinamica = max(250, min(420, 52 * len(orden_cats) + 95))
    fig.update_layout(
        title=dict(text=titulo, font=dict(size=14)),
        barmode="stack",
        height=altura_dinamica,
        margin=dict(t=40, b=10, l=5, r=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=""),
        clickmode="event+select"
    )
    if ordenar_por_categoria:
        fig.update_yaxes(type="category")
    return fig


def mostrar_ficha_unidad(fila):
    sit = str(fila.get("Situacion", ""))
    pat = str(fila.get("Patente", "")).strip()
    arribo = str(fila.get("Fecha_Arribo", "")).strip()
    fecha_pat = str(fila.get("Fecha_Patentamiento", "")).strip()
    fecha_conf = str(fila.get("Fecha_Confirmacion_Entrega", "")).strip()
    estado_conf = str(fila.get("Estado_Entrega_Conf", "")).strip()
    dias_txt = str(fila.get("Dias_Stock", "")).strip()
    est_adm = normalizar_texto_clave(fila.get("Estado_Administrativo", ""))
    est_fis = normalizar_texto_clave(fila.get("Estado", ""))

    paso_arribo = arribo != "" or ("SIN ARRIBO" not in normalizar_texto_clave(sit))
    paso_gestoria = ("GESTORIA" in normalizar_texto_clave(sit)) or ("PATENTADO" in normalizar_texto_clave(sit))
    paso_patentado = (pat != "") or (fecha_pat != "") or ("PATENTADO" in normalizar_texto_clave(sit))
    paso_listo = (fecha_conf != "") or ("LISTO PARA ENTREGA" in est_adm) or ("CON PRE ENTREGA" in est_fis)

    etapas = [
        ("1. Asignado", True),
        ("2. En Concesionaria", paso_arribo),
        ("3. En Gestoría", paso_gestoria),
        ("4. Patentado", paso_patentado),
        ("5. Entrega Confirmada", paso_listo),
    ]
    linea_tiempo = "  ➔  ".join([f"✅ **{nombre}**" if ok else f"⬜ {nombre}" for nombre, ok in etapas])

    with st.container(border=True):
        c1, c2 = st.columns([2.2, 1])
        with c1:
            st.markdown(f"#### 🚘 {fila.get('Cliente', 'CIEL SA')} — {fila.get('Modelo', '')}")
        with c2:
            antig_badge = f" | ⏱️ **{dias_txt} días**" if dias_txt else ""
            st.markdown(f"**{sit}** | `{fila.get('Marca', '')}`{antig_badge}")

        st.markdown(linea_tiempo)

        d1, d2, d3, d4 = st.columns(4)
        d1.markdown(f"**Patente:** `{pat if pat else 'Pendiente'}`\n\n**Fecha Pat.:** {fecha_pat if fecha_pat else '-'}")
        d2.markdown(f"**VIN / Chasis:** `{fila.get('VIN_Chasis', '-')}`\n\n**Fecha Arribo:** {arribo if arribo else '-'}")
        d3.markdown(f"**Ubicación:** {fila.get('Ubicacion', '-')}\n\n**Estado Físico:** {fila.get('Estado', '-') or '-'}")
        d4.markdown(f"**Canal:** {fila.get('Canal', '-')}\n\n**Entrega Conf.:** {fecha_conf if fecha_conf else 'Pendiente'}")

        det_txt = str(fila.get("Detalles", "")).strip()
        adm_txt = str(fila.get("Estado_Administrativo", "")).strip()
        if adm_txt or det_txt or estado_conf:
            st.caption(
                f"📅 **Seguimiento Entrega:** {estado_conf or '-'}   |   "
                f"📋 **Estado Adm.:** {adm_txt or '-'}   |   "
                f"📝 **Detalles:** {det_txt or 'Sin observaciones'}"
            )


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

    df_st["Es_Plan_Ahorro"] = df_st["Canal_Limpio"].str.lower().str.contains("plan|ppaa|ahorro", regex=True)

    col_cli_st = buscar_columna(df_st, ["cliente de planning", "Cliente"])
    if not col_cli_st and len(df_st.columns) > 0:
        col_cli_st = df_st.columns[0]

    if col_cli_st:
        cli_s = df_st[col_cli_st].fillna("").astype(str).str.strip()
        df_st["Cliente_Status_Limpio"] = cli_s.apply(
            lambda x: "CIEL SA" if x.lower() in ["", "nan", "none", "0", "-"] else x
        )
    else:
        df_st["Cliente_Status_Limpio"] = "CIEL SA"

    # Detección de pedidos cancelados / anulados (Codigo Estado = 9 o texto Cancelado/Canceled)
    es_canc_cod = pd.Series(False, index=df_st.index)
    if "Codigo Estado" in df_st.columns:
        es_canc_cod = pd.to_numeric(df_st["Codigo Estado"], errors="coerce") == 9
    es_canc_txt = pd.Series(False, index=df_st.index)
    if "Estado" in df_st.columns:
        es_canc_txt = df_st["Estado"].fillna("").astype(str).str.lower().str.contains("cancel|anulad|baja|renunci", regex=True)
    df_st["Es_Cancelado"] = es_canc_cod | es_canc_txt

    def clasificar_estado(val):
        s = str(val).strip().lower()
        if "document" in s and "print" in s:
            return "Documents Print"
        if "accept" in s or "aceptad" in s:
            return "Aceptados Plan de Ahorro"
        if "allocat" in s or "credit" in s or "invoic" in s:
            return "En Proceso (VIN/Fact.)"
        if "cancel" in s:
            return "Cancelado"
        return str(val).strip() if pd.notna(val) and str(val).strip() != "" else "Sin Estado"

    if "Estado" in df_st.columns:
        df_st["Estado_Limpio"] = df_st["Estado"].apply(clasificar_estado)
    else:
        df_st["Estado_Limpio"] = "Sin Estado"

    # Fecha congelada de ingreso a objetivo (Opción A)
    col_fecha_obj = buscar_columna(df_st, ["Fecha_Ingreso_Objetivo", "Fecha Ingreso Objetivo"])
    if col_fecha_obj:
        df_st["Fecha_Objetivo_Col"] = df_st[col_fecha_obj].fillna("").astype(str).str.strip()
        df_st["Fecha_Objetivo_Real"] = parsear_fecha_es(df_st[col_fecha_obj])
    else:
        df_st["Fecha_Objetivo_Col"] = ""
        df_st["Fecha_Objetivo_Real"] = pd.NaT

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

        col_conf_ent = buscar_columna(df_pl, [
            "Fecha de confirmacion de entrega",
            "Fecha de confirmación de entrega",
            "Fecha confirmacion de entrega",
            "Fecha confirmación entrega"
        ])
        if col_conf_ent:
            df_pl["Fecha_Conf_Entrega_Txt"] = df_pl[col_conf_ent].fillna("").astype(str).str.strip()
            df_pl["Fecha_Conf_Entrega_Real"] = parsear_fecha_es(df_pl[col_conf_ent])
        else:
            df_pl["Fecha_Conf_Entrega_Txt"] = ""
            df_pl["Fecha_Conf_Entrega_Real"] = pd.NaT

        if "Patente" in df_pl.columns:
            pat_s = df_pl["Patente"].fillna("").astype(str).str.upper().str.strip()
            df_pl["Patente_Limpia"] = pat_s.apply(
                lambda x: "" if x in ["", "NAN", "NONE", "0", "-", "SIN PATENTE"] else x
            )
        else:
            df_pl["Patente_Limpia"] = ""

        if "Chasis" in df_pl.columns:
            df_pl["VIN_Limpio"] = limpiar_vin(df_pl["Chasis"])
        else:
            df_pl["VIN_Limpio"] = ""

        col_est = buscar_columna(df_pl, ["Estado"])
        col_est_adm = buscar_columna(df_pl, ["Estado Administrativo"])
        col_est_may = buscar_columna(df_pl, [
            "Estado de Unidad por Administración/Mayorista",
            "Estado de Unidad por Administracion/Mayorista",
            "Estado de Unidad por Administración / Mayorista"
        ])
        col_ubi = buscar_columna(df_pl, ["Ubicación", "Ubicacion"])
        col_det = buscar_columna(df_pl, ["Detalles del vehiculo", "Detalles del vehículo", "Detalle del vehiculo"])

        df_pl["Ubicacion_Limpia"] = (
            df_pl[col_ubi].fillna("Sin Ubicación").astype(str).str.strip().replace({"": "Sin Ubicación"})
            if col_ubi else "Sin Ubicación"
        )
        df_pl["Estado_Limpio_Fila"] = (
            df_pl[col_est].fillna("").astype(str).str.strip()
            if col_est else ""
        )
        df_pl["Estado_Adm_Limpio"] = (
            df_pl[col_est_adm].fillna("").astype(str).str.strip()
            if col_est_adm else ""
        )
        df_pl["Detalles_Limpio"] = (
            df_pl[col_det].fillna("").astype(str).str.strip()
            if col_det else ""
        )

        salio, texto_norm = evaluar_salida_o_baja(df_pl, [col_est, col_est_adm, col_est_may, col_ubi])
        df_pl["Ya_Salio_O_Baja"] = salio
        df_pl["Texto_Estado_Ubi_Norm"] = texto_norm

        return df_pl, ""
    except Exception as e:
        return pd.DataFrame(), str(e)


@st.cache_data(ttl=60)
def cargar_stock_wg():
    try:
        df_raw = pd.read_csv(URL_STOCK_WG, header=None)
        if df_raw.empty:
            return pd.DataFrame(), ""

        fila_header = 0
        for idx in range(min(8, len(df_raw))):
            vals = [normalizar_texto_clave(v) for v in df_raw.iloc[idx].tolist()]
            if "VIN" in vals or "CHASIS" in vals:
                fila_header = idx
                break

        df_wg = df_raw.iloc[fila_header + 1:].copy()
        df_wg.columns = [str(c).strip() for c in df_raw.iloc[fila_header].tolist()]

        col_vin = buscar_columna(df_wg, ["VIN", "Chasis"])
        if not col_vin:
            return pd.DataFrame(), "No se encontró columna VIN en STOCK WG"

        df_wg["VIN_Limpio"] = limpiar_vin(df_wg[col_vin])
        df_wg = df_wg[df_wg["VIN_Limpio"] != ""].copy()
        df_wg = df_wg.drop_duplicates(subset=["VIN_Limpio"], keep="last")

        col_marca = buscar_columna(df_wg, ["Marca"])
        if col_marca:
            df_wg["Marca_WG"] = df_wg[col_marca].fillna("").astype(str).str.upper().str.strip().replace({"CITROEN": "CITROËN"})
        else:
            df_wg["Marca_WG"] = ""

        col_modelo = buscar_columna(df_wg, ["Modelo", "Descripcion Personalizacion", "Vehiculo"])
        df_wg["Modelo_WG"] = df_wg[col_modelo].fillna("").astype(str).str.strip() if col_modelo else ""

        col_arribo = buscar_columna(df_wg, ["Fecha Arribo", "Fecha de Arribo", "Arribo"])
        df_wg["Fecha_Arribo_WG"] = df_wg[col_arribo].fillna("").astype(str).str.strip() if col_arribo else ""

        col_ubi = buscar_columna(df_wg, ["Ubicación", "Ubicacion"])
        df_wg["Ubicacion_WG"] = (
            df_wg[col_ubi].fillna("Sin Ubicación").astype(str).str.strip().replace({"": "Sin Ubicación"})
            if col_ubi else "Sin Ubicación"
        )

        col_est = buscar_columna(df_wg, ["Estado", "Situacion", "Situación"])
        df_wg["Estado_WG"] = df_wg[col_est].fillna("").astype(str).str.strip() if col_est else ""

        col_det = buscar_columna(df_wg, [
            "Detalle del Estado y fecha de disponibilidad de unidad",
            "Detalles del vehiculo",
            "Detalles del vehículo",
            "Detalle del vehiculo",
            "Observaciones",
            "Novedades"
        ])
        df_wg["Detalles_WG"] = df_wg[col_det].fillna("").astype(str).str.strip() if col_det else ""

        salio, _ = evaluar_salida_o_baja(df_wg, [col_est, col_ubi])
        df_wg["Ya_Salio_O_Baja"] = salio

        return df_wg, ""
    except Exception as e:
        return pd.DataFrame(), str(e)


def grafico_cumplimiento_marca(df_agrupado, col_periodo, df_obj_bloque, mostrar_obj=True, altura=None):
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
        max_y = max(df_m["Cantidad"].max(), df_m["Objetivo"].max(), 1)
        umbral_chica = max_y * 0.28

        # Elige el tramo más amplio para evitar recortes o choques con la línea de meta
        def elegir_ubicacion(r):
            if r["Cantidad"] == 0:
                return "none"
            if r["Base"] >= umbral_chica and (r["Excedente"] <= r["Base"] or r["Excedente"] < umbral_chica):
                return "base"
            if r["Excedente"] >= umbral_chica:
                return "excedente"
            if r["Faltante"] >= umbral_chica:
                return "faltante"
            return "arriba"

        df_m["Ubic_Txt"] = df_m.apply(elegir_ubicacion, axis=1)
        df_m["Txt_Base"] = df_m.apply(lambda r: r["Etiqueta"] if r["Ubic_Txt"] == "base" else "", axis=1)
        df_m["Txt_Excedente"] = df_m.apply(lambda r: r["Etiqueta"] if r["Ubic_Txt"] == "excedente" else "", axis=1)
        df_m["Txt_Faltante"] = df_m.apply(lambda r: r["Etiqueta"] if r["Ubic_Txt"] == "faltante" else "", axis=1)
        df_m["Txt_Arriba"] = df_m.apply(lambda r: f" {r['Etiqueta']}" if r["Ubic_Txt"] == "arriba" else "", axis=1)
        df_m["Cap_Arriba"] = df_m["Ubic_Txt"].apply(lambda u: max_y * 0.28 if u == "arriba" else 0)

        fig.add_trace(go.Bar(
            x=eje_x, y=df_m["Base"], name="_base_data",
            customdata=df_m["Cantidad"],
            marker_color=df_m["Color_Base"], text=df_m["Txt_Base"],
            textposition="inside", insidetextanchor="middle",
            textangle=-90,
            insidetextfont=dict(color="white", size=12, weight="bold"),
            showlegend=False, hovertemplate="%{x}<br>Realizado: %{customdata}<extra></extra>"
        ))
        fig.add_trace(go.Bar(
            x=eje_x, y=df_m["Faltante"], name="_falt_data",
            marker_color=df_m["Color_Faltante"],
            marker_line=dict(color=df_m["Color_Base"], width=1.5),
            text=df_m["Txt_Faltante"],
            textposition="inside", insidetextanchor="middle",
            textangle=-90,
            insidetextfont=dict(color="#1F2D3D", size=12, weight="bold"),
            showlegend=False, hovertemplate="%{x}<br>Faltante: %{y}<extra></extra>"
        ))
        fig.add_trace(go.Bar(
            x=eje_x, y=df_m["Excedente"], name="_exc_data",
            customdata=df_m["Cantidad"],
            marker_color=df_m["Color_Base"], text=df_m["Txt_Excedente"],
            textposition="inside", insidetextanchor="middle",
            textangle=-90,
            insidetextfont=dict(color="white", size=12, weight="bold"),
            showlegend=False, hovertemplate="%{x}<br>Realizado: %{customdata}<extra></extra>"
        ))

        if (df_m["Cap_Arriba"] > 0).any():
            fig.add_trace(go.Bar(
                x=eje_x, y=df_m["Cap_Arriba"], name="_cap_txt",
                marker_color="rgba(0,0,0,0)", marker_line_width=0,
                text=df_m["Txt_Arriba"],
                textposition="inside", insidetextanchor="start",
                textangle=-90,
                insidetextfont=dict(color="#1F2D3D", size=11, weight="bold"),
                hoverinfo="skip", showlegend=False
            ))

        df_obj_val = df_m[df_m["Objetivo"] > 0]
        if not df_obj_val.empty:
            meses_m = df_m[col_periodo].nunique()
            size_l = 42 if meses_m <= 3 else (26 if meses_m <= 6 else (18 if meses_m <= 9 else 15))
            fig.add_trace(go.Scatter(
                x=[df_obj_val[col_periodo], df_obj_val["Marca"]],
                y=df_obj_val["Objetivo"], mode="markers", name="_obj_data",
                marker=dict(symbol="line-ew", size=size_l, line=dict(color="black", width=3.5)),
                hovertemplate="%{x}<br>Objetivo: %{y}<extra></extra>", showlegend=False
            ))

        fig.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(128,128,128,1)", name="Realizado"))
        fig.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(128,128,128,0.25)", marker_line=dict(color="rgba(128,128,128,1)", width=1.5), name="Faltante a la Meta"))
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(symbol="line-ew", size=15, line=dict(color="black", width=3)), name="Objetivo"))

        top_y = (df_m["Base"] + df_m["Faltante"] + df_m["Excedente"] + df_m["Cap_Arriba"]).max()
        fig.update_layout(
            barmode="stack",
            margin=dict(t=50, b=10, l=10, r=10),
            yaxis=dict(range=[0, max(max_y * 1.12, top_y * 1.05)]),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5, title="", traceorder="normal"),
            xaxis=dict(title=""),
            uniformtext_minsize=10,
            uniformtext_mode="show"
        )
    else:
        max_y = max(df_m["Cantidad"].max(), 1)
        fig.add_trace(go.Bar(
            x=eje_x, y=df_m["Cantidad"], name="_real_data",
            marker_color=df_m["Color_Base"], text=df_m["Cantidad"].astype(str),
            textposition="auto", insidetextanchor="middle",
            insidetextfont=dict(color="white", size=13, weight="bold"),
            outsidetextfont=dict(color="black", size=12, weight="bold"),
            showlegend=False, hovertemplate="%{x}<br>Realizado: %{y}<extra></extra>"
        ))
        fig.update_layout(
            margin=dict(t=35, b=10, l=10, r=10),
            yaxis=dict(range=[0, max_y * 1.15]),
            showlegend=False,
            xaxis=dict(title="")
        )

    if altura:
        fig.update_layout(height=altura)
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
df_stock_wg_global, error_stock_wg = cargar_stock_wg()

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
                    st.plotly_chart(fig_marca, use_container_width=True, key=f"chart_susc_{mostrar_objetivos}")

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
                "Marca", "Tipo de Solicitud", "FECHA CONFIRMACION CLIENTE",
                "cliente", "localidad", "Fecha de TMK", "Fecha  de Ingreso en CISA"
            ]
            columnas_finales = [col for col in columnas_deseadas if col in df_tabla.columns]
            st.dataframe(df_tabla[columnas_finales].sort_values(by="Fecha  de Ingreso en CISA", ascending=False), use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"Error en la pestaña de Suscripciones: {e}")

# ==============================================================================
# PESTAÑA 2: PEDIDOS (BASADO EN Fecha_Ingreso_Objetivo — OPCIÓN A)
# ==============================================================================
with tab_ped:
    for aviso in avisos_status:
        st.warning(f"⚠️ {aviso}")

    df_objetivos_ped = objetivos_dict["pedidos"].rename(columns={"Periodo": "Mes_Objetivo"})

    if not df_status_global.empty:
        # Excluimos cancelados para objetivos y seguimiento operativo
        df_st_activos = df_status_global[~df_status_global["Es_Cancelado"]].copy()

        # Pedidos computables al objetivo (tienen Fecha_Ingreso_Objetivo congelada)
        df_ped = df_st_activos[df_st_activos["Fecha_Objetivo_Real"].notna()].copy()
        df_ped["Fecha_Real"] = df_ped["Fecha_Objetivo_Real"]
        df_ped["Año"] = df_ped["Fecha_Real"].dt.year.astype(str)
        df_ped["Mes"] = df_ped["Fecha_Real"].dt.month.astype(str).str.zfill(2)
        df_ped["Mes_Objetivo"] = df_ped["Fecha_Real"].dt.strftime("%Y-%m")

        # Plan de Ahorro aprobados en STATUS pero sin pago aún (Fecha_Ingreso_Objetivo vacía)
        df_pend_pago_all = df_st_activos[
            (df_st_activos["Es_Plan_Ahorro"]) &
            (df_st_activos["Fecha_Objetivo_Real"].isna())
        ].copy()

        if df_ped.empty:
            st.warning("⚠️ No se encontraron registros con 'Fecha_Ingreso_Objetivo' cargada. Verificá haber ejecutado ACTUALIZAR BASE en el Google Sheet.")
        else:
            st.subheader("🔍 Filtros de Pedidos (por Fecha Ingreso Objetivo)")
            col_pf1, col_pf2, col_pf3 = st.columns(3)

            with col_pf1:
                ped_anios = st.multiselect("📅 Seleccionar Año:", sorted(df_ped["Año"].unique().tolist()), key="ped_anio")
            with col_pf2:
                ped_meses = st.multiselect(
                    "📆 Seleccionar Mes:",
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

            df_pend_pago_vis = df_pend_pago_all.copy()
            if ped_marcas:
                df_pend_pago_vis = df_pend_pago_vis[df_pend_pago_vis["Marca"].isin(ped_marcas)]

            st.divider()

            # ---------------- BLOQUE DESTACADO: PLAN DE AHORRO ----------------
            st.markdown("## 🎯 Pedidos Plan de Ahorro (Cumplimiento por Inicio de Pago)")
            df_ppaa = df_ped_filtrado[df_ped_filtrado["Es_Plan_Ahorro"]].copy()

            df_ppaa["Bloque_PPAA"] = df_ppaa["Estado_Limpio"].apply(
                lambda e: "Documents Print" if e == "Documents Print" else "Aceptados Pagados (Esp. VIN)"
            )

            total_ppaa = len(df_ppaa)
            cant_doc_print = len(df_ppaa[df_ppaa["Bloque_PPAA"] == "Documents Print"])
            cant_esp_vin = len(df_ppaa[df_ppaa["Bloque_PPAA"] == "Aceptados Pagados (Esp. VIN)"])

            pct_doc = (cant_doc_print / total_ppaa * 100) if total_ppaa > 0 else 0
            pct_esp_vin = (cant_esp_vin / total_ppaa * 100) if total_ppaa > 0 else 0

            meta_periodo = 0
            if not df_objetivos_ped.empty and not df_ppaa.empty:
                periodos_activos = df_ppaa["Mes_Objetivo"].unique().tolist()
                marcas_activas = df_ppaa["Marca"].unique().tolist()
                meta_periodo = int(df_objetivos_ped[
                    (df_objetivos_ped["Mes_Objetivo"].isin(periodos_activos)) &
                    (df_objetivos_ped["Marca"].isin(marcas_activas))
                ]["Objetivo"].sum())

            kpi1, kpi2, kpi3, kpi4 = st.columns(4)
            kpi1.metric("📦 Pedidos PPAA Computables", total_ppaa)
            kpi2.metric("✅ Documents Print (Facturados)", f"{cant_doc_print} ({pct_doc:.0f}%)")
            kpi3.metric("⏳ Aceptados Pagados (Esp. VIN)", f"{cant_esp_vin} ({pct_esp_vin:.0f}%)")
            if meta_periodo > 0:
                cumpl_total = (total_ppaa / meta_periodo) * 100
                kpi4.metric("🎯 Objetivo PPAA Período", meta_periodo, f"{cumpl_total:.0f}% cumplido")
            else:
                kpi4.metric("🎯 Objetivo PPAA Período", "Sin cargar")

            # Aviso separado para carpetas aprobadas que todavía no iniciaron pago
            if not df_pend_pago_vis.empty:
                pp_peu = len(df_pend_pago_vis[df_pend_pago_vis["Marca"] == "PEUGEOT"])
                pp_cit = len(df_pend_pago_vis[df_pend_pago_vis["Marca"] == "CITROËN"])
                with st.expander(
                    f"💳 Carpetas Plan de Ahorro pendientes de pago (no suman al objetivo): "
                    f"{len(df_pend_pago_vis)} pedidos  —  Peugeot: {pp_peu} | Citroën: {pp_cit}"
                ):
                    cols_pp = [
                        c for c in ["Marca", "Estado_Limpio", "Fecha Orden", "Fecha Aprobacion",
                                    "cliente de planning", "Modelo", "Grupo", "Orden"]
                        if c in df_pend_pago_vis.columns
                    ]
                    st.dataframe(df_pend_pago_vis[cols_pp].fillna("").astype(str), use_container_width=True, hide_index=True)

            col_pgraf1, col_pgraf2 = st.columns([3, 2])

            with col_pgraf1:
                titulo_ppaa = (
                    "### 📊 Plan de Ahorro: Cumplimiento vs. Meta"
                    if st.session_state.get("ped_obj", True)
                    else "### 📊 Plan de Ahorro: Documents Print vs. Aceptados Pagados"
                )
                st.markdown(titulo_ppaa)
                mostrar_obj_ped = st.toggle("🎯 Mostrar Objetivos / Metas", value=True, key="ped_obj")

                if not df_ppaa.empty:
                    if mostrar_obj_ped:
                        # Vista idéntica a Suscripciones (barra unificada vs. meta)
                        df_ppaa_marca = df_ppaa.groupby(["Mes_Objetivo", "Marca"]).size().reset_index(name="Cantidad")
                        fig_ppaa = grafico_cumplimiento_marca(df_ppaa_marca, "Mes_Objetivo", df_objetivos_ped, mostrar_obj=True)
                        st.plotly_chart(fig_ppaa, use_container_width=True, key="chart_ppaa_obj_on")
                    else:
                        # Vista detallada Documents Print vs. Aceptados Pagados (sin metas)
                        grp_ppaa = df_ppaa.groupby(["Mes_Objetivo", "Marca", "Bloque_PPAA"]).size().unstack(fill_value=0).reset_index()
                        if "Documents Print" not in grp_ppaa.columns:
                            grp_ppaa["Documents Print"] = 0
                        if "Aceptados Pagados (Esp. VIN)" not in grp_ppaa.columns:
                            grp_ppaa["Aceptados Pagados (Esp. VIN)"] = 0

                        grp_ppaa["Total_Computable"] = grp_ppaa["Documents Print"] + grp_ppaa["Aceptados Pagados (Esp. VIN)"]
                        grp_ppaa["Color_Solido"] = grp_ppaa["Marca"].map({"PEUGEOT": "rgba(46, 134, 193, 1)", "CITROËN": "rgba(231, 76, 60, 1)"})
                        grp_ppaa["Color_Medio"] = grp_ppaa["Marca"].map({"PEUGEOT": "rgba(46, 134, 193, 0.52)", "CITROËN": "rgba(231, 76, 60, 0.52)"})
                        max_tot = max(grp_ppaa["Total_Computable"].max(), 1)

                        fig_ppaa = go.Figure()
                        eje_x_ped = [grp_ppaa["Mes_Objetivo"], grp_ppaa["Marca"]]

                        fig_ppaa.add_trace(go.Bar(
                            x=eje_x_ped, y=grp_ppaa["Documents Print"], name="_dp_data",
                            marker_color=grp_ppaa["Color_Solido"],
                            text=grp_ppaa["Documents Print"].apply(lambda v: str(int(v)) if v > 0 else ""),
                            textposition="inside", insidetextanchor="middle",
                            insidetextfont=dict(color="white", size=12, weight="bold"),
                            showlegend=False, hovertemplate="%{x}<br>Documents Print: %{y}<extra></extra>"
                        ))

                        fig_ppaa.add_trace(go.Bar(
                            x=eje_x_ped, y=grp_ppaa["Aceptados Pagados (Esp. VIN)"], name="_ap_data",
                            marker_color=grp_ppaa["Color_Medio"],
                            text=grp_ppaa["Aceptados Pagados (Esp. VIN)"].apply(lambda v: str(int(v)) if v > 0 else ""),
                            textposition="inside", insidetextanchor="middle",
                            insidetextfont=dict(color="white", size=12, weight="bold"),
                            showlegend=False, hovertemplate="%{x}<br>Aceptados Pagados: %{y}<extra></extra>"
                        ))

                        fig_ppaa.add_trace(go.Scatter(
                            x=eje_x_ped,
                            y=grp_ppaa["Total_Computable"],
                            mode="text",
                            text=grp_ppaa["Total_Computable"].apply(lambda v: f"Total: {int(v)}" if v > 0 else ""),
                            textposition="top center",
                            textfont=dict(color="black", size=11, weight="bold"),
                            hoverinfo="skip",
                            showlegend=False
                        ))

                        fig_ppaa.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(100,100,100,1)", name="Documents Print"))
                        fig_ppaa.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(100,100,100,0.52)", name="Aceptados Pagados"))

                        fig_ppaa.update_layout(
                            barmode="stack",
                            margin=dict(t=55, b=10, l=10, r=10),
                            yaxis=dict(range=[0, max_tot * 1.15]),
                            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5, title="", traceorder="normal"),
                            xaxis=dict(title="")
                        )
                        st.plotly_chart(fig_ppaa, use_container_width=True, key="chart_ppaa_obj_off")
                else:
                    st.warning("No hay pedidos computables de Plan de Ahorro en el período seleccionado.")

            with col_pgraf2:
                st.markdown("### 🌐 Pedidos por Canal de Venta")
                df_canales = df_ped_filtrado.groupby(["Canal_Limpio", "Marca"]).size().reset_index(name="Cantidad")
                if not df_canales.empty:
                    totales_canal = df_canales.groupby("Canal_Limpio")["Cantidad"].sum().reset_index(name="Total")
                    total_general_canales = totales_canal["Total"].sum()
                    totales_canal["Pct"] = (totales_canal["Total"] / total_general_canales * 100) if total_general_canales > 0 else 0
                    totales_canal = totales_canal.sort_values(by="Total", ascending=True)
                    orden_canales = totales_canal["Canal_Limpio"].tolist()

                    fig_canales = px.bar(
                        df_canales, x="Cantidad", y="Canal_Limpio", color="Marca",
                        orientation="h", text="Cantidad",
                        category_orders={"Canal_Limpio": orden_canales},
                        color_discrete_map={"PEUGEOT": "#2E86C1", "CITROËN": "#E74C3C"},
                        labels={"Cantidad": "Pedidos Computables", "Canal_Limpio": ""}
                    )
                    fig_canales.update_traces(textposition="inside", textfont=dict(color="white", weight="bold"))

                    # Etiqueta externa con total y porcentaje del canal
                    fig_canales.add_trace(go.Scatter(
                        x=totales_canal["Total"],
                        y=totales_canal["Canal_Limpio"],
                        mode="text",
                        text=totales_canal.apply(lambda r: f"  {int(r['Total'])} ({r['Pct']:.1f}%)", axis=1),
                        textposition="middle right",
                        textfont=dict(color="black", size=12, weight="bold"),
                        showlegend=False,
                        hoverinfo="skip"
                    ))

                    max_x = totales_canal["Total"].max()
                    fig_canales.update_layout(
                        barmode="stack",
                        margin=dict(t=45, r=20),
                        xaxis=dict(range=[0, max_x * 1.28]),
                        legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="right", x=1, title="")
                    )
                    st.plotly_chart(fig_canales, use_container_width=True)

            # ---------------- TABLA: SOLO ACEPTADOS SIN FACTURAR ----------------
            st.divider()
            df_acep_pag = df_ppaa[df_ppaa["Bloque_PPAA"] == "Aceptados Pagados (Esp. VIN)"].copy()
            st.subheader(f"⏳ Plan de Ahorro — Aceptados sin Facturar ({len(df_acep_pag)})")

            if not df_acep_pag.empty:
                st.caption(
                    "Clientes de Plan de Ahorro aceptados que todavía no fueron facturados "
                    "(responde a los filtros de Año, Mes y Marca de arriba)."
                )

                col_cli_ap = buscar_columna(df_acep_pag, ["cliente de planning", "Cliente"])
                col_ford_ap = buscar_columna(df_acep_pag, ["Fecha Orden", "Fecha de Orden"])
                col_fapr_ap = buscar_columna(df_acep_pag, ["Fecha Aprobacion", "Fecha Aprobación"])
                col_mod_ap = buscar_columna(df_acep_pag, ["Modelo", "Descripcion Modelo", "Codigo Modelo"])
                col_grp_ap = buscar_columna(df_acep_pag, ["Grupo"])
                col_ord_ap = buscar_columna(df_acep_pag, ["Orden"])

                df_acep_pag = df_acep_pag.sort_values(by="Fecha_Objetivo_Real", ascending=False).reset_index(drop=True)

                def _limpiar_num_txt(val):
                    if pd.isna(val):
                        return ""
                    s = str(val).strip()
                    if s.lower() in ["", "nan", "none"]:
                        return ""
                    return s[:-2] if s.endswith(".0") else s

                tabla_acep = pd.DataFrame({
                    "Marca": df_acep_pag["Marca"].fillna("").astype(str).str.strip(),
                    "Cliente": df_acep_pag[col_cli_ap].fillna("").astype(str).str.strip() if col_cli_ap else "",
                    "Fecha Orden": df_acep_pag[col_ford_ap].fillna("").astype(str).str.strip() if col_ford_ap else "",
                    "Fecha Aprobación": df_acep_pag[col_fapr_ap].fillna("").astype(str).str.strip() if col_fapr_ap else "",
                    "Modelo": df_acep_pag[col_mod_ap].fillna("").astype(str).str.strip() if col_mod_ap else "",
                    "Grupo": df_acep_pag[col_grp_ap].apply(_limpiar_num_txt) if col_grp_ap else "",
                    "Orden": df_acep_pag[col_ord_ap].apply(_limpiar_num_txt) if col_ord_ap else "",
                    "Estado": df_acep_pag["Estado_Limpio"].fillna("").astype(str).str.strip(),
                })

                st.dataframe(
                    tabla_acep,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Marca": st.column_config.TextColumn("Marca"),
                        "Cliente": st.column_config.TextColumn("Cliente"),
                        "Fecha Orden": st.column_config.TextColumn("Fecha Orden"),
                        "Fecha Aprobación": st.column_config.TextColumn("Fecha Aprobación"),
                        "Modelo": st.column_config.TextColumn("Modelo"),
                        "Grupo": st.column_config.TextColumn("Grupo"),
                        "Orden": st.column_config.TextColumn("Orden"),
                        "Estado": st.column_config.TextColumn("Estado"),
                    }
                )
            else:
                st.info("No hay pedidos de Plan de Ahorro aceptados sin facturar para el período y marca seleccionados.")

# ==============================================================================
# PESTAÑA 3: PATENTAMIENTOS Y STOCK FÍSICO (3 VISTAS INTERACTIVAS)
# ==============================================================================
with tab_pat:
    if error_planning:
        st.error(f"Error al cargar la hoja Planning: {error_planning}")
    if error_stock_wg:
        st.warning(f"⚠️ No se pudo leer la hoja STOCK WG: {error_stock_wg}")

    df_objetivos_pat = objetivos_dict["patentamientos"].rename(columns={"Periodo": "Mes_Patentamiento"})
    hoy_ts = pd.Timestamp(datetime.now().date())

    # Mapa de enriquecimiento desde Status (VIN -> Cliente Col A / CIEL SA, Canal, Marca, Modelo)
    status_por_vin = {}
    if not df_status_global.empty and "VIN" in df_status_global.columns:
        df_st_map = df_status_global.copy()
        df_st_map["VIN_Limpio"] = limpiar_vin(df_st_map["VIN"])
        df_st_map = df_st_map[df_st_map["VIN_Limpio"] != ""].copy()
        df_st_map["_tiene_cli_real"] = df_st_map["Cliente_Status_Limpio"].str.upper() != "CIEL SA"
        df_st_map = df_st_map.sort_values(by="_tiene_cli_real", ascending=False).drop_duplicates(subset=["VIN_Limpio"], keep="first")

        for _, row_st in df_st_map.iterrows():
            status_por_vin[row_st["VIN_Limpio"]] = {
                "Cliente": row_st["Cliente_Status_Limpio"],
                "Canal": row_st["Canal_Limpio"],
                "Marca": row_st["Marca"],
                "Modelo": str(row_st["Modelo"]).strip() if "Modelo" in df_st_map.columns and pd.notna(row_st["Modelo"]) else ""
            }

    vins_todos_stock_wg = set()
    vins_activos_stock_wg = set()
    arribo_por_vin_wg = {}
    if not df_stock_wg_global.empty:
        vins_todos_stock_wg = set(df_stock_wg_global["VIN_Limpio"])
        df_wg_activos = df_stock_wg_global[~df_stock_wg_global["Ya_Salio_O_Baja"]].copy()
        vins_activos_stock_wg = set(df_wg_activos["VIN_Limpio"])
        for _, r_wg in df_stock_wg_global.iterrows():
            if r_wg["Fecha_Arribo_WG"]:
                arribo_por_vin_wg[r_wg["VIN_Limpio"]] = r_wg["Fecha_Arribo_WG"]
    else:
        df_wg_activos = pd.DataFrame()

    df_pat = pd.DataFrame()
    df_falta_planning = pd.DataFrame()
    df_inconsistencias = pd.DataFrame()

    chasis_todos_planning = set()
    chasis_salidos_planning = set()
    chasis_patentados_planning = set()
    clientes_planning_sin_chasis = set()

    filas_stock_unificado = []
    filas_previos_unificado = []

    if not df_planning_global.empty:
        chasis_pl_s = df_planning_global["VIN_Limpio"]
        if "Cliente" in df_planning_global.columns:
            cliente_pl_norm = df_planning_global["Cliente"].apply(normalizar_texto_clave)
        else:
            cliente_pl_norm = pd.Series("", index=df_planning_global.index)

        chasis_todos_planning = set(chasis_pl_s[chasis_pl_s != ""])
        chasis_salidos_planning = set(chasis_pl_s[(chasis_pl_s != "") & df_planning_global["Ya_Salio_O_Baja"]])

        genericos_concesionaria = {
            "", "CIEL", "CIEL SA", "CIEL S A", "AUTOCIEL", "CIEL SA AUTOCIEL",
            "AUTOPATENTADO", "AUTOPATENTADO CIEL", "STOCK", "MAYORISTA"
        }
        clientes_sin_chasis_s = cliente_pl_norm[(chasis_pl_s == "") & (~cliente_pl_norm.isin(genericos_concesionaria))]
        clientes_planning_sin_chasis = set(clientes_sin_chasis_s)

        # Control de calidad
        cond_inconsistente = (
            df_planning_global["Fecha_Pat_Real"].isna() &
            (
                (df_planning_global["Patente_Limpia"] != "") |
                df_planning_global["Texto_Estado_Ubi_Norm"].str.contains("LISTO PARA ENTREGA|OK DOCUMENT", regex=True)
            )
        )
        df_inconsistencias = df_planning_global[cond_inconsistente].copy()

        # 1. Patentamientos Realizados
        df_pat = df_planning_global[df_planning_global["Fecha_Pat_Real"].notna()].copy()
        df_pat["Año"] = df_pat["Fecha_Pat_Real"].dt.year.astype(str)
        df_pat["Mes"] = df_pat["Fecha_Pat_Real"].dt.month.astype(str).str.zfill(2)
        df_pat["Mes_Patentamiento"] = df_pat["Fecha_Pat_Real"].dt.strftime("%Y-%m")

        # 2A. Stock Físico — Grupo 1: Patentados sin entregar (Planning)
        es_patentado_actual = (
            df_planning_global["Fecha_Pat_Real"].notna() |
            (df_planning_global["Patente_Limpia"] != "")
        )
        df_sf_pat = df_planning_global[es_patentado_actual & (~df_planning_global["Ya_Salio_O_Baja"])].copy()
        chasis_patentados_planning = set(df_sf_pat["VIN_Limpio"][df_sf_pat["VIN_Limpio"] != ""])

        for _, r in df_sf_pat.iterrows():
            vin_limp = r["VIN_Limpio"]
            vin_val = vin_limp if vin_limp != "" else (str(r["Chasis"]).strip() if "Chasis" in df_sf_pat.columns and pd.notna(r["Chasis"]) else "")
            sin_arribo_wg = (vin_limp != "") and (len(vins_todos_stock_wg) > 0) and (vin_limp not in vins_todos_stock_wg)
            sit_pat = "🚚 Patentado (Sin arribo WG)" if sin_arribo_wg else "✅ Patentado (En Stock)"

            arribo_str = arribo_por_vin_wg.get(vin_limp, "")
            fecha_arribo_dt = parsear_fecha_unica(arribo_str)
            fecha_pat_dt = r["Fecha_Pat_Real"]
            fecha_ref_dt = fecha_arribo_dt if pd.notna(fecha_arribo_dt) else fecha_pat_dt

            anio_ing = str(int(fecha_ref_dt.year)) if pd.notna(fecha_ref_dt) else "Sin fecha"
            dias_stock = str(max(0, int((hoy_ts - fecha_ref_dt).days))) if pd.notna(fecha_ref_dt) else ""

            fecha_conf_dt = r.get("Fecha_Conf_Entrega_Real", pd.NaT)
            fecha_conf_txt = str(r.get("Fecha_Conf_Entrega_Txt", "")).strip()
            if pd.notna(fecha_conf_dt):
                fecha_conf_mostrar = fecha_conf_dt.strftime("%d/%m/%Y")
                if not sin_arribo_wg:
                    if fecha_conf_dt < hoy_ts:
                        dias_venc = int((hoy_ts - fecha_conf_dt).days)
                        estado_conf_entrega = f"🚨 Vencida ({dias_venc}d)"
                        codigo_conf_entrega = "vencida"
                    elif fecha_conf_dt == hoy_ts:
                        estado_conf_entrega = "📅 Confirmada (Hoy)"
                        codigo_conf_entrega = "confirmada"
                    else:
                        estado_conf_entrega = "📅 Confirmada"
                        codigo_conf_entrega = "confirmada"
                else:
                    estado_conf_entrega = "🚚 Confirmada (Sin arribo)"
                    codigo_conf_entrega = "confirmada"
            else:
                fecha_conf_mostrar = fecha_conf_txt if fecha_conf_txt not in ["", "nan", "None"] else ""
                if not sin_arribo_wg:
                    estado_conf_entrega = "⏳ Pendiente confirmar"
                    codigo_conf_entrega = "sin_confirmar"
                else:
                    estado_conf_entrega = ""
                    codigo_conf_entrega = "no_aplica"

            filas_stock_unificado.append({
                "Situacion": sit_pat,
                "Anio_Ingreso": anio_ing,
                "Dias_Stock": dias_stock,
                "Marca": str(r["Marca"]).strip(),
                "Canal": str(r["Canal_Limpio"]).strip(),
                "Patente": str(r["Patente_Limpia"]).strip(),
                "Fecha_Patentamiento": str(r["Fecha de Patentamiento"]).strip() if "Fecha de Patentamiento" in df_sf_pat.columns and pd.notna(r["Fecha de Patentamiento"]) else "",
                "Fecha_Confirmacion_Entrega": fecha_conf_mostrar,
                "Estado_Entrega_Conf": estado_conf_entrega,
                "_codigo_conf_entrega": codigo_conf_entrega,
                "_es_entrega_hoy": bool(pd.notna(fecha_conf_dt) and fecha_conf_dt == hoy_ts and not sin_arribo_wg),
                "Fecha_Arribo": arribo_str,
                "Cliente": str(r["Cliente"]).strip() if "Cliente" in df_sf_pat.columns and pd.notna(r["Cliente"]) else "CIEL SA",
                "Modelo": str(r["Modelo"]).strip() if "Modelo" in df_sf_pat.columns and pd.notna(r["Modelo"]) else "",
                "VIN_Chasis": vin_val,
                "Estado": str(r["Estado_Limpio_Fila"]).strip(),
                "Estado_Administrativo": str(r["Estado_Adm_Limpio"]).strip(),
                "Ubicacion": str(r["Ubicacion_Limpia"]).strip(),
                "Detalles": str(r["Detalles_Limpio"]).strip(),
                "Vendedor": str(r["Vendedor"]).strip() if "Vendedor" in df_sf_pat.columns and pd.notna(r["Vendedor"]) else "",
                "_prioridad_sit": 1 if not sin_arribo_wg else 2,
                "_orden_fecha": fecha_ref_dt if pd.notna(fecha_ref_dt) else pd.Timestamp.min
            })

        # 3. Falta Patentar — En Gestoría (Planning)
        tiene_identificador = (chasis_pl_s != "") | (cliente_pl_norm != "")
        sin_patentar_aun = (
            df_planning_global["Fecha_Pat_Real"].isna() &
            (df_planning_global["Patente_Limpia"] == "")
        )
        df_falta_planning = df_planning_global[sin_patentar_aun & tiene_identificador & (~df_planning_global["Ya_Salio_O_Baja"])].copy()

    planning_gestoria_por_vin = {}
    if not df_falta_planning.empty:
        for _, r_fp in df_falta_planning.iterrows():
            vin_fp = r_fp["VIN_Limpio"]
            if vin_fp != "":
                planning_gestoria_por_vin[vin_fp] = r_fp

            if vin_fp == "" or vin_fp not in vins_activos_stock_wg:
                filas_previos_unificado.append({
                    "Etapa": "📄 Papeles en Gestoría (Sin arribo)",
                    "Marca": str(r_fp["Marca"]).strip(),
                    "Canal": str(r_fp["Canal_Limpio"]).strip(),
                    "Estado": str(r_fp["Estado_Adm_Limpio"] or r_fp["Estado_Limpio_Fila"]).strip(),
                    "VIN": vin_fp if vin_fp != "" else (str(r_fp["Chasis"]).strip() if "Chasis" in df_falta_planning.columns and pd.notna(r_fp["Chasis"]) else ""),
                    "Cliente": str(r_fp["Cliente"]).strip() if "Cliente" in df_falta_planning.columns and pd.notna(r_fp["Cliente"]) else "CIEL SA",
                    "Modelo": str(r_fp["Modelo"]).strip() if "Modelo" in df_falta_planning.columns and pd.notna(r_fp["Modelo"]) else "",
                    "Color": "",
                    "Fecha_Asignacion": "",
                    "Fecha_Factura": str(r_fp["Fecha de Facturación"]).strip() if "Fecha de Facturación" in df_falta_planning.columns and pd.notna(r_fp["Fecha de Facturación"]) else "",
                    "Fecha_Despacho": "",
                    "_prioridad_etapa": 1
                })

    # 2B. Stock Físico — Grupos 2 y 3: Unidades activas en STOCK WG (sin patentar aún)
    if not df_wg_activos.empty:
        for _, r_wg in df_wg_activos.iterrows():
            vin_wg = r_wg["VIN_Limpio"]
            if vin_wg in chasis_patentados_planning or vin_wg in chasis_salidos_planning:
                continue

            info_st = status_por_vin.get(vin_wg, {})
            en_gestoria = vin_wg in planning_gestoria_por_vin

            arribo_str = str(r_wg["Fecha_Arribo_WG"]).strip()
            fecha_arribo_dt = parsear_fecha_unica(arribo_str)
            anio_ing = str(int(fecha_arribo_dt.year)) if pd.notna(fecha_arribo_dt) else "Sin fecha"
            dias_stock = str(max(0, int((hoy_ts - fecha_arribo_dt).days))) if pd.notna(fecha_arribo_dt) else ""

            if en_gestoria:
                r_pl = planning_gestoria_por_vin[vin_wg]
                situacion_label = "⏳ Sin patentar (En Gestoría)"
                prioridad_val = 3
                marca_val = r_pl["Marca"] if r_pl["Marca"] != "SIN MARCA" else (r_wg["Marca_WG"] or info_st.get("Marca") or inferir_marca_por_vin(vin_wg))
                canal_val = r_pl["Canal_Limpio"] if r_pl["Canal_Limpio"] != "Sin Especificar" else (info_st.get("Canal") or "Sin Especificar")
                cli_pl = str(r_pl["Cliente"]).strip() if "Cliente" in df_falta_planning.columns and pd.notna(r_pl["Cliente"]) else ""
                cliente_val = cli_pl if cli_pl != "" else info_st.get("Cliente", "CIEL SA")
                modelo_val = str(r_pl["Modelo"]).strip() if "Modelo" in df_falta_planning.columns and pd.notna(r_pl["Modelo"]) else (r_wg["Modelo_WG"] or info_st.get("Modelo", ""))
                estado_val = r_pl["Estado_Limpio_Fila"] or r_wg["Estado_WG"]
                est_adm_val = r_pl["Estado_Adm_Limpio"]
                ubi_val = r_pl["Ubicacion_Limpia"] if r_pl["Ubicacion_Limpia"] != "Sin Ubicación" else r_wg["Ubicacion_WG"]
                det_val = r_pl["Detalles_Limpio"] or r_wg["Detalles_WG"]
                vend_val = str(r_pl["Vendedor"]).strip() if "Vendedor" in df_falta_planning.columns and pd.notna(r_pl["Vendedor"]) else ""
            else:
                situacion_label = "📦 Sin patentar (Stock WG)"
                prioridad_val = 4
                marca_val = r_wg["Marca_WG"] if r_wg["Marca_WG"] in ["PEUGEOT", "CITROËN"] else (info_st.get("Marca") or inferir_marca_por_vin(vin_wg))
                canal_val = info_st.get("Canal", "Sin Especificar")
                cliente_val = info_st.get("Cliente", "CIEL SA")
                modelo_val = r_wg["Modelo_WG"] or info_st.get("Modelo", "")
                estado_val = r_wg["Estado_WG"]
                est_adm_val = "Pendiente ingreso a Planning"
                ubi_val = r_wg["Ubicacion_WG"]
                det_val = r_wg["Detalles_WG"]
                vend_val = ""

            filas_stock_unificado.append({
                "Situacion": situacion_label,
                "Anio_Ingreso": anio_ing,
                "Dias_Stock": dias_stock,
                "Marca": str(marca_val).strip(),
                "Canal": str(canal_val).strip(),
                "Patente": "",
                "Fecha_Patentamiento": "",
                "Fecha_Confirmacion_Entrega": "",
                "Estado_Entrega_Conf": "",
                "_codigo_conf_entrega": "no_aplica",
                "_es_entrega_hoy": False,
                "Fecha_Arribo": arribo_str,
                "Cliente": str(cliente_val).strip(),
                "Modelo": str(modelo_val).strip(),
                "VIN_Chasis": str(vin_wg).strip(),
                "Estado": str(estado_val).strip(),
                "Estado_Administrativo": str(est_adm_val).strip(),
                "Ubicacion": str(ubi_val).strip(),
                "Detalles": str(det_val).strip(),
                "Vendedor": str(vend_val).strip(),
                "_prioridad_sit": prioridad_val,
                "_orden_fecha": fecha_arribo_dt if pd.notna(fecha_arribo_dt) else pd.Timestamp.min
            })

    df_stock_fisico = pd.DataFrame(filas_stock_unificado)

    # 4. Falta Patentar — Cargados en Status (Con VIN, aún sin ingreso a Planning ni arribo a STOCK WG)
    df_falta_status = pd.DataFrame()
    if not df_status_global.empty and "VIN" in df_status_global.columns:
        df_falta_status = df_status_global[~df_status_global["Es_Cancelado"]].copy()
        df_falta_status["VIN_Limpio"] = limpiar_vin(df_falta_status["VIN"])
        df_falta_status = df_falta_status[df_falta_status["VIN_Limpio"] != ""].copy()

        for col_check in ["Patente", "Fecha Patentamiento", "Fecha de Patentamiento"]:
            if col_check in df_falta_status.columns:
                df_falta_status = df_falta_status[
                    df_falta_status[col_check].isna() | (df_falta_status[col_check].astype(str).str.strip().isin(["", "nan", "None"]))
                ]

        vins_excluir_status = chasis_todos_planning.union(vins_todos_stock_wg)
        if vins_excluir_status:
            df_falta_status = df_falta_status[~df_falta_status["VIN_Limpio"].isin(vins_excluir_status)]

        if clientes_planning_sin_chasis and "Cliente_Status_Limpio" in df_falta_status.columns:
            cli_st_norm = df_falta_status["Cliente_Status_Limpio"].apply(normalizar_texto_clave)
            df_falta_status = df_falta_status[~cli_st_norm.isin(clientes_planning_sin_chasis)]

        for _, r_st in df_falta_status.iterrows():
            filas_previos_unificado.append({
                "Etapa": "🏭 En Fábrica / Tránsito (Status)",
                "Marca": str(r_st["Marca"]).strip(),
                "Canal": str(r_st["Canal_Limpio"]).strip(),
                "Estado": str(r_st["Estado_Limpio"]).strip(),
                "VIN": str(r_st["VIN_Limpio"]).strip(),
                "Cliente": str(r_st["Cliente_Status_Limpio"]).strip(),
                "Modelo": str(r_st["Modelo"]).strip() if "Modelo" in df_falta_status.columns and pd.notna(r_st["Modelo"]) else "",
                "Color": str(r_st["Color"]).strip() if "Color" in df_falta_status.columns and pd.notna(r_st["Color"]) else "",
                "Fecha_Asignacion": str(r_st["Fecha Asignacion"]).strip() if "Fecha Asignacion" in df_falta_status.columns and pd.notna(r_st["Fecha Asignacion"]) else "",
                "Fecha_Factura": str(r_st["Fecha Factura"]).strip() if "Fecha Factura" in df_falta_status.columns and pd.notna(r_st["Fecha Factura"]) else "",
                "Fecha_Despacho": str(r_st["Fecha Despacho"]).strip() if "Fecha Despacho" in df_falta_status.columns and pd.notna(r_st["Fecha Despacho"]) else "",
                "_prioridad_etapa": 2
            })

    df_previos_transito = pd.DataFrame(filas_previos_unificado)

    # ---------------- FILTROS DEL PERÍODO (COMPACTOS) ----------------
    df_pat_filtrado = df_pat.copy()
    if not df_pat.empty:
        col_patf1, col_patf2, col_patf3 = st.columns(3)
        with col_patf1:
            pat_anios = st.multiselect("📅 Año (Patentados):", sorted(df_pat["Año"].unique().tolist()), key="pat_anio")
        with col_patf2:
            pat_meses = st.multiselect(
                "📆 Mes (Patentados):",
                options=sorted(df_pat["Mes"].unique().tolist()),
                format_func=lambda m: NOMBRES_MESES.get(m, m),
                key="pat_mes"
            )
        with col_patf3:
            pat_marcas = st.multiselect("🚘 Marca (Patentados):", sorted(df_pat["Marca"].unique().tolist()), key="pat_marca")

        if pat_anios:
            df_pat_filtrado = df_pat_filtrado[df_pat_filtrado["Año"].isin(pat_anios)]
        if pat_meses:
            df_pat_filtrado = df_pat_filtrado[df_pat_filtrado["Mes"].isin(pat_meses)]
        if pat_marcas:
            df_pat_filtrado = df_pat_filtrado[df_pat_filtrado["Marca"].isin(pat_marcas)]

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

    cant_sf_pat = len(df_stock_fisico[df_stock_fisico["_prioridad_sit"].isin([1, 2])]) if not df_stock_fisico.empty else 0
    cant_sf_sin_pat = len(df_stock_fisico) - cant_sf_pat if not df_stock_fisico.empty else 0
    total_pendientes = len(df_falta_planning) + len(df_falta_status)

    pk1, pk2, pk3, pk4 = st.columns(4)
    pk1.metric("🚗 Patentados (Período)", total_pat)
    if meta_pat_periodo > 0:
        cumpl_pat = (total_pat / meta_pat_periodo) * 100
        pk2.metric("🎯 Objetivo Patentamientos", meta_pat_periodo, f"{cumpl_pat:.0f}% cumplido")
    else:
        pk2.metric("🎯 Objetivo Patentamientos", "Sin cargar")
    pk3.metric(
        "🏢 Stock Físico Concesionaria",
        len(df_stock_fisico),
        f"{cant_sf_pat} patentados | {cant_sf_sin_pat} sin patentar"
    )
    pk4.metric(
        "⏳ Pendiente de Patentar",
        total_pendientes,
        f"{len(df_falta_planning)} en Planning | {len(df_falta_status)} en Status"
    )

    if not df_inconsistencias.empty:
        with st.expander(f"⚠️ Control de carga: {len(df_inconsistencias)} fila(s) en Planning con patente o 'listo para entrega' sin fecha válida"):
            cols_inc = [c for c in ["Marca", "Cliente", "Patente", "Fecha de Patentamiento", "Estado Administrativo"] if c in df_inconsistencias.columns]
            st.dataframe(df_inconsistencias[cols_inc].fillna("").astype(str), use_container_width=True, hide_index=True)

    # ---------------- GRÁFICOS DE CUMPLIMIENTO (IGUAL QUE PEDIDOS) ----------------
    if not df_pat_filtrado.empty:
        col_patg1, col_patg2 = st.columns([3, 2])

        with col_patg1:
            titulo_pat = (
                "### 🏢 Patentamientos: Cumplimiento vs. Meta"
                if st.session_state.get("pat_obj", True)
                else "### 🏢 Patentamientos Realizados"
            )
            st.markdown(titulo_pat)
            mostrar_obj_pat = st.toggle("🎯 Mostrar Objetivos / Metas", value=True, key="pat_obj")

            df_pat_marca = df_pat_filtrado[df_pat_filtrado["Marca"].isin(["PEUGEOT", "CITROËN"])].groupby(["Mes_Patentamiento", "Marca"]).size().reset_index(name="Cantidad")
            if not df_pat_marca.empty:
                fig_pat_marca = grafico_cumplimiento_marca(df_pat_marca, "Mes_Patentamiento", df_objetivos_pat, mostrar_obj_pat)
                st.plotly_chart(fig_pat_marca, use_container_width=True, key=f"chart_pat_{mostrar_obj_pat}")
            else:
                st.info("No hay registros de Peugeot o Citroën para el filtro seleccionado.")

        with col_patg2:
            st.markdown("### 🌐 Patentamientos por Canal")
            df_pat_canal = df_pat_filtrado.groupby(["Canal_Limpio", "Marca"]).size().reset_index(name="Cantidad")
            if not df_pat_canal.empty:
                totales_pat_canal = df_pat_canal.groupby("Canal_Limpio")["Cantidad"].sum().reset_index(name="Total")
                total_general_pat_canales = totales_pat_canal["Total"].sum()
                totales_pat_canal["Pct"] = (totales_pat_canal["Total"] / total_general_pat_canales * 100) if total_general_pat_canales > 0 else 0
                totales_pat_canal = totales_pat_canal.sort_values(by="Total", ascending=True)
                orden_pat_canales = totales_pat_canal["Canal_Limpio"].tolist()

                fig_pat_canal = px.bar(
                    df_pat_canal, x="Cantidad", y="Canal_Limpio", color="Marca",
                    orientation="h", text="Cantidad",
                    category_orders={"Canal_Limpio": orden_pat_canales},
                    color_discrete_map={"PEUGEOT": "#2E86C1", "CITROËN": "#E74C3C", "SIN MARCA": "#7F8C8D"},
                    labels={"Cantidad": "Unidades Patentadas", "Canal_Limpio": ""}
                )
                fig_pat_canal.update_traces(textposition="inside", textfont=dict(color="white", weight="bold"))

                # Etiqueta externa con total y porcentaje del canal
                fig_pat_canal.add_trace(go.Scatter(
                    x=totales_pat_canal["Total"],
                    y=totales_pat_canal["Canal_Limpio"],
                    mode="text",
                    text=totales_pat_canal.apply(lambda r: f"  {int(r['Total'])} ({r['Pct']:.1f}%)", axis=1),
                    textposition="middle right",
                    textfont=dict(color="black", size=12, weight="bold"),
                    showlegend=False,
                    hoverinfo="skip"
                ))

                max_x_pat = totales_pat_canal["Total"].max()
                fig_pat_canal.update_layout(
                    barmode="stack",
                    margin=dict(t=45, r=20),
                    xaxis=dict(range=[0, max_x_pat * 1.28]),
                    legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="right", x=1, title="")
                )
                st.plotly_chart(fig_pat_canal, use_container_width=True, key="chart_pat_canal")

    st.divider()

    # ==========================================================================
    # SELECTOR HORIZONTAL DE 3 VISTAS (SIN DUPLICADOS)
    # ==========================================================================
    etiquetas_vista_pat = {
        "detalle": f"📋 Detalle Patentados ({len(df_pat_filtrado)})",
        "stock": f"🏢 Stock Físico ({len(df_stock_fisico)})",
        "previos": f"🏭 Previos / En Tránsito ({len(df_previos_transito)})",
    }
    vista_pat = st.radio(
        "Seleccionar vista:",
        options=["detalle", "stock", "previos"],
        format_func=lambda k: etiquetas_vista_pat[k],
        horizontal=True,
        label_visibility="collapsed",
        key="pat_vista_detalle"
    )

    # ---------------- VISTA 1: DETALLE PATENTADOS ----------------
    if vista_pat == "detalle":
        if not df_pat_filtrado.empty:
            col_dp1, col_dp2 = st.columns([1.5, 1.5])
            with col_dp1:
                busq_pat = st.text_input("🔎 Buscar Cliente, Patente o Chasis:", placeholder="Ej: Flores, AI681...", key="busq_pat")
            with col_dp2:
                canales_pat_disp = sorted(df_pat_filtrado["Canal_Limpio"].unique().tolist())
                canales_pat_sel = st.multiselect("Filtrar por Canal de Venta:", canales_pat_disp, key="pat_canal_tabla")

            df_tabla_pat = df_pat_filtrado.copy()
            if canales_pat_sel:
                df_tabla_pat = df_tabla_pat[df_tabla_pat["Canal_Limpio"].isin(canales_pat_sel)]
            df_tabla_pat = filtrar_busqueda_texto(df_tabla_pat, busq_pat, ["Cliente", "Patente", "Chasis", "Modelo"])

            cols_pat_deseadas = [
                "Marca", "Canal_Limpio", "Fecha de Patentamiento", "Patente",
                "Cliente", "Modelo", "Chasis", "Vendedor", "Estado Administrativo", "Ubicación"
            ]
            cols_pat_finales = [c for c in cols_pat_deseadas if c in df_tabla_pat.columns]
            df_pat_render = df_tabla_pat.sort_values(by="Fecha_Pat_Real", ascending=False)[cols_pat_finales].reset_index(drop=True).fillna("").astype(str)
            st.dataframe(df_pat_render, use_container_width=True, hide_index=True, height=360)
        else:
            st.info("No hay unidades patentadas para el período seleccionado.")

    # ---------------- VISTA 2: STOCK FÍSICO INTERACTIVO ----------------
    elif vista_pat == "stock":
        if not df_stock_fisico.empty:
            sf_peu = len(df_stock_fisico[df_stock_fisico["Marca"] == "PEUGEOT"])
            sf_cit = len(df_stock_fisico[df_stock_fisico["Marca"] == "CITROËN"])

            st.markdown(f"**Total en Concesionaria:** {len(df_stock_fisico)} unidades  —  🔵 Peugeot: **{sf_peu}** | 🔴 Citroën: **{sf_cit}**")

            col_sf0, col_sf1, col_sf2, col_sf3, col_sf4, col_sf5 = st.columns([1.3, 0.9, 1.2, 0.9, 1.0, 1.0])
            with col_sf0:
                busq_sf = st.text_input("🔎 Buscar Cliente, Patente o VIN:", placeholder="Ej: Quispe, AI681...", key="busq_sf")
            with col_sf1:
                anios_sf_disp = sorted(df_stock_fisico["Anio_Ingreso"].unique().tolist(), reverse=True)
                sf_anio_sel = st.multiselect("📅 Año Ingreso:", anios_sf_disp, key="sf_anio")
            with col_sf2:
                sf_sit_sel = st.multiselect("Situación:", sorted(df_stock_fisico["Situacion"].unique().tolist()), key="sf_sit")
            with col_sf3:
                sf_marca_sel = st.multiselect("Marca:", sorted(df_stock_fisico["Marca"].unique().tolist()), key="sf_marca")
            with col_sf4:
                sf_canal_sel = st.multiselect("Canal:", sorted(df_stock_fisico["Canal"].unique().tolist()), key="sf_canal")
            with col_sf5:
                sf_ubi_sel = st.multiselect("Ubicación:", sorted(df_stock_fisico["Ubicacion"].unique().tolist()), key="sf_ubi")

            df_sf_base = df_stock_fisico.copy()
            if sf_anio_sel:
                df_sf_base = df_sf_base[df_sf_base["Anio_Ingreso"].isin(sf_anio_sel)]
            if sf_sit_sel:
                df_sf_base = df_sf_base[df_sf_base["Situacion"].isin(sf_sit_sel)]
            if sf_marca_sel:
                df_sf_base = df_sf_base[df_sf_base["Marca"].isin(sf_marca_sel)]
            if sf_canal_sel:
                df_sf_base = df_sf_base[df_sf_base["Canal"].isin(sf_canal_sel)]
            if sf_ubi_sel:
                df_sf_base = df_sf_base[df_sf_base["Ubicacion"].isin(sf_ubi_sel)]
            df_sf_base = filtrar_busqueda_texto(df_sf_base, busq_sf, ["Cliente", "Patente", "VIN_Chasis", "Modelo"])

            col_graf_sf, col_tab_sf = st.columns([1.15, 1.85])
            cat_seleccionada_sf = None
            col_eje_sf = "Ubicacion"

            with col_graf_sf:
                modo_graf_sf = st.radio(
                    "Agrupar gráfico por:",
                    options=["Ubicación", "Situación", "Año Ingreso"],
                    horizontal=True,
                    key="modo_graf_sf"
                )
                mapa_eje = {"Ubicación": "Ubicacion", "Situación": "Situacion", "Año Ingreso": "Anio_Ingreso"}
                col_eje_sf = mapa_eje[modo_graf_sf]
                fig_sf = grafico_barras_interactivo(
                    df_sf_base,
                    col_eje_sf,
                    f"Stock por {modo_graf_sf} (clic para filtrar)",
                    ordenar_por_categoria=(modo_graf_sf == "Año Ingreso")
                )
                if fig_sf:
                    sel_sf = st.plotly_chart(fig_sf, use_container_width=True, on_select="rerun", key="chart_sf")
                    if sel_sf and sel_sf.get("selection") and sel_sf["selection"].get("points"):
                        cat_seleccionada_sf = str(sel_sf["selection"]["points"][0].get("y"))

            df_sf_tabla = df_sf_base.copy()
            if cat_seleccionada_sf:
                df_sf_tabla = df_sf_tabla[df_sf_tabla[col_eje_sf].astype(str) == cat_seleccionada_sf]

            df_sf_tabla = df_sf_tabla.sort_values(
                by=["_prioridad_sit", "_orden_fecha"], ascending=[True, True]
            ).reset_index(drop=True)

            with col_tab_sf:
                # Avisos de entregas de patentados en stock justo arriba de la tabla
                df_pat_stock_vis = df_sf_tabla[df_sf_tabla["_prioridad_sit"] == 1]
                if len(df_pat_stock_vis) > 0:
                    cant_vencidas = len(df_pat_stock_vis[df_pat_stock_vis["_codigo_conf_entrega"] == "vencida"])
                    cant_confirmadas = len(df_pat_stock_vis[df_pat_stock_vis["_codigo_conf_entrega"] == "confirmada"])
                    cant_hoy = len(df_pat_stock_vis[df_pat_stock_vis["_es_entrega_hoy"]])
                    cant_sin_conf = len(df_pat_stock_vis[df_pat_stock_vis["_codigo_conf_entrega"] == "sin_confirmar"])

                    detalle_hoy = f" ({cant_hoy} para hoy)" if cant_hoy > 0 else ""
                    st.info(
                        f"📅 **Entregas de patentados ({len(df_pat_stock_vis)}):** "
                        f"**{cant_confirmadas}** con fecha confirmada{detalle_hoy}  |  "
                        f"**{cant_sin_conf}** pendientes de confirmar fecha."
                    )
                    if cant_vencidas > 0:
                        st.error(
                            f"🚨 **Atención:** Hay **{cant_vencidas}** unidad(es) patentada(s) "
                            f"con fecha de entrega vencida que siguen en stock."
                        )

                if cat_seleccionada_sf:
                    st.info(f"🔎 Filtrando por **{modo_graf_sf}: {cat_seleccionada_sf}** ({len(df_sf_tabla)} unidades) — tocá de nuevo la barra para quitar el filtro.")
                else:
                    st.caption("💡 Tocá una barra del gráfico para filtrar la lista, o seleccioná una fila para ver su ficha completa.")

                cols_sf_mostrar = [
                    "Situacion", "Estado_Entrega_Conf", "Fecha_Confirmacion_Entrega",
                    "Anio_Ingreso", "Dias_Stock", "Marca", "Canal", "Patente",
                    "Fecha_Patentamiento", "Fecha_Arribo", "Cliente", "Modelo", "VIN_Chasis",
                    "Estado", "Estado_Administrativo", "Ubicacion", "Detalles", "Vendedor"
                ]
                cols_sf_finales = [c for c in cols_sf_mostrar if c in df_sf_tabla.columns]
                df_sf_render = df_sf_tabla[cols_sf_finales].fillna("").astype(str)

                evento_fila = st.dataframe(
                    df_sf_render,
                    use_container_width=True,
                    hide_index=True,
                    height=350,
                    on_select="rerun",
                    selection_mode="single-row",
                    key="tabla_sf_interactiva",
                    column_config={
                        "Situacion": st.column_config.TextColumn("Situación"),
                        "Estado_Entrega_Conf": st.column_config.TextColumn("Estado Entrega"),
                        "Fecha_Confirmacion_Entrega": st.column_config.TextColumn("Fecha Conf. Entrega"),
                        "Anio_Ingreso": st.column_config.TextColumn("Año"),
                        "Dias_Stock": st.column_config.TextColumn("Días Stock"),
                        "Fecha_Patentamiento": st.column_config.TextColumn("Fecha Pat."),
                        "Fecha_Arribo": st.column_config.TextColumn("Arribo"),
                        "VIN_Chasis": st.column_config.TextColumn("VIN / Chasis"),
                        "Estado_Administrativo": st.column_config.TextColumn("Estado Adm."),
                        "Ubicacion": st.column_config.TextColumn("Ubicación"),
                    }
                )

            # Ficha interactiva con línea de tiempo si se selecciona una fila
            filas_sel = evento_fila.selection.rows if evento_fila and hasattr(evento_fila, "selection") else []
            if filas_sel:
                idx_sel = filas_sel[0]
                if idx_sel < len(df_sf_tabla):
                    mostrar_ficha_unidad(df_sf_tabla.iloc[idx_sel])
        else:
            st.success("✅ No hay unidades físicas pendientes de entrega en la concesionaria.")

    # ---------------- VISTA 3: PREVIOS / EN TRÁNSITO (PAPELES SIN AUTO + STATUS) ----------------
    elif vista_pat == "previos":
        if not df_previos_transito.empty:
            pr_peu = len(df_previos_transito[df_previos_transito["Marca"] == "PEUGEOT"])
            pr_cit = len(df_previos_transito[df_previos_transito["Marca"] == "CITROËN"])
            pr_papeles = len(df_previos_transito[df_previos_transito["_prioridad_etapa"] == 1])
            pr_status = len(df_previos_transito[df_previos_transito["_prioridad_etapa"] == 2])

            st.markdown(
                f"**Total Previos / En Tránsito:** {len(df_previos_transito)} unidades  —  "
                f"🔵 Peugeot: **{pr_peu}** | 🔴 Citroën: **{pr_cit}**  "
                f"*(📄 Papeles sin arribo: {pr_papeles} | 🏭 En fábrica/tránsito: {pr_status})*"
            )

            col_pr0, col_pr1, col_pr2, col_pr3 = st.columns([1.5, 1.3, 1.1, 1.2])
            with col_pr0:
                busq_pr = st.text_input("🔎 Buscar Cliente o VIN:", placeholder="Ej: Alejo, 935C...", key="busq_pr")
            with col_pr1:
                pr_etapa_sel = st.multiselect("Etapa:", sorted(df_previos_transito["Etapa"].unique().tolist()), key="pr_etapa")
            with col_pr2:
                pr_marca_sel = st.multiselect("Marca:", sorted(df_previos_transito["Marca"].unique().tolist()), key="pr_marca")
            with col_pr3:
                pr_canal_sel = st.multiselect("Canal:", sorted(df_previos_transito["Canal"].unique().tolist()), key="pr_canal")

            df_pr_base = df_previos_transito.copy()
            if pr_etapa_sel:
                df_pr_base = df_pr_base[df_pr_base["Etapa"].isin(pr_etapa_sel)]
            if pr_marca_sel:
                df_pr_base = df_pr_base[df_pr_base["Marca"].isin(pr_marca_sel)]
            if pr_canal_sel:
                df_pr_base = df_pr_base[df_pr_base["Canal"].isin(pr_canal_sel)]
            df_pr_base = filtrar_busqueda_texto(df_pr_base, busq_pr, ["Cliente", "VIN", "Modelo"])

            col_graf_pr, col_tab_pr = st.columns([1.1, 1.9])
            etapa_clic_pr = None

            with col_graf_pr:
                fig_pr = grafico_barras_interactivo(df_pr_base, "Etapa", "Unidades por Etapa (clic para filtrar)")
                if fig_pr:
                    sel_pr = st.plotly_chart(fig_pr, use_container_width=True, on_select="rerun", key="chart_pr")
                    if sel_pr and sel_pr.get("selection") and sel_pr["selection"].get("points"):
                        etapa_clic_pr = sel_pr["selection"]["points"][0].get("y")

            df_pr_tabla = df_pr_base.copy()
            if etapa_clic_pr:
                df_pr_tabla = df_pr_tabla[df_pr_tabla["Etapa"] == etapa_clic_pr]

            df_pr_tabla = df_pr_tabla.sort_values(by=["_prioridad_etapa", "Cliente"], ascending=[True, True]).reset_index(drop=True)

            with col_tab_pr:
                if etapa_clic_pr:
                    st.info(f"🔎 Filtrando por **{etapa_clic_pr}** ({len(df_pr_tabla)} unidades) — tocá de nuevo la barra para quitar el filtro.")
                else:
                    st.caption("💡 Tocá una barra para aislar las carpetas con papeles sin arribo físico o las unidades en fábrica/tránsito.")

                cols_pr_mostrar = [
                    "Etapa", "Marca", "Canal", "Estado", "VIN",
                    "Cliente", "Modelo", "Color",
                    "Fecha_Asignacion", "Fecha_Factura", "Fecha_Despacho"
                ]
                cols_pr_finales = [c for c in cols_pr_mostrar if c in df_pr_tabla.columns]
                df_pr_render = df_pr_tabla[cols_pr_finales].fillna("").astype(str)
                st.dataframe(
                    df_pr_render,
                    use_container_width=True,
                    hide_index=True,
                    height=350,
                    column_config={
                        "Fecha_Asignacion": st.column_config.TextColumn("Fecha Asignación"),
                        "Fecha_Factura": st.column_config.TextColumn("Fecha Factura"),
                        "Fecha_Despacho": st.column_config.TextColumn("Fecha Despacho"),
                    }
                )
        else:
            st.success("✅ No hay unidades previas al arribo pendientes en Planning o Status.")
