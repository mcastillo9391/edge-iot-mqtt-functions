# Edge IoT MQTT Functions

Backend serverless desarrollado con Azure Functions para la recepción, procesamiento y almacenamiento de datos provenientes de dispositivos IoT conectados mediante MQTT y Azure IoT Hub.

La solución actúa como capa de integración entre los dispositivos Edge, los servicios de Azure y las aplicaciones consumidoras, permitiendo el almacenamiento de telemetría, eventos y alertas en Azure Cosmos DB.

---

# Descripción

Este proyecto implementa un conjunto de Azure Functions encargadas de:

- Recibir mensajes enviados por dispositivos IoT.
- Procesar telemetría ambiental.
- Procesar eventos detectados mediante sensores.
- Procesar resultados de modelos TinyML.
- Generar alertas automáticas.
- Almacenar información en Azure Cosmos DB.
- Exponer APIs REST para consulta desde el Dashboard.

La arquitectura sigue un enfoque serverless para facilitar la escalabilidad y reducir costos operativos.

---

# Arquitectura

```text
┌─────────────────┐
│     ESP32       │
│ DHT11 + MPU6050 │
└────────┬────────┘
         │
         ▼
      MQTT
         │
         ▼
┌─────────────────┐
│ Azure IoT Hub   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Azure Functions │
└────────┬────────┘
         │
         ├──────────────► Cosmos DB
         │
         ├──────────────► Telegram Alerts
         │
         └──────────────► REST APIs
                               │
                               ▼
                      React Dashboard
```

---

# Componentes principales

## Azure IoT Hub Trigger

Recibe mensajes provenientes de los dispositivos IoT registrados.

Responsabilidades:

- Leer mensajes MQTT.
- Validar estructura JSON.
- Procesar información recibida.
- Enviar datos a Cosmos DB.

---

## Cosmos DB Integration

Permite almacenar:

### Telemetría

```json
{
  "device_id": "esp32_001",
  "temperature": 28.5,
  "humidity": 65,
  "timestamp": "2026-05-29T10:30:00Z"
}
```

### Eventos

```json
{
  "device_id": "esp32_001",
  "event_type": "intrusion",
  "confidence": 0.94,
  "timestamp": "2026-05-29T10:30:00Z"
}
```

### Alertas

```json
{
  "device_id": "esp32_001",
  "alert_type": "future_anomaly",
  "message": "Possible anomaly detected",
  "timestamp": "2026-05-29T10:30:00Z"
}
```

---

# Funcionalidades

## Procesamiento de telemetría

Se reciben variables ambientales como:

- Temperatura
- Humedad
- Estado térmico
- Estado de enfriamiento
- Estado de calefacción

---

## Procesamiento de eventos

Se procesan eventos detectados mediante sensores y modelos TinyML:

- Intrusión
- Impacto
- Caída
- Normal

---

## Predicción de anomalías

El sistema recibe resultados de inferencia generados en el borde mediante Edge Impulse.

Ejemplo:

```json
{
  "future_anomaly": true,
  "future_anomaly_score": 0.87
}
```

---

## Generación de alertas

Cuando se cumplen determinadas condiciones, se generan alertas automáticas.

Ejemplos:

### Temperatura crítica

```text
Temperature exceeded configured threshold.
```

### Humedad crítica

```text
Humidity exceeded configured threshold.
```

### Predicción de anomalía

```text
Future anomaly predicted by Edge AI model.
```

---

## Notificaciones por Telegram

Las alertas pueden enviarse automáticamente a Telegram mediante Bots.

Formato del mensaje:

```text
🚨 ALERTA Cold Room

📡 Device: esp32_001
⚠ Type: Anomaly prediction
📝 Message: Future anomaly predicted
🌡 Temp: 32°C
💧 Humidity: 80%
🕒 2026-05-29T10:30:00Z
```

---

# APIs disponibles

Las Azure Functions exponen endpoints HTTP para consulta desde el Dashboard.

## Obtener telemetría

```http
GET /api/telemetry
```

---

## Obtener eventos

```http
GET /api/events
```

---

## Obtener alertas

```http
GET /api/alerts
```

---

## Health Check

```http
GET /api/health
```

Respuesta:

```json
{
  "status": "ok"
}
```

---

# Tecnologías utilizadas

## Cloud

- Azure Functions
- Azure IoT Hub
- Azure Cosmos DB

## Backend

- Python
- Azure Functions Runtime

## Comunicación

- MQTT
- HTTP REST

## Notificaciones

- Telegram Bot API

## Edge AI

- Edge Impulse
- TinyML

---

# Estructura del proyecto

```text
edge-iot-mqtt-functions/
│
├── iothub_trigger/
│   ├── __init__.py
│   └── function.json
│
├── get_telemetry/
│   ├── __init__.py
│   └── function.json
│
├── get_events/
│   ├── __init__.py
│   └── function.json
│
├── get_alerts/
│   ├── __init__.py
│   └── function.json
│
├── shared/
│   ├── cosmos.py
│   ├── alerts.py
│   └── utils.py
│
├── requirements.txt
├── host.json
├── local.settings.json
└── README.md
```

---

# Instalación local

## Clonar repositorio

```bash
git clone https://github.com/mcastillo9391/edge-iot-mqtt-functions.git
cd edge-iot-mqtt-functions
```

---

## Crear entorno virtual

### Windows

```bash
python -m venv .venv
.venv\Scripts\activate
```

### Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
```

---

## Instalar dependencias

```bash
pip install -r requirements.txt
```

---

## Ejecutar localmente

```bash
func start
```

---

# Variables de entorno

Ejemplo de configuración:

```json
{
  "IsEncrypted": false,
  "Values": {
    "AzureWebJobsStorage": "",
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "IOT_HUB_CONNECTION_STRING": "",
    "COSMOS_ENDPOINT": "",
    "COSMOS_KEY": "",
    "COSMOS_DATABASE": "iotdb",
    "COSMOS_CONTAINER": "telemetry",
    "TELEGRAM_BOT_TOKEN": "",
    "TELEGRAM_CHAT_ID": ""
  }
}
```

---

# Despliegue en Azure

Publicar la aplicación:

```bash
func azure functionapp publish func-edge-iot-mqtt
```

Verificar logs:

```bash
func azure functionapp logstream func-edge-iot-mqtt
```

---

# Flujo operativo

1. El ESP32 captura datos de sensores.
2. Se ejecutan modelos TinyML localmente.
3. Los resultados son enviados mediante MQTT.
4. Azure IoT Hub recibe los mensajes.
5. Azure Functions procesa la información.
6. Los datos se almacenan en Cosmos DB.
7. Se generan alertas si corresponde.
8. El Dashboard consume las APIs REST.

---

# Casos de uso

## Cadena de frío

- Monitoreo de temperatura.
- Monitoreo de humedad.
- Detección temprana de anomalías.

## Seguridad

- Detección de intrusiones.
- Detección de impactos.
- Detección de caídas.

## Mantenimiento predictivo

- Identificación de comportamientos anormales.
- Prevención de fallos operativos.

---

# Autor

**Manuel Castillo**

Proyecto académico de Internet de las Cosas (IoT), Computación en la Nube y Edge Artificial Intelligence.

---

# Licencia

MIT License
