# Modelo de datos (fase 1)

Nueve tablas del consultorio, más la de usuarios. El **plan de tratamiento** las une:
de él cuelgan las citas, los ítems a realizar y los pagos.

```mermaid
erDiagram
    PACIENTE ||--o{ PLAN_TRATAMIENTO : tiene
    PACIENTE ||--o{ CITA : agenda
    PACIENTE ||--o{ EVOLUCION : tiene
    PACIENTE ||--o{ REGISTRO_ODONTOGRAMA : tiene
    PACIENTE ||--o{ PAGO : hace
    PACIENTE ||--o{ ARCHIVO : tiene
    PACIENTE ||--o{ ANTECEDENTES : "versiona"
    PACIENTE ||--o{ EXAMEN_CLINICO : tiene
    PLAN_TRATAMIENTO ||--o{ ITEM_PLAN : incluye
    PLAN_TRATAMIENTO ||--o{ CITA : agrupa
    PLAN_TRATAMIENTO ||--o{ PAGO : recibe
    PRESTACION ||--o{ ITEM_PLAN : "se presupuesta en"
    EVOLUCION ||--o{ ITEM_PLAN : "marca realizados"
    EVOLUCION ||--o{ REGISTRO_ODONTOGRAMA : "actualiza diente"
    EVOLUCION ||--o{ ARCHIVO : adjunta
    CITA ||--o{ EVOLUCION : deja
```

| Tabla | App | Qué guarda | Se anula en vez de borrarse |
| --- | --- | --- | --- |
| `Paciente` | pacientes | Datos personales y administrativos; dentición (solo odontólogo) | Se desactiva (`activo`) |
| `Antecedentes` | clinica | Anamnesis: motivo, antecedentes médicos, alergias, medicamentos, hábitos (JSON, ver `docs/ficha-clinica.md`) | Nunca se edita: cada cambio es una versión nueva |
| `ExamenClinico` | clinica | Examen extra e intraoral, oclusión y diagnóstico de una fecha (JSON) | Sí |
| `Cita` | agenda | Fecha, estado (agendada, confirmada, atendida, no asistió, cancelada), plan opcional | Se cancela |
| `Prestacion` | clinica | Catálogo con precio de lista y marca que deja en el odontograma | Se desactiva |
| `PlanTratamiento` | clinica | Primario o alternativo, estado, descuento total | Queda como "no aceptado" |
| `ItemPlan` | clinica | Prestación por diente, caras o boca completa; fase, precio, descuento, estado | Sí |
| `Evolucion` | clinica | Lo que se hizo en la sesión | Sí |
| `RegistroOdontograma` | clinica | Una marca en un diente FDI y sus caras | Sí, y versiona |
| `Archivo` | clinica | Rx, fotos y documentos | Sí |
| `Pago` | caja | Monto en USD, medio, Bs y tasa si entró en bolívares, odontólogo, referencia, plan y cita opcionales | Sí |
| `CierreCaja` | caja | Cierre de un día: efectivo contado y totales del momento | Sí (se reabre con motivo) |

## Anulación

Las tablas marcadas heredan de `Anulable` (`apps/cuentas/mixins.py`): `anulado`, `motivo_anulacion`,
`anulado_por`, `anulado_en`, además de `creado_por` y `creado_en`. `delete()` lanza un error, también
en lote, y el admin no muestra el botón de borrar. Para corregir algo se anula con `registro.anular(usuario, motivo)`
y se crea uno nuevo.

## Versiones del odontograma

No hay una tabla de versiones: el odontograma es la suma de registros vigentes, y como nada se edita ni
se borra, el estado de cualquier día se reconstruye con
`RegistroOdontograma.objects.filter(paciente=p).version_al(dia)`. `versiones()` lista los días en que hubo cambios.
Esto da "una versión por día", parecido a las versiones de 24 h de la especificación.

## Saldo

`Paciente.saldo()` = valor de los ítems **realizados** (vigentes) − pagos vigentes. Positivo: debe.
Lo presupuestado y no realizado no cuenta como deuda.

## Roles

| Rol | Ve |
| --- | --- |
| Odontólogo | Todo |
| Recepción | Agenda, datos básicos de pacientes, caja y presupuestos en PDF. **No** ficha clínica, antecedentes ni edición de planes |

Se controla con los decoradores `cualquier_rol` y `solo_odontologo` (`apps/cuentas/permisos.py`).
