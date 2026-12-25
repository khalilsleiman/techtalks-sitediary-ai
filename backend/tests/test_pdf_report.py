from datetime import UTC, date, datetime, timedelta
from io import BytesIO

import pytest
from PIL import Image as PILImage
from pypdf import PdfReader

from app.services.pdf_report import (
    DefectReport,
    HistoryEvent,
    PhotoUnavailableError,
    RepairAttempt,
    ReportPhoto,
    build_defect_pdf,
)

DESCRIPTION = "Diagonal plaster crack, about 40 cm, at the top-right corner of the bedroom window."
START = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)


def _jpeg(color: str) -> bytes:
    buffer = BytesIO()
    PILImage.new("RGB", (640, 480), color).save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture
def photo_store() -> dict[str, bytes]:
    return {
        "defects/before_crack.jpg": _jpeg("gray"),
        "repairs/after_repair_1.jpg": _jpeg("orange"),
        "repairs/after_repair_2.jpg": _jpeg("green"),
    }


@pytest.fixture
def report() -> DefectReport:
    def at(minutes: int) -> datetime:
        return START + timedelta(minutes=minutes)

    statuses = [
        (None, "Draft", "engineer1"),
        ("Draft", "Approved", "engineer1"),
        ("Approved", "Assigned", "engineer1"),
        ("Assigned", "Repair submitted", "contractor1"),
        ("Repair submitted", "Rejected", "engineer2"),
        ("Rejected", "Repair submitted", "contractor1"),
        ("Repair submitted", "Closed", "engineer2"),
    ]
    history = [
        HistoryEvent(i + 1, prev, new, actor, at(i * 10))
        for i, (prev, new, actor) in enumerate(statuses)
    ]
    return DefectReport(
        reference_code="SDA-DEF-000001",
        project_name="Test Project A",
        location="Block A / Floor 3 / Apt 3B / Bedroom",
        description=DESCRIPTION,
        category="Finishing / Plaster",
        status="Closed",
        created_by="engineer1",
        created_at=at(0),
        contractor_name="contractor1",
        due_date=date(2026, 11, 25),
        original_photos=[ReportPhoto("defects/before_crack.jpg", "Original photo")],
        attempts=[
            RepairAttempt(
                1,
                "contractor1",
                at(30),
                "Rejected",
                "engineer2",
                at(40),
                [ReportPhoto("repairs/after_repair_1.jpg", "Attempt 1 photo")],
            ),
            RepairAttempt(
                2,
                "contractor1",
                at(50),
                "Verified",
                "engineer2",
                at(60),
                [ReportPhoto("repairs/after_repair_2.jpg", "Attempt 2 photo")],
            ),
        ],
        history=history,
        generated_at=at(70),
    )


def _read(pdf_bytes: bytes) -> tuple[str, int]:
    reader = PdfReader(BytesIO(pdf_bytes))
    text = "\n".join(page.extract_text() for page in reader.pages)
    images = sum(len(page.images) for page in reader.pages)
    return text, images


def test_returns_a_pdf(report, photo_store):
    pdf = build_defect_pdf(report, photo_store.__getitem__)
    assert pdf.startswith(b"%PDF")


def test_pdf_contains_required_fields(report, photo_store):
    text, _ = _read(build_defect_pdf(report, photo_store.__getitem__))
    for expected in [
        "SDA-DEF-000001",
        "Block A / Floor 3 / Apt 3B / Bedroom",
        "Diagonal plaster crack",
        "contractor1",
        "Rejected",
        "Verified",
        "2026-11-20 09:00 UTC",
    ]:
        assert expected in text, f"missing from PDF: {expected}"


def test_pdf_contains_three_images(report, photo_store):
    _, images = _read(build_defect_pdf(report, photo_store.__getitem__))
    assert images == 3


def _history_rows(text: str) -> list[list[str]]:
    """Each table cell is extracted on its own line; a row is 5 cells:
    number, from, to, by, when."""
    part = text[text.index("Status history") : text.index("Generated at")]
    lines = [line.strip() for line in part.splitlines() if line.strip()]
    cells = lines[lines.index("When") + 1 :]
    return [cells[i : i + 5] for i in range(0, len(cells), 5)]


def test_pdf_lists_seven_history_events_in_order(report, photo_store):
    text, _ = _read(build_defect_pdf(report, photo_store.__getitem__))
    rows = _history_rows(text)

    assert len(rows) == 7
    assert [row[0] for row in rows] == ["1", "2", "3", "4", "5", "6", "7"]
    assert [row[2] for row in rows] == [
        "Draft",
        "Approved",
        "Assigned",
        "Repair submitted",
        "Rejected",
        "Repair submitted",
        "Closed",
    ]
    assert [row[3] for row in rows] == [
        "engineer1",
        "engineer1",
        "engineer1",
        "contractor1",
        "engineer2",
        "contractor1",
        "engineer2",
    ]


def test_missing_photo_raises_instead_of_incomplete_report(report, photo_store):
    del photo_store["repairs/after_repair_2.jpg"]
    with pytest.raises(PhotoUnavailableError):
        build_defect_pdf(report, photo_store.__getitem__)


def test_user_text_is_printed_literally(report, photo_store):
    tricky = DefectReport(**{**report.__dict__, "description": "Crack <b>& gap</b>"})
    text, _ = _read(build_defect_pdf(tricky, photo_store.__getitem__))
    assert "Crack <b>& gap</b>" in text


def test_long_description_and_optional_values(report, photo_store):
    from dataclasses import replace

    long = replace(
        report,
        description="Inspection <wall> " * 215 + "end of record",
        category=None,
        contractor_name=None,
        due_date=None,
    )
    pdf = build_defect_pdf(long, photo_store.__getitem__)
    text, images = _read(pdf)
    assert "end of record" in text and "Page 2" in text
    assert images == 3


def test_missing_or_corrupt_evidence(report, photo_store):
    from dataclasses import replace

    for incomplete in (
        replace(report, original_photos=[]),
        replace(report, attempts=[replace(report.attempts[0], photos=[])]),
    ):
        with pytest.raises(PhotoUnavailableError):
            build_defect_pdf(incomplete, photo_store.__getitem__)
    with pytest.raises(PhotoUnavailableError):
        build_defect_pdf(report, lambda key: b"not an image")


def test_repair_notes_stay_with_their_attempt(report, photo_store):
    from dataclasses import replace

    first, second = report.attempts
    attempts = [
        replace(first, notes="Sealed <edge> & inspected"),
        replace(second, notes="Finish " * 570 + "complete"),
    ]
    text, count = _read(
        build_defect_pdf(replace(report, attempts=attempts), photo_store.__getitem__)
    )
    assert count == 3
    assert (
        text.index("Attempt 1")
        < text.index("Sealed <edge> & inspected")
        < text.index("Attempt 2")
    )
    assert (
        text.index("Attempt 2") < text.index("complete") < text.index("Status history")
    )
