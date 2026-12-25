# options.py - routes for what the pages choose from: the option lists, and this PC's hardware

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter

from ccgen.config.options import option_lists
from ccgen.engines import hardware

router = APIRouter()


@router.get("/options")
def get_options() -> dict[str, list]:
    """Return every option list needed to populate the task settings UI (the same as `ccgen options`)."""
    return option_lists()


@router.get("/hardware")
def get_hardware() -> dict[str, Any]:
    """Measure this PC and return its hardware with the performance profile that suits it."""
    found = hardware.detect()
    return {**asdict(found), "summary": found.summary, "fingerprint": found.fingerprint,
            "recommended": found.recommended}
