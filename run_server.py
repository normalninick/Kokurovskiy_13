"""Запуск сервера: python run_server.py"""

import argparse
import sys

from chat.config import PROJECT_NAME, SERVER_PORT
from chat.server import ChatServer

if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(description=f"{PROJECT_NAME}: сервер чата")
    parser.add_argument("--port", type=int, default=SERVER_PORT, help="порт сервера")
    arguments = parser.parse_args()
    if not 1 <= arguments.port <= 65535:
        parser.error("порт должен быть от 1 до 65535")
    sys.exit(0 if ChatServer(port=arguments.port).start() else 1)
