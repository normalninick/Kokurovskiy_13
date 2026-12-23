"""Обмен данными между клиентом и сервером.

TCP передаёт поток байтов и не знает, где кончается одно сообщение
и начинается другое. Поэтому каждое сообщение — это одна строка JSON,
а граница между сообщениями — символ перевода строки.
"""

import json
import socket
import threading
import time

from chat.config import MAX_MESSAGE_LENGTH, MAX_NAME_LENGTH, SOCKET_TIMEOUT

MAX_LINE_SIZE = 64 * 1024


class ProtocolError(Exception):
    """Собеседник прислал данные, которые невозможно разобрать."""


class Connection:
    """Обёртка над сокетом: отправляет и принимает словари."""

    def __init__(self, client_socket):
        self.socket = client_socket
        self.socket.settimeout(SOCKET_TIMEOUT)
        self.buffer = b""
        # Писать в один сокет могут несколько потоков, поэтому нужна блокировка.
        self.send_lock = threading.Lock()

    def send(self, message):
        data = json.dumps(message).encode("utf-8") + b"\n"
        with self.send_lock:
            self.socket.sendall(data)

    def receive(self, timeout=None):
        """Вернуть следующее сообщение или None, если соединение закрыто."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while b"\n" not in self.buffer:
            if len(self.buffer) > MAX_LINE_SIZE:
                raise ProtocolError("слишком длинное сообщение")
            if deadline is not None and time.monotonic() > deadline:
                raise TimeoutError("истекло время ожидания")
            try:
                chunk = self.socket.recv(4096)
            except TimeoutError:
                continue  # собеседник просто молчит, ждём дальше
            if not chunk:
                return None
            self.buffer += chunk

        line, self.buffer = self.buffer.split(b"\n", 1)
        try:
            message = json.loads(line)
        except (ValueError, RecursionError) as error:
            raise ProtocolError("получены повреждённые данные") from error
        if not isinstance(message, dict):
            raise ProtocolError("неизвестный формат сообщения")
        return message

    def disconnect(self):
        """Прервать обмен. Поток, ждущий в receive(), сразу проснётся."""
        try:
            self.socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # соединение уже разорвано

    def close(self):
        self.disconnect()
        self.socket.close()


def clean_text(value):
    """Убрать переводы строк и управляющие символы, обрезать пробелы по краям."""
    if not isinstance(value, str):
        return ""
    return "".join(char if char.isprintable() else " " for char in value).strip()


def check_name(client_name):
    """Вернуть текст ошибки или None, если имя подходит."""
    if not client_name:
        return "Имя не может быть пустым."
    if len(client_name) > MAX_NAME_LENGTH:
        return f"Имя слишком длинное (максимум {MAX_NAME_LENGTH} символов)."
    if ":" in client_name:
        return "В имени нельзя использовать двоеточие."
    return None


def check_message(message_text):
    """Вернуть текст ошибки или None, если сообщение подходит."""
    if not message_text:
        return "Пустое сообщение не отправлено."
    if len(message_text) > MAX_MESSAGE_LENGTH:
        return f"Сообщение слишком длинное (максимум {MAX_MESSAGE_LENGTH} символов)."
    return None
