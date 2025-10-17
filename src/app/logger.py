import logging
import sys

logger = logging.getLogger("my_app")
logger.setLevel(logging.DEBUG)  # или INFO для продакшена

formatter = logging.Formatter(
    fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

# StreamHandler (консоль)
ch = logging.StreamHandler(sys.stdout)
ch.setFormatter(formatter)
logger.addHandler(ch)

# Можно добавить FileHandler, если нужен файл логов
# fh = logging.FileHandler("app.log")
# fh.setFormatter(formatter)
# logger.addHandler(fh)