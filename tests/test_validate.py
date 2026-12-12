from agent.validate import copia_textual, filtrar_hashtags, titular_copiado, validar
from tests.conftest import borrador, grupo, noticia

OK_REV = (True, [])
SIN_CIFRAS = ("sin_cifras", "")


def _confirmado():
    return grupo(
        noticia("Colo-Colo vence a la U en el Superclásico", "La Tercera"),
        noticia("Superclásico: los albos derrotan a la U", "ADN Radio"),
    )


def test_borrador_correcto_pasa(kw):
    res = validar(borrador(), _confirmado(), kw, OK_REV, SIN_CIFRAS)
    assert res.ok, res.motivos


def test_una_fuente_exige_segun(kw):
    g = grupo(noticia("Colo-Colo vence a la U en el Superclásico", "La Tercera"))
    assert not validar(borrador(), g, kw, OK_REV, SIN_CIFRAS).ok
    b = borrador(texto="Según La Tercera, Colo-Colo le ganó a la U en el Monumental.")
    res = validar(b, g, kw, OK_REV, SIN_CIFRAS)
    assert res.ok and any("una sola fuente" in a for a in res.avisos)


def test_rumor_sin_segun_se_descarta(kw):
    res = validar(borrador(es_rumor=True), _confirmado(), kw, OK_REV, SIN_CIFRAS)
    assert not res.ok


def test_revision_y_cifras(kw):
    assert not validar(borrador(), _confirmado(), kw, (False, ["inventó un gol"]), SIN_CIFRAS).ok
    assert not validar(borrador(), _confirmado(), kw, OK_REV, ("no_cuadra", "2-1")).ok
    res = validar(borrador(), _confirmado(), kw, OK_REV, ("no_contrastable", "liga chilena"))
    assert res.ok and any("no contrastables" in a for a in res.avisos)


def test_tema_vetado_es_aviso(kw):
    b = borrador(texto="Colo-Colo ganó, pero hubo violencia en las afueras del estadio.")
    res = validar(b, _confirmado(), kw, OK_REV, SIN_CIFRAS)
    assert res.ok and any("tema vetado" in a for a in res.avisos)


def test_copia_y_titular():
    fuente = "El delantero firmó por tres temporadas con el club tras pasar los exámenes médicos de rigor"
    assert copia_textual(
        "Atención: firmó por tres temporadas con el club tras pasar los exámenes médicos", [fuente]
    )
    # una frase hecha de nombres propios no es copia
    nombres = (
        "Este domingo se juega la final de la Copa Chile entre Colo Colo y la U en el Nacional"
    )
    assert not copia_textual(
        "Atención: la final de la Copa Chile entre Colo Colo y la U en el Nacional", [nombres]
    )
    assert not copia_textual("El atacante ya es nuevo jugador del club por tres años", [fuente])
    assert titular_copiado(
        "Colo-Colo vence a la U en el Superclásico", ["Colo-Colo vence a la U en el superclásico"]
    )


def test_hashtags_sin_repetir_y_maximo_5():
    tags = ["#A", "#B", "#C", "#D", "#E", "#F", "#G"]
    assert filtrar_hashtags(tags, ["#b"]) == ["#A", "#C", "#D", "#E", "#F"]
