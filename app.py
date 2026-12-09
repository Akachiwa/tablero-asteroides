# Tablero: asteroides que pasan cerca de la Tierra
# Datos: NASA NeoWs (Near Earth Object Web Service) - https://api.nasa.gov
# Herramientas de Visualización · IDIA224 · Unidad III

from datetime import date, timedelta

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

# ---------------------------------------------------------------
# Configuración general
# ---------------------------------------------------------------
st.set_page_config(page_title="Asteroides cerca de la Tierra", page_icon="☄️", layout="wide")

# Paleta del curso
GRIS = "#B9C3D1"     # contexto
AZUL = "#1C4C9A"     # lo que se destaca
EXTRA = ["#E69F00", "#56B4E9", "#009E73", "#0072B2"]

URL_API = "https://api.nasa.gov/neo/rest/v1/feed"
DIAS_HISTORIAL = 56          # 8 semanas de datos
ORDEN_TAMANOS = ["Menos de 25 m", "25 a 100 m", "100 a 300 m", "Más de 300 m"]


class ErrorAPI(Exception):
    """Error al consultar la API, con un mensaje entendible para el usuario."""


# ---------------------------------------------------------------
# Consulta a la API (con caché)
# ---------------------------------------------------------------
@st.cache_data(ttl=6 * 60 * 60, show_spinner="Consultando la API de la NASA...")
def descargar_datos(token: str, inicio: date, fin: date) -> pd.DataFrame:
    """Descarga los acercamientos entre dos fechas.

    La API solo deja pedir 7 días por consulta, así que se pide por semanas
    y luego se juntan. Todo queda en caché por 6 horas para no gastar el límite.
    """
    registros = []
    actual = inicio
    while actual <= fin:
        fin_bloque = min(actual + timedelta(days=6), fin)
        params = {
            "start_date": actual.isoformat(),
            "end_date": fin_bloque.isoformat(),
            "api_key": token,
        }
        try:
            r = requests.get(URL_API, params=params, timeout=20)
        except requests.exceptions.Timeout:
            raise ErrorAPI("La API de la NASA tardó demasiado en responder. Intenta de nuevo en unos minutos.")
        except requests.exceptions.RequestException:
            raise ErrorAPI("No se pudo conectar con la API de la NASA. Revisa tu conexión a internet.")

        if r.status_code == 403:
            raise ErrorAPI("La NASA rechazó el token. Revisa que esté bien copiado en los Secrets.")
        if r.status_code == 429:
            raise ErrorAPI("Se agotó el límite de consultas por hora del token. Espera un rato y recarga.")
        if r.status_code != 200:
            raise ErrorAPI(f"La API respondió con un error (código {r.status_code}).")

        try:
            datos = r.json()
        except ValueError:
            raise ErrorAPI("La API devolvió una respuesta que no es JSON.")

        for dia, asteroides in datos.get("near_earth_objects", {}).items():
            for a in asteroides:
                for acerc in a.get("close_approach_data", []):
                    diam = a["estimated_diameter"]["meters"]
                    registros.append({
                        "id": a["id"],
                        "nombre": a["name"].strip("()"),
                        "fecha": acerc["close_approach_date"],
                        "magnitud_absoluta": a.get("absolute_magnitude_h"),
                        "diametro_m": (diam["estimated_diameter_min"] + diam["estimated_diameter_max"]) / 2,
                        "velocidad_kms": acerc["relative_velocity"]["kilometers_per_second"],
                        "distancia_lunar": acerc["miss_distance"]["lunar"],
                        "peligroso": a["is_potentially_hazardous_asteroid"],
                    })
        actual = fin_bloque + timedelta(days=1)

    return pd.DataFrame(registros)


def limpiar(df: pd.DataFrame) -> pd.DataFrame:
    """Tipos correctos, sin duplicados ni nulos, y categoría de tamaño."""
    if df.empty:
        return df
    df = df.copy()
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    for col in ["magnitud_absoluta", "diametro_m", "velocidad_kms", "distancia_lunar"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["fecha", "diametro_m", "velocidad_kms", "distancia_lunar"])
    df = df.drop_duplicates(subset=["id", "fecha"])
    df["tamano"] = pd.cut(
        df["diametro_m"],
        bins=[0, 25, 100, 300, np.inf],
        labels=ORDEN_TAMANOS,
        right=False,
    )
    df["estado"] = np.where(df["peligroso"], "Potencialmente peligroso", "No peligroso")
    return df.sort_values("fecha").reset_index(drop=True)


# ---------------------------------------------------------------
# Títulos con hallazgo (se calculan con lo que se está viendo)
# ---------------------------------------------------------------
def titulo_distribucion(d: pd.DataFrame) -> str:
    p25, p75 = d["velocidad_kms"].quantile([0.25, 0.75])
    maximo = d["velocidad_kms"].max()
    return (f"La mitad de los asteroides pasa entre {p25:.0f} y {p75:.0f} km/s; "
            f"el más rápido llegó a {maximo:.0f} km/s")


def titulo_comparacion(conteo: pd.Series) -> str:
    grupo = conteo.idxmax()
    pct = conteo.max() / conteo.sum() * 100
    return f"Dominan los asteroides de {grupo.lower()}: son el {pct:.0f}% de los que pasaron"


def titulo_relacion(d: pd.DataFrame) -> str:
    if len(d) < 3 or d["diametro_m"].nunique() < 2 or d["distancia_lunar"].nunique() < 2:
        return "Hay muy pocos asteroides para ver si el tamaño y la distancia se relacionan"
    rho = d["diametro_m"].rank().corr(d["distancia_lunar"].rank())
    if rho > 0.3:
        return f"Los asteroides grandes se detectan pasando más lejos; a los chicos solo se les ve de cerca (ρ = {rho:.2f})"
    if rho < -0.3:
        return f"Los asteroides más grandes tienden a pasar más cerca (ρ = {rho:.2f})"
    return f"El tamaño casi no tiene que ver con qué tan cerca pasa el asteroide (ρ = {rho:.2f})"


def titulo_evolucion(diario: pd.Series) -> str:
    dia_max = diario.idxmax()
    return (f"El {dia_max.day} de {MESES[dia_max.month - 1]} fue el día más movido: "
            f"{diario.max()} asteroides, contra {diario.mean():.0f} en un día normal")


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def estilo(fig: go.Figure, titulo: str, eje_x: str, eje_y: str, leyenda: bool = False) -> go.Figure:
    fig.update_layout(
        title=dict(text=titulo, font=dict(size=15)),
        xaxis_title=eje_x,
        yaxis_title=eje_y,
        showlegend=leyenda,
        plot_bgcolor="white",
        margin=dict(t=70, l=10, r=10, b=10),
        height=400,
    )
    fig.update_xaxes(showgrid=False, linecolor=GRIS)
    fig.update_yaxes(gridcolor="#EEF1F5", linecolor=GRIS)
    return fig


# ---------------------------------------------------------------
# 1) Token
# ---------------------------------------------------------------
try:
    TOKEN = st.secrets["mi_token"]
except Exception:
    TOKEN = None

st.title("☄️ Asteroides que pasan cerca de la Tierra")
st.caption("Datos del servicio NeoWs de la NASA. Una distancia lunar (DL) ≈ 384,400 km.")

if not TOKEN or TOKEN == "AQUI_VA_TU_TOKEN":
    st.error(
        "No se encontró el token de la NASA. En tu equipo agrégalo en `.streamlit/secrets.toml` "
        "y en Streamlit Cloud en la sección **Secrets**, con la línea: `mi_token = \"tu-token\"`."
    )
    st.stop()

# ---------------------------------------------------------------
# 2) Descarga y limpieza
# ---------------------------------------------------------------
hoy = date.today()
inicio_historial = hoy - timedelta(days=DIAS_HISTORIAL - 1)

try:
    datos = limpiar(descargar_datos(TOKEN, inicio_historial, hoy))
except ErrorAPI as e:
    st.error(str(e))
    st.stop()
except Exception:
    st.error("Algo salió mal al leer los datos de la API. Intenta recargar la página.")
    st.stop()

if datos.empty:
    st.warning("La API no devolvió asteroides para estas fechas.")
    st.stop()

# ---------------------------------------------------------------
# 3) Controles en la barra lateral
# ---------------------------------------------------------------
st.sidebar.header("Filtros")

fecha_min, fecha_max = datos["fecha"].min().date(), datos["fecha"].max().date()
rango = st.sidebar.date_input(
    "Rango de fechas",
    value=(fecha_max - timedelta(days=27), fecha_max),
    min_value=fecha_min,
    max_value=fecha_max,
    format="DD/MM/YYYY",
)

tamanos = st.sidebar.multiselect("Tamaño del asteroide", ORDEN_TAMANOS, default=ORDEN_TAMANOS)

estado = st.sidebar.radio(
    "Clasificación de la NASA",
    ["Todos", "Solo potencialmente peligrosos", "Solo no peligrosos"],
)

dist_max_total = float(np.ceil(datos["distancia_lunar"].max()))
dist_max = st.sidebar.slider(
    "Distancia máxima de paso (distancias lunares)",
    min_value=1.0,
    max_value=dist_max_total,
    value=dist_max_total,
    step=1.0,
)

st.sidebar.caption(f"Historial disponible: {fecha_min:%d/%m/%Y} a {fecha_max:%d/%m/%Y}")

# El date_input regresa una sola fecha mientras el usuario está eligiendo
if not isinstance(rango, (list, tuple)) or len(rango) != 2:
    st.info("Elige la fecha final del rango en la barra lateral.")
    st.stop()

desde, hasta = rango
filtro = (
    (datos["fecha"].dt.date >= desde)
    & (datos["fecha"].dt.date <= hasta)
    & (datos["tamano"].isin(tamanos))
    & (datos["distancia_lunar"] <= dist_max)
)
if estado == "Solo potencialmente peligrosos":
    filtro &= datos["peligroso"]
elif estado == "Solo no peligrosos":
    filtro &= ~datos["peligroso"]

df = datos[filtro]

if df.empty:
    st.warning("No hay asteroides con esos filtros. Prueba con otro rango de fechas o con más tamaños.")
    st.stop()

# ---------------------------------------------------------------
# 4) Indicadores
# ---------------------------------------------------------------
dias = (hasta - desde).days + 1
mas_cercano = df.loc[df["distancia_lunar"].idxmin()]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Asteroides en el periodo", f"{len(df):,}", help=f"En {dias} días")
c2.metric("Potencialmente peligrosos", f"{df['peligroso'].mean() * 100:.1f}%",
          help="Según la clasificación de la NASA")
c3.metric("Velocidad promedio", f"{df['velocidad_kms'].mean():.1f} km/s")
c4.metric("Paso más cercano", f"{mas_cercano['distancia_lunar']:.2f} DL",
          help=f"Asteroide {mas_cercano['nombre']}, el {mas_cercano['fecha']:%d/%m/%Y}")

st.divider()

# ---------------------------------------------------------------
# 5) Gráficas
# ---------------------------------------------------------------
col_a, col_b = st.columns(2)

# Distribución: velocidades
with col_a:
    fig = px.histogram(df, x="velocidad_kms", nbins=30, color_discrete_sequence=[GRIS])
    fig.add_vline(x=df["velocidad_kms"].median(), line_color=AZUL, line_width=2,
                  annotation_text=f"Mediana {df['velocidad_kms'].median():.1f} km/s",
                  annotation_font_color=AZUL)
    fig.update_traces(marker_line_color="white", marker_line_width=1)
    st.plotly_chart(estilo(fig, titulo_distribucion(df), "Velocidad relativa (km/s)",
                           "Número de asteroides"))

# Comparación: cuántos hay de cada tamaño
with col_b:
    conteo = df["tamano"].value_counts().reindex(ORDEN_TAMANOS).dropna()
    conteo = conteo[conteo > 0]
    colores = [AZUL if g == conteo.idxmax() else GRIS for g in conteo.index]
    fig = go.Figure(go.Bar(x=conteo.index.astype(str), y=conteo.values, marker_color=colores,
                           text=conteo.values.astype(int), textposition="outside"))
    st.plotly_chart(estilo(fig, titulo_comparacion(conteo), "Diámetro estimado (m)",
                           "Número de asteroides"))

col_c, col_d = st.columns(2)

# Relación: tamaño contra distancia de paso
with col_c:
    fig = px.scatter(
        df, x="diametro_m", y="distancia_lunar", color="estado", log_x=True,
        color_discrete_map={"No peligroso": GRIS, "Potencialmente peligroso": AZUL},
        hover_name="nombre",
        labels={"estado": "", "diametro_m": "Diámetro (m)", "distancia_lunar": "Distancia (DL)"},
    )
    fig.update_traces(marker=dict(size=7, opacity=0.8))
    fig = estilo(fig, titulo_relacion(df), "Diámetro estimado (m, escala logarítmica)",
                 "Distancia de paso (distancias lunares)", leyenda=df["estado"].nunique() > 1)
    fig.update_layout(legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom"))
    st.plotly_chart(fig)

# Evolución: acercamientos por día
with col_d:
    diario = (df.groupby(df["fecha"].dt.normalize()).size()
              .reindex(pd.date_range(desde, hasta), fill_value=0))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=diario.index, y=diario.values, mode="lines",
                             line=dict(color=AZUL, width=2)))
    fig.add_hline(y=diario.mean(), line_dash="dash", line_color=GRIS,
                  annotation_text=f"Promedio {diario.mean():.1f}", annotation_font_color="#6B7685")
    fig.add_trace(go.Scatter(x=[diario.idxmax()], y=[diario.max()], mode="markers",
                             marker=dict(color=AZUL, size=10)))
    st.plotly_chart(estilo(fig, titulo_evolucion(diario), "Fecha de acercamiento",
                           "Asteroides por día"))

with st.expander("Ver los datos filtrados"):
    st.dataframe(
        df[["fecha", "nombre", "diametro_m", "velocidad_kms", "distancia_lunar", "tamano", "estado"]]
        .rename(columns={"fecha": "Fecha", "nombre": "Asteroide", "diametro_m": "Diámetro (m)",
                         "velocidad_kms": "Velocidad (km/s)", "distancia_lunar": "Distancia (DL)",
                         "tamano": "Tamaño", "estado": "Clasificación"}),
        hide_index=True,
    )
