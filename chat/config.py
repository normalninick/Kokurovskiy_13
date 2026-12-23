"""Общие настройки проекта. Используются и сервером, и клиентом."""

from pathlib import Path

PROJECT_NAME = "Кокуросвкий_13"

SERVER_BIND_HOST = "0.0.0.0"       # сервер принимает подключения со всех адресов
DEFAULT_SERVER_HOST = "127.0.0.1"  # куда по умолчанию подключается клиент
SERVER_PORT = 5000

MAX_CLIENTS = 5
MAX_NAME_LENGTH = 20
MAX_MESSAGE_LENGTH = 1000

SOCKET_TIMEOUT = 5   # секунд на одну операцию с сокетом
AUTH_TIMEOUT = 10    # секунд на отправку имени после подключения

EXIT_COMMAND = "/exit"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
HISTORY_FILE = Path(__file__).resolve().parent.parent / "data" / "historymessage.txt"
