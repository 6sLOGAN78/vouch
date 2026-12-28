"""Only administrators can inspect or run fixed maintenance tasks."""

from typing import Any

from fastapi import APIRouter, Depends, Request

from vouch_server.accounts.service import check_origin, require_admin
from vouch_server.core.errors import VouchError
from vouch_server.platform.scheduler import Scheduler

router = APIRouter(prefix="/v1/admin/scheduler", dependencies=[Depends(require_admin)])


@router.get("")
def scheduled_jobs(request: Request) -> dict[str, Any]:
    scheduler: Scheduler = request.app.state.scheduler
    return {"jobs": scheduler.list_jobs()}


@router.post("/{name}/run", dependencies=[Depends(check_origin)])
def run_job(request: Request, name: str) -> dict[str, Any]:
    scheduler: Scheduler = request.app.state.scheduler
    result = scheduler.run(name)
    if result is None:
        raise VouchError(409, "JOB_RUNNING", "This scheduled job is running")
    return result
