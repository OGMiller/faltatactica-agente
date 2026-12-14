"""Lectura del artículo completo y citas textuales verificadas."""

from agent.articulo import extraer_cuerpo
from agent.validate import revisar_citas

LARGO = "El técnico explicó en conferencia que el equipo tuvo pasajes de buen fútbol."


def test_extrae_parrafos_del_articulo_sin_menus():
    html = f"""<html><body><nav><p>{"Menú " * 20}</p></nav>
    <article><p>{LARGO}</p><p>"Fuimos superiores, merecimos ganar la final", dijo el DT tras
    el partido en el estadio.</p><p>Corto</p></article>
    <footer><p>Todos los derechos reservados a este medio de comunicación nacional.</p></footer>
    </body></html>"""
    cuerpo = extraer_cuerpo(html)
    assert LARGO in cuerpo
    assert "Fuimos superiores" in cuerpo
    assert "Menú" not in cuerpo and "derechos" not in cuerpo and "Corto" not in cuerpo


def test_html_roto_no_revienta():
    assert extraer_cuerpo("<p>sin cerrar") == ""


def test_citas_deben_estar_en_la_fuente_y_ser_breves():
    fuentes = ['Mosa dijo: "Fuimos superiores, merecimos ganar la final" tras el partido.']
    assert (
        revisar_citas('Mosa fue claro: "Fuimos superiores, merecimos ganar la final".', fuentes)
        == []
    )
    inventada = revisar_citas('Mosa dijo: "Fuimos muy superiores y ganamos bien".', fuentes)
    assert inventada and "no aparece" in inventada[0]
    larga = " ".join(["palabra"] * 35)
    assert "más de" in revisar_citas(f'Dijo: "{larga}"', [larga])[0]
