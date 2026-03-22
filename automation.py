"""
automation.py

Автоматическое прохождение формы https://sixmo.ru/ через Playwright.
"""

from __future__ import annotations

import mimetypes
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Mapping

from playwright.sync_api import Locator, Page, Response, sync_playwright
from playwright_stealth import Stealth


TARGET_URL = "https://sixmo.ru/"
PAGE_OPEN_WAIT_MS = 30_000
UI_WAIT_MS = 60_000
MAX_ARTIFACT_BYTES = 50 * 1024

PUBLIC_FIELD_ALIASES: dict[str, str] = {
    "favorite_color": "house",
    "logic_mode": "owl_name",
    "orbital_path": "school",
    "shape_signal": "platform",
    "tempo_choice": "quidditch_item",
}

DEFAULT_INTERNAL_ANSWERS: dict[str, str] = {
    "favorite_color": "Гриффиндор",
    "logic_mode": "Букля",
    "orbital_path": "Хогвартс",
    "shape_signal": "Платформа 9 3/4",
    "tempo_choice": "Снитч",
}
DEFAULT_ARTIFACT: dict[str, str] = {
    "filename": "artifact.txt",
    "content": "крестраж",
    "content_type": "text/plain",
}
PUBLIC_OUTPUT_ORDER: list[str] = [
    "house",
    "owl_name",
    "school",
    "platform",
    "quidditch_item",
    "artifact_file",
]


def _public_field_name(internal_name: str) -> str:
    return PUBLIC_FIELD_ALIASES.get(internal_name, internal_name)


def _public_answers_payload(internal_answers: Mapping[str, Any]) -> dict[str, Any]:
    return {
        _public_field_name(field_name): value
        for field_name, value in internal_answers.items()
    }


def _ordered_submitted_answers(values: Mapping[str, Any]) -> dict[str, Any]:
    ordered = {key: values[key] for key in PUBLIC_OUTPUT_ORDER if key in values}
    ordered.update({key: value for key, value in values.items() if key not in ordered})
    return ordered


def default_payload_template() -> dict[str, Any]:
    return {
        "answers": _public_answers_payload(DEFAULT_INTERNAL_ANSWERS),
        "artifact_file": dict(DEFAULT_ARTIFACT),
    }


def _coerce_mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _normalize_text(text: str) -> str:
    return " ".join(str(text).strip().split())


def lookup_answer(payload: Mapping[str, Any], field_name: str) -> Any:
    candidate_names = [field_name]
    public_name = _public_field_name(field_name)
    if public_name not in candidate_names:
        candidate_names.append(public_name)

    answers = _coerce_mapping(payload.get("answers"))
    for source in (answers, payload):
        for candidate in candidate_names:
            if candidate in source:
                return source[candidate]

    return DEFAULT_INTERNAL_ANSWERS[field_name]


def resolve_text_value(field_name: str, raw_value: Any) -> str:
    public_name = _public_field_name(field_name)
    candidate = _normalize_text(raw_value)
    if len(candidate) < 2:
        raise ValueError(f"Поле '{public_name}' должно содержать минимум 2 символа.")
    if len(candidate) > 60:
        raise ValueError(f"Поле '{public_name}' должно содержать не более 60 символов.")
    return candidate


@dataclass(slots=True)
class PreparedArtifact:
    path: Path
    filename: str
    content_type: str
    size_bytes: int
    source: str
    cleanup_path: Path | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "content_type": self.content_type,
            "size_bytes": self.size_bytes,
            "source": self.source,
        }

    def cleanup(self) -> None:
        if self.cleanup_path:
            self.cleanup_path.unlink(missing_ok=True)


def resolve_artifact_spec(spec: Any) -> PreparedArtifact:
    if isinstance(spec, (str, Path)):
        spec = {"path": str(spec)}

    spec_map = _coerce_mapping(spec)
    if "path" in spec_map:
        path = Path(str(spec_map["path"])).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f"Файл для загрузки не найден: {path}")
        content = path.read_bytes()
        filename = path.name
        content_type = spec_map.get("content_type") or mimetypes.guess_type(path.name)[0] or "text/plain"
        source = str(path)
        cleanup_path = None
    else:
        filename = str(spec_map.get("filename") or DEFAULT_ARTIFACT["filename"])
        suffix = Path(filename).suffix.lower() or ".txt"
        inline_content = spec_map.get("content", DEFAULT_ARTIFACT["content"])
        content = inline_content if isinstance(inline_content, bytes) else str(inline_content).encode("utf-8")
        content_type = str(spec_map.get("content_type") or DEFAULT_ARTIFACT["content_type"])
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        tmp.write(content)
        tmp.close()
        path = Path(tmp.name)
        source = "inline"
        cleanup_path = path

    if Path(filename).suffix.lower() not in {".txt", ".md", ".json"}:
        raise ValueError("Файл для загрузки должен иметь расширение .txt, .md или .json.")
    if len(content) > MAX_ARTIFACT_BYTES:
        raise ValueError(f"Файл для загрузки слишком большой: {len(content)} байт.")

    return PreparedArtifact(
        path=path,
        filename=filename,
        content_type=content_type,
        size_bytes=len(content),
        source=source,
        cleanup_path=cleanup_path,
    )


@dataclass(slots=True)
class FormInput:
    answers: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_INTERNAL_ANSWERS))
    artifact_file: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_ARTIFACT))
    headless: bool = True

    @classmethod
    def from_payload(
        cls,
        payload: Mapping[str, Any] | None = None,
        *,
        headless: bool | None = None,
    ) -> "FormInput":
        payload_map = dict(payload or {})
        answers = {
            field_name: lookup_answer(payload_map, field_name)
            for field_name in DEFAULT_INTERNAL_ANSWERS
        }

        artifact_spec = dict(DEFAULT_ARTIFACT)
        raw_artifact = payload_map.get("artifact_file")
        if raw_artifact is not None:
            if isinstance(raw_artifact, Mapping):
                artifact_spec.update(raw_artifact)
            else:
                artifact_spec = {"path": str(raw_artifact)}

        return cls(
            answers=answers,
            artifact_file=artifact_spec,
            headless=headless if headless is not None else bool(payload_map.get("headless", True)),
        )


@dataclass(slots=True)
class FormResult:
    success: bool
    final_identifier: str = ""
    completed_at: str = ""
    flow_id: str = ""
    error: str = ""
    submitted_answers: dict[str, Any] = field(default_factory=dict)
    uploaded_artifact: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _wait_for_loading_to_finish(page: Page) -> None:
    loader = page.get_by_text("подготавливается", exact=False).first
    try:
        loader.wait_for(state="visible", timeout=3_000)
    except Exception:
        pass

    try:
        loader.wait_for(state="hidden", timeout=UI_WAIT_MS)
    except Exception:
        pass


def _attach_api_observers(page: Page) -> tuple[dict[int, dict[str, Any]], dict[str, Any]]:
    # Подсматриваем metadata прямо в текущей сессии браузера,
    # чтобы искать поля по стабильным data-field-key.
    step_cache: dict[int, dict[str, Any]] = {}
    result_cache: dict[str, Any] = {}

    def on_response(response: Response) -> None:
        try:
            payload = response.json()
        except Exception:
            return

        try:
            if "/api/step.php" in response.url and payload.get("status") == "ready":
                step_data = _coerce_mapping(payload.get("stepData"))
                step_cache[int(step_data.get("step"))] = dict(step_data)
            elif "/api/result.php" in response.url and payload.get("ok"):
                result_cache.update(payload)
        except Exception:
            return

    page.on("response", on_response)
    return step_cache, result_cache


def _wait_for_step_metadata(page: Page, step_cache: dict[int, dict[str, Any]], step_number: int) -> dict[str, Any]:
    deadline = time.monotonic() + UI_WAIT_MS / 1000
    while time.monotonic() < deadline:
        if step_number in step_cache:
            return step_cache[step_number]
        page.wait_for_timeout(150)
    raise RuntimeError(f"Не удалось получить metadata шага {step_number} из API.")


def _field_container(page: Page, field_data: Mapping[str, Any]) -> Locator:
    field_name = str(field_data["name"])
    by_name = page.locator(f'[data-field-key="{field_name}"]').first
    if by_name.count() > 0:
        return by_name

    field_label = _normalize_text(field_data.get("label") or "")
    if field_label:
        by_label = page.locator(".field-shell").filter(has=page.get_by_text(field_label, exact=False)).first
        if by_label.count() > 0:
            return by_label

    raise RuntimeError(f"Не удалось найти контейнер поля '{_public_field_name(field_name)}'.")


def _select_option(select_el: Locator, raw_value: Any | None) -> str:
    options = select_el.locator("option").evaluate_all(
        """
        els => els
          .map(el => ({ value: el.value, label: (el.textContent || '').trim() }))
          .filter(option => option.value !== '')
        """
    )
    if not options:
        raise RuntimeError("Не удалось прочитать варианты select.")

    raw_text = _normalize_text("" if raw_value is None else raw_value)
    if not raw_text:
        option = options[0]
        select_el.select_option(value=option["value"])
        return option["label"]

    raw_lower = raw_text.casefold()

    if raw_text.isdigit():
        index = int(raw_text) - 1
        if 0 <= index < len(options):
            option = options[index]
            select_el.select_option(value=option["value"])
            return option["label"]

    for option in options:
        if raw_lower in {str(option["label"]).casefold(), str(option["value"]).casefold()}:
            select_el.select_option(value=option["value"])
            return option["label"]

    available = ", ".join(option["label"] for option in options)
    raise ValueError(f"Неподдерживаемое значение select: '{raw_text}'. Доступные варианты: {available}.")


def _fill_field(page: Page, field_data: Mapping[str, Any], raw_value: Any, artifact: PreparedArtifact) -> str:
    container = _field_container(page, field_data)
    container.wait_for(state="visible", timeout=UI_WAIT_MS)
    field_type = str(field_data.get("type") or "")

    if field_type == "file":
        file_input = container.locator("input[type='file']").first
        file_input.wait_for(state="attached", timeout=UI_WAIT_MS)
        file_input.set_input_files(str(artifact.path))
        return artifact.filename

    if field_type == "select":
        select_el = container.locator("select").first
        select_el.wait_for(state="visible", timeout=UI_WAIT_MS)
        return _select_option(select_el, raw_value)

    field_name = str(field_data["name"])
    input_el = container.locator("input[type='text'], input:not([type]), textarea").first
    input_el.wait_for(state="visible", timeout=UI_WAIT_MS)
    value = resolve_text_value(field_name, raw_value)
    input_el.fill(value)
    return value


def _click_primary_button(page: Page, *names: str) -> None:
    for name in names:
        button = page.get_by_role("button", name=name)
        if button.count() > 0:
            button.first.click(timeout=UI_WAIT_MS)
            return
    raise RuntimeError(f"Не удалось найти кнопку ни по одному из вариантов: {list(names)}")


def _extract_result(page: Page, result_cache: Mapping[str, Any]) -> tuple[str, str, str]:
    page.get_by_text("Прохождение завершено", exact=False).wait_for(timeout=UI_WAIT_MS)

    if (
        result_cache.get("finalIdentifier")
        and result_cache.get("completedAt")
        and result_cache.get("flowId")
    ):
        return (
            str(result_cache["finalIdentifier"]).strip(),
            str(result_cache["completedAt"]).strip(),
            str(result_cache["flowId"]).strip(),
        )

    identifier_box = page.locator(".identifier-box").filter(has=page.get_by_text("Идентификатор", exact=False)).first
    flow_box = page.locator(".result-meta > div").filter(has=page.get_by_text("Поток", exact=False)).first
    completed_box = page.locator(".result-meta > div").filter(has=page.get_by_text("Завершено", exact=False)).first

    for locator in (identifier_box, flow_box, completed_box):
        locator.wait_for(state="visible", timeout=UI_WAIT_MS)

    return (
        identifier_box.locator("strong").first.inner_text().strip(),
        completed_box.locator("strong").first.inner_text().strip(),
        flow_box.locator("strong").first.inner_text().strip(),
    )


def _fill_step_fields(
    page: Page,
    step_data: Mapping[str, Any],
    answers: Mapping[str, Any],
    artifact: PreparedArtifact,
) -> dict[str, Any]:
    submitted: dict[str, Any] = {}
    for field in step_data.get("fields", []):
        field_name = str(field["name"])
        submitted[_public_field_name(field_name)] = _fill_field(
            page,
            field,
            answers.get(field_name),
            artifact,
        )

    return submitted


def run_form_automation(inp: FormInput | None = None) -> FormResult:
    inp = inp or FormInput.from_payload()
    artifact = resolve_artifact_spec(inp.artifact_file)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=inp.headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        ctx = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/134.0.0.0 Safari/537.36"
            ),
        )
        page = ctx.new_page()
        Stealth().apply_stealth_sync(page)
        step_cache, result_cache = _attach_api_observers(page)

        submitted_answers: dict[str, Any] = {}

        try:
            page.goto(TARGET_URL, wait_until="networkidle", timeout=PAGE_OPEN_WAIT_MS)
            _click_primary_button(page, "Начать задание")

            for step_number, button_names in (
                (1, ("Продолжить",)),
                (2, ("Зафиксировать идентификатор", "Продолжить")),
            ):
                _wait_for_loading_to_finish(page)
                step_data = _wait_for_step_metadata(page, step_cache, step_number)
                submitted_answers.update(_fill_step_fields(page, step_data, inp.answers, artifact))
                _click_primary_button(page, *button_names)

            final_identifier, completed_at, flow_id = _extract_result(page, result_cache)
            return FormResult(
                success=True,
                final_identifier=final_identifier,
                completed_at=completed_at,
                flow_id=flow_id,
                submitted_answers=_ordered_submitted_answers(submitted_answers),
                uploaded_artifact=artifact.as_dict(),
            )
        except Exception as exc:
            return FormResult(
                success=False,
                error=str(exc),
                submitted_answers=_ordered_submitted_answers(submitted_answers),
                uploaded_artifact=artifact.as_dict(),
            )
        finally:
            artifact.cleanup()
            page.close()
            ctx.close()
            browser.close()
