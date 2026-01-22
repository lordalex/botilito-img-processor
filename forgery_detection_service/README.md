# Proyecto de Detección de Falsificación de Imágenes y Videos

Este proyecto es una aplicación web de pila completa diseñada para detectar manipulaciones en imágenes y videos. Utiliza un backend de Python con FastAPI para el procesamiento de medios y un frontend de React para la interacción del usuario.

## Descripción General

El sistema permite a los usuarios cargar un archivo de imagen o video. El backend analiza el archivo utilizando una serie de algoritmos de análisis forense digital para identificar posibles alteraciones, como empalmes (splicing), eliminación de ruido inconsistente y análisis de nivel de error (ELA). Los resultados se presentan visualmente al usuario, mostrando un veredicto, una puntuación de confianza y mapas de calor que resaltan las áreas sospechosas.

## Tecnologías Utilizadas

- **Backend**:
  - Python 3
  - FastAPI: Para construir la API REST.
  - OpenCV, Scikit-Image, Pillow, PyWavelets: Para el procesamiento de imágenes y la implementación de los algoritmos de detección.
  - NumPy, SciPy: Para cálculos numéricos.

- **Frontend**:
  - React: Para construir la interfaz de usuario.
  - Vite: Como herramienta de construcción y servidor de desarrollo.
  - CSS: Para el estilizado de los componentes.

- **Contenerización**:
  - Docker: Para crear entornos consistentes para el backend, el frontend y el servidor Nginx.

## Cómo Empezar

Siga estos pasos para configurar y ejecutar el proyecto en su entorno local.

### Prerrequisitos

- Docker y Docker Compose instalados.
- Un navegador web moderno.

### Instalación y Ejecución

1.  **Construir y levantar los contenedores**:
    Utilice el script `run.sh` para construir las imágenes de Docker y ejecutar los servicios (backend, frontend y Nginx).

    ```bash
    ./run.sh
    ```

2.  **Acceder a la aplicación**:
    Una vez que los contenedores estén en funcionamiento, abra su navegador y vaya a `http://localhost:8080`.

3.  **Detener la aplicación**:
    Para detener todos los servicios, puede presionar `Ctrl+C` en la terminal donde se está ejecutando `run.sh`.

### Scripts Útiles

- `setup.sh`: Instala las dependencias necesarias (no es necesario si se usa Docker).
- `run_local.sh`: Ejecuta el backend de FastAPI localmente sin Docker.
- `test_endpoint.sh`: Envía una solicitud de prueba al endpoint de detección.
- `create_test_image.py`: Crea una imagen de prueba con una sección alterada.

## Documentación de la API

La API expone un único endpoint para la detección de falsificaciones. Para obtener una descripción detallada de la API, incluyendo los endpoints, parámetros, y ejemplos de solicitud/respuesta, consulte los siguientes documentos:

- **[USAGE.md](USAGE.md)**: Guía de uso detallada de la API.
- **[openapi.json](openapi.json)**: Especificación formal de OpenAPI 3.0.

## Referencia de Librerías

Para obtener una lista completa de las librerías y frameworks utilizados en este proyecto, junto con una descripción de su función, consulte:

- **[libreference.md](libreference.md)**
