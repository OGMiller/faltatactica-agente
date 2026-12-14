# faltatactica-agente

Agente automatizado de noticias de fútbol para @Faltatactica.cl.

**Fase actual: 1 · solo borradores.** El agente busca noticias, las redacta, las valida, arma la
tarjeta y la manda a Telegram. No publica en Instagram.

## Cómo funciona una corrida

1. **Buscar:** 17 feeds RSS (`config/feeds.yaml`).
2. **Filtrar (sin IA):** fútbol sí, otros deportes y "en vivo" no; agrupa noticias del mismo hecho
   y descarta lo ya procesado (`config/keywords.yaml`, `state/`).
3. **Redactar:** Gemini → Groq (respaldo). Una llamada para todas las noticias de la corrida.
4. **Validar:** reglas editoriales + segunda pasada LLM contra la fuente + marcadores contrastados
   con football-data.org.
   **El dato:** agrega "📊 El dato" con cifras reales: football-data.org para Europa (tabla y
   goleadores) y los datos públicos de ESPN para la liga chilena, Libertadores y Sudamericana. El LLM solo redacta; cada número y nombre se valida
   contra la API y, si algo no cuadra, se usa la cifra base tal cual.
   **Foto:** si el protagonista tiene foto con licencia libre en Wikimedia Commons (y no es un tema
   sensible), la tarjeta la usa recortada al rostro y en duotono, con crédito en el pie de foto
   (regla 6 del CLAUDE.md). Variable `FOTOS=false` para apagarlas.
5. **Tarjeta:** 1080×1350 JPEG, diseño propio (tipografías OFL Anton, Bricolage Grotesque y Space Mono), 5 estilos, uno por tipo de noticia: Radar (rumores, con sello "RUMOR · SIN CONFIRMAR"), Bloque (mercado), Zine (Chile), Roja (La Roja y chilenos afuera) y Ácida (Europa y Champions).
6. **Telegram:** responde `OK <id>` o `NO <id>`; sin respuesta en 2 h se marca como expirado.

Corre en GitHub Actions (`.github/workflows/run.yml`): un turno cada 2 horas entre las 08:00 y las
23:59 de Chile. Un chequeo diario (`healthcheck.yml`) revisa los feeds y manda un resumen.

## Uso local

```powershell
py -V:3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
copy .env.example .env   # y completa las claves (nunca se sube)
.\.venv\Scripts\python.exe -m agent --dry-run        # todo local, sin Telegram ni cambios en state/
.\.venv\Scripts\python.exe -m agent.render.card      # muestras de los 5 estilos en salida/
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check . ; .\.venv\Scripts\ruff.exe format .
```

Sin claves de LLM, `--dry-run` usa textos de prueba para revisar el flujo y el diseño.

### Historial (`state/`)

Vive en la rama **`estado`**, no en `main`: así `main` solo tiene cambios de código. Los workflows
la traen y la guardan con `scripts/estado.sh`. Para revisarla o probar con el historial real:

```powershell
git fetch origin estado
git show origin/estado:state/borradores.json
git archive origin/estado state | tar -x   # copia el historial real a state/ local (ignorado por git)
```

Respuestas en Telegram: `OK <id>` o `NO <id> <motivo>` (el motivo es opcional y aparece en el
resumen diario).

## Interruptores (GitHub → Settings → Secrets and variables → Actions → Variables)

- `PAUSE=true`: la corrida termina sin hacer nada.
- `PUBLISH_MODE`: `draft` (Fase 1). `approve` y `auto` llegan en las Fases 2 y 3.
