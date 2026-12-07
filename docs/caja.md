# Cobros y caja del día

Recepción y odontólogos pueden cobrar. Todo se registra en dólares (la moneda del consultorio), y los pagos
en bolívares guardan además el monto en Bs y la tasa usada.

## Pantallas

| Pantalla | Dónde | Qué hace |
| --- | --- | --- |
| Cobrar | Ficha del paciente → «Cobrar», Caja → «Pacientes de este día», agenda (cita atendida) | Registra un pago y lleva al recibo |
| Recibo | Después de cobrar, o desde cualquier lista de pagos | PDF en media carta, con número, monto, medio, Bs y tasa, saldo de la cuenta y firma de quien recibe. Si se anula, sale con marca «ANULADO» |
| Estado de cuenta | Ficha del paciente → «Ver estado de cuenta» | Cargos (lo realizado en sesiones) y abonos (pagos) con saldo corrido, planes y pagos anulados |
| Caja del día | Menú: «Cobros del día» (administrador) o «Caja del día» (recepción) | Totales por medio de pago (USD y Bs), por odontólogo (cobrado y realizado), lista de pagos, cierre, pacientes del día y pacientes con deuda. Se puede ver cualquier día e imprimir |

## Qué tratamientos paga cada cobro

Al cobrar se marcan los tratamientos del plan que el paciente está pagando (uno o varios). Vienen marcados los que
se hicieron hoy. Cada uno trae «A pagar ahora» con lo que le falta; el monto del pago se llena con la suma.

- **Abono:** si el paciente paga menos de lo que falta, se baja «A pagar ahora». El tratamiento queda **abonado**
  (no pagado) hasta completar su total en otro cobro.
- **Saldo a favor:** lo que entregue de más, o un pago sin tratamientos marcados, queda como saldo a favor. En el
  siguiente cobro se marca «Usar primero su saldo a favor» y se aplica a los tratamientos elegidos (del pago más
  antiguo al más nuevo). Para pagar solo con saldo a favor, se deja el monto vacío.
- **Materiales de casa dental:** lo pagado a un tratamiento cubre primero su material, así se sabe cuándo el
  material ya está pagado aunque el tratamiento siga abonado.
- El recibo, el estado de cuenta y el plan (columna «Pago») muestran qué está pagado, abonado o sin pagar.
- Anular un pago devuelve sus tratamientos a «sin pagar». Anular un tratamiento devuelve lo aplicado al saldo a favor.
- La liquidación no cambia: cada pago cuenta por su fecha, su monto y su odontólogo, como antes.
- **Pagos anteriores a este cambio:** se asignaron solos a los tratamientos ya realizados de cada paciente, en orden
  (el pago más antiguo al tratamiento más antiguo). Lo que sobró quedó como saldo a favor.

## Medios de pago

| Medio | Entra en | Qué se escribe |
| --- | --- | --- |
| Efectivo en dólares, Zelle, Otro | USD | Monto en USD |
| Efectivo en bolívares, Pago móvil, Transferencia en bolívares, Punto de venta | Bs | Monto en Bs y tasa (o monto en USD y tasa); el otro se calcula |

Si se escriben los bolívares, ese es el dato que manda: los dólares abonados = Bs ÷ tasa, redondeado a céntimos.
La tasa se prellena con la última usada ese día.

## Cierre de caja

Al final del día alguien cuenta el efectivo (dólares y bolívares) y cierra. El sistema guarda los totales del momento
y la diferencia entre lo esperado y lo contado. Con la caja cerrada no se registran ni anulan pagos de ese día.
Para corregir algo se **reabre** con motivo (queda en el historial) y se cierra de nuevo.

## Liquidación de odontólogos

Cada odontólogo deja un porcentaje a la clínica. El administrador lo fija en Caja → Liquidación → «Porcentajes»
(o en Software → Usuarios). Cada pago guarda el porcentaje vigente al cobrar, así que cambiarlo después no
altera lo ya cobrado. El reporte «Liquidación» muestra, para un período (por defecto la semana en curso), lo cobrado
por cada odontólogo, la parte de la clínica y lo que le toca, con el detalle de pagos y descarga para Excel (CSV).
Los pagos sin odontólogo asignado no entran y se avisan aparte.

## Supuestos (por confirmar)

- El porcentaje se aplica sobre lo **cobrado**, no sobre lo presupuestado ni lo realizado.
- Administrador y recepción ven la liquidación de todos; cada odontólogo ve solo la suya. Solo el administrador
  cambia porcentajes.

- Cada pago se atribuye a un odontólogo, que se elige al cobrar. Se prellena con quien atendió al paciente ese día,
  si no con el de su cita de hoy, si no con el de su plan en curso. «Por odontólogo» es lo **cobrado**; al lado se
  muestra lo **realizado** en sus sesiones del día (no es dinero).
- La tasa la escribe recepción (por ejemplo, la del BCV). No se consulta en internet.
- El pago queda con la fecha y hora en que se registra; no se puede registrar con fecha atrasada.
- El número de recibo es el número interno del pago (puede saltar números si algo falla al guardar).
- El recibo no es factura fiscal. La facturación fiscal requiere un proveedor autorizado.
- Cualquier usuario puede anular un pago o reabrir la caja, siempre con motivo; queda quién y cuándo.
- Un pago puede ir a un plan o a la cuenta en general. El saldo es por paciente, no por plan.

## Materiales de casa dental

Algunos tratamientos llevan materiales especiales comprados en casas dentales (coronas de laboratorio, implantes, injertos…). Se registran en el plan del paciente, en «Material de casa dental» (o con «+ agregar» en la columna Materiales del tratamiento): material, casa dental, monto, fecha de compra y odontólogo.

- **Paciente:** el monto se suma al total del tratamiento, así que entra en el presupuesto, el estado de cuenta y el saldo.
- **Liquidación:** el material se resta de lo cobrado por el odontólogo antes de repartir. Clínica y odontólogo se reparten el neto con el porcentaje del odontólogo al registrar el material. Entra en el período por su **fecha de compra**.
- Un material mal cargado se anula con motivo; deja de cobrarse y de restarse.
- La liquidación abre por defecto en **esta semana** (lunes a hoy) y tiene atajos de semana pasada, este mes y mes pasado.

## Tasa EURO del BCV y calculadora en bolívares

- El programa guarda la tasa oficial del euro del BCV (bcv.org.ve) por «fecha valor» y la propone al cobrar
  en bolívares: **monto en divisas × tasa EURO BCV = bolívares a cobrar**. El saldo del paciente baja por el
  monto en divisas.
- Se descarga sola, sin cron ni costo extra: mientras alguien use el programa, como mucho cada 30 minutos se
  revisa en segundo plano si falta la tasa de hoy (`apps/caja/tasa_bcv.py`). Opcional para un cron o el
  Programador de tareas de Windows: `python manage.py actualizar_tasa`. Se apaga con `TASA_BCV_AUTOMATICA=0`.
- Respaldo manual: Cobros → **Tasa BCV**. El administrador escribe o corrige la tasa (se acepta tal cual la
  copia del BCV, `1.013,25437333`); la escrita a mano no la pisa la descarga. Si no hay ninguna tasa, o la
  guardada tiene más de 4 días, cualquiera puede escribir la tasa en el mismo cobro.
- Recepción y odontólogos no cambian la tasa del día al cobrar; el administrador sí.
- Si la página del BCV cambia de forma, la descarga avisa el error en la página de la tasa y se sigue con la
  última guardada. Un salto de más de 25 % frente a la anterior no se guarda solo.
