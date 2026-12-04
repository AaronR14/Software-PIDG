# Despliegue en la nube (opción futura)

**Estado (4 dic 2026):** por costo, la fase 1 se instala en la red local del consultorio
(ver `docs/despliegue-red-local.md`). Este documento queda como plan para cuando se quiera consultar
historias y presupuestos desde fuera del consultorio. Para pasar, basta restaurar un respaldo; los pasos
están al final de `docs/despliegue-red-local.md`. **Nada está desplegado ni contratado.**

## Dónde alojarlo

| Opción | Qué incluye | Costo aprox. al mes |
| --- | --- | --- |
| **Render (recomendado)** | Servidor web siempre encendido (USD 7) + PostgreSQL de 1 GB (USD 19) + disco de 5 GB para Rx y fotos (USD 1,25). HTTPS, respaldos con recuperación a cualquier punto de los últimos 3 días en el plan Hobby | ~USD 27 |
| DigitalOcean | PostgreSQL gestionado de 1 GB con respaldo diario (USD 15) + App Platform o un servidor pequeño | ~USD 20 a 30 |
| Servidor propio (VPS) | Más barato, pero tú mantienes sistema operativo, base y respaldos | ~USD 6 a 12 + tu tiempo |

Precios tomados de [render.com/pricing](https://render.com/pricing) y
[DigitalOcean PostgreSQL](https://docs.digitalocean.com/products/databases/postgresql/details/pricing/) el 4 dic 2026.
La opción de PostgreSQL de USD 6 de Render (256 MB) es demasiado pequeña para 6 usuarios a la vez.

El repositorio ya trae `render.yaml` y `build.sh` para Render. **Sin probar todavía**: se valida al crear la cuenta.

## Cómo se protegen los datos clínicos

Ya hecho en el código:

- **Solo usuarios con contraseña.** No hay registro público ni acceso de pacientes. Los usuarios los crea el administrador.
- **Roles.** Recepción no ve antecedentes ni la ficha clínica.
- **Bloqueo por intentos.** 5 contraseñas fallidas bloquean ese usuario desde esa IP por 30 minutos (django-axes).
- **Registro de accesos.** Cada apertura de una ficha clínica guarda quién, cuándo y desde qué IP. No se puede editar ni borrar.
- **Nada clínico se borra.** Se anula con motivo, usuario y fecha.
- **Sesiones cortas.** Se cierran al cerrar el navegador o tras 8 horas sin uso.
- **HTTPS obligatorio** en producción, cookies seguras y HSTS.
- **Base de datos sin acceso desde internet.** En Render, `ipAllowList: []`: solo el servidor web llega a ella.
- **Archivos privados.** Rx y fotos van en un disco del servidor, no en una URL pública; se entregarán por una vista con permisos.

Decidido: sin verificación en dos pasos por ahora (Aaron, 4 dic 2026); se puede agregar después.

Recomendado, pendiente de tu OK:

- **Respaldo semanal cifrado fuera de Render** (por ejemplo a tu Google Drive), además de los respaldos del proveedor, y una prueba de restauración al mes.
- **Dominio propio** (p. ej. `historias.tuconsultorio.com`), unos USD 12 al año.

## Normativa

Los datos quedarían en servidores de EE. UU. Revisa con tu colegio de odontólogos o un abogado qué exige la
ley venezolana sobre conservación de historias clínicas y datos personales; no lo investigué aquí.
