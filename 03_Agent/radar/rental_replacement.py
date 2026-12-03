"""Evaluate replacement economics independently of itinerary routing."""

from datetime import timedelta
import re

from .evidence import MAX_AGE
from .model import amount, instant, label


def evaluate_replacement(item, as_of):
    current, new = item["actual"], item["nueva"]
    result = {"reserva_id": current.get("id"), "oferta_id": new.get("id"), "ahorro_neto": None,
              "moneda": current.get("moneda"), "sustitucion_completada": False}
    if current.get("estado") == "no_realizada":
        return {**result, "estado": "comparar_ofertas", "pendientes": []}
    if current.get("estado") not in {"confirmada", "iniciada"}:
        raise ValueError("Estado de reserva desconocido.")
    pending = [key for key in ("total", "moneda", "inicio", "fin", "recogida", "devolucion", "fuente")
               if any(record.get(key) in (None, "") for record in (current, new))]
    if "moneda" not in pending and any(
            not re.fullmatch(r"[A-Z]{3}", str(record["moneda"])) for record in (current, new)):
        pending.append("moneda")
    if current.get("total") is not None and new.get("total") is not None:
        current_cost, new_cost = amount(current["total"]), amount(new["total"])
    if any(new.get(key) is not True for key in ("disponible", "condiciones_equivalentes")):
        pending.append("disponibilidad_o_condiciones")
    if (not new.get("verificada_en") or
            not timedelta(0) <= as_of - instant(new["verificada_en"]) <= timedelta(seconds=MAX_AGE)):
        pending.append("vigencia_nueva_oferta")
    if item.get("cargos_adicionales") is None or not label(item.get("fuente_cargos")):
        pending.append("cargos_adicionales")
    if pending:
        return {**result, "estado": "sin_datos_suficientes", "pendientes": pending}
    if (current["moneda"] != new["moneda"] or current["recogida"] != new["recogida"]
            or current["devolucion"] != new["devolucion"] or instant(current["fin"]) != instant(new["fin"])):
        return {**result, "estado": "no_equivalente", "pendientes": []}

    active = current["estado"] == "iniciada" or as_of >= instant(current["inicio"])
    if active:
        if not current.get("terminacion_en") or current.get("costo_retenido") is None or (
                current.get("devolucion_anticipada_confirmada") is not True):
            return {**result, "estado": "evaluar_devolucion_anticipada",
                    "pendientes": ["hora_y_costo_total_de_terminacion"]}
        if not as_of <= instant(current["terminacion_en"]) == instant(new["inicio"]) < instant(current["fin"]):
            return {**result, "estado": "no_equivalente", "pendientes": []}
        retained = amount(current["costo_retenido"])
    else:
        if instant(current["inicio"]) != instant(new["inicio"]):
            return {**result, "estado": "no_equivalente", "pendientes": []}
        deadline = current.get("cancelacion_limite")
        free = (current.get("cancelacion_gratuita") is True and deadline and
                as_of < instant(deadline) <= instant(current["inicio"]))
        if free and current.get("penalizacion") is not None and amount(current["penalizacion"]) != 0:
            return {**result, "estado": "contradictorio", "pendientes": ["penalizacion_y_cancelacion_gratuita"]}
        if not free and current.get("penalizacion") is None:
            return {**result, "estado": "sin_datos_suficientes", "pendientes": ["penalizacion_vigente"]}
        retained = DecimalZero if free else amount(current["penalizacion"])

    if current.get("prepago_realizado") is not False:
        if current.get("reembolso") is None or current.get("prepago") is None:
            return {**result, "estado": "sin_datos_suficientes", "pendientes": ["prepago_y_reembolso"]}
        prepaid, refund = amount(current["prepago"]), amount(current["reembolso"])
        if refund > prepaid or prepaid - refund > retained:
            return {**result, "estado": "contradictorio", "pendientes": ["reembolso_y_costo_retenido"]}
    extra = amount(item["cargos_adicionales"])
    savings = current_cost - new_cost - retained - extra
    new_confirmed = new.get("reserva_confirmada") is True and label(new.get("confirmacion_id"))
    completed = bool(new_confirmed and current.get("cierre_confirmado") is True
                     and label(current.get("cierre_id")))
    state = ("sustitucion_completada" if completed else "no_conviene" if savings <= 0 else
             "nueva_reserva_confirmada" if new_confirmed else "evaluar_sustitucion")
    return {**result, "estado": state, "ahorro_neto": str(savings),
            "costo_actual": str(current_cost), "costo_nueva": str(new_cost),
            "costo_retenido": str(retained), "cargos_adicionales": str(extra),
            "fuente_actual": current["fuente"], "fuente_nueva": new["fuente"],
            "fuente_cargos": item["fuente_cargos"], "sustitucion_completada": completed, "pendientes": []}


DecimalZero = amount(0)
