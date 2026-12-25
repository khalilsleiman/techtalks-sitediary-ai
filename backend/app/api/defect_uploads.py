from contextlib import ExitStack
from dataclasses import dataclass
from tempfile import SpooledTemporaryFile
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from python_multipart.exceptions import FormParserError
from sqlalchemy.orm import Session
from starlette.datastructures import FormData, UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

from app.core.database import get_db
from app.core.dependencies import get_current_user_for_write
from app.core.permissions import require_project_engineer
from app.core.rate_limiter import upload_rate_limiter
from app.models.user import User
from app.schemas.defect import DefectCreate, DefectEdit
from app.schemas.repair import RepairForm
from app.services.inspection_images import (
    MAX_FILE_BYTES,
    MAX_FILES,
    InspectionImage,
    prepare_image,
)

# Includes boundaries, part headers and the UTF-8 defect description.
MAX_FORM_BYTES = MAX_FILES * MAX_FILE_BYTES + 128 * 1024
DraftSchema = type[DefectCreate] | type[DefectEdit]


@dataclass
class DraftWrite:
    data: DefectCreate | DefectEdit | RepairForm
    photos: list[InspectionImage]


class UploadTooLarge(MultiPartException):
    pass


class PhotoFormParser(MultiPartParser):
    complete = False

    def on_part_begin(self) -> None:
        super().on_part_begin()
        self.part_bytes = 0

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        self.part_bytes += end - start
        if self._current_part.file is not None and self.part_bytes > MAX_FILE_BYTES:
            raise UploadTooLarge("Each photograph must be 10 MiB or smaller.")
        super().on_part_data(data, start, end)

    def on_end(self) -> None:
        self.complete = True
        super().on_end()

    async def parse(self) -> FormData:
        try:
            return await super().parse()
        except (ClientDisconnect, FormParserError) as exc:
            # Older supported Starlette releases only clean up MultiPartException.
            for file in self._files_to_close_on_error:
                file.close()
            raise MultiPartException("Incomplete or invalid upload.") from exc


async def read_form(request: Request) -> FormData:
    async def limited_stream():
        received = 0
        async for chunk in request.stream():
            received += len(chunk)
            if received > MAX_FORM_BYTES:
                raise UploadTooLarge("The photograph upload is too large.")
            yield chunk
        # A disconnected/incomplete batch may already have yielded earlier files.
        if not parser.complete:
            raise MultiPartException("Incomplete upload.")

    parser = PhotoFormParser(
        request.headers,
        limited_stream(),
        max_files=MAX_FILES,
        max_fields=3,
        max_part_size=32 * 1024,
    )
    try:
        return await parser.parse()
    except UploadTooLarge as exc:
        raise HTTPException(413, exc.message) from None
    except MultiPartException as exc:
        if exc.message.startswith("Too many files"):
            raise HTTPException(
                413, "Select at most five photographs per save."
            ) from None
        raise HTTPException(
            422, "Incomplete or invalid upload. Select the photographs again."
        ) from None


def parse_form(
    form: FormData, schema: DraftSchema | type[RepairForm], opened: ExitStack
) -> DraftWrite:
    files = []
    fields = {}
    for name, value in form.multi_items():
        if name == "photos" and isinstance(value, UploadFile):
            files.append(value)
        elif (
            not isinstance(value, str)
            or name not in schema.model_fields
            or name in fields
        ):
            raise HTTPException(422, "Unexpected or duplicate form field.")
        else:
            fields[name] = value

    data = schema.model_validate_strings(fields, context={"has_photos": bool(files)})
    images = []
    for file in files:
        output = opened.enter_context(SpooledTemporaryFile(max_size=1024 * 1024))  # noqa: SIM115
        images.append(prepare_image(file, output))
    return DraftWrite(data, images)


def draft_body(schema: DraftSchema):
    async def parse(
        request: Request,
        project_id: UUID,
        user: Annotated[User, Depends(get_current_user_for_write)],
        db: Annotated[Session, Depends(get_db)],
    ):
        media = (
            request.headers.get("content-type", "application/json")
            .partition(";")[0]
            .strip()
            .lower()
        )
        with ExitStack() as opened:
            try:
                if media == "multipart/form-data":
                    # Reject unauthorized uploads before spooling or decoding images.
                    await run_in_threadpool(
                        require_project_engineer, db, project_id, user.id
                    )
                    upload_rate_limiter.check_limits(
                        ((str(user.id), 10),),
                        "Too many photo uploads. Try again in a minute.",
                    )
                    form = await read_form(request)
                    try:
                        result = await run_in_threadpool(
                            parse_form, form, schema, opened
                        )
                    finally:
                        await form.close()
                elif media == "application/json" or media.endswith("+json"):
                    result = DraftWrite(
                        schema.model_validate_json(await request.body()), []
                    )
                else:
                    raise HTTPException(
                        415, "Use JSON or multipart/form-data for a defect."
                    )
            except ValidationError as exc:
                raise RequestValidationError(
                    exc.errors(include_input=False, include_context=False)
                ) from None
            yield result

    return parse


def draft_request_docs(schema: DraftSchema | type[RepairForm]) -> dict:
    json_schema = schema.model_json_schema()
    form_schema = {
        **json_schema,
        "properties": {
            **json_schema["properties"],
            "photos": {
                "type": "array",
                "maxItems": MAX_FILES,
                "items": {"type": "string", "format": "binary"},
            },
        },
    }
    if schema in (DefectCreate, RepairForm):
        form_schema["required"] = [*json_schema["required"], "photos"]
        form_schema["properties"]["photos"]["minItems"] = 1
    content = {"multipart/form-data": {"schema": form_schema}}
    if schema is DefectEdit:
        content["application/json"] = {"schema": json_schema}
    return {
        "requestBody": {
            "required": True,
            "content": content,
        }
    }
