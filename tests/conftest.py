from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent.filter import cargar_palabras
from agent.modelos import Borrador, Grupo, Noticia

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def kw():
    return cargar_palabras(RAIZ / "config" / "keywords.yaml")


def noticia(titulo, medio="La Tercera", resumen="", oficial=False, region="chile", url=None):
    return Noticia(
        id=(url or titulo)[:16],
        titulo=titulo,
        url=url or f"https://ejemplo.cl/{abs(hash(titulo))}",
        resumen=resumen,
        medio=medio,
        feed="test",
        region=region,
        publicada=datetime.now(UTC),
        oficial=oficial,
    )


def borrador(**kw):
    base = dict(
        id_grupo="g1",
        titular="El Cacique se queda con el clásico en el Monumental",
        bajada="Triunfo albo en casa.",
        texto="Colo-Colo le ganó a la U en el Monumental y sigue en la pelea.",
        hashtags=["#ColoColo", "#Superclasico"],
        categoria="CHILE",
        es_rumor=False,
        tema_sensible=False,
        partido=None,
    )
    base.update(kw)
    return Borrador(**base)


def grupo(*noticias):
    return Grupo(list(noticias))
