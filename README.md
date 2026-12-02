# El Observador Global

Periódico digital diario en español, generado y publicado automáticamente en
https://leonbrujo.github.io/el-observador-global/ a las 08:00 de Washington.

## Cómo funciona

1. **GitHub Actions** (`.github/workflows/publicar.yml`) se ejecuta cada 30 minutos entre las 11:10 y las 03:40 UTC.
   El generador decide en hora de Nueva York (con cambio de horario automático) y empieza a redactar a las 07:15.
   Si una ejecución falla, la siguiente lo reintenta; hay un máximo de 6 intentos diarios para proteger la cuota gratuita.
2. **RSS** (`config/fuentes_rss.json`): unas 40 fuentes gratuitas. Si una fuente falla, el sistema continúa con las demás y registra el fallo.
3. **Redacción** (`observador/motor_gemini.py`): Gemini API, nivel gratuito, con rotación automática de modelos
   (variable opcional `GEMINI_MODELS`), reintentos y detección de cuota agotada.
4. **Control de calidad** (`observador/calidad.py`). La edición no se publica si:
   - una noticia no cita fuentes del lote o el texto no coincide con ellas;
   - aparecen cifras que no figuran en las fuentes citadas;
   - falta alguna sección;
   - la edición tiene menos de 1.000 palabras;
   - una fecha de agenda ya pasó;
   - una noticia barrial o de River no está respaldada.

   Ante un error, el modelo recibe la lista de problemas y corrige (hasta 3 rondas). Los elementos secundarios
   que siguen sin respaldo se retiran y quedan registrados; las grandes noticias nunca se publican sin superar el control.
5. **Fotografías** (`observador/imagenes.py`): imagen principal del artículo de Wikipedia del protagonista, lugar o institución.
   Solo se publica si está alojada en Wikimedia Commons con licencia libre y autoría identificada. Si no, la noticia va sin foto.
6. **Memoria editorial** (`data/seguimiento.json`): procesos en seguimiento con su historial. Cada gran noticia explica
   qué sabíamos, qué ocurrió, qué cambió, qué es incierto y el próximo hito.
7. **Sitio estático** (`construir_sitio.py`), sin IA. Genera:
   - la portada;
   - una URL permanente por edición (`ediciones/AAAA-MM-DD/`);
   - la lectura completa de una columna, sin JavaScript (`lectura/AAAA-MM-DD.html`);
   - el diccionario (`glosario/AAAA-MM-DD.html`);
   - el archivo con búsqueda (`archivo/`) y el estado del sistema (`estado/`).

   La construcción falla si algún texto de la edición no aparece en cada versión publicada.
8. **Archivo**: `data/ediciones/AAAA-MM-DD.json` nunca se sobrescribe. Las correcciones se añaden en `data/correcciones.json`
   con la forma `{"edicion": "AAAA-MM-DD", "fecha": "...", "descripcion": "..."}` y se muestran en la edición.

## Configuración (una sola vez)

- Secreto `GEMINI_API_KEY` en *Settings → Secrets and variables → Actions*. Usa una clave del nivel gratuito, sin facturación.
- *Settings → Pages → Source*: **GitHub Actions**.

## Pruebas

```
pip install -r requirements.txt
python -m pytest -q tests        # generador completo con Gemini y RSS simulados
python construir_sitio.py _site  # construye y verifica el sitio
```
