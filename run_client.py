"""Запуск клиента: python run_client.py"""

import argparse
import sys

from chat.client import ChatClient
from chat.config import DEFAULT_SERVER_HOST, PROJECT_NAME, SERVER_PORT

if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(description=f"{PROJECT_NAME}: клиент чата")
    parser.add_argument("--host", default=DEFAULT_SERVER_HOST, help="IP сервера")
    parser.add_argument("--port", type=int, default=SERVER_PORT, help="порт сервера")
    arguments = parser.parse_args()
    if not 1 <= arguments.port <= 65535:
        parser.error("порт должен быть от 1 до 65535")
    sys.exit(0 if ChatClient(arguments.host, arguments.port).start() else 1)
