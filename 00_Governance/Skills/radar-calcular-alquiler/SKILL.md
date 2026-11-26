---
name: radar-calcular-alquiler
description: Calcula precio diario y costo marginal diario de autos de alquiler en Radar AI. Úsala al comparar tarifas, duraciones o alternativas de alquiler.
metadata:
  version: "1.0.0"
---

# Calcular tarifas de alquiler

1. Usa el total de la tarifa en su moneda y la duración entre los instantes de recogida y devolución con zona horaria. Divide los segundos transcurridos entre 86.400. Calcula el precio diario como total dividido por los días de alquiler. Conserva precisión en el cálculo y redondea para mostrar.
2. Lee `02_Project_Definition/TEST-OPT-001.md` para comparar duraciones con recogida fija. Conserva ubicación, hora local de devolución y condiciones comerciales. Usa la tarifa mínima de cada duración dentro de un grupo comparable. Compara duraciones consecutivas y calcula el costo marginal diario como (precio nuevo menos precio anterior) dividido entre (días nuevos menos días anteriores). La duración adicional debe ser positiva. Conserva diferencias negativas.
3. Presenta por separado los rankings de precio total, precio diario y costo marginal por día adicional. Identifica moneda, comparación de origen, diferencia total y días adicionales. Explica que los resultados proceden del alcance observado. Marca las cifras de capturas manuales como observadas hasta la verificación independiente y deja pendientes los datos ausentes o contradictorios.
4. Si la pregunta es si conviene cambiar de vehículo, distingue la comparación de duraciones de un itinerario que cubra todos los tramos. Para calificar una ruta, verifica continuidad, sucursales, horario de transición, traslados y cargos obligatorios. Si falta un costo necesario, deja el total combinado pendiente. Muestra depósitos y franquicias por separado.
