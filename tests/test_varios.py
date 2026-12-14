import logging
from datetime import UTC, date, datetime, timedelta

import pytest
from PIL import Image

from agent.horario import turno_actual
from agent.llm import CadenaLLM, ProveedorError, SinProveedores
from agent.render.card import generar_tarjeta
from agent.render.palettes import PALETAS
from agent.sources import rss
from agent.sources.football_data import contrastar
from agent.state import Estado
from agent.telegram import id_corto, parsear_respuestas
from agent.util import configurar_logging, extraer_json, ocultar_secretos, registrar_secretos


# --- horario ---
def test_turnos_verano_e_invierno():
    # 12-dic (verano, UTC-3): 11:10 UTC = 08:10 Chile
    assert turno_actual(datetime(2026, 12, 12, 11, 10, tzinfo=UTC)) == "2026-12-12T08"
    assert turno_actual(datetime(2026, 12, 12, 10, 50, tzinfo=UTC)) is None  # 07:50
    assert turno_actual(datetime(2026, 12, 13, 2, 30, tzinfo=UTC)) == "2026-12-12T22"  # 23:30
    # julio (invierno, UTC-4): 12:05 UTC = 08:05 Chile
    assert turno_actual(datetime(2026, 7, 1, 12, 5, tzinfo=UTC)) == "2026-07-01T08"
    assert turno_actual(datetime(2026, 7, 1, 11, 5, tzinfo=UTC)) is None


# --- util / secretos ---
def test_extraer_json_tolerante():
    assert extraer_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extraer_json('Claro, aquí va: {"a": {"b": "x}"}} y nada más') == {"a": {"b": "x}"}}
    with pytest.raises(ValueError):
        extraer_json("sin json")


def test_logs_no_muestran_secretos(caplog):
    registrar_secretos(["clave-super-secreta-123"])
    assert "clave-super-secreta-123" not in ocultar_secretos("error con clave-super-secreta-123")
    assert "AAH" not in ocultar_secretos(
        "https://api.telegram.org/bot123456:AAHxyz-abc/sendMessage"
    )
    configurar_logging()
    logging.getLogger("agente").warning("fallo clave-super-secreta-123")
    assert "clave-super-secreta-123" not in caplog.text


# --- LLM ---
class _Prov:
    def __init__(self, nombre, respuestas):
        self.nombre = nombre
        self.respuestas = list(respuestas)

    def generar(self, sistema, usuario):
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_cadena_respaldo_y_backoff():
    esperas = []
    gemini = _Prov("gemini", [ProveedorError("429", reintentable=True)] * 3)
    groq = _Prov("groq", ['{"ok": true}'])
    cadena = CadenaLLM([gemini, groq], dormir=esperas.append)
    assert cadena.json("s", "u") == {"ok": True}
    assert esperas == [5, 20]


def test_cadena_reintenta_json_invalido_y_falla_limpio():
    cadena = CadenaLLM([_Prov("local", ["no es json", '{"x": 1}'])], dormir=lambda s: None)
    assert cadena.json("s", "u") == {"x": 1}
    with pytest.raises(SinProveedores):
        CadenaLLM([_Prov("g", [ProveedorError("HTTP 401")])]).json("s", "u")


# --- football-data ---
class _FD:
    token = "x"

    def __init__(self, partidos):
        self._p = partidos

    def partidos(self, codigo, desde, hasta):
        return self._p


PARTIDO = {
    "status": "FINISHED",
    "homeTeam": {"name": "Manchester City FC", "shortName": "Man City", "tla": "MCI"},
    "awayTeam": {"name": "Chelsea FC", "shortName": "Chelsea", "tla": "CHE"},
    "score": {"fullTime": {"home": 2, "away": 2}},
}


def test_contrastar_marcador():
    hoy = date(2026, 12, 12)
    base = {
        "local": "Manchester City",
        "visita": "Chelsea",
        "codigo_competicion": "PL",
        "fecha": "2026-12-12",
    }
    assert contrastar({**base, "goles_local": 2, "goles_visita": 2}, _FD([PARTIDO]), hoy)[0] == "ok"
    assert (
        contrastar({**base, "goles_local": 2, "goles_visita": 1}, _FD([PARTIDO]), hoy)[0]
        == "no_cuadra"
    )
    invertido = {
        **base,
        "local": "Chelsea",
        "visita": "Man City",
        "goles_local": 2,
        "goles_visita": 2,
    }
    assert contrastar(invertido, _FD([PARTIDO]), hoy)[0] == "ok"
    chile = {**base, "codigo_competicion": "OTRA", "goles_local": 1, "goles_visita": 0}
    assert contrastar(chile, _FD([PARTIDO]), hoy)[0] == "no_contrastable"
    assert contrastar(None, None)[0] == "sin_cifras"


# --- RSS ---
GNEWS = b"""<?xml version="1.0"?><rss><channel><item>
<title>La Roja Sub 20 conoce su fixture - La Tercera</title><link>https://news.google.com/x</link>
<pubDate>%s</pubDate><source url="https://latercera.com">La Tercera</source></item>
<item><title>Noticia vieja - ADN</title><link>https://news.google.com/y</link>
<pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate></item></channel></rss>"""


def test_parsear_google_news():
    ahora = datetime.now(UTC)
    xml = GNEWS.replace(b"%s", ahora.strftime("%a, %d %b %Y %H:%M:%S GMT").encode())
    feed = rss.Feed(id="g", nombre="Google News", url="", region="chile", tipo="google_news")
    items = rss.parsear(feed, xml, ahora + timedelta(minutes=1))
    assert len(items) == 1  # la vieja se descarta
    assert items[0].titulo == "La Roja Sub 20 conoce su fixture"
    assert items[0].medio == "La Tercera"


# --- Telegram ---
def test_respuestas_solo_del_chat_autorizado():
    updates = [
        {"update_id": 1, "message": {"chat": {"id": 42}, "text": "OK ab3d\nno XY7Z"}},
        {"update_id": 2, "message": {"chat": {"id": 99}, "text": "OK ZZZZ"}},
        {"update_id": 3, "message": {"chat": {"id": 42}, "text": "hola"}},
    ]
    assert [r[:2] for r in parsear_respuestas(updates, "42")] == [("OK", "AB3D"), ("NO", "XY7Z")]
    nuevo = id_corto({"AAAA"})
    assert len(nuevo) == 4 and nuevo != "AAAA"


# --- tarjeta ---
@pytest.mark.parametrize("clave", list(PALETAS))
def test_tarjeta_jpeg_1080x1350(tmp_path, clave):
    ruta = generar_tarjeta(
        "Un titular bastante largo para probar que el texto se ajusta bien en varias líneas",
        "Bajada de prueba.",
        "EUROPA",
        datetime(2026, 12, 12),
        clave,
        tmp_path / "t.jpg",
        destacar=["titular"],
        es_rumor=clave == "zine",
    )
    with Image.open(ruta) as img:
        assert img.format == "JPEG" and img.size == (1080, 1350)
    assert ruta.stat().st_size <= 8 * 1024 * 1024


# --- estado ---
def test_estado_ida_y_vuelta(tmp_path):
    e = Estado.cargar(tmp_path)
    e.marcar_vista("a1", "Titular", "procesada", "borrador X")
    e.marcar_vista("a1", "Titular", "candidata")  # no retrocede
    e.sumar_llamadas(2)
    e.guardar()
    e2 = Estado.cargar(tmp_path)
    assert e2.ya_procesada("a1") and e2.llamadas_hoy() == 2


# --- elección de modelos ---
def test_orden_modelos_gemini_y_groq():
    from agent.llm.gemini import ordenar_gemini
    from agent.llm.groq import ordenar_groq

    gem = ["gemini-2.0-flash", "gemini-omni-1.2-flash", "gemini-3-flash", "gemini-3-flash-lite"]
    assert ordenar_gemini(gem)[0] == "gemini-3-flash"
    assert "gemini-omni-1.2-flash" not in ordenar_gemini(gem)
    assert ordenar_gemini(gem + ["gemini-flash-latest"])[0] == "gemini-flash-latest"
    groq = ["meta-llama/llama-prompt-guard-2-86m", "whisper-large-v3", "openai/gpt-oss-120b"]
    assert ordenar_groq(groq) == ["openai/gpt-oss-120b"]


def test_modelo_no_disponible():
    assert ProveedorError("x", codigo=404).modelo_no_disponible
    assert ProveedorError("x", codigo=429, detalle="Quota exceeded, limit: 0").modelo_no_disponible
    assert not ProveedorError("x", codigo=429, detalle="limit: 15").modelo_no_disponible
    assert ProveedorError(
        "x", codigo=400, detalle="The model x has been decommissioned"
    ).modelo_no_disponible
    assert not ProveedorError("x", codigo=400, detalle="json_validate_failed").modelo_no_disponible


def test_cambia_de_modelo_si_no_esta_disponible():
    from agent.llm.base import ConModelos

    class P(ConModelos):
        nombre = "p"

        def listar_modelos(self):
            return ["malo", "bueno"]

        def ordenar(self, m):
            return m

        def llamar(self, s, u):
            if self.modelo != "bueno":
                raise ProveedorError("p: HTTP 404", codigo=404)
            return "{}"

    p = P("viejo")
    assert p.generar("s", "u") == "{}" and p.modelo == "bueno"


def test_destacadas_y_respaldo():
    from agent.render.card import destacadas

    palabras = ["BARCELONA", "GOLEA", "AL", "MÁLAGA"]
    assert destacadas(palabras, ["golea"]) == {1}
    assert destacadas(palabras, ["Málaga"]) == {3}
    assert destacadas(palabras, []) == {0}  # sin indicación: la más larga


# --- reenvío ---
def test_reenviar_desde_estado(tmp_path):
    from types import SimpleNamespace

    from agent.reenviar import elegir, reenviar
    from agent.state import ahora_iso

    e = Estado.cargar(tmp_path)
    base = {
        "titular": "Barcelona golea al Málaga",
        "bajada": "Seis a cero.",
        "texto": "Texto.",
        "hashtags": ["#Barca"],
        "categoria": "EUROPA",
        "avisos": [],
        "medios": ["AS"],
        "urls": ["https://as.com/x"],
        "enviado": ahora_iso(),
    }
    e.borradores = {
        "AAAA": {**base, "estado": "expirado"},
        "BBBB": {**base, "estado": "aprobado"},
    }
    assert elegir(e, ["todos"]) == ["AAAA"]
    assert elegir(e, ["aaaa", "ZZZZ", "x;rm"]) == ["AAAA"]
    cfg = SimpleNamespace(dir_salida=tmp_path / "salida", minutos_aprobacion=120)
    nuevos = reenviar(cfg, e, None, ["AAAA"])
    assert len(nuevos) == 1 and e.borradores["AAAA"]["estado"] == "reemplazado"
    assert e.borradores[nuevos[0]]["reemplaza"] == "AAAA"
    assert (tmp_path / "salida" / f"{nuevos[0]}.jpg").exists()


# --- motivo del NO, íconos y regla de medios curados ---
def test_no_con_motivo():
    updates = [
        {"message": {"chat": {"id": 42}, "text": "NO AB3D dato malo\nok xy7z\nNO QW12: tono raro"}},
    ]
    assert parsear_respuestas(updates, "42") == [
        ("NO", "AB3D", "dato malo"),
        ("OK", "XY7Z", ""),
        ("NO", "QW12", "tono raro"),
    ]


def test_limites_de_iconos():
    from agent.util import contar_emojis, limitar_emojis, sin_emojis

    texto = "⚡ Golazo. 🔁 Fichaje. ⏱️ Al 90'. 🗣️ Dijo algo. 🏆 Campeón."
    assert contar_emojis(texto) == 5
    assert contar_emojis(limitar_emojis(texto, 3)) == 3
    assert "🗣" not in limitar_emojis(texto, 3)
    assert sin_emojis("⚡ Colo-Colo campeón 🏆") == "Colo-Colo campeón"


def test_confirmacion_exige_medio_curado():
    from agent.modelos import Grupo
    from tests.conftest import noticia

    a = noticia("Hecho", medio="Tropicalisima.cl")
    b = noticia("Hecho", medio="Radio Pudahuel")
    a.curada = b.curada = False
    assert not Grupo([a, b]).confirmada  # dos medios, ninguno de la lista
    b.curada = True
    assert Grupo([a, b]).confirmada


def test_tarjeta_con_foto(tmp_path):
    from PIL import Image

    foto = Image.new("RGB", (600, 700), "#777777")
    for clave in PALETAS:
        ruta = generar_tarjeta(
            "Vidal renueva con el Cacique hasta 2027",
            "Bajada de prueba.",
            "MERCADO",
            datetime(2026, 12, 13),
            clave,
            tmp_path / f"{clave}.jpg",
            foto=foto,
        )
        with Image.open(ruta) as img:
            assert img.size == (1080, 1350)


def test_cifra_del_reel():
    from agent.render.reel import cifra_de, sin_emojis

    assert cifra_de("O'Higgins es 12° del Campeonato con 35 puntos") == "12°"
    assert cifra_de("Desde 2019 no ganaba: 3-2 en penales") == "3-2"
    assert cifra_de("Lleva un 12,5% de efectividad") == "12,5%"
    assert cifra_de("Sin cifras") == ""
    assert sin_emojis("Es 1° con 64 goles 🎯.") == "Es 1° con 64 goles ."


def test_reel_falla_no_bloquea_borrador(tmp_path):
    from agent.telegram import Telegram, TelegramError

    class Tg(Telegram):
        def __init__(self):
            self.enviados = []

        def enviar_foto(self, foto, caption):
            self.enviados.append("foto")
            return 1

        def enviar_video(self, video, caption):
            raise TelegramError("sendVideo: 413 Request Entity Too Large")

        def enviar_mensaje(self, texto):
            self.enviados.append(texto)
            return 2

    tg = Tg()
    tg.enviar_borrador(tmp_path / "a.jpg", "enc", "pie completo", tmp_path / "a.mp4")
    assert tg.enviados[0] == "foto" and tg.enviados[-1] == "pie completo"
    assert any("No se pudo enviar el Reel" in e for e in tg.enviados)
