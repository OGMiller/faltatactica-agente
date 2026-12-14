from agent.filter import (
    agrupar,
    coincidencias,
    mismo_hecho,
    motivo_descarte,
    seleccionar,
    ya_cubierto,
)
from tests.conftest import noticia


def test_coincidencias_palabra_completa_y_prefijo(kw):
    assert coincidencias("Colo-Colo anotó un gol", kw.futbol)
    assert not coincidencias("Se jugó al golf en Viña", ["gol"])
    assert coincidencias("Investigan asesinato de hincha", kw.vetados) == ["asesin*"]


def test_descarta_otros_deportes_y_en_vivo(kw):
    assert motivo_descarte(noticia("Jarry avanza en el ATP de Santiago"), "futbol", kw).startswith(
        "otro deporte"
    )
    assert "en vivo" in motivo_descarte(noticia("En vivo: Colo-Colo vs. la U"), "futbol", kw)
    assert (
        motivo_descarte(noticia("Sube el precio del pan en Santiago"), "futbol", kw)
        == "no es de fútbol"
    )
    assert motivo_descarte(noticia("Colo-Colo confirma a su nuevo entrenador"), "futbol", kw) == ""
    # feeds solo de fútbol no exigen palabras clave
    assert motivo_descarte(noticia("Isco eclipsa a Zabiri"), "ninguno", kw) == ""


def test_mismo_hecho():
    assert mismo_hecho(
        "Colo-Colo vence a la U en el Superclásico del Monumental",
        "Superclásico: Colo-Colo derrota a Universidad de Chile en el Monumental",
    )
    assert not mismo_hecho(
        "Real Madrid ficha a un lateral", "Colo-Colo vence a la U en el Superclásico"
    )


def test_agrupar_y_confirmacion():
    a = noticia("Alexis Sánchez vuelve a la Roja para las Eliminatorias", "La Tercera")
    b = noticia("La Roja: Alexis Sánchez regresa a la selección para Eliminatorias", "ADN Radio")
    c = noticia("Bayern golea al Dortmund en la Bundesliga", "AS", region="europa")
    grupos = agrupar([a, b, c])
    assert len(grupos) == 2
    roja = next(g for g in grupos if g.region == "chile")
    assert roja.confirmada
    assert sorted(roja.medios) == ["ADN Radio", "La Tercera"]
    europa = next(g for g in grupos if g.region == "europa")
    assert not europa.confirmada


def test_oficial_confirma_solo():
    g = agrupar([noticia("ANFP fija la programación de la última fecha", "ANFP", oficial=True)])[0]
    assert g.confirmada


def test_seleccionar_mezcla_regiones():
    grupos = agrupar(
        [
            noticia("Colo-Colo anuncia refuerzo para el próximo torneo", "La Tercera"),
            noticia("Colo-Colo anuncia refuerzo de cara al torneo", "ADN Radio"),
            noticia("Universidad Católica presenta a su nuevo técnico", "La Cuarta"),
            noticia(
                "Manchester City empata con Chelsea en un duelo caótico",
                "BBC Sport",
                region="europa",
            ),
        ]
    )
    elegidos = seleccionar(grupos, 2)
    assert {g.region for g in elegidos} == {"chile", "europa"}


def test_ya_cubierto():
    g = agrupar([noticia("Colo-Colo vence a la U en el Superclásico del Monumental")])[0]
    assert ya_cubierto(g, ["Superclásico: Colo-Colo vence a la U en el Monumental"])
    assert not ya_cubierto(g, ["Bayern golea al Dortmund"])


def test_mismo_medio_con_dos_nombres_cuenta_una_vez():
    g = agrupar(
        [
            noticia("Beccacece quería un último baile con La Roja", "AlAireLibre.cl"),
            noticia("Beccacece y su último baile con La Roja dorada", "Al Aire Libre"),
        ]
    )[0]
    assert len(g.medios) == 1 and not g.confirmada
    assert len(agrupar([noticia("x y z w", "BioBioChile")])[0].medios) == 1


def test_pronosticos_excluidos(kw):
    assert motivo_descarte(noticia("Pronósticos Colo Colo vs la U"), "ninguno", kw)


def test_fuera_de_nicho_por_titulo_o_url(kw):
    catalana = noticia(
        "Tres duelos culminan la jornada 12",
        url="https://www.mundodeportivo.com/futbol/futbol-catala/20261214/1004262750/x.html",
    )
    assert "fuera del nicho" in motivo_descarte(catalana, "ninguno", kw)
    assert "fuera del nicho" in motivo_descarte(noticia("Inter Miami gana la MLS"), "ninguno", kw)
    assert motivo_descarte(noticia("Colo-Colo cae ante la U en la final"), "ninguno", kw) == ""
