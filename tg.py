import time
import requests
import html
import logging
from datetime import datetime, timezone
from typing import Dict, Optional, Any

# ----------------- НАСТРОЙКИ -----------------
BOT_TOKEN = "8649669769:AAEILP_CjodVl_vvCfiK510BJ_jIFRHrK_Q"       # <-- замени
ADMIN_USER_ID = 7346232357            # твой числовой ID
# ---------------------------------------------

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger("DirectSpyBot")

BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"

# Новый кэш: ключ (chat_id, message_id), значение – словарь с деталями
last_messages: Dict[tuple, Dict[str, Any]] = {}

def send_message(chat_id: int, text: str):
    try:
        requests.post(
            f"{BASE_URL}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
            timeout=10
        )
    except Exception as e:
        logger.error(f"Ошибка отправки: {e}")

def format_sender(sender: Optional[dict]) -> str:
    """Возвращает строку с именем и username отправителя."""
    if not sender:
        return "неизвестный"
    username = sender.get("username")
    if username:
        return f"@{username}"
    first = sender.get("first_name", "")
    last = sender.get("last_name", "")
    full = f"{first} {last}".strip()
    return full if full else f"ID{sender.get('id', '?')}"

def format_time(ts: Optional[int]) -> str:
    """Преобразует Unix timestamp в читаемое время."""
    if not ts:
        return "?"
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%d.%m.%Y %H:%M:%S UTC")
    except:
        return str(ts)

def cache_message(chat_id: int, msg_id: int, msg_data: dict):
    """Сохраняет все детали сообщения."""
    last_messages[(chat_id, msg_id)] = {
        "from": msg_data.get("from"),
        "date": msg_data.get("date"),
        "text": msg_data.get("text") or msg_data.get("caption") or "[не текст]"
    }

def process_updates():
    offset = 0
    logger.info("Бот запущен. Ожидание бизнес-событий...")

    while True:
        try:
            resp = requests.get(
                f"{BASE_URL}/getUpdates",
                params={
                    "offset": offset,
                    "timeout": 30,
                    "allowed_updates": [
                        "business_message",
                        "edited_business_message",
                        "deleted_business_messages",
                        "business_connection"
                    ]
                },
                timeout=35
            ).json()

            if not resp.get("ok"):
                logger.error(f"Ошибка getUpdates: {resp}")
                time.sleep(2)
                continue

            for update in resp["result"]:
                offset = update["update_id"] + 1

                # 1. Подключение бизнеса
                if "business_connection" in update:
                    conn = update["business_connection"]
                    status = "подключен ✅" if conn.get("is_enabled", False) else "отключен ❌"
                    logger.info(f"Статус: {status}")
                    send_message(ADMIN_USER_ID, f"Статус бота: {status}")

                # 2. Новое сообщение → кэшируем полностью
                elif "business_message" in update:
                    msg = update["business_message"]
                    chat_id = msg["chat"]["id"]
                    msg_id = msg["message_id"]
                    cache_message(chat_id, msg_id, msg)
                    logger.info(f"Записано: chat={chat_id}, msg={msg_id}")

                # 3. Редактирование
                elif "edited_business_message" in update:
                    msg = update["edited_business_message"]
                    chat_id = msg["chat"]["id"]
                    msg_id = msg["message_id"]
                    new_text = msg.get("text") or msg.get("caption") or "[не текст]"

                    old_data = last_messages.get((chat_id, msg_id), {})
                    old_text = old_data.get("text", "[оригинал не найден]")
                    old_sender = old_data.get("from")
                    old_time = old_data.get("date")

                    new_sender = msg.get("from")
                    new_time = msg.get("date")

                    alert = (
                        f"✏️ <b>Сообщение изменено</b>\n"
                        f"👤 <b>Автор:</b> {format_sender(new_sender)}\n"
                        f"🕒 <b>Время изменения:</b> {format_time(new_time)}\n"
                        f"📝 <b>Старая версия</b> (от {format_sender(old_sender)} в {format_time(old_time)}):\n"
                        f"{html.escape(old_text)}\n"
                        f"🔄 <b>Новая версия:</b>\n"
                        f"{html.escape(new_text)}"
                    )
                    send_message(ADMIN_USER_ID, alert)
                    # обновляем кэш
                    cache_message(chat_id, msg_id, msg)

                # 4. Удаление
                elif "deleted_business_messages" in update:
                    deleted = update["deleted_business_messages"]
                    chat_id = deleted["chat"]["id"]
                    for msg_id in deleted["message_ids"]:
                        data = last_messages.pop((chat_id, msg_id), None)
                        if data:
                            sender_str = format_sender(data.get("from"))
                            time_str = format_time(data.get("date"))
                            text = data.get("text", "[не текст]")
                            alert = (
                                f"🗑 <b>Сообщение удалено</b>\n"
                                f"👤 <b>Отправитель:</b> {sender_str}\n"
                                f"🕒 <b>Время отправки:</b> {time_str}\n"
                                f"💬 <b>Текст:</b> {html.escape(text)}"
                            )
                        else:
                            alert = (
                                f"🗑 <b>Сообщение удалено</b>\n"
                                f"🆔 <code>{msg_id}</code> (детали не найдены в кэше)"
                            )
                        send_message(ADMIN_USER_ID, alert)

        except requests.ReadTimeout:
            logger.debug("Long poll timeout, повтор...")
        except Exception as e:
            logger.error(f"Ошибка в цикле: {e}")
            time.sleep(5)

if __name__ == "__main__":
    # Проверка связи
    try:
        me = requests.get(f"{BASE_URL}/getMe").json()
        logger.info(f"Бот @{me['result']['username']} готов")
    except Exception as e:
        logger.critical(f"Нет связи с Telegram: {e}")
        exit(1)

    process_updates()