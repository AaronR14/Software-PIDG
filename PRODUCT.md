# Product

<!-- impeccable:product-schema 1 -->

> Escrito a partir de lo que Aaron ya confirmó en el proyecto (especificación, decisiones guardadas y el repositorio). No hubo entrevista aparte; lo marcado como *supuesto* está por confirmar.

## Platform

web

## Users
- **Odontólogos (6)**, incluido Aaron, que es además el administrador. Usan el programa en el sillón o entre pacientes, en la PC del consultorio: agenda del día, ficha clínica, odontograma, evoluciones, plan de tratamiento, récipes y órdenes.
- **Recepción**: agenda de todos los odontólogos, pacientes, cobros en USD y Bs, caja del día y controles por llamar. No ve la parte clínica.
- Los pacientes no usan el programa. Solo firman en la PC o en su teléfono (enlace con QR) y reciben PDF o correos.

## Product Purpose
Software propio del consultorio Palacios Iucci Dental Group (Valencia, Venezuela), inspirado en Dentalink, para llevar agenda, historia clínica, tratamientos, cobros y liquidación de los odontólogos sin pagar una suscripción. Éxito: que el equipo lo use todo el día sin papel y sin errores de cobro.

## Operating Context
- Se abre como app instalada desde Chrome o Edge (ventana propia) en PCs de escritorio y laptops; Windows y Chrome de Aaron están en inglés.
- Moneda del consultorio en USD; pagos en Bs con tasa manual del día (efectivo, pago móvil, transferencia, Zelle…).
- Documentos impresos o en PDF: presupuesto, recibo, récipe (media carta), órdenes al técnico dental y de exámenes, consentimientos firmados.
- *Supuesto:* pantallas de 1366×768 a 1920×1080; el teléfono solo se usa para firmar.

## Capabilities and Constraints
- Django con páginas renderizadas en el servidor, CSS propio en `static/css/app.css`, sin framework de JavaScript.
- Todo en español. Fechas dd/mm/aaaa y horas en 12 h con «a. m./p. m.»; no confiar en los campos nativos de fecha/hora del navegador.
- Nada se borra: se anula con motivo.
- Roles: odontólogo, recepción, administrador.
- Costo bajo es prioridad; nada de servicios pagos extra.

## Brand Commitments
- Nombre: Palacios Iucci Dental Group (PIDG). Paleta del logo: pizarra #3E4A5A y menta #B0E9D6 (derivados #95C8B9, #E9F7F2, enlaces #2C6E62). Tipografías Poppins (títulos) y Nunito Sans (texto). Ver `docs/marca.md`.
- No cambiar los colores de la marca ni quitar secciones o funciones.
- Respuestas a pacientes siempre humanas; sin IA ni WhatsApp Business.

## Evidence on Hand
- Falta el logo original (el diente es un dibujo aproximado).
- Faltan la ficha en papel del consultorio, precios y porcentajes reales: los de ahora son de ejemplo.

## Product Principles
1. Rápido de usar entre pacientes: lo diario a un clic, filas enteras clicables.
2. Claro antes que vistoso: datos clínicos y montos legibles de un vistazo.
3. Duradero y seguro: nada se pierde, todo se anula con rastro.
4. Familiar para quien viene de Dentalink.
