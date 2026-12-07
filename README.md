# Система обліку матеріальних цінностей та оргтехніки

Вебзастосунок за архітектурою **Django MVT** для обліку матеріальних цінностей і оргтехніки підрозділу з розмежуванням прав доступу за ролями (`admin`, `mvo`, `auditor`), історією переміщень між кабінетами та експортом інвентаризаційних відомостей у `.xlsx` / `.csv`.

## Стек технологій

- **Python 3** + **Django**
- **SQLite** (на старті розробки) / **PostgreSQL**
- **Django Templates + Bootstrap 5**
- `python-dotenv`, `openpyxl`, `pytest-django`

## Швидкий старт

1. Створіть та активуйте віртуальне середовище:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. Встановіть залежності:
   ```powershell
   pip install -r requirements.txt
   ```
3. Створіть локальний файл `.env` на основі `.env.example` та задайте власний `SECRET_KEY`:
   ```powershell
   Copy-Item .env.example .env
   ```
4. Виконайте міграції та запустіть сервер розробки:
   ```powershell
   python manage.py migrate
   python manage.py runserver
   ```

## Запуск тестів

```powershell
pytest
```
