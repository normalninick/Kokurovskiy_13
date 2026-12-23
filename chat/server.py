"""Сервер чата: принимает клиентов, рассылает сообщения, ведёт историю."""

import os
import socket
import threading

from chat.config import (
    AUTH_TIMEOUT, MAX_CLIENTS, PROJECT_NAME, SERVER_BIND_HOST, SERVER_PORT,
)
from chat.history import load_history, save_history
from chat.protocol import (
    Connection, ProtocolError, check_message, check_name, clean_text,
)


class ChatServer:
    def __init__(self, host=SERVER_BIND_HOST, port=SERVER_PORT):
        self.host = host
        self.port = port
        # Авторизованные клиенты: имя -> {"ip": ..., "connection": ...}
        self.clients = {}
        # Все открытые соединения, включая ещё не авторизованные.
        self.connections = set()
        # Списки меняют разные потоки, поэтому доступ к ним — под блокировкой.
        self.clients_lock = threading.Lock()

    def start(self):
        """Открыть порт и принимать клиентов, пока не нажато Ctrl+C."""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_socket:
            if os.name != "nt":  # в Linux позволяет сразу перезапустить сервер
                server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                server_socket.bind((self.host, self.port))
                server_socket.listen()
            except OSError as error:
                print(f"[ОШИБКА] Не удалось запустить сервер на порту {self.port}: {error}")
                print("Возможно, сервер уже запущен. Другой порт: --port 5001")
                return False
            # С тайм-аутом accept() не блокирует Ctrl+C в Windows.
            server_socket.settimeout(1)
            print(f"{PROJECT_NAME}: сервер запущен на порту {self.port}, "
                  f"максимум клиентов: {MAX_CLIENTS}. Остановка: Ctrl+C")
            try:
                self.accept_clients(server_socket)
            except KeyboardInterrupt:
                print("\nОстановка сервера...")
            finally:
                self.stop()
        return True

    def accept_clients(self, server_socket):
        """Для каждого подключения создать отдельный поток."""
        while True:
            try:
                client_socket, address = server_socket.accept()
            except TimeoutError:
                continue
            except OSError as error:
                print(f"[ОШИБКА] Не удалось принять подключение: {error}")
                continue
            threading.Thread(
                target=self.handle_client,
                args=(client_socket, address[0]),
                daemon=True,
            ).start()

    def handle_client(self, client_socket, client_ip):
        """Вся работа с одним клиентом. Выполняется в отдельном потоке."""
        connection = Connection(client_socket)
        client_name = None
        try:
            if not self.reserve_place(connection):
                print(f"[ОТКАЗ] {client_ip}: нет свободных мест")
                self.reject_client(connection, "server_full",
                                   f"Сервер заполнен (максимум {MAX_CLIENTS}).")
                return
            client_name = self.authorize_client(connection, client_ip)
            if client_name is not None:
                self.receive_messages(connection, client_ip, client_name)
        except TimeoutError:
            print(f"[ОШИБКА] {client_ip}: истекло время ожидания")
        except ProtocolError as error:
            print(f"[ОШИБКА] {client_ip}: {error}")
        except OSError as error:  # сюда входит и ConnectionResetError
            print(f"[ОБРЫВ] {client_ip}: {error}")
        finally:
            self.remove_client(connection, client_name)

    def reserve_place(self, connection):
        """Занять одно из MAX_CLIENTS мест."""
        with self.clients_lock:
            if len(self.connections) >= MAX_CLIENTS:
                return False
            self.connections.add(connection)
            return True

    def reject_client(self, connection, code, error_text):
        """Сообщить причину отказа и дождаться, пока клиент отключится."""
        connection.send({"type": "error", "code": code, "text": error_text})
        connection.socket.shutdown(socket.SHUT_WR)
        while connection.receive(timeout=2) is not None:
            pass

    def authorize_client(self, connection, client_ip):
        """Принять имя, запомнить имя и IP, отправить историю."""
        request = connection.receive(timeout=AUTH_TIMEOUT)
        if request is None:
            return None
        client_name = clean_text(request.get("name"))
        error_text = check_name(client_name)
        if request.get("type") != "auth":
            error_text = "Сначала нужно авторизоваться."

        if error_text is None:
            # Блокировка на весь вход: иначе сообщение, пришедшее между
            # отправкой истории и добавлением в список, потерялось бы.
            with self.clients_lock:
                if client_name in self.clients:
                    error_text = f"Имя «{client_name}» уже занято."
                else:
                    connection.send({"type": "auth_ok"})
                    for history_line in load_history():
                        connection.send({"type": "history", "text": history_line})
                    connection.send({"type": "history_end"})
                    self.clients[client_name] = {
                        "ip": client_ip, "connection": connection,
                    }
        if error_text is not None:
            print(f"[ОТКАЗ] {client_ip}: {error_text}")
            self.reject_client(connection, "bad_name", error_text)
            return None

        print(f"[ВХОД] {client_name} ({client_ip})")
        self.print_clients()
        self.broadcast_message(
            {"type": "system", "text": f"{client_name} вошёл в чат"}, client_name)
        return client_name

    def receive_messages(self, connection, client_ip, client_name):
        """Принимать сообщения клиента, пока он не выйдет."""
        while True:
            request = connection.receive()
            if request is None or request.get("type") == "exit":
                return
            message_text = clean_text(request.get("text"))
            error_text = check_message(message_text)
            if request.get("type") != "message":
                error_text = "Неизвестный тип запроса."
            if error_text is not None:
                connection.send({"type": "error", "text": error_text})
                continue
            print(f"[СООБЩЕНИЕ] {client_ip} {client_name}: {message_text}")
            self.broadcast_message(
                {"type": "message", "name": client_name, "text": message_text},
                client_name, client_ip)

    def broadcast_message(self, message, sender_name, sender_ip=None):
        """Разослать всем, кроме отправителя. Сообщения чата сохранить."""
        with self.clients_lock:
            if message["type"] == "message":
                save_history(sender_ip, sender_name, message["text"])
            for client_name, client in self.clients.items():
                if client_name == sender_name:
                    continue
                try:
                    client["connection"].send(message)
                except OSError as error:
                    print(f"[ОБРЫВ] Не доставлено для {client_name}: {error}")
                    # Поток этого клиента проснётся и сам удалит его из списка.
                    client["connection"].disconnect()

    def remove_client(self, connection, client_name):
        """Убрать клиента из списков и закрыть его сокет."""
        with self.clients_lock:
            self.connections.discard(connection)
            if client_name is not None:
                self.clients.pop(client_name, None)
        connection.close()
        if client_name is not None:
            print(f"[ВЫХОД] {client_name}")
            self.print_clients()
            self.broadcast_message(
                {"type": "system", "text": f"{client_name} вышел из чата"}, client_name)

    def print_clients(self):
        with self.clients_lock:
            client_list = [f"{name} ({client['ip']})"
                           for name, client in self.clients.items()]
        print(f"[В СЕТИ] {len(client_list)}/{MAX_CLIENTS}: "
              f"{', '.join(client_list) or 'никого'}")

    def stop(self):
        """Отключить всех клиентов."""
        with self.clients_lock:
            for connection in self.connections:
                connection.disconnect()
        # Ждём, пока потоки клиентов закончат работу.
        for thread in threading.enumerate():
            if thread is not threading.current_thread() and thread.daemon:
                thread.join(timeout=2)
        print("Сервер остановлен.")
