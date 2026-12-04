# Plan de tratamiento y presupuesto

Pestaña **Planes y presupuestos** de la ficha clínica (solo odontólogos). Recepción ve la lista de planes
en el detalle del paciente y descarga los presupuestos en PDF, pero no los edita.

## Flujo

1. **Crear el plan:** nombre, tipo (primario o alternativo), odontólogo y notas (salen en el PDF).
2. **Agregar prestaciones:** prestación de la lista, fase (1, 2, 3…), diente FDI (y caras, solo en los
   tratamientos marcados «Pide las caras del diente», como resinas y sellantes) o boca completa,
   cantidad, precio (vacío = precio de lista) y descuento en monto o en %.
3. **Descuento a todo el plan:** un % o un monto que se reparte entre los ítems pendientes. Se guarda en
   cada ítem para que la cuenta del paciente también lo refleje.
4. **Presentar y aceptar:** botones de estado (borrador, presentado, aceptado, no aceptado, cerrado).
   Un plan no aceptado no se borra: queda para retomarlo.
5. **Registrar la sesión:** en **Evoluciones** se marcan los ítems hechos. Pasan a «realizado», suman a la
   cuenta del paciente y, si la prestación tiene una marca de odontograma y un diente, el diente queda
   marcado como tratamiento realizado. El plan pasa solo a «en curso», y a «terminado» cuando no queda nada.
   Desde el plan, el estado «Pendiente» de cada ítem abre la evolución con ese ítem ya elegido.
6. **Deshacer:** anular la evolución devuelve sus ítems a pendientes y anula las marcas del odontograma
   que creó. Un ítem realizado en una sesión no se anula directamente.

## Presupuesto en PDF

| Formato | Qué muestra |
| --- | --- |
| Detallado | Cada prestación con precio, descuento y total; subtotal por fase y total |
| Solo total | Las prestaciones sin precios, el ahorro por descuentos y el total |
| Sin montos | Solo las prestaciones (plan de tratamiento para el paciente) |

Todos llevan datos del paciente, fecha, odontólogo, notas, validez (30 días, cambia con
`CONSULTORIO_VALIDEZ_PRESUPUESTO_DIAS`) y líneas de firma. Cada descarga queda en el registro de accesos.

## Lista de precios

Los precios cargados son **de ejemplo** (USD), en `apps/clinica/datos/prestaciones_ejemplo.csv`.
Para poner los reales:

- **Desde el menú Precios** (solo el administrador): se cambian los precios en la tabla y se guardan de una vez;
  «Agregar tratamiento» crea uno nuevo, y «Editar» cambia nombre, categoría, marca de odontograma o lo
  desactiva. Los demás usuarios ven la lista sin poder cambiarla. Nada se borra: se desactiva.
- **Con un CSV propio** (mismas columnas: `codigo,nombre,categoria,precio,por_diente,usa_caras,marca_odontograma`):
  `python manage.py cargar_prestaciones mis_precios.csv`. Actualiza por código y crea las nuevas.

Cambiar un precio no cambia los planes ya hechos: cada ítem guarda el precio con que se presupuestó.
`build.sh` carga la lista de ejemplo solo si el catálogo está vacío.
