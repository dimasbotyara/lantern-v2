"""
Корень репозитория в sys.path для pytest:

- `pytest` (console script) и `python -m pytest` должны одинаково
  находить пакеты `client` и `server`;
- без этого файл импорты вида `from client.config import ...`
  падают с collection error.
"""
