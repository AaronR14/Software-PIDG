# Despliegue: app en cada PC, datos en la nube

Decisión de Aaron (4 dic 2026): el programa se abre en cada computadora del consultorio como una app con
su propia ventana, y los **datos** (historias, odontogramas, presupuestos, pagos) están en la nube, para
consultarlos también desde fuera. El consultorio tiene internet y UPS. **Nada está contratado todavía.**

## Cómo queda

```
 PCs del consultorio y de casa                 Nube (EE. UU., Ohio)
 ┌──────────────────────────┐   HTTPS   ┌───────────────────────────┐        ┌──────────────────────┐
 │ App "Consultorio"        │ ────────► │ Servidor del programa     │ ─────► │ Base de datos Neon   │
 │ (ventana propia, sin     │  usuario  │ (Render)                  │  SSL   │ (PostgreSQL)         │
 │  claves de la base)      │  y clave  │ guarda la clave de la base│        │                      │
 └──────────────────────────┘           │ + disco para Rx y fotos   │        └──────────────────────┘
                                        └───────────────────────────┘
```

**¿Por qué no conectar cada PC directo a la base?** Se puede, pero entonces la clave de la base queda en
cada computadora. Quien la copie puede leer, cambiar o borrar todas las historias sin pasar por el login,
los roles (recepción no ve antecedentes), el registro de accesos ni la regla de "no se borra, se anula".
Además cada pantalla haría decenas de viajes de ida y vuelta hasta EE. UU. y cargaría lento. Con un
servidor intermedio pequeño la clave nunca sale de la nube y cada pantalla es un solo viaje.

## Servicios y costo

| Pieza | Servicio | Plan | Costo al mes |
| --- | --- | --- | --- |
| Base de datos | Neon | Free: 1 GB, 100 horas de cómputo al mes, se apaga sola tras 5 min sin uso y no se pausa por inactividad | USD 0 |
| Servidor del programa | Render | Instancia siempre encendida de 512 MB | USD 7 |
| Rx y fotos | Disco de Render | 5 GB a USD 0,25/GB | USD 1,25 |
| **Total** | | | **~USD 8,25** |

Precios leídos el 4 dic 2026 en [neon.com/pricing](https://neon.com/pricing),
[neon.com/docs/introduction/plans](https://neon.com/docs/introduction/plans) y
[render.com/pricing](https://render.com/pricing).

**¿Alcanza el plan gratuito de Neon?** 1 GB son decenas de miles de historias en texto (las Rx van en el
disco de Render, no en la base). Las 100 horas de cómputo se gastan solo mientras alguien usa el programa
(a 0,25 CU, unas 400 horas de uso al mes). Si se queda corto, el plan Launch de Neon cobra por uso, sin
mínimo; Neon estima USD 15 a 22 al mes para un uso como este.

**Límite importante del plan gratuito:** Neon solo permite volver atrás hasta **6 horas**. Por eso el
programa trae su propio respaldo (abajo).

## Seguridad

- La clave de la base solo está en el servidor (variable `DATABASE_URL` en Render), con conexión cifrada.
- Las PCs solo tienen la app: entran con usuario y contraseña por HTTPS.
- Roles, bloqueo tras 5 intentos fallidos, registro de quién abre cada ficha, nada clínico se borra.
- Sesiones que se cierran al cerrar la app o a las 8 horas.
- Rx y fotos en un disco privado del servidor, no en enlaces públicos.
- Pendiente de decidir más adelante: verificación en dos pasos (Aaron: "no por ahora").
- **El repositorio de GitHub es público.** No contiene datos ni claves, pero cualquiera puede leer el
  código. Recomendado hacerlo privado (Settings › General › Danger Zone › Change visibility).

## Respaldos

1. **Neon:** vuelta atrás de hasta 6 horas (para un error reciente).
2. **Descarga manual (semanal):** el administrador entra a **Respaldo** en el menú y descarga un archivo
   con todos los datos. Guardarlo en Google Drive o un disco externo.
3. **Comando `python manage.py respaldar`:** guarda el mismo archivo en el disco del servidor y conserva 30.
4. Restaurar: `python manage.py migrate` y `python manage.py loaddata consultorio-AAAA-MM-DD_HHMM.json.gz`.
   Probarlo una vez al mes en una PC.

## Instalar la app en cada computadora

No hay que instalar Python ni nada en las PCs. Con **Microsoft Edge** o **Google Chrome**:

1. Abrir la dirección del consultorio (por ejemplo `https://consultorio.onrender.com`).
2. Edge: menú **⋯ › Aplicaciones › Instalar este sitio como aplicación**. Chrome: menú **⋮ › Transmitir,
   guardar y compartir › Instalar página como aplicación**.
3. Queda un ícono "Consultorio" en el escritorio y en el menú Inicio, y se abre en su propia ventana, sin
   barra del navegador.

Las actualizaciones llegan solas: al publicar una versión nueva en el servidor, todas las PCs la ven.

## Pasos para ponerlo en marcha (cuando Aaron lo autorice)

1. Crear cuenta en Neon (gratis), proyecto en **AWS us-east-2 (Ohio)**, y copiar la URL de conexión.
2. Crear cuenta en Render, "New › Blueprint" con este repositorio, pegar la URL de Neon en `DATABASE_URL`
   y la dirección final en `DJANGO_ALLOWED_HOSTS` y `DJANGO_CSRF_TRUSTED_ORIGINS`.
3. Crear los usuarios: `python manage.py crear_usuario ...` desde la consola de Render.
4. Instalar la app en cada PC (arriba).

## Normativa

Los datos quedarían en servidores de EE. UU. Revisa con tu colegio de odontólogos o un abogado qué exige
la ley venezolana sobre historias clínicas y datos personales; no lo investigué aquí.
