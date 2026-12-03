import os
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# Configuración de la página
st.set_page_config(page_title="Suscripciones Autociel", layout="wide")

# URLs de exportación directa a CSV
URL_DATOS = "https://docs.google.com/spreadsheets/d/1Juea0cEn3t7Emdtx0HexD7IpemaPNkHi2XoBTJ2mexc/export?format=csv&gid=2059629715"
URL_OBJETIVOS = "https://docs.google.com/spreadsheets/d/1Juea0cEn3t7Emdtx0HexD7IpemaPNkHi2XoBTJ2mexc/export?format=csv&gid=1392546647"

@st.cache_data(ttl=60)
def cargar_datos(url):
    df = pd.read_csv(url)
    df.columns = df.columns.str.strip()
    return df

@st.cache_data(ttl=60)
def cargar_objetivos(url):
    try:
        df_obj = pd.read_csv(url, header=None)
        
        fila_header = df_obj[df_obj.apply(lambda x: x.astype(str).str.contains('AÑO', case=False).any(), axis=1)].index[0]
        
        df_obj.columns = df_obj.iloc[fila_header].astype(str).str.strip().str.upper()
        df_obj = df_obj.iloc[fila_header + 1:].copy()
        
        cols_marcas = [c for c in df_obj.columns if "PEUGEOT" in str(c) or "CITR" in str(c)]
        cols = ["AÑO", "MES"] + cols_marcas
        df_obj = df_obj[cols].copy()
        
        meses_map = {
            "enero": "01", "febrero": "02", "marzo": "03", "abril": "04",
            "mayo": "05", "junio": "06", "julio": "07", "agosto": "08",
            "septiembre": "09", "setiembre": "09", "octubre": "10",
            "noviembre": "11", "diciembre": "12"
        }

        def normalizar_mes(val):
            s = str(val).strip().lower()
            if s in meses_map:
                return meses_map[s]
            num = pd.to_numeric(s, errors="coerce")
            if pd.notna(num):
                return str(int(num)).zfill(2)
            return None

        df_obj["AÑO"] = pd.to_numeric(df_obj["AÑO"], errors="coerce")
        df_obj["MES"] = df_obj["MES"].apply(normalizar_mes)
        df_obj = df_obj.dropna(subset=["AÑO", "MES"])
        
        df_obj["AÑO"] = df_obj["AÑO"].astype(int).astype(str)
        df_obj["Mes_Ingreso"] = df_obj["AÑO"] + "-" + df_obj["MES"]
        
        df_obj = df_obj.melt(id_vars=["Mes_Ingreso"], value_vars=cols_marcas, 
                             var_name="Marca", value_name="Objetivo")
        
        df_obj["Marca"] = df_obj["Marca"].astype(str).str.upper().str.strip()
        df_obj["Marca"] = df_obj["Marca"].replace({"CITRÖEN": "CITROËN", "CITROEN": "CITROËN"})
        
        df_obj["Objetivo"] = pd.to_numeric(df_obj["Objetivo"], errors="coerce").fillna(0)
        
        return df_obj, ""
    except Exception as e:
        return pd.DataFrame(columns=["Mes_Ingreso", "Marca", "Objetivo"]), str(e)

# Encabezado con Título y Logo
col_titulo, col_logo = st.columns([2, 1])

with col_titulo:
    st.title("📊 Tablero de Suscripciones")

with col_logo:
    if os.path.exists("Logo de Autociel.jpeg"):
        st.image("Logo de Autociel.jpeg", width=430)

st.divider()

# Cargamos los datos
try:
    df = cargar_datos(URL_DATOS)
    df_objetivos, error_obj = cargar_objetivos(URL_OBJETIVOS)
    
    # ---------------- LIMPIEZA Y TRANSFORMACIÓN ----------------
    df["Marca"] = df["Marca"].astype(str).str.upper().str.strip()
    df["Marca"] = df["Marca"].replace({"CITROEN": "CITROËN"})
    
    df = df[df["ESTADO"].astype(str).str.lower().str.strip().isin(["aceptado", "aceptada"])]
    
    df = df[df["Fecha  de Ingreso en CISA"].notna()]
    filtro_textos_invalidos = ["pendiente", "renunciado", "none", "nan", ""]
    df = df[~df["Fecha  de Ingreso en CISA"].astype(str).str.lower().str.strip().isin(filtro_textos_invalidos)]
    
    df["fecha_limpia"] = df["Fecha  de Ingreso en CISA"].astype(str).str.lower().str.strip()
    meses = {
        "ene": "01", "feb": "02", "mar": "03", "abr": "04", 
        "may": "05", "jun": "06", "jul": "07", "ago": "08", 
        "sep": "09", "oct": "10", "nov": "11", "dic": "12"
    }
    for letra, num in meses.items():
        df["fecha_limpia"] = df["fecha_limpia"].str.replace(letra, num, regex=False)
        
    df["Fecha_Real"] = pd.to_datetime(df["fecha_limpia"], errors="coerce", dayfirst=True)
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
    df["Vendedor_Limpio"] = df["Vendedor"].astype(str).str.upper().str.strip()
    df["Vendedor_Limpio"] = df["Vendedor_Limpio"].replace(reemplazos_vendedores)
    
    # -------------------------------------------------------------------------------

    if not df.empty:
        if error_obj:
            st.warning(f"⚠️ No se pudieron cargar los objetivos. Error detectado: {error_obj}")
            
        st.subheader("🔍 Filtros Globales")
        col_filtro1, col_filtro2 = st.columns(2)
        
        with col_filtro1:
            años_disponibles = sorted(df["Año"].unique().tolist())
            años_sel = st.multiselect("📅 Seleccionar Año (dejá en blanco para todos):", años_disponibles)
            
        nombres_meses = {
            "01": "Enero", "02": "Febrero", "03": "Marzo", "04": "Abril",
            "05": "Mayo", "06": "Junio", "07": "Julio", "08": "Agosto",
            "09": "Septiembre", "10": "Octubre", "11": "Noviembre", "12": "Diciembre"
        }

        with col_filtro2:
            meses_disponibles = sorted(df["Mes"].unique().tolist())
            meses_sel = st.multiselect(
                "📆 Seleccionar Mes (dejá en blanco para todos):",
                options=meses_disponibles,
                format_func=lambda m: nombres_meses.get(m, m)
            )

        df_filtrado = df.copy()
        if años_sel:
            df_filtrado = df_filtrado[df_filtrado["Año"].isin(años_sel)]
        if meses_sel:
            df_filtrado = df_filtrado[df_filtrado["Mes"].isin(meses_sel)]
            
        st.success(f"✅ Mostrando {len(df_filtrado)} operaciones aprobadas en el período seleccionado.")
        st.divider()
        
        vendedor_seleccionado = None
        
        if not df_filtrado.empty:
            
            col_graf1, col_graf2 = st.columns(2)
            
            with col_graf1:
                st.markdown("### 🏢 Cumplimiento vs Meta")
                mostrar_objetivos = st.toggle("🎯 Mostrar Objetivos / Metas", value=True)
                
                df_marca = df_filtrado.groupby(["Mes_Ingreso", "Marca"]).size().reset_index(name="Cantidad")
                
                # Definimos los colores por marca
                color_peugeot_solido = "rgba(46, 134, 193, 1)"      
                color_peugeot_claro = "rgba(46, 134, 193, 0.25)"    
                color_citroen_solido = "rgba(231, 76, 60, 1)"       
                color_citroen_claro = "rgba(231, 76, 60, 0.25)"     

                df_marca["Color_Base"] = df_marca["Marca"].map({"PEUGEOT": color_peugeot_solido, "CITROËN": color_citroen_solido})
                df_marca["Color_Faltante"] = df_marca["Marca"].map({"PEUGEOT": color_peugeot_claro, "CITROËN": color_citroen_claro})

                fig_marca = go.Figure()
                eje_x_agrupado = [df_marca["Mes_Ingreso"], df_marca["Marca"]]

                if mostrar_objetivos:
                    if not df_objetivos.empty:
                        df_marca = df_marca.merge(df_objetivos, on=["Mes_Ingreso", "Marca"], how="left")
                        df_marca["Objetivo"] = df_marca["Objetivo"].fillna(0)
                    else:
                        df_marca["Objetivo"] = 0
                    
                    # LÓGICA DE APILADO (Base, Faltante, Excedente)
                    df_marca["Base"] = df_marca.apply(lambda row: min(row["Cantidad"], row["Objetivo"]) if row["Objetivo"] > 0 else row["Cantidad"], axis=1)
                    df_marca["Faltante"] = df_marca.apply(lambda row: max(0, row["Objetivo"] - row["Cantidad"]) if row["Objetivo"] > 0 else 0, axis=1)
                    df_marca["Excedente"] = df_marca.apply(lambda row: max(0, row["Cantidad"] - row["Objetivo"]) if row["Objetivo"] > 0 else 0, axis=1)

                    # Generar etiqueta combinada: Cantidad (Porcentaje%)
                    def generar_etiqueta(row):
                        if row["Cantidad"] == 0:
                            return ""
                        if row["Objetivo"] > 0:
                            pct = (row["Cantidad"] / row["Objetivo"]) * 100
                            return f"{int(row['Cantidad'])} ({pct:.0f}%)"
                        else:
                            return str(int(row["Cantidad"]))
                            
                    df_marca["Etiqueta_Principal"] = df_marca.apply(generar_etiqueta, axis=1)

                    # 1. Barra Sólida (Base Ejecutada)
                    fig_marca.add_trace(go.Bar(
                        x=eje_x_agrupado,
                        y=df_marca["Base"],
                        name="Realizado",
                        marker_color=df_marca["Color_Base"],
                        text=df_marca["Etiqueta_Principal"],
                        textposition="inside", 
                        insidetextanchor="middle", 
                        insidetextfont=dict(color="white", size=13, weight="bold"),
                        showlegend=False,
                        hoverinfo="y+name"
                    ))

                    # 2. Barra Clara (Faltante para llegar a la meta)
                    fig_marca.add_trace(go.Bar(
                        x=eje_x_agrupado,
                        y=df_marca["Faltante"],
                        name="Faltante",
                        marker_color=df_marca["Color_Faltante"],
                        marker_line=dict(color=df_marca["Color_Base"], width=1.5),
                        text=[""] * len(df_marca),
                        textposition="inside",
                        showlegend=False,
                        hoverinfo="y+name"
                    ))

                    # 3. Barra Sólida (Sobre Ejecución)
                    fig_marca.add_trace(go.Bar(
                        x=eje_x_agrupado,
                        y=df_marca["Excedente"],
                        name="Sobre Ejecución",
                        marker_color=df_marca["Color_Base"],
                        text=[""] * len(df_marca), 
                        showlegend=False,
                        hoverinfo="y+name"
                    ))

                    # 4. Línea negra horizontal para la Meta (con tamaño dinámico)
                    df_obj_validos = df_marca[df_marca["Objetivo"] > 0]
                    if not df_obj_validos.empty:
                        meses_mostrados = df_marca["Mes_Ingreso"].nunique()
                        if meses_mostrados <= 3:
                            size_linea = 45
                        elif meses_mostrados <= 6:
                            size_linea = 28
                        elif meses_mostrados <= 9:
                            size_linea = 20
                        else:
                            size_linea = 15
                            
                        fig_marca.add_trace(go.Scatter(
                            x=[df_obj_validos["Mes_Ingreso"], df_obj_validos["Marca"]],
                            y=df_obj_validos["Objetivo"],
                            mode="markers", 
                            name="Objetivo",
                            marker=dict(symbol="line-ew", size=size_linea, line=dict(color="black", width=4)),
                            hoverinfo="skip",
                            showlegend=False
                        ))

                    # 5. Trazos falsos (Dummy traces) para leyenda limpia
                    fig_marca.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(128,128,128,1)", name="Realizado"))
                    fig_marca.add_trace(go.Bar(x=[None], y=[None], marker_color="rgba(128,128,128,0.25)", marker_line=dict(color="rgba(128,128,128,1)", width=1.5), name="Faltante a la Meta"))
                    fig_marca.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(symbol="line-ew", size=15, line=dict(color="black", width=3)), name="Objetivo"))

                    fig_marca.update_layout(
                        barmode="stack",
                        margin=dict(t=40),
                        legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="right", x=1, title=""),
                        xaxis=dict(title=""),
                        uniformtext_minsize=12,        
                        uniformtext_mode='show'        
                    )
                else:
                    # MODO SOLO REALES (Sin objetivos ni porcentajes)
                    fig_marca.add_trace(go.Bar(
                        x=eje_x_agrupado,
                        y=df_marca["Cantidad"],
                        name="Suscripciones",
                        marker_color=df_marca["Color_Base"],
                        text=df_marca["Cantidad"].astype(str),
                        textposition="auto",
                        insidetextanchor="middle",
                        insidetextfont=dict(color="white", size=13, weight="bold"),
                        outsidetextfont=dict(color="black", size=12, weight="bold"),
                        showlegend=False,
                        hoverinfo="y+name"
                    ))

                    fig_marca.update_layout(
                        margin=dict(t=40),
                        showlegend=False,
                        xaxis=dict(title="")
                    )
                
                st.plotly_chart(fig_marca, use_container_width=True)

            with col_graf2:
                st.markdown("### 🏆 Ranking de Ventas")
                df_ranking = df_filtrado.groupby("Vendedor_Limpio").size().reset_index(name="Cantidad")
                
                df_ranking = df_ranking.sort_values(by="Cantidad", ascending=True)
                df_ranking["Etiqueta_Barra"] = df_ranking["Vendedor_Limpio"] + " (" + df_ranking["Cantidad"].astype(str) + ")"

                fig_ranking = px.bar(
                    df_ranking, 
                    x="Cantidad", 
                    y="Vendedor_Limpio", 
                    orientation='h',
                    text="Etiqueta_Barra",
                    labels={"Cantidad": "Volumen Aprobado", "Vendedor_Limpio": ""},
                    color_discrete_sequence=["#27AE60"]
                )
                
                fig_ranking.update_traces(textposition='inside', insidetextanchor='middle', textfont=dict(color="white", size=14))
                fig_ranking.update_yaxes(showticklabels=False)
                fig_ranking.update_layout(
                    margin=dict(t=30),
                    clickmode='event+select'
                )
                
                seleccion = st.plotly_chart(fig_ranking, use_container_width=True, on_select="rerun")
                
                if seleccion and seleccion.get("selection") and seleccion["selection"].get("points"):
                    vendedor_seleccionado = seleccion["selection"]["points"][0]["y"]

        st.divider()

        # ---------------- TABLA DE DETALLES FINAL ----------------
        st.subheader("📋 Detalle de Operaciones")
        
        df_tabla = df_filtrado.copy()
        
        if vendedor_seleccionado:
            df_tabla = df_tabla[df_tabla["Vendedor_Limpio"] == vendedor_seleccionado]
            st.info(f"🔎 Filtrando tabla inferior por el vendedor seleccionado: **{vendedor_seleccionado}**. (Para ver todos, hacé clic en el espacio en blanco del gráfico de ranking).")
        
        columnas_deseadas = [
            "Marca", "Tipo de Solicitud", "Vendedor_Limpio", "FECHA CONFIRMACION CLIENTE", 
            "cliente", "localidad", "Fecha de TMK", "TMK", "Fecha  de Ingreso en CISA", "ESTADO"
        ]
        columnas_finales = [col for col in columnas_deseadas if col in df_tabla.columns]
        
        st.dataframe(df_tabla[columnas_finales].sort_values(by="Fecha  de Ingreso en CISA", ascending=False), use_container_width=True, hide_index=True)
        
    else:
        st.warning("Actualmente no hay registros en la base de datos que cumplan las condiciones estrictas (Aceptados y con fecha).")
        
except Exception as e:
    st.error(f"Error al cargar los datos: {e}")
