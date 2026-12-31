from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.models import Project, ProjectProfile, User, Workflow, WorkflowVersion
from app.db.session import get_db
from app.projects.engine import catalog_items_from_db
from app.workflows import exports, service
from app.workflows.graph import Draft

router = APIRouter(prefix="/api/v1/workflows", tags=["workflows"])


@router.get("")
def library(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Workflow.id, Workflow.name, func.max(WorkflowVersion.number).label("latest"))
                      .join(WorkflowVersion).where(Workflow.owner_id == user.id)
                      .group_by(Workflow.id, Workflow.name).order_by(Workflow.id.desc()))
    profiles = db.execute(select(ProjectProfile.id, Project.name, ProjectProfile.version).join(Project)
                          .where(Project.user_id == user.id, ProjectProfile.confirmed.is_(True)))
    return dict(workflows=[dict(r._mapping) for r in rows], profiles=[dict(r._mapping) for r in profiles],
                offerings=[dict(id=i.offering_id, label=f"{i.provider_name} / {i.model_name} · {i.deployment_type}")
                           for i in catalog_items_from_db(db)])


@router.post("/plan")
def preview(payload: Draft, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.analyze(db, user.id, payload)


@router.post("", status_code=201)
def create(payload: Draft, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.save(db, user.id, payload)


@router.post("/{workflow_id}/versions", status_code=201)
def append(workflow_id: int, payload: Draft, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.save(db, user.id, payload, workflow_id)


@router.get("/{workflow_id}/versions/{number}")
def read(workflow_id: int, number: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.snapshot(db, user.id, workflow_id, number)


@router.get("/{workflow_id}/versions/{number}/export")
def export(workflow_id: int, number: int, format: Literal["json", "mermaid", "markdown"],
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    report = service.snapshot(db, user.id, workflow_id, number)
    service.check_content(report)
    if format == "json":
        return report
    return {"content": exports.mermaid(report) if format == "mermaid" else exports.markdown(report)}
