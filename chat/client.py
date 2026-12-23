"""Клиент чата: один поток читает ввод, второй принимает сообщения."""

import socket
import threading
from datetime import datetime

from chat.config import (
    DEFAULT_SERVER_HOST, EXIT_COMMAND, PROJECT_NAME, SERVER_PORT,
    SOCKET_TIMEOUT, TIME_FORMAT,
)
from chat.protocol import (
    Connection, ProtocolError, check_message, check_name, clean_text,
)


class ChatClient:
    def __init__(self, host=DEFAULT_SERVER_HOST, port=SERVER_PORT):
        self.host = host
        self.port = port
        self.connection = None
        self.client_ip = None
        self.stop_event = threading.Event()

    def start(self):
        """Войти в чат и общаться до команды /exit."""
        print(f"{PROJECT_NAME}: клиент чата")
        try:
            if not self.login():
                return False
            receiver_thread = threading.Thread(target=self.receive_messages, daemon=True)
            receiver_thread.start()
            self.send_messages()
            self.stop_event.set()
            self.connection.disconnect()
            receiver_thread.join(timeout=2)
        except (KeyboardInterrupt, EOFError):
            print()  # Ctrl+C или закрытый ввод — обычный выход
        finally:
            self.stop_event.set()
            if self.connection is not None:
                self.connection.close()
        print("Вы отключены от сервера.")
        return True

    def login(self):
        """Спрашивать имя и подключаться, пока сервер не примет имя."""
        while True:
            client_name = self.ask_name()
            try:
                client_socket = socket.create_connection(
                    (self.host, self.port), timeout=SOCKET_TIMEOUT)
                self.connection = Connection(client_socket)
                self.client_ip = client_socket.getsockname()[0]
                self.connection.send({"type": "auth", "name": client_name})
                answer = self.connection.receive(timeout=SOCKET_TIMEOUT * 2)
            except ConnectionRefusedError:
                print(f"[ОШИБКА] Сервер {self.host}:{self.port} не запущен.")
                return False
            except (OSError, ProtocolError) as error:
                print(f"[ОШИБКА] Не удалось подключиться к {self.host}:{self.port}: {error}")
                return False

            if answer is None:
                print("[ОШИБКА] Сервер закрыл соединение.")
                return False
            if answer.get("type") == "auth_ok":
                print(f"Вы вошли как {client_name}. Выход: {EXIT_COMMAND}")
                return True
            print(f"[ОШИБКА] {answer.get('text')}")
            self.connection.close()
            if answer.get("code") != "bad_name":
                return False

    def ask_name(self):
        while True:
            client_name = clean_text(input("Введите имя: "))
            error_text = check_name(client_name)
            if error_text is None:
                return client_name
            print(f"[ОШИБКА] {error_text}")

    def send_messages(self):
        """Читать ввод и отправлять на сервер (главный поток)."""
        while not self.stop_event.is_set():
            message_text = clean_text(input())
            if self.stop_event.is_set():
                return
            try:
                if message_text.lower() == EXIT_COMMAND:
                    self.connection.send({"type": "exit"})
                    return
                error_text = check_message(message_text)
                if error_text is not None:
                    print(f"[ОШИБКА] {error_text}")
                    continue
                self.connection.send({"type": "message", "text": message_text})
            except OSError as error:
                print(f"[ОШИБКА] Сообщение не отправлено: {error}")
                return

    def receive_messages(self):
        """Принимать сообщения сервера (отдельный поток)."""
        reason = "сервер закрыл соединение"
        try:
            print("--- История переписки (IP:имя:текст:время) ---")
            while (message := self.connection.receive()) is not None:
                self.show_message(message)
        except (OSError, ProtocolError) as error:
            reason = str(error)
        if not self.stop_event.is_set():  # отключились не по своей команде
            self.stop_event.set()
            print(f"[ОШИБКА] Связь с сервером потеряна: {reason}. "
                  "Нажмите Enter для выхода.")

    def show_message(self, message):
        message_type = message.get("type")
        message_text = message.get("text")
        if message_type == "message":
            receive_time = datetime.now().strftime(TIME_FORMAT)
            print(f"{receive_time}: {self.client_ip}: {message.get('name')}: {message_text}")
        elif message_type == "history":
            print(message_text)
        elif message_type == "history_end":
            print("--- Конец истории, можно писать ---")
        elif message_type == "system":
            print(f"* {message_text}")
        elif message_type == "error":
            print(f"[ОШИБКА] {message_text}")
