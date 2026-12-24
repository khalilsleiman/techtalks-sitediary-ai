from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from io import BytesIO
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


@dataclass(frozen=True)
class ReportPhoto:
    storage_key: str
    caption: str


@dataclass(frozen=True)
class RepairAttempt:
    attempt_no: int
    contractor_name: str
    submitted_at: datetime
    decision: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    photos: list[ReportPhoto] = field(default_factory=list)
    rejection_reason: str | None = None
    notes: str | None = None


@dataclass(frozen=True)
class HistoryEvent:
    sequence_no: int
    previous_status: str | None
    new_status: str
    actor_name: str
    changed_at: datetime
    attempt_no: int | None = None


@dataclass(frozen=True)
class DefectReport:
    reference_code: str
    project_name: str
    location: str
    description: str
    category: str | None
    status: str
    created_by: str
    created_at: datetime
    contractor_name: str | None
    due_date: date | None
    original_photos: list[ReportPhoto]
    attempts: list[RepairAttempt]
    history: list[HistoryEvent]
    generated_at: datetime
    defect_id: str | None = None


class PhotoUnavailableError(Exception):
    pass


PhotoLoader = Callable[[str], bytes]


MAX_PHOTO_WIDTH = 7 * cm
MAX_PHOTO_HEIGHT = 5 * cm
DATETIME_FORMAT = "%Y-%m-%d %H:%M UTC"

_styles = getSampleStyleSheet()
TITLE = _styles["Title"]
HEADING = _styles["Heading2"]
HEADING.textColor = TITLE.textColor = colors.HexColor("#155565")
BODY = _styles["BodyText"]
SMALL = _styles["Italic"]


def _text(value: object) -> Paragraph:
    return Paragraph(escape("" if value is None else str(value)), BODY)


def _when(value: datetime | date | None) -> str:
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return value.astimezone(UTC).strftime(DATETIME_FORMAT)
    return value.isoformat()


def _key_value_table(rows: list[tuple[str, object]]) -> Table:
    table = Table(
        [[_text(label), _text(value)] for label, value in rows],
        colWidths=[4.5 * cm, 12 * cm],
    )
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#edf5f6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def _photo_block(photo: ReportPhoto, image_bytes: bytes) -> list:
    width, height = ImageReader(BytesIO(image_bytes)).getSize()
    scale = min(MAX_PHOTO_WIDTH / width, MAX_PHOTO_HEIGHT / height, 1)
    image = Image(BytesIO(image_bytes), width=width * scale, height=height * scale)
    image.hAlign = "LEFT"
    return [
        image,
        Paragraph(escape(photo.caption), SMALL),
        Spacer(1, 0.3 * cm),
    ]


def _load_all_photos(report: DefectReport, load_photo: PhotoLoader) -> dict[str, bytes]:
    if not report.original_photos or any(not a.photos for a in report.attempts):
        raise PhotoUnavailableError("Missing evidence")
    keys = [p.storage_key for p in report.original_photos]
    keys += [p.storage_key for a in report.attempts for p in a.photos]
    loaded: dict[str, bytes] = {}
    for key in keys:
        try:
            loaded[key] = load_photo(key)
            with PILImage.open(BytesIO(loaded[key])) as image:
                image.load()
        except Exception as error:
            raise PhotoUnavailableError("Photo unavailable.") from error
    return loaded


def build_defect_pdf(report: DefectReport, load_photo: PhotoLoader) -> bytes:

    photos = _load_all_photos(report, load_photo)

    story: list = [
        Paragraph(f"Defect report {escape(report.reference_code)}", TITLE),
        _key_value_table(
            [
                ("Defect ID", report.defect_id or "Unavailable"),
                ("Project", report.project_name),
                ("Location", report.location),
                ("Current status", report.status),
                ("Category", report.category or "—"),
                ("Registered by", report.created_by),
                ("Registered at", _when(report.created_at)),
                ("Responsible contractor", report.contractor_name or "—"),
                ("Due date", _when(report.due_date)),
            ]
        ),
        Paragraph("Description", HEADING),
        Paragraph(escape(report.description), BODY),
        Paragraph("Original photos", HEADING),
    ]
    for photo in report.original_photos:
        story.append(KeepTogether(_photo_block(photo, photos[photo.storage_key])))

    repairs_start = len(story)
    story.append(Paragraph("Repair attempts", HEADING))
    if not report.attempts:
        story.append(Paragraph("No repair has been submitted.", BODY))
    for index, attempt in enumerate(report.attempts):
        start = repairs_start if index == 0 else len(story)
        story.append(Paragraph(f"Attempt {attempt.attempt_no}", _styles["Heading3"]))
        story.append(
            _key_value_table(
                [
                    ("Submitted by", attempt.contractor_name),
                    ("Submitted at", _when(attempt.submitted_at)),
                    ("Decision", attempt.decision or "Pending review"),
                    ("Reviewed by", attempt.reviewed_by or "—"),
                    ("Reviewed at", _when(attempt.reviewed_at)),
                ]
            )
        )
        if attempt.notes:
            story.append(_text("Repair notes: " + attempt.notes))
        if attempt.decision == "Rejected":
            story.append(
                _text(
                    "Rejection reason: " + (attempt.rejection_reason or "Not recorded")
                )
            )
        story.append(Spacer(1, 0.3 * cm))
        for photo in attempt.photos:
            story.extend(_photo_block(photo, photos[photo.storage_key]))

        story[start:] = [KeepTogether(story[start:])]

    history_start = len(story)
    story.append(Paragraph("Status history", HEADING))
    history_rows = [
        [_text("#"), _text("From"), _text("To"), _text("By"), _text("When")]
    ]
    for event in sorted(report.history, key=lambda e: e.sequence_no):
        history_rows.append(
            [
                _text(event.sequence_no),
                _text(event.previous_status or "—"),
                _text(
                    event.new_status
                    + (f" (attempt {event.attempt_no})" if event.attempt_no else "")
                ),
                _text(event.actor_name),
                _text(_when(event.changed_at)),
            ]
        )
    history_table = Table(
        history_rows,
        colWidths=[1 * cm, 3.5 * cm, 3.5 * cm, 3.5 * cm, 5 * cm],
        repeatRows=1,
    )
    history_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(history_table)
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph(f"Generated at {_when(report.generated_at)}", SMALL))

    story[history_start:] = [KeepTogether(story[history_start:])]
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=f"Defect report {report.reference_code}",
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#365468"))
        canvas.setFont("Helvetica", 9)
        canvas.drawString(2 * cm, cm, "SiteDiary AI   /   Inspection records")
        canvas.drawRightString(A4[0] - 2 * cm, cm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
