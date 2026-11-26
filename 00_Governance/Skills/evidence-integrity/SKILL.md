---
name: evidence-integrity
description: Audita el origen, alcance, vigencia e identidad de la evidencia comercial de cada tarifa de Radar AI.
metadata:
  version: "1.0.0"
---

# Integridad de evidencia

Actívala al examinar claims de una tarifa. Recibe la matriz de condiciones y los datos originales de cada variable. Usa `radar.evidence`, el contrato v2 y una revisión independiente cuando haya citas en texto libre. Devuelve los campos respaldados y los motivos de incertidumbre. La evidencia debe identificar la misma tarifa, el mismo itinerario y el ámbito pertinente.

En datos estructurados vuelve a derivar el valor. En citas, contrasta el texto con el original y registra el valor revisado. Si una política corresponde a otro proveedor, una cita caducó o un total difiere del desglose, deja la condición pendiente. Conserva referencias sanitizadas y excluye enlaces con tokens.

Prueba un total modificado, una cita sin revisión, una cita contrastada, un token en URL y una política de otra tarifa.
