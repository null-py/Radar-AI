---
name: provider-priority
description: Distingue proveedores preferidos y alternativos al ordenar tarifas verificadas de Radar AI.
metadata:
  version: "1.0.0"
---

# Prioridad de proveedor

Actívala después de verificar las tarifas. Recibe identidad confirmada, preferencias de la solicitud, estado y precio total de cada tarifa. Usa `radar.ranking`. Devuelve prioridad comercial y orden ascendente de precio dentro de cada estado. Usa la preferencia para desempatar y conserva proveedores alternativos elegibles. Un proveedor sin evidencia deja la identidad pendiente.

Prueba una alternativa más económica, un empate de precio y un proveedor sin identificar. Usa el total en la moneda solicitada y preserva depósito y cargos informativos en sus campos.
