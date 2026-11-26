# Arquitectura y evaluación

El orquestador `radar.agent` controla cada ejecución. Input Manager y Validator operan en `radar.input`. Search Engine, resolución de ubicación y captura web operan en el agente anfitrión, con las instrucciones de `AGENTS.md`. `radar.source` valida lotes y normaliza su envoltorio. Verification y Comparison están en `radar.verify`. Reporting Engine y persistencia están en `radar.report`. Los registros por ejecución guardan configuración efectiva, versiones de skills, fecha, duración, ofertas, verificaciones e incidentes. El historial vive en `04_Logs`.

## Conjunto de referencia

Para evaluar una plataforma, recopilar tarifas observadas junto con sus páginas de detalle y políticas en el mismo intervalo de consulta. Etiquetar las variables y los estados de forma independiente antes de comparar los resultados del agente. Incluir prepago, precio parcial, bloqueo de tarjeta, cambio de moneda, horarios inconsistentes, tarifa agotada y términos ambiguos. Registrar el universo de ofertas evaluable en la plataforma para poder estimar cobertura. Una corrección del supervisor se registra con el identificador de ejecución en `04_Logs/OPERATOR`.

| Métrica | Cálculo |
| --- | --- |
| Precisión | Verificadas correctas / verificadas revisadas |
| Cobertura | Elegibles encontradas / elegibles del conjunto de referencia |
| Exactitud de variables | Campos normalizados correctos / campos con etiqueta de referencia |
| Tasa de verificación | Verificadas / ofertas encontradas |
| Errores de extracción | Campos extraídos que contradicen la evidencia publicada |
| Intervención humana | Ejecuciones con intervención / ejecuciones |
| Tiempo | Duración del motor y, en una evaluación de plataforma, duración desde el inicio de la navegación |
| Reincidencia | Repeticiones de cada tipo de error tras su primera observación |
| Falsos positivos | Verificadas que incumplen al menos un requisito |

Si un denominador carece de datos, registrar la métrica como no evaluable. El criterio de aceptación es cero falsos positivos en las ofertas auditadas, con evidencia suficiente de todos los requisitos obligatorios. Registrar también el tamaño y el alcance de la muestra.
