import logging
import json
import os
import uuid
import requests
import azure.functions as func

from datetime import datetime, UTC
from azure.cosmos import CosmosClient

# =====================================================
# APP
# =====================================================

app = func.FunctionApp()

# =====================================================
# COSMOS DB
# =====================================================

COSMOS_CONNECTION = os.getenv("COSMOS_DB_CONNECTION")

client = CosmosClient.from_connection_string(COSMOS_CONNECTION)
database = client.get_database_client("iotdb")

telemetry_container = database.get_container_client("telemetry")
alerts_container = database.get_container_client("alerts")
subscribers_container = database.get_container_client("telegram_subscribers")

# =====================================================
# TELEGRAM
# =====================================================

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"

# =====================================================
# AUTH
# =====================================================

def is_authorized(chat_id: str) -> bool:
    try:
        users = list(subscribers_container.query_items(
            query="""
                SELECT TOP 1 *
                FROM c
                WHERE c.chat_id = @id
                ORDER BY c._ts DESC
            """,
            parameters=[{"name": "@id", "value": str(chat_id)}],
            enable_cross_partition_query=True
        ))

        return bool(users and users[0].get("authorized") is True)

    except Exception as e:
        logging.error(f"Auth error: {e}")
        return False


# =====================================================
# TELEGRAM SEND
# =====================================================

def send_telegram(chat_id, text):
    try:
        resp = requests.post(TELEGRAM_API, json={
            "chat_id": chat_id,
            "text": text
        }, timeout=5)

        logging.info(f"Telegram response: {resp.status_code} {resp.text}")

    except Exception as e:
        logging.error(f"Telegram error: {e}")


# =====================================================
# EVENT HUB TRIGGER
# =====================================================

@app.event_hub_message_trigger(

    arg_name="event",

    event_hub_name="messages/events",

    connection="IOTHUB_CONNECTION",

    cardinality="one"
)

def iotHubTrigger(event: func.EventHubEvent):

    logging.info(
        "Evento recibido desde IoT Hub"
    )

    try:

        payload = event.get_body().decode(
            "utf-8"
        )

        logging.info(payload)

        data = json.loads(payload)

        document = {

            "id": str(uuid.uuid4()),

            "device_id": data.get("device_id"),

            # DHT11
            "temperature": data.get("temperature"),
            "humidity": data.get("humidity"),
            "cooling": data.get("cooling"),
            "heating": data.get("heating"),
            "future_anomaly": data.get("future_anomaly"),

            # NUEVO CAMPO UNIFICADO EDGE AI
            "event_type": data.get("event_type"),

            "event_confidence": data.get("confidence"),

            # MPU (opcional para análisis avanzado)
            "mpu": {
                "ax": data.get("ax"),
                "ay": data.get("ay"),
                "az": data.get("az")
            },

            # visión (opcional si quieres trazabilidad)
            "vision_person": data.get("vision_person"),

            "timestamp": datetime.now(UTC).isoformat()
        }

        telemetry_container.create_item(
            body=document
        )

        logic_app_url = os.getenv(
            "LOGIC_APP_URL"
        )

        alerts = []

        # =========================
        # AI ANOMALY ALERT
        # =========================

        if data.get("future_anomaly") == True:

            alerts.append({

                "alert_type": "future_anomaly",

                "message":
                "Predictive anomaly detected in Cold Room! Immediate attention required.",

                "device_id":
                data.get("device_id"),

                "temperature":
                data.get("temperature"),

                "humidity":
                data.get("humidity"),

                "timestamp":
                datetime.utcnow().isoformat()
            })

        # =========================
        # INTRUSION ALERT
        # =========================

        if data.get("event_type") != "normal":

            alerts.append({

                "alert_type": data.get("event_type"),

                "message":
                f"{data.get('event_type')} detected in Cold Room! Immediate attention required.",

                "device_id":
                data.get("device_id"),

                "temperature":
                data.get("temperature"),

                "humidity":
                data.get("humidity"),

                "timestamp":
                datetime.utcnow().isoformat()
            })

        # =========================
        # SEND ALERTS
        # =========================

        for alert in alerts:

            try:
                
                alerts_container.create_item(body={
                    "id": str(uuid.uuid4()),
                    "device_id": alert.get("device_id"),
                    "alert_type": alert.get("alert_type"),
                    "message": alert.get("message"),
                    "temperature": alert.get("temperature"),
                    "humidity": alert.get("humidity"),
                    "timestamp": alert.get("timestamp")
                })

                try:

                    subscribers = list(

                        subscribers_container.query_items(

                            query="SELECT * FROM c",

                            enable_cross_partition_query=True
                        )
                    )

                    for sub in subscribers:

                        try:

                            requests.post(

                                #f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                                logic_app_url,

                                json={
                                    "chat_id": sub["chat_id"],

                                    "text":
                                        f"🚨 ALERTA Cold Room\n\n"
                                        f"📡 Device: {alert.get('device_id')}\n"
                                        f"⚠ Type: {'Anomaly prediction' if alert.get('alert_type') == 'future_anomaly' else alert.get('alert_type')}\n"
                                        f"📝 Message: {alert.get('message')}\n"
                                        f"🌡 Temp: {alert.get('temperature')}°C\n"
                                        f"💧 Humidity: {alert.get('humidity')}%\n"
                                        f"🕒 {alert.get('timestamp')}"
                                    },

                                timeout=5
                            )

                        except Exception as e:

                            logging.error(
                                f"Telegram user error: {str(e)}"
                            )

                except Exception as e:

                    logging.error(
                        f"Subscribers error: {str(e)}"
                    )
                logging.info(
                    f"Alert sent: {alert}"
                )

            except Exception as e:

                logging.error(
                    f"Logic App Error: {str(e)}"
                )
        logging.info(
            "Documento guardado"
        )

    except Exception as e:

        logging.error(str(e))


# =====================================================
# TELEGRAM WEBHOOK
# =====================================================

@app.function_name(name="telegramWebhook")
@app.route(route="telegram/webhook", auth_level=func.AuthLevel.ANONYMOUS)
def telegram_webhook(req: func.HttpRequest):

    try:
        data = req.get_json()

        message = data.get("message", {})
        chat_id = str(message.get("chat", {}).get("id"))
        text = message.get("text", "")

        # FIX BOT NAME
        text = text.split("@")[0].strip()

        logging.info(f"Incoming: {text} from {chat_id}")

        # =================================================
        # CREATE USER IF NOT EXISTS
        # =================================================
        users = list(subscribers_container.query_items(
            query="SELECT * FROM c WHERE c.chat_id=@id",
            parameters=[{"name": "@id", "value": chat_id}],
            enable_cross_partition_query=True
        ))

        if not users:
            subscribers_container.create_item({
                "id": chat_id,
                "chat_id": chat_id,
                "authorized": False,
                "created_at": datetime.utcnow().isoformat()
            })

        response_text = "Command not recognized."

        # =================================================
        # LOGIN
        # =================================================
        if text.startswith("/login"):

            password = text.replace("/login", "").strip()
            expected = os.getenv("BOT_PASSWORD")

            if not password:
                response_text = "⚠️ Use: /login <password>"

            elif password == expected:

                users = list(subscribers_container.query_items(
                    query="SELECT TOP 1 * FROM c WHERE c.chat_id=@id",
                    parameters=[{"name": "@id", "value": chat_id}],
                    enable_cross_partition_query=True
                ))

                if users:
                    user = users[0]
                    user["authorized"] = True
                    user["last_login"] = datetime.utcnow().isoformat()
                    subscribers_container.upsert_item(user)

                response_text = "✅ Access granted"

            else:
                response_text = "❌ Invalid password"

        # =================================================
        # START
        # =================================================
        elif text == "/start":
            response_text = "🚀 Use /login <password> to access bot"

        # =================================================
        # AUTH GUARD
        # =================================================
        elif not is_authorized(chat_id):
            response_text = "🚫 Unauthorized. Use /login first"

        # =================================================
        # COMMANDS
        # =================================================
        else:

            if text == "/logout":

                users = list(subscribers_container.query_items(
                    query="SELECT TOP 1 * FROM c WHERE c.chat_id=@id",
                    parameters=[{"name": "@id", "value": chat_id}],
                    enable_cross_partition_query=True
                ))

                if users:
                    user = users[0]
                    user["authorized"] = False
                    subscribers_container.upsert_item(user)

                response_text = "🚫 Logged out"
            elif text == "/about":    
                response_text = (
                    "🚨 Cold Room Alerts Bot\n\n"
                    "IoT + Edge AI monitoring system using:\n"
                    "- ESP32\n"
                    "- Azure IoT Hub\n"
                    "- Azure Functions\n"
                    "- Cosmos DB\n"
                    "- Telegram Bot API"
                )

            elif text == "/help":
                response_text = (
                    "/latest - Latest telemetry\n"
                    "/temperature - Current temperature\n"
                    "/humidity - Current humidity\n"
                    "/vision - Vision detection status\n"
                    "/anomaly - Future anomaly prediction\n"
                    "/about - About project"
                )
            elif text == "/alerts":

                items = list(alerts_container.query_items(
                    query="SELECT TOP 10 * FROM c ORDER BY c.timestamp DESC",
                    enable_cross_partition_query=True
                ))

                if not items:
                    response_text = "🚨 No alerts found."
                else:
                    response_text = "🚨 Latest 10 Alerts:\n\n"
                    i = 1
                    for a in items:
                        response_text += (
                            f"⚠ Type: {a.get('alert_type')}\n"
                            f"📡 Device: {a.get('device_id')}\n"
                            f"🌡 Temp: {a.get('temperature', 'N/A')}°C\n"
                            f"💧 Humidity: {a.get('humidity', 'N/A')}%\n"
                            f"💬 {a.get('message', '')}\n"
                            f"🕒 {a.get('timestamp')}\n"
                            f"─────Alarm #{i}─────\n\n"
                        )
                        i += 1

            elif text in ["/latest", "/temperature", "/humidity", "/vision", "/anomaly"]:
    
                query = "SELECT TOP 1 * FROM c ORDER BY c.timestamp DESC"

                items = list(telemetry_container.query_items(
                    query=query,
                    enable_cross_partition_query=True
                ))

                if items:
                    latest = items[0]

                    if text == "/latest":
                        response_text = (
                            f"📡 Latest Telemetry\n\n"
                            f"🌡 Temperature: {latest.get('temperature')}°C\n"
                            f"💧 Humidity: {latest.get('humidity')}%\n"
                            f"👁 Vision: {'Sí' if latest.get('vision_person') else 'No'}\n"
                            f"🧠 Future anomaly: {'Sí' if latest.get('future_anomaly') else 'No'}"
                        )

                    elif text == "/temperature":
                        response_text = f"🌡 Temperature: {latest.get('temperature')}°C"

                    elif text == "/humidity":
                        response_text = f"💧 Humidity: {latest.get('humidity')}%"

                    elif text == "/vision":
                        if latest.get("vision_person") == True:
                            response_text = "👁 Vision detected: Person detected in cold room!"
                        else:
                            response_text = "👁 Vision detected: No person detected in cold room!"

                    elif text == "/anomaly":
                        if latest.get("future_anomaly") == True:
                            response_text = "🧠 Future anomaly predicted! Immediate attention required! "
                        else:
                            response_text = f"🧠 There are no future anomalies." 
            

        # =================================================
        # SEND RESPONSE
        # =================================================
        send_telegram(chat_id, response_text)

        return func.HttpResponse("OK", status_code=200)

    except Exception as e:
        logging.error(str(e))
        return func.HttpResponse(str(e), status_code=500)

# =====================================================
# HTTP - LATEST TELEMETRY
# =====================================================

@app.route(
    route="telemetry/latest",
    auth_level=func.AuthLevel.ANONYMOUS
)
def telemetry_latest(req: func.HttpRequest):

    try:

        query = """
        SELECT TOP 50 *
        FROM c
        ORDER BY c.timestamp DESC
        """

        items = list(
            telemetry_container.query_items(
                query=query,
                enable_cross_partition_query=True
            )
        )

        return func.HttpResponse(

            json.dumps({
                "success": True,
                "data": items
            }),

            mimetype="application/json",
            status_code=200
        )

    except Exception as e:

        logging.error(f"Telemetry endpoint error: {str(e)}")

        return func.HttpResponse(

            json.dumps({
                "success": False,
                "error": str(e)
            }),

            mimetype="application/json",
            status_code=500
        )

# =====================================================
# HTTP - ALERTS
# =====================================================

@app.route(
    route="alerts/latest",
    auth_level=func.AuthLevel.ANONYMOUS
)
def alerts_latest(req: func.HttpRequest):

    try:

        query = """
        SELECT TOP 20 *
        FROM c
        ORDER BY c.timestamp DESC
        """

        items = list(
            alerts_container.query_items(
                query=query,
                enable_cross_partition_query=True
            )
        )

        return func.HttpResponse(

            json.dumps({
                "success": True,
                "data": items
            }),

            mimetype="application/json",
            status_code=200
        )

    except Exception as e:

        return func.HttpResponse(

            json.dumps({
                "success": False,
                "error": str(e)
            }),

            mimetype="application/json",
            status_code=500
        )