# CLAUDE.md · Agente Faltatactica

Instrucciones para Claude Code. Léelas completas antes de escribir código.

## 1. Qué es este proyecto

Agente automatizado que opera la cuenta de Instagram **@Faltatactica.cl** (noticias de fútbol, Chile).
Busca noticias, las analiza, redacta, genera una tarjeta gráfica y la publica, sin intervención humana en régimen.
Costo objetivo: **USD 0/mes** (solo planes gratuitos).

- Dueño: Matías. Idioma de trabajo: **español**. Prefiere instrucciones paso a paso con checkpoints de confirmación.
- Repositorio: `OGMiller/faltatactica-agente` (público). Copia local: `E:\Proyectos Claude\faltatactica-agente`.
- Documento de diseño completo: doc "Propuesta agente autónomo Instagram noticias de fútbol" (lo tiene Matías).

## 2. Estado actual

- **Fase 0 (cuentas) completada el 12-dic-2026:** 7 secretos y 2 variables cargados en GitHub.
- **Fase 1 · solo borradores: implementada el 12-dic-2026** (17 feeds aprobados, Python 3.12 en `.venv`). El agente NO publica en Instagram; envía cada borrador a Telegram. Pendiente: primera corrida real en Actions y 3 días de borradores para el checkpoint.
- football-data.org gratis no cubre liga chilena, Libertadores ni Sudamericana. Desde el 13-dic-2026 esas tablas y marcadores salen de los datos públicos de ESPN (sin clave, no oficial; API-Football gratis no sirve: solo temporadas 2022–2024). Si ESPN falla, las cifras van a Telegram con aviso "no contrastable" (decisión de Matías, 12-dic-2026).
- "📊 El dato" (13-dic-2026): análisis con cifras reales de football-data o ESPN, validado número por número. Nada del agente puede depender del PC de Matías: todo corre en GitHub.
- No avances de fase sin confirmación explícita de Matías.

## 3. Secretos (GitHub → Settings → Secrets and variables → Actions)

| Secreto | Uso |
| --- | --- |
| `IG_ACCESS_TOKEN` | Token de usuario del sistema de Meta (inicio de sesión unificado). **No vence.** |
| `IG_USER_ID` | ID de la cuenta de Instagram profesional (17841455217057525) |
| `GEMINI_API_KEY` | LLM principal (plan gratis, sin facturación) |
| `GROQ_API_KEY` | LLM de respaldo (plan gratis) |
| `FOOTBALL_DATA_TOKEN` | football-data.org v4, header `X-Auth-Token` |
| `TELEGRAM_BOT_TOKEN` | Bot de aprobaciones y alertas |
| `TELEGRAM_CHAT_ID` | Chat privado de Matías |

Pendiente (pedirlo cuando se necesite): `HF_TOKEN` para el Dataset privado de Hugging Face (historial). En la Fase 1 el historial puede vivir en `state/` del repo.

Variables (no secretas, pestaña **Variables**), **ya creadas el 12-dic-2026**:

| Variable | Valor actual | Valores posibles |
| --- | --- | --- |
| `PUBLISH_MODE` | `draft` | `draft` \| `approve` \| `auto` |
| `PAUSE` | `false` | `false` \| `true` (interruptor de emergencia: si es `true`, la corrida termina sin hacer nada) |

En los workflows se leen como `${{ vars.PUBLISH_MODE }}` y `${{ vars.PAUSE }}` (no como `secrets`).

## 4. Reglas de seguridad (obligatorias)

1. El repositorio es **público**: nunca escribas secretos en código, logs, commits, mensajes de error ni nombres de archivo.
2. Local: usa `.env` (ya cubierto por el `.gitignore` de Python) y `python-dotenv`. Nunca lo subas.
3. Nunca imprimas ni registres tokens, ni siquiera parcialmente.
4. No ejecutes acciones de publicación real en Instagram mientras `PUBLISH_MODE=draft`.
5. Antes de cualquier `git push`, revisa el diff buscando secretos.

## 5. Arquitectura (8 pasos por corrida)

1. **Buscar:** feeds RSS curados + football-data.org.
2. **Filtrar (sin IA):** deduplicación (hash de URL + similitud de títulos), palabras clave, descartar lo ya procesado (`state/`).
3. **Redactar:** Gemini (principal) → Groq (respaldo). Agrupa varias noticias por llamada. Presupuesto: 20–40 llamadas/día.
4. **Validar:** reglas editoriales (sección 7) + segunda pasada LLM que compara el texto generado con la fuente y rechaza datos inventados. Cifras de partidos se contrastan con football-data.org.
5. **Diseñar tarjeta:** Python + Pillow, plantilla propia 1080×1350, **JPEG ≤ 8 MB**, sin fotos ajenas ni escudos (salvo la excepción de Wikimedia Commons de la regla 6).
6. **Aprobar (fases 1–2):** envío a Telegram con un ID corto. Matías responde `OK <id>` o `NO <id>`. La corrida siguiente lee las respuestas con `getUpdates` (sin servidor, sin webhook). Sin respuesta en 2 h → se descarta.
7. **Publicar (fases 2–3):** Instagram API (ver sección 6). Máximo 6 posts/día + 1 carrusel resumen.
8. **Registrar:** historial de noticias vistas, descartadas (con motivo) y publicadas.

Orquestador: **GitHub Actions** con cron cada 2 h entre 08:00 y 23:00 hora de Chile. El cron va en **UTC**: Chile es UTC-3 en horario de verano y UTC-4 en invierno; documenta la conversión elegida. Cada corrida commitea `state/` en la rama **`estado`** (no en main, desde el 13-dic-2026; ver `scripts/estado.sh`). Para que GitHub no desactive los cron (lo hace tras 60 días sin actividad en repos públicos), el chequeo diario los re-habilita por la API. Agrega también `workflow_dispatch` para correr a mano.

Hosting de imágenes: **GitHub Pages** (rama `gh-pages`), URL pública directa al `.jpg`. Borra imágenes con más de 7 días.

## 6. Instagram API (inicio de sesión unificado)

- Host: **`graph.facebook.com`** (no `graph.instagram.com`). Usa la versión estable más reciente de la Graph API.
- Flujo: `POST /{IG_USER_ID}/media` con `image_url` + `caption` → consultar `status_code` del contenedor hasta `FINISHED` → `POST /{IG_USER_ID}/media_publish` con `creation_id`.
- Carrusel: contenedores hijos con `is_carousel_item=true`, luego contenedor `CAROUSEL`.
- Límite: 50 publicaciones por 24 h móviles. Consulta `GET /{IG_USER_ID}/content_publishing_limit` antes de publicar.
- Solo JPEG; Meta descarga la imagen desde la URL, así que debe responder 200 con `image/jpeg` al momento de publicar.
- Si la API responde error de token (revocado o inválido): alerta inmediata por Telegram y detener publicaciones.
- No usar webhooks, comentarios automáticos, follows ni DMs.

## 7. Reglas editoriales (el agente publica solo si cumple las 8)

1. **Confirmación:** fuente oficial (club, liga, federación) o al menos 2 medios distintos.
2. **Rumores:** se redactan como "Según [medio]…", nunca como hecho. En modo `auto` no se publican: van a Telegram. Rumor es solo mercado de pases no cerrado o algo que podría pasar y aún no pasa (decisión de Matías, 13-dic-2026); un hecho ya ocurrido contado por un solo medio no es rumor, solo va atribuido.
3. **Cifras:** marcadores, tablas y goleadores contrastados con football-data.org; si no cuadran, no se publica.
4. **Doble pasada:** segunda llamada LLM que rechaza el texto si agrega datos ausentes en la fuente.
5. **Redacción propia** citando la fuente en el pie. Nunca copiar párrafos ni titulares textuales (Ley 17.336, art. 71 B: solo fragmentos breves con fuente y autor).
6. **Imágenes:** plantillas propias. Prohibido: fotos de agencias/medios, escudos oficiales como elemento gráfico, imágenes realistas generadas con IA.
   **Excepción (decisión de Matías, 13-dic-2026): fotos con licencia libre de Wikimedia Commons**, solo si cumplen las 5 condiciones:
   1. Persona correcta en Wikidata: humano, futbolista o entrenador, nombre exacto y un solo candidato (si hay dudas, sin foto). La foto es su foto principal (P18) o una de su categoría de Commons (P373) con un solo rostro y su apellido en el nombre del archivo (ampliado el 13-dic-2026). Resolución mínima: si el recorte queda chico, sin foto.
   2. Licencia de la lista blanca: dominio público, CC0, CC BY o CC BY-SA (nunca NC ni ND).
   3. Crédito en el pie de foto: autor, licencia, "vía Wikimedia Commons (editada)".
   4. Siempre estilizada con el diseño de la tarjeta (recorte al rostro y duotono), nunca la foto tal cual.
   5. Nunca en temas sensibles (lesiones graves, muertes, violencia, apuestas, política).
   Interruptor: variable `FOTOS=false` las apaga. Escudos o publicidad que aparezcan de forma incidental en la camiseta se aceptan en uso informativo; con auspiciadores, revisar derechos de imagen.
7. **Etiqueta IA:** las tarjetas no son realistas, no requieren etiqueta. Bio sin declaración por ahora (decisión de Matías).
8. **Temas vetados** (siempre a Telegram, nunca automático): lesiones graves, muertes, violencia, apuestas, política.

## 8. Contenido

- **Nicho:** fútbol chileno + europeo.
  - Chileno (Primera División, la Roja, chilenos en el extranjero): vía **RSS de medios chilenos**. football-data.org gratis no cubre la liga chilena.
  - Europeo (ligas top y Champions): RSS + **football-data.org** (plan gratis: 12 competiciones, 10 consultas/min, marcadores con retraso). Verifica las competiciones disponibles con `GET /v4/competitions`.
- **Fuentes RSS:** propone una lista de 10–20 feeds, **verifica que cada uno responda** y preséntala a Matías para aprobación. Chequeo diario de salud: si un feed falla 3 días seguidos, avisa por Telegram.
- **Tono:** cercano, con modismos chilenos moderados, sin perder precisión ni caer en lo ofensivo. Sin hashtags repetidos entre posts (máx. 5 por post).
- **Estilos de tarjeta (decisión de Matías, 13-dic-2026):** uno por tipo de noticia. Rumor → Radar (con sello "RUMOR · SIN CONFIRMAR"), Mercado → Bloque, Chile → Zine, La Roja y chilenos afuera → Roja, Europa y Champions → Ácida. Ver `agent/render/palettes.py`.

## 9. Límites y respaldos

- football-data.org: lee los **headers de respuesta** para el throttling automático (lo pide su autor; si no, se topa el rate limiter).
- Gemini y Groq: capa de proveedores intercambiables (Gemini → Groq → opcional IA local). Ante 429, espera y reintenta con backoff; si ambos fallan, la corrida termina limpia y avisa.
- Alerta a Telegram si una corrida falla 2 veces seguidas.

## 10. Convenciones de código

- Python 3.12, dependencias en `requirements.txt` (fijar versiones), tests con `pytest`, formato con `ruff`.
- Estructura sugerida:
  ```
  agent/            # sources/, filter.py, llm/, validate.py, render/, telegram.py, instagram.py, state.py
  templates/        # plantillas y fuentes tipográficas con licencia libre
  state/            # historial JSON: vive en la rama `estado` (en main está en .gitignore)
  tests/
  .github/workflows/  # run.yml (cron), healthcheck.yml
  ```
- `python -m agent --dry-run` debe correr todo localmente sin publicar ni mandar Telegram.
- Mensajes de commit y comentarios en español.

## 11. Fases y checkpoints

| Fase | Qué hace | Checkpoint para avanzar |
| --- | --- | --- |
| 1 · Borradores | `PUBLISH_MODE=draft`, todo a Telegram | 3 días de borradores, < 1 error cada 10 |
| 2 · Semiautónomo | `approve`, publica lo aprobado con OK | 2 semanas con ≥ 95 % aprobado sin cambios |
| 3 · Autónomo | `auto`, rumores y vetados siguen a Telegram | 30 días sin incidentes |
| 4 · Crecimiento | Reels con ffmpeg, horarios según Insights | Opcional |

Primera tarea sugerida: proponer la estructura del repo y la lista de RSS, esperar el OK de Matías, y recién ahí implementar la Fase 1.
