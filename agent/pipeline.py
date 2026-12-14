"""Orquestación de una corrida (Fase 1: borradores a Telegram, nunca publica en Instagram)."""

from __future__ import annotations

import json
import traceback
from datetime import UTC, datetime, timedelta

from agent.articulo import completar_cuerpos
from agent.config import Config
from agent.datos import Datos, dato_de_respaldo, recolectar, validar_dato
from agent.filter import agrupar, cargar_palabras, motivo_descarte, seleccionar, ya_cubierto
from agent.fotos import Foto, Wikimedia, buscar_foto
from agent.horario import hora_chile, turno_actual
from agent.llm import CadenaLLM, SinProveedores, crear_cadena
from agent.modelos import Borrador, Grupo
from agent.redaccion import redactar, redactar_datos, revisar
from agent.render.card import generar_tarjeta
from agent.render.palettes import PALETAS, estilo_para
from agent.render.reel import generar_reel
from agent.sources import rss
from agent.sources.espn import ESPN
from agent.sources.football_data import FootballData, contrastar
from agent.state import Estado, ahora_iso, desde_iso
from agent.telegram import Telegram, id_corto
from agent.util import log, ocultar_secretos
from agent.validate import Resultado, filtrar_hashtags, validar

LLAMADAS_POR_CORRIDA = 3  # redacción + revisión + "El dato" (cada una agrupa todas las noticias)


class FalsoLLM(CadenaLLM):
    """Solo para --dry-run sin claves: respuestas fijas para probar el flujo completo."""

    def __init__(self):
        super().__init__([])

    def json(self, sistema: str, usuario: str) -> dict:
        datos = json.loads(usuario)
        if "grupos" in datos:
            return {
                "borradores": [
                    {
                        "id": g["id"],
                        "titular": f"Titular de prueba número {i + 1}",
                        "bajada": "Bajada de prueba generada sin LLM para revisar el diseño.",
                        "texto": "Texto de prueba: en una corrida real aquí va la redacción propia.",
                        "hashtags": [f"#Prueba{i + 1}", "#Faltatactica"],
                        "categoria": "PRUEBA",
                        "es_rumor": False,
                        "tema_sensible": False,
                        "partido": None,
                    }
                    for i, g in enumerate(datos["grupos"])
                ]
            }
        if "casos_dato" in datos:
            return {"datos": [{"id": c["id"], "dato": c["hechos"][0]} for c in datos["casos_dato"]]}
        return {
            "resultados": [{"id": c["id"], "ok": True, "problemas": []} for c in datos["casos"]]
        }


def componer_pie(
    texto: str, medios: list[str], hashtags: list[str], dato: str = "", credito: str = ""
) -> str:
    """Pie de foto tal como se publicaría: texto, "El dato", fuente (regla 5), crédito de la
    foto (regla 6) y hashtags."""
    partes = [texto.strip()]
    if dato:
        partes.append(f"📊 El dato\n{dato.strip()}")
    fuentes = f"📰 Fuente: {', '.join(medios[:3])}"
    partes.append(f"{fuentes}\n{credito}" if credito else fuentes)
    if hashtags:
        partes.append(" ".join(hashtags))
    return "\n\n".join(partes)


def aviso_foto(foto: Foto | None) -> list[str]:
    if not foto:
        return []
    return [
        "",
        f"📷 Foto de {foto.persona} (wikidata.org/wiki/{foto.qid}): revisa que sea la persona "
        "correcta; si no, NO <id> foto mala",
    ]


def componer_encabezado(
    id_: str, b: Borrador, clave_paleta: str, res: Resultado, minutos: int, foto: Foto | None = None
) -> str:
    lineas = [f"📝 BORRADOR {id_} · estilo {PALETAS[clave_paleta].nombre}", "", b.titular]
    lineas += aviso_foto(foto)
    if res.avisos:
        lineas += ["", "⚠️ " + "\n⚠️ ".join(res.avisos)]
    lineas += ["", f"Responde OK {id_} o NO {id_} <motivo> (plazo {minutos // 60} h)"]
    return "\n".join(lineas)


def procesar_respuestas(tg: Telegram | None, estado: Estado, minutos: int) -> None:
    ahora = datetime.now(UTC)
    registradas = []
    if tg:
        respuestas, offset = tg.leer_respuestas(estado.control["telegram_offset"])
        estado.control["telegram_offset"] = offset
        for orden, id_, motivo in respuestas:
            b = estado.borradores.get(id_)
            if b and b["estado"] == "enviado":
                b["estado"] = "aprobado" if orden == "OK" else "rechazado"
                b["respuesta"] = ahora_iso()
                if motivo:
                    b["motivo"] = motivo
                registradas.append(f"{orden} {id_}")
    for id_, b in estado.borradores.items():
        if b["estado"] == "enviado" and ahora - desde_iso(b["enviado"]) > timedelta(
            minutes=minutos
        ):
            b["estado"] = "expirado"
            log.info("Borrador %s expiró sin respuesta", id_)
    if registradas:
        log.info("Respuestas registradas: %s", ", ".join(registradas))
        if tg:
            tg.enviar_mensaje(
                "✅ Registrado: " + ", ".join(registradas) + "\n(Fase 1: no se publica nada)"
            )


def _corrida(cfg: Config, estado: Estado, tg: Telegram | None) -> None:
    kw = cargar_palabras(cfg.raiz / "config" / "keywords.yaml")
    feeds = rss.cargar_feeds(cfg.raiz / "config" / "feeds.yaml")
    filtro_de = {f.id: f.filtro for f in feeds}

    # 6 (respuestas de la corrida anterior)
    procesar_respuestas(tg, estado, cfg.minutos_aprobacion)

    # 1. Buscar
    noticias, _salud = rss.buscar(feeds)

    # 2. Filtrar
    candidatos = []
    for n in noticias:
        if estado.ya_procesada(n.id):
            continue
        motivo = motivo_descarte(n, filtro_de.get(n.feed, "futbol"), kw)
        estado.marcar_vista(n.id, n.titulo, "descartada" if motivo else "candidata", motivo)
        if not motivo:
            candidatos.append(n)
    procesados = estado.titulos_procesados()
    grupos = []
    for g in agrupar(candidatos):
        if ya_cubierto(g, procesados):
            for n in g.noticias:
                estado.marcar_vista(n.id, n.titulo, "procesada", "hecho ya cubierto")
        else:
            grupos.append(g)
    elegidos = seleccionar(grupos, cfg.max_borradores_por_corrida)
    log.info(
        "Filtro: %d candidatas, %d hechos distintos, %d elegidos",
        len(candidatos),
        len(grupos),
        len(elegidos),
    )
    if not elegidos:
        return

    # 3. Redactar (una llamada para todos) y 4. revisión LLM (otra llamada)
    if estado.llamadas_hoy() + LLAMADAS_POR_CORRIDA > cfg.presupuesto_llm_diario:
        log.warning("Presupuesto diario de LLM agotado (%d llamadas)", estado.llamadas_hoy())
        return
    llm = crear_cadena(cfg)
    if not llm.proveedores and cfg.dry_run:
        log.info("Dry-run sin claves de LLM: uso respuestas de prueba")
        llm = FalsoLLM()
    # Leer el artículo completo de los medios curados: detalles y citas para la redacción
    leidos = completar_cuerpos(elegidos)
    log.info("Artículos leídos completos: %d", leidos)
    por_id = {f"g{i + 1}": g for i, g in enumerate(elegidos)}
    try:
        borradores = redactar(llm, por_id)
        revisiones = revisar(llm, por_id, borradores) if borradores else {}
    finally:
        estado.sumar_llamadas(llm.llamadas)

    # 4. Validar (reglas editoriales + revisión + marcador contra football-data)
    fd = FootballData(cfg.football_data_token) if cfg.football_data_token else None
    espn = ESPN()
    aprobados: dict[str, tuple[Borrador, Grupo, Resultado, tuple[str, str]]] = {}
    for gid, g in por_id.items():
        b = borradores.get(gid)
        if not b:
            _marcar_grupo(estado, g, "el LLM no lo redactó")
            continue
        b.hashtags = filtrar_hashtags(b.hashtags, estado.control["hashtags_recientes"])
        cifras = contrastar(b.partido, fd, espn=espn)
        res = validar(b, g, kw, revisiones.get(gid, (False, ["sin revisión"])), cifras)
        if not res.ok:
            motivo = "; ".join(res.motivos)
            log.info("Descartado '%s': %s", b.titular, motivo)
            _marcar_grupo(estado, g, motivo)
            continue
        aprobados[gid] = (b, g, res, cifras)

    # 4b. "El dato": cifras reales (football-data o ESPN), redactadas en una sola llamada
    agregar_datos(llm, estado, Datos(fd, espn), aprobados)

    # 5. Tarjeta (con foto de Wikimedia Commons si cumple la regla 6) y 6. envío a Telegram
    wiki = Wikimedia() if cfg.fotos else None
    ahora_cl = hora_chile()
    for b, g, res, cifras in aprobados.values():
        foto = buscar_foto(
            wiki,
            b.contexto.get("jugadores", []),
            b.contexto.get("equipos", []),
            b.tema_sensible,
            b.titular,
        )
        id_ = id_corto(set(estado.borradores))
        clave = estilo_para(b.categoria, b.es_rumor)
        ruta = generar_tarjeta(
            b.titular,
            b.bajada,
            b.categoria,
            ahora_cl,
            clave,
            cfg.dir_salida / f"{id_}.jpg",
            destacar=b.destacar,
            es_rumor=b.es_rumor,
            foto=foto.imagen if foto else None,
        )
        credito = foto.credito() if foto else ""
        video = crear_reel(cfg, id_, b, clave, foto) if cfg.reels else None
        pie = componer_pie(b.texto, g.medios, b.hashtags, b.dato, credito)
        encabezado = componer_encabezado(id_, b, clave, res, cfg.minutos_aprobacion, foto)
        enlaces = "\n".join(f"• {n.medio}: {n.url}" for n in g.noticias[:4])
        if tg:
            tg.enviar_borrador(ruta, encabezado, f"{pie}\n\n———\nFuentes:\n{enlaces}", video)
        else:
            log.info(
                "[dry-run] %s (reel: %s)\n%s\n---\n%s\n---\n%s",
                ruta,
                video,
                encabezado,
                pie,
                enlaces,
            )
        _marcar_grupo(estado, g, f"borrador {id_}")
        estado.registrar_hashtags(b.hashtags)
        estado.borradores[id_] = {
            "enviado": ahora_iso(),
            "estado": "enviado",
            "titular": b.titular,
            "bajada": b.bajada,
            "texto": b.texto,
            "dato": b.dato,
            "hashtags": b.hashtags,
            "destacar": b.destacar,
            "categoria": b.categoria,
            "es_rumor": b.es_rumor,
            "contexto": b.contexto,
            "foto": foto.a_dict() if foto else None,
            "paleta": clave,
            "avisos": res.avisos,
            "medios": g.medios,
            "urls": [n.url for n in g.noticias[:5]],
            "cifras": cifras[0],
        }


def crear_reel(cfg: Config, id_: str, b: Borrador, clave: str, foto: Foto | None):
    """Versión Reel del borrador. Nunca bloquea el envío: si falla, va solo la tarjeta."""
    try:
        credito = (
            f"Foto: {foto.autor} · {foto.licencia} · Wikimedia Commons (editada)" if foto else ""
        )
        ruta = generar_reel(
            cfg.dir_salida / f"{id_}.mp4",
            b.titular,
            b.bajada,
            b.categoria,
            clave,
            dato=b.dato,
            foto=foto.imagen if foto else None,
            credito=credito,
            destacar=b.destacar,
            es_rumor=b.es_rumor,
            semilla=sum(map(ord, id_)),
        )
        if ruta:
            log.info("Reel %s: %.1f MB", id_, ruta.stat().st_size / 1e6)
        return ruta
    except Exception as ex:
        log.warning("No se pudo generar el Reel de %s: %s", id_, ocultar_secretos(str(ex))[:200])
        return None


def agregar_datos(llm: CadenaLLM, estado: Estado, datos: Datos | None, aprobados: dict) -> None:
    """Completa b.dato en cada borrador con cobertura. Nunca bloquea el envío del borrador."""
    hechos = {gid: recolectar(datos, b) for gid, (b, *_resto) in aprobados.items()}
    hechos = {gid: h for gid, h in hechos.items() if h}
    if not hechos:
        return
    log.info("Datos: %d noticias con cifras reales", len(hechos))
    redactados: dict[str, str] = {}
    previas = llm.llamadas
    try:
        redactados = redactar_datos(llm, {gid: aprobados[gid][0] for gid in hechos}, hechos)
    except Exception as ex:
        log.warning("No se pudo redactar el dato: %s", ocultar_secretos(str(ex))[:200])
    finally:
        estado.sumar_llamadas(llm.llamadas - previas)
    for gid, h in hechos.items():
        b = aprobados[gid][0]
        dato = redactados.get(gid, "")
        problemas = validar_dato(dato, h, b) if dato else ["sin respuesta"]
        if problemas and dato:
            log.info(
                "Dato de '%s' reemplazado por el hecho base: %s", b.titular, "; ".join(problemas)
            )
        b.dato = dato if not problemas else dato_de_respaldo(h)


def _marcar_grupo(estado: Estado, g: Grupo, motivo: str) -> None:
    for n in g.noticias:
        estado.marcar_vista(n.id, n.titulo, "procesada", motivo)


def ejecutar(cfg: Config, forzar: bool = False) -> int:
    if cfg.pause:
        log.info("PAUSE=true: la corrida termina sin hacer nada")
        return 0
    estado = Estado.cargar(cfg.dir_estado)
    turno = turno_actual()
    if not cfg.dry_run and not forzar:
        if turno is None:
            log.info("Fuera de horario (Chile): nada que hacer")
            return 0
        if estado.control["ultimo_turno"] == turno:
            log.info("El turno %s ya corrió", turno)
            return 0

    tg = Telegram(cfg.telegram_token, cfg.telegram_chat_id) if cfg.telegram_activo else None
    if not cfg.dry_run and not tg:
        log.warning("Telegram no configurado: los borradores solo quedan en el log")
    codigo = 0
    try:
        _corrida(cfg, estado, tg)
        estado.control["fallos_seguidos"] = 0
    except SinProveedores as ex:
        # Gemini y Groq fallaron: termina limpia y avisa. Se reintenta en el próximo turno.
        log.error("%s", ex)
        if tg:
            _alerta_segura(
                tg, "Gemini y Groq fallaron en esta corrida. Se reintenta en el próximo turno."
            )
    except Exception:
        codigo = 1
        estado.control["fallos_seguidos"] += 1
        log.error("La corrida falló:\n%s", ocultar_secretos(traceback.format_exc()))
        if tg and estado.control["fallos_seguidos"] >= 2:
            _alerta_segura(
                tg,
                f"La corrida falló {estado.control['fallos_seguidos']} veces seguidas. Revisa GitHub Actions.",
            )
    if codigo == 0 and turno and not forzar:
        estado.control["ultimo_turno"] = turno
    if not cfg.dry_run:
        estado.guardar()
    return codigo


def _alerta_segura(tg: Telegram, texto: str) -> None:
    try:
        tg.alerta(texto)
    except Exception as ex:
        log.error("No se pudo enviar la alerta: %s", ocultar_secretos(str(ex)))
