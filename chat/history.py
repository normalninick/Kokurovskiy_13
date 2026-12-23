"""История переписки в файле historymessage.txt.

Формат строки: IP:имя:текст:время
"""

import re
from datetime import datetime

from chat.config import HISTORY_FILE, TIME_FORMAT

# В тексте и во времени тоже бывают двоеточия, поэтому обычный split(":")
# не подходит. В IP и имени двоеточий нет, а время всегда стоит в конце.
HISTORY_LINE = re.compile(
    r"[^:]+:[^:]+:.+:\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}"
)


def save_history(client_ip, client_name, message_text, history_file=HISTORY_FILE):
    """Дописать сообщение в файл. Вернуть False, если записать не удалось."""
    message_time = datetime.now().strftime(TIME_FORMAT)
    try:
        history_file.parent.mkdir(parents=True, exist_ok=True)
        with open(history_file, "a", encoding="utf-8") as file:
            file.write(f"{client_ip}:{client_name}:{message_text}:{message_time}\n")
    except OSError as error:
        print(f"[ОШИБКА] Не удалось записать историю: {error}")
        return False
    return True


def load_history(history_file=HISTORY_FILE):
    """Прочитать историю. Повреждённые строки пропускаются."""
    try:
        with open(history_file, encoding="utf-8", errors="replace") as file:
            lines = [line.strip() for line in file]
    except FileNotFoundError:
        return []  # первый запуск: истории ещё нет
    except OSError as error:
        print(f"[ОШИБКА] Не удалось прочитать историю: {error}")
        return []

    history_lines = []
    for number, line in enumerate(lines, start=1):
        if not line:
            continue
        if HISTORY_LINE.fullmatch(line) and "\ufffd" not in line:
            history_lines.append(line)
        else:
            print(f"[ВНИМАНИЕ] Строка {number} истории повреждена и пропущена")
    return history_lines
