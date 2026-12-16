"""Abastecimiento: el problema del transporte, con PuLP."""

import pulp

from siq_proyecto.modelo import Proyecto


def transporte(p: Proyecto) -> dict:
    """Envíos de coste mínimo desde los orígenes hasta los destinos."""
    ab = p.abastecimiento
    if ab is None:
        raise ValueError("El proyecto no tiene datos de abastecimiento")
    plantas = {o.id: o.capacidad for o in ab.origenes}
    clientes = {d.id: d.demanda for d in ab.destinos}
    c = ab.coste_transporte
    m = pulp.LpProblem("transporte", pulp.LpMinimize)
    x = m.add_variable_dict("x", (list(plantas), list(clientes)), lowBound=0)
    m += pulp.lpSum(c[i][j] * x[i, j] for i in plantas for j in clientes)
    for i in plantas:
        m += pulp.lpSum(x[i, j] for j in clientes) <= plantas[i]
    for j in clientes:
        m += pulp.lpSum(x[i, j] for i in plantas) >= clientes[j]
    if not m.solve(pulp.HiGHS(msg=False)).has_solution:
        raise ValueError("Problema de transporte infactible (capacidad insuficiente)")
    coste = round(pulp.value(m.objective), 6)
    flujos = {}
    for (i, j), v in x.items():
        if v.value() > 1e-6:  # solo los envíos que no son cero
            flujos.setdefault(i, {})[j] = round(v.value(), 6)
    envios = "; ".join(f"{i}->{j}: {q:g}" for i, f in flujos.items() for j, q in f.items())
    modelo = (
        "Variables: x_ij >= 0, unidades enviadas del origen i al destino j.\n"
        "Formulación (PL): min sum_ij c_ij x_ij  s.a.  sum_j x_ij <= capacidad_i (cada origen), "
        "sum_i x_ij >= demanda_j (cada destino), x_ij >= 0.\n"
        f"Lectura: coste mínimo {coste:g} {p.moneda}; flujos no nulos: {envios}."
    )
    return {
        "coste": coste,
        "flujos": flujos,
        "modelo": modelo,
        "resumen": f"Coste mínimo de transporte: {coste:g} {p.moneda}, con los envíos {envios}.",
    }


def cerrar_plantas(p: Proyecto, n_plantas: int, con_coste_fijo: bool = False) -> dict:
    """Coste mínimo al mantener abiertas exactamente n_plantas."""
    ab = p.abastecimiento
    if ab is None:
        raise ValueError("El proyecto no tiene datos de abastecimiento")
    if not 1 <= n_plantas <= 3:
        raise ValueError("n_plantas debe estar entre 1 y 3")

    plantas = {o.id: o.capacidad for o in ab.origenes}
    clientes = {d.id: d.demanda for d in ab.destinos}
    fijo = {o.id: o.coste_fijo if con_coste_fijo else 0 for o in ab.origenes}
    c = ab.coste_transporte
    m = pulp.LpProblem("cerrar_plantas", pulp.LpMinimize)
    x = m.add_variable_dict("x", (list(plantas), list(clientes)), lowBound=0)
    y = m.add_variable_dict("y", (list(plantas),), cat="Binary")
    m += (
        pulp.lpSum(c[i][j] * x[i, j] for i in plantas for j in clientes)
        + pulp.lpSum(fijo[i] * y[i] for i in plantas)
    )
    m += pulp.lpSum(y[i] for i in plantas) == n_plantas
    for i in plantas:
        m += pulp.lpSum(x[i, j] for j in clientes) <= plantas[i] * y[i]
    for j in clientes:
        m += pulp.lpSum(x[i, j] for i in plantas) >= clientes[j]
    if not m.solve(pulp.HiGHS(msg=False)).has_solution:
        if n_plantas == 1:
            raise ValueError("Con n_plantas = 1 no se cubre la demanda")
        raise ValueError("Problema de transporte infactible (capacidad insuficiente)")

    coste = round(pulp.value(m.objective), 6)
    plantas_abiertas = [i for i in plantas if y[i].value() > 0.5]
    flujos = {}
    for (i, j), v in x.items():
        if v.value() > 1e-6:
            flujos.setdefault(i, {})[j] = round(v.value(), 6)
    envios = "; ".join(f"{i}->{j}: {q:g}" for i, f in flujos.items() for j, q in f.items())
    modelo = (
        "Variables: x_ij >= 0, unidades enviadas del origen i al destino j; "
        "y_i binaria, 1 si la planta i permanece abierta.\n"
        "Formulación (PLNE): min sum_ij c_ij x_ij + sum_i fijo_i y_i; "
        "s.a. sum_j x_ij <= capacidad_i y_i, sum_i x_ij >= demanda_j, "
        "sum_i y_i = n_plantas.\n"
        f"Lectura: coste mínimo {coste:g} {p.moneda}; plantas abiertas: "
        f"{', '.join(plantas_abiertas)}; flujos no nulos: {envios}."
    )
    return {
        "coste": coste,
        "plantas_abiertas": plantas_abiertas,
        "flujos": flujos,
        "modelo": modelo,
        "resumen": (
            f"Coste mínimo: {coste:g} {p.moneda}; plantas abiertas: "
            f"{', '.join(plantas_abiertas)}, con los envíos {envios}."
        ),
    }

def localizar_planta(p: Proyecto) -> dict:
    """Localiza plantas nuevas con el menor coste de construcción, mantenimiento y transporte."""
    ab = p.abastecimiento
    if ab is None:
        raise ValueError("El proyecto no tiene datos de abastecimiento")
    if not ab.candidatos:
        raise ValueError("El proyecto no tiene candidatas para construir plantas")

    plantas = {o.id: o for o in ab.candidatos}
    clientes = {d.id: d.demanda for d in ab.destinos}
    fijo = {i: plantas[i].coste + plantas[i].mantenimiento for i in plantas}
    c = ab.coste_transporte
    m = pulp.LpProblem("localizar_planta", pulp.LpMinimize)
    x = m.add_variable_dict("x", (list(plantas), list(clientes)), lowBound=0)
    y = m.add_variable_dict("y", (list(plantas),), cat="Binary")
    m += (
        pulp.lpSum(c[i][j] * x[i, j] for i in plantas for j in clientes)
        + pulp.lpSum(fijo[i] * y[i] for i in plantas)
    )
    for i in plantas:
        m += pulp.lpSum(x[i, j] for j in clientes) <= plantas[i].capacidad * y[i]
    for j in clientes:
        m += pulp.lpSum(x[i, j] for i in plantas) >= clientes[j]
    localizaciones = {planta.localizacion for planta in plantas.values()}
    for localizacion in localizaciones:
        m += pulp.lpSum(
            y[i] for i in plantas if plantas[i].localizacion == localizacion
        ) <= 1
    if not m.solve(pulp.HiGHS(msg=False)).has_solution:
        raise ValueError("Problema de localización infactible (capacidad insuficiente)")

    coste = round(pulp.value(m.objective), 6)
    candidatas = [i for i in plantas if y[i].value() > 0.5]
    coste_fijo = round(sum(fijo[i] for i in candidatas), 6)
    flujos = {}
    for (i, j), v in x.items():
        if v.value() > 1e-6:
            flujos.setdefault(i, {})[j] = round(v.value(), 6)
    envios = "; ".join(f"{i}->{j}: {q:g}" for i, f in flujos.items() for j, q in f.items())
    modelo = (
        "Variables: x_ij >= 0, unidades enviadas de la candidata i al destino j; "
        "y_i binaria, 1 si se construye la candidata i.\n"
        "Formulación (PLNE): min sum_ij c_ij x_ij + sum_i (coste_i + mantenimiento_i) y_i; "
        "s.a. sum_j x_ij <= capacidad_i y_i, sum_i x_ij >= demanda_j y por localización "
        "sum_i y_i <= 1.\n"
        f"Lectura: coste mínimo {coste:g} {p.moneda}, coste fijo {coste_fijo:g} "
        f"{p.moneda}; candidatas: {', '.join(candidatas)}; flujos no nulos: {envios}."
    )
    return {
        "coste": coste,
        "candidatas": candidatas,
        "coste_fijo": coste_fijo,
        "flujos": flujos,
        "modelo": modelo,
        "resumen": (
            f"Coste mínimo de localización: {coste:g} {p.moneda} "
            f"(coste fijo {coste_fijo:g} {p.moneda}); candidatas: "
            f"{', '.join(candidatas)}, con los envíos {envios}."
        ),
    }
