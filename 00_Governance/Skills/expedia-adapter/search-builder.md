# Preparación de búsqueda

Valida la solicitud v2. Usa la hora local de cada tramo y el ID Rapid de la región aeroportuaria, o el área resuelta mediante coordenadas. Aplica moneda, idioma, país de venta y perfil asignado. En Rapid usa `sort=total_price` y los filtros `refundable` y `vendor_collect`. La edad real se usa para resolver suplementos cuando corresponde. Con edad desconocida usa el valor técnico 40 y registra un precio provisional. Conserva a los proveedores alternativos.
