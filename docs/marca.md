# Identidad visual (Palacios Iucci Dental Group)

Colores y estilo tomados del logo y del Instagram del consultorio (@pidentalgroup).

| Nombre | Color | Uso |
|---|---|---|
| Pizarra | `#3E4A5A` | Barra superior, botones principales, títulos (fondo del logo) |
| Menta | `#B0E9D6` | Logo, opción activa del menú, pestaña activa (con verde agua), detalles (círculos de las historias) |
| Verde agua | `#95C8B9` | Bordes destacados, día de hoy en la agenda, foco del teclado |
| Menta suave | `#E9F7F2` | Fondos resaltados |
| Verde enlace | `#2C6E62` | Enlaces (contraste 6:1 sobre blanco) |
| Fondo | `#F3F6F6` | Fondo general |

- Todas las combinaciones de texto cumplen el contraste AA (4,5:1 o más).
- Los colores clínicos no cambian: estados de cita (azul, verde, rojo) y odontograma
  (rojo diagnóstico, azul realizado, verde previo).
- Tipografías: Poppins (títulos, parecida a la del logo) y Nunito Sans (texto). Están dentro del
  programa (`static/fonts`), así que no dependen de internet. Licencia SIL Open Font License.
- El diente de `static/img/diente-menta.svg` es un dibujo aproximado del logo. Si el consultorio
  tiene el logo original en SVG o PNG grande, basta con reemplazar ese archivo y los íconos
  `icono-192.png` / `icono-512.png`.
- Las variables están al inicio de `static/css/app.css`; los PDF usan la pizarra en
  `apps/clinica/presupuesto.py`.
