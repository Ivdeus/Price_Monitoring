# Price_Monitoring

# RetailPrice IQ ·

Sistema automatizado de inteligencia competitiva y monitoreo diario de precios de refrigeradores en los principales canales de comercio electrónico en Colombia (**Éxito, Jumbo, Alkosto y Falabella**).

🔗 **Dashboard en vivo:** [https://ivdeus.github.io/Price_Monitoring/](https://ivdeus.github.io/Price_Monitoring/)

---

## Arquitectura del Pipeline

El sistema opera mediante una arquitectura híbrida diseñada para garantizar puntualidad diaria y sortear bloqueos perimetrales (WAF/Akamai):

1. **Extracción en la nube (GitHub Actions + cron-job.org):**
   * Se dispara automáticamente todos los días a las **8:10 AM COT** mediante llamada API (`workflow_dispatch`) respaldada por `schedule` en `.github/workflows/daily_scrape.yml`.
   * Ejecuta `scraper.py` usando `curl_cffi` para capturar catálogo, precios de lista, precios de oferta y disponibilidad en **Jumbo, Alkosto y Falabella**.
2. **Extracción local complementaria (Windows Task Scheduler):**
   * Ejecuta diariamente `actualizar_exito.bat` desde entorno residencial para extraer el catálogo de **Éxito** sin bloqueos de IP y consolidarlo con el corte del día.
3. **Normalización y almacenamiento:**
   * Estandariza atributos técnicos clave (marca, capacidad en litros, tecnología de enfriamiento y costo por litro `$/L`).
   * Persiste la serie de tiempo en `historico_neveras.csv` y exporta el corte procesado a `data_dashboard.json` para su publicación continua en **GitHub Pages**.

---

## Funcionalidades del Dashboard

* **KPIs de mercado en tiempo real:** Total de SKUs monitoreados, precio oferta promedio, descuento promedio, precio mínimo detectado, eficiencia volumétrica promedio (`$/L`) y canal más competitivo.
* **Filtros dinámicos:** Segmentación por marca, retailer, tecnología, rango de capacidad en litros (Compactas, Medianas, Familiares, Nevecones) y búsqueda por referencia.
* **Análisis comparativo e histórico:** Comparador intra-capacidad entre marcas, evolución histórica de precios por SKU y exportación de datos filtrados a CSV.

---

## Estructura del Repositorio

```text
Price_Monitoring/
├── .github/workflows/
│   └── daily_scrape.yml     # Automatización CI/CD en GitHub Actions
├── scraper.py               # Motor de extracción, limpieza y normalización de SKUs
├── index.html               # Frontend interactivo del dashboard (GitHub Pages)
├── data_dashboard.json      # Dataset procesado para visualización en vivo
├── historico_neveras.csv    # Base de datos histórica acumulada
└── README.md                # Documentación del proyecto
