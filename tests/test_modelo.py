from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from siq_proyecto.modelo import Abastecimiento, Actividad, Proyecto, cargar, guardar

EJEMPLO = Path(__file__).parent.parent / "proyectos" / "ejemplo.yaml"


def test_carga_el_ejemplo():
    p = cargar(EJEMPLO)
    assert len(p.actividades) == 6
    assert p.actividades[2].precedentes == ["A", "B"]
    assert p.abastecimiento is not None
    assert len(p.abastecimiento.origenes) == 3
    assert len(p.abastecimiento.destinos) == 5
    assert p.abastecimiento.candidatos[0].localizacion == "1"


def test_guardar_y_volver_a_cargar(tmp_path):
    p = cargar(EJEMPLO)
    guardar(p, tmp_path / "copia.yaml")
    assert cargar(tmp_path / "copia.yaml") == p


def test_modelos_aplican_valores_por_defecto_sin_compartir_listas():
    primera = Actividad(id="A", duracion=1)
    segunda = Actividad(id="B", duracion=2)
    proyecto = Proyecto(nombre="Prueba")

    primera.precedentes.append("X")
    proyecto.actividades.append(primera)

    assert segunda.precedentes == []
    assert Proyecto(nombre="Otro").actividades == []
    assert proyecto.unidad_tiempo == "días"
    assert proyecto.moneda == "€"
    assert proyecto.abastecimiento is None


@pytest.mark.parametrize(
    "datos",
    [
        {"id": "A", "duracion": -1},
        {"id": "A", "duracion": 1, "reduccion_max": -1},
    ],
)
def test_actividad_rechaza_duraciones_o_reducciones_negativas(datos):
    with pytest.raises(ValidationError):
        Actividad.model_validate(datos)


def test_abastecimiento_valida_y_construye_modelos_anidados():
    datos = {
        "origenes": [{"id": "P1", "capacidad": 12, "coste_fijo": 3}],
        "destinos": [{"id": "C1", "demanda": 8}],
        "candidatos": [
            {
                "id": "1-S",
                "localizacion": "1",
                "coste": 10,
                "capacidad": 12,
                "mantenimiento": 2,
            }
        ],
        "coste_transporte": {"P1": {"C1": 1.5}},
    }

    abastecimiento = Abastecimiento.model_validate(datos)

    assert abastecimiento.origenes[0].capacidad == 12
    assert abastecimiento.destinos[0].demanda == 8
    assert abastecimiento.candidatos[0].mantenimiento == 2
    assert abastecimiento.coste_transporte["P1"]["C1"] == 1.5


def test_cargar_rechaza_un_proyecto_que_no_cumple_el_esquema(tmp_path):
    ruta = tmp_path / "invalido.yaml"
    ruta.write_text("nombre: Proyecto inválido\nactividades:\n- id: A\n  duracion: -1\n", encoding="utf-8")

    with pytest.raises(ValidationError):
        cargar(ruta)


def test_guardar_omite_campos_opcionales_nulos(tmp_path):
    ruta = tmp_path / "minimo.yaml"

    guardar(Proyecto(nombre="Proyecto válido"), ruta)

    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    assert datos == {
        "nombre": "Proyecto válido",
        "unidad_tiempo": "días",
        "moneda": "€",
        "actividades": [],
    }
