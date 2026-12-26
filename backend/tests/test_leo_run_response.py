"""Ответ запуска кода из блока: что из вывода песочницы доезжает до читателя.

Блок кода в статье и в чате один, и графики в разборах строят на каждом шаге.
Проверяется стык: картинка из matplotlib приезжает картинкой, а не отсылкой
в лабораторию, и встаёт в том порядке, в каком её выдал код.
"""

from app.features.lab.outputs import HtmlOutput, ImageOutput, StreamOutput
from app.features.lab.schemas import ExecutionResult
from app.features.leo.blocks import ImageArtifact
from app.features.leo.run_view import as_run_response
from app.shared.enums import Locale


def test_matplotlib_picture_arrives_as_an_image() -> None:
    result = ExecutionResult(
        status="success",
        outputs=[
            StreamOutput(name="stdout", text="R² = 0.91\n"),
            ImageOutput(mime="image/png", data="iVBORw0KGgo="),
        ],
        elapsed_ms=40,
    )

    response = as_run_response(result, Locale.RU)

    assert response.status == "ok"
    assert response.stdout == "R² = 0.91\n"
    assert response.artifacts == [ImageArtifact(mime="image/png", data="iVBORw0KGgo=")]


def test_interactive_chart_still_points_to_the_lab() -> None:
    """Чужой JavaScript без изолированной рамки не рисуется — только пометка."""
    result = ExecutionResult(
        status="success",
        outputs=[HtmlOutput(html="<div id='plotly'></div>")],
    )

    response = as_run_response(result, Locale.RU)

    assert response.artifacts == []
    assert "ноутбуке лаборатории" in response.stdout
