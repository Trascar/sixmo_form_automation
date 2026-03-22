# sixmo-form-automation

Браузерная автоматизация формы на [sixmo.ru](https://sixmo.ru/). Решение можно запускать как CLI и как MCP tool.

## Что делает

- проходит форму от начала до конца;
- загружает текстовый файл на 2-м шаге;
- не зависит от порядка полей на экране;
- берёт metadata шагов из `/api/step.php`, а DOM ищет по `data-field-key`;
- возвращает структурированный результат: `success`, `final_identifier`, `completed_at`, `flow_id`, `error`.

## Установка

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

## CLI

Запуск с payload по умолчанию:

```bash
python main.py
```

Видимый браузер:

```bash
python main.py --headful
```

Шаблон payload:

```bash
python main.py template
```

Запуск со своим payload:

```bash
python main.py --input payload.example.json
```

## Payload

```json
{
  "answers": {
    "house": "Гриффиндор",
    "owl_name": "Букля",
    "school": "Хогвартс",
    "platform": "Платформа 9 3/4",
    "quidditch_item": "Снитч"
  },
  "artifact_file": {
    "filename": "artifact.txt",
    "content": "крестраж",
    "content_type": "text/plain"
  }
}
```

Названия полей формы:

- `house`
- `owl_name`
- `school`
- `platform`
- `quidditch_item`
- `artifact_file`

Для `artifact_file` также можно передать путь:

```json
{
  "artifact_file": {
    "path": "C:/path/to/file.txt"
  }
}
```

## MCP

Запуск сервера:

```bash
python mcp_server.py
```

Инструмент: `fill_sixmo_form`

Аргументы:

- `payload`
- `headless`

Результат:

- `structuredContent` с полями результата
- текстовый summary в `content`

Пример `mcp_config.json`:

```json
{
  "mcpServers": {
    "sixmo": {
      "command": "python",
      "args": ["mcp_server.py"],
      "cwd": "/absolute/path/to/folder"
    }
  }
}
```

## Файлы

```text
automation.py
main.py
mcp_server.py
payload.example.json
requirements.txt
README.md
```
