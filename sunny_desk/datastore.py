"""Loads the invented bakery data (orders, stock, sales) from data/*.json."""
import json
from pathlib import Path

from . import config


def _load(name: str, data_dir=None) -> dict:
    path = Path(data_dir or config.DATA_DIR) / name
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_orders(data_dir=None) -> dict:
    return _load("orders.json", data_dir)


def load_stock(data_dir=None) -> dict:
    return _load("stock.json", data_dir)


def load_sales(data_dir=None) -> dict:
    return _load("sales.json", data_dir)
