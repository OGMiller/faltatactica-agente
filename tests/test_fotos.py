"""Fotos de Wikimedia Commons (regla 6): identidad, licencia, presupuesto y recorte."""

from PIL import Image

from agent.fotos import (
    ESPERA_TOTAL,
    Foto,
    SinTiempo,
    Wikimedia,
    buscar_foto,
    candidatos,
    elegir,
    licencia_ok,
    recortar_rostro,
)


def _ent(qid, nombre, humano=True, ocupacion="Q937857", p18="Foto.jpg", equipos=(), alias=()):
    claims = {
        "P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q5" if humano else "Q4167410"}}}}],
        "P106": [{"mainsnak": {"datavalue": {"value": {"id": ocupacion}}}}],
        "P54": [{"mainsnak": {"datavalue": {"value": {"id": t}}}} for t in equipos],
    }
    if p18:
        claims["P18"] = [{"mainsnak": {"datavalue": {"value": p18}}}]
    return {
        "labels": {"es": {"value": nombre}},
        "aliases": {"es": [{"value": a} for a in alias]},
        "claims": claims,
    }


class FalsaWiki(Wikimedia):
    def __init__(self, entidades, equipos=None):
        super().__init__(dormir=lambda s: None)
        self.entidades = entidades
        self.equipos = equipos or {}

    def get(self, url, params):
        if params["action"] == "wbsearchentities":
            return {"search": [{"id": q} for q in self.entidades]}
        if params["props"] == "labels":
            return {
                "entities": {q: {"labels": {"es": {"value": n}}} for q, n in self.equipos.items()}
            }
        return {"entities": self.entidades}


def test_licencias():
    assert licencia_ok("cc-by-sa-4.0") and licencia_ok("cc-by-2.0")
    assert licencia_ok("cc0") and licencia_ok("pd")
    assert not licencia_ok("cc-by-nc-2.0")
    assert not licencia_ok("cc-by-nd-4.0")
    assert not licencia_ok("")
    assert not licencia_ok("fair use")


def test_candidatos_exigen_humano_futbolista_y_nombre_exacto():
    api = FalsaWiki(
        {
            "Q1": _ent("Q1", "Arturo Vidal"),
            "Q2": _ent("Q2", "Arturo Vidal", ocupacion="Q82955"),  # político homónimo
            "Q3": _ent("Q3", "Arturo Vidal (álbum)", humano=False),
            "Q4": _ent("Q4", "John Velásquez"),  # aparece en la búsqueda pero no se llama así
            "Q5": _ent("Q5", "Manuel Pellegrini", ocupacion="Q628099", alias=["Ingeniero"]),
        }
    )
    assert [c["qid"] for c in candidatos(api, "Arturo Vidal")] == ["Q1"]
    assert [c["qid"] for c in candidatos(api, "Manuel Pellegrini")] == ["Q5"]
    assert candidatos(api, "Vi") == []


def test_elegir_desempata_por_equipo_o_descarta():
    entidades = {
        "Q1": _ent("Q1", "Juan Pérez", equipos=["Q100"]),
        "Q2": _ent("Q2", "Juan Pérez", equipos=["Q200"]),
    }
    api = FalsaWiki(entidades, equipos={"Q100": "Colo-Colo", "Q200": "Club Atlético Tigre"})
    cands = candidatos(api, "Juan Pérez")
    assert elegir(api, cands, []) is None  # dos homónimos sin equipo: sin foto
    assert elegir(api, cands, ["el Cacique"])["qid"] == "Q1"  # apodo -> Colo-Colo
    assert elegir(api, cands, ["Universidad de Chile"]) is None


def test_sin_foto_en_temas_sensibles_o_sin_api():
    api = FalsaWiki({"Q1": _ent("Q1", "Arturo Vidal")})
    assert buscar_foto(api, ["Arturo Vidal"], [], sensible=True) is None
    assert buscar_foto(None, ["Arturo Vidal"], [], sensible=False) is None


def test_presupuesto_de_espera():
    api = Wikimedia(dormir=lambda s: None)
    api.esperado = ESPERA_TOTAL - 0.5
    try:
        api._esperar(1)
        raise AssertionError("debió cortar")
    except SinTiempo:
        pass


def test_recorte_sin_rostro_devuelve_none():
    assert recortar_rostro(Image.new("RGB", (800, 900), "#808080")) is None


def test_credito():
    f = Foto(Image.new("RGB", (10, 10)), "Arturo Vidal", "Q1", "x.jpg", "Autor X", "CC BY-SA 3.0")
    assert f.credito() == "📷 Foto: Autor X, CC BY-SA 3.0, vía Wikimedia Commons (editada)"


def test_apellido_en_nombre_de_archivo():
    from agent.fotos import _apellido_en

    assert _apellido_en("Arturo Vidal Copiapó v Colo-Colo 20241110 41.jpg", "Arturo Vidal")
    assert _apellido_en("Charles-Aranguiz-2018-08-19.jpg", "Charles Aránguiz")
    assert not _apellido_en("Estadio Monumental 2020.jpg", "Arturo Vidal")


def test_estilo_por_tipo_de_noticia():
    from agent.render.palettes import ESTILOS, estilo_para

    assert estilo_para("MERCADO", es_rumor=True) == "radar"  # el rumor manda
    assert estilo_para("MERCADO") == "bloque"
    assert estilo_para("CHILE") == "zine"
    assert estilo_para("LA ROJA") == estilo_para("CHILENOS AFUERA") == "roja"
    assert estilo_para("CHAMPIONS") == estilo_para("EUROPA") == "acida"
    assert estilo_para("OTRA") == "zine"
    assert len(ESTILOS) == 5


def test_foto_solo_del_protagonista_del_titular():
    from agent.fotos import protagonistas

    personas = ["Marcelo Morales", "Javier Correa"]
    assert protagonistas(personas, "El picante festejo de Marcelo Morales") == ["Marcelo Morales"]
    assert protagonistas(personas, "Correa y Morales celebran") == personas
    # el titular no nombra a nadie: solo el primero de la lista, nunca el secundario
    assert protagonistas(["Pablo Guede", "Esteban Pavez"], "La U queda en el bombo 3") == [
        "Pablo Guede"
    ]
    assert protagonistas([], "Algo") == []
