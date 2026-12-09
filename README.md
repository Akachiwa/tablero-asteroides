# Asteroides que pasan cerca de la Tierra

Tablero en Streamlit que consulta la API NeoWs de la NASA y muestra los asteroides que
han pasado cerca de la Tierra en las últimas ocho semanas: cuántos fueron, qué tan grandes,
qué tan rápido iban y qué tan cerca pasaron.

Proyecto para Herramientas de Visualización (IDIA224), Unidad III.

## Cómo correrlo en tu equipo

1. Saca una llave gratis en https://api.nasa.gov
2. Copia `secrets.toml.ejemplo` a `.streamlit/secrets.toml` y pon tu llave
3. Instala dependencias y ejecuta:

```
pip install -r requirements.txt
streamlit run app.py
```

El archivo `.streamlit/secrets.toml` no se sube al repositorio.
