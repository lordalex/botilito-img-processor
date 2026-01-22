# Referencia de Librerías y Frameworks

Este documento proporciona una lista de las librerías, frameworks y herramientas clave utilizadas en el proyecto, junto con una breve descripción de su propósito.

## Backend (Python)

Estas librerías se especifican en el archivo `requirements.txt`.

| Librería/Framework      | Versión Mínima | Descripción                                                                                                                            |
| :---------------------- | :------------- | :------------------------------------------------------------------------------------------------------------------------------------- |
| `fastapi`               | `0.104.0`      | Un framework web moderno y de alto rendimiento para construir APIs con Python 3.7+ basado en type hints estándar de Python.               |
| `uvicorn`               | `0.24.0`       | Un servidor ASGI (Asynchronous Server Gateway Interface) ultrarrápido, utilizado para ejecutar la aplicación FastAPI.                    |
| `python-multipart`      | `0.0.6`        | Necesario para que FastAPI maneje la subida de archivos a través de formularios (`multipart/form-data`).                                  |
| `numpy`                 | `1.26.0`       | Librería fundamental para la computación científica en Python. Se utiliza para todas las operaciones con arrays y matrices de píxeles.    |
| `scikit-image`          | `0.22.0`       | Una colección de algoritmos para el procesamiento de imágenes. Se utiliza para la segmentación SLIC y otras utilidades de imagen.         |
| `scikit-learn`          | `1.3.0`        | Herramientas simples y eficientes para el análisis predictivo de datos. Aunque se incluye, su uso principal es a través de `scikit-image`. |
| `opencv-python-headless`| `4.8.0`        | La librería Open Source Computer Vision. Se utiliza para leer, escribir, manipular y convertir imágenes y videos.                       |
| `scipy`                 | `1.11.0`       | Un ecosistema de software de código abierto para matemáticas, ciencia e ingeniería. Se utiliza para operaciones científicas y técnicas. |
| `Pillow`                | `10.1.0`       | La librería de imágenes de Python (PIL Fork). Se utiliza para el análisis de nivel de error (ELA) y la manipulación de imágenes.       |
| `PyWavelets`            | `1.4.1`        | Una librería de transformación de Wavelets en Python. Se utiliza para el análisis de ruido basado en wavelets.                          |

## Frontend (JavaScript/React)

Estas dependencias se especifican en el archivo `frontend/package.json`.

### Dependencias Principales

| Paquete             | Descripción                                                                                                                            |
| :------------------ | :------------------------------------------------------------------------------------------------------------------------------------- |
| `react`             | Una librería de JavaScript para construir interfaces de usuario.                                                                       |
| `react-dom`         | Proporciona métodos específicos del DOM que pueden ser utilizados en el nivel superior de tu aplicación.                               |
| `react-router-dom`  | Proporciona enrutamiento del lado del cliente para aplicaciones de React.                                                              |
| `react-zoom-pan-pinch` | Una librería de React que ofrece funcionalidades de zoom y paneo para los elementos, utilizada en el visor de imágenes.             |

### Herramientas de Desarrollo

| Paquete               | Descripción                                                                                                                            |
| :-------------------- | :------------------------------------------------------------------------------------------------------------------------------------- |
| `vite`                | Una herramienta de construcción que tiene como objetivo proporcionar una experiencia de desarrollo más rápida y ágil para proyectos web modernos. |
| `eslint`              | Una herramienta de linting para identificar y reportar patrones encontrados en el código ECMAScript/JavaScript.                          |
| `@vitejs/plugin-react`| Un plugin de Vite que proporciona integración con React.                                                                               |
