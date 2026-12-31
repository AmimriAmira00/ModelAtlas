"""Local management CLI for catalog writes (no public write endpoints in V1)."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Optional

import typer

from app.catalog import repositories as repo
from app.catalog import services
from app.catalog.schemas import (
    ModelCreate,
    ModelUpdate,
    OfferingCreate,
    OfferingUpdate,
    ProviderCreate,
    ProviderUpdate,
    SnapshotCreate,
    SourceCreate,
)
from app.catalog.seed import seed_catalog
from app.core.enums import (
    AuthenticationType,
    AvailabilityStatus,
    DeploymentType,
    FreeTierType,
    SnapshotEntityType,
    SourceType,
    VerificationStatus,
)
from app.core.errors import APIError
from app.core.security import hash_password
from app.db.models.user import User
from app.db.session import get_session_factory

app = typer.Typer(help="ModelAtlas local catalog and account management commands.")
provider_app = typer.Typer(help="Manage providers.")
model_app = typer.Typer(help="Manage models.")
offering_app = typer.Typer(help="Manage offerings.")
provenance_app = typer.Typer(help="Manage sources and snapshots.")
user_app = typer.Typer(help="Manage local accounts.")
app.add_typer(provider_app, name="provider")
app.add_typer(model_app, name="model")
app.add_typer(offering_app, name="offering")
app.add_typer(provenance_app, name="provenance")
app.add_typer(user_app, name="user")


def _csv(value: Optional[str]) -> Optional[list[str]]:
    if value is None:
        return None
    return [part.strip() for part in value.split(",") if part.strip()]


def _decimal(value: Optional[str]) -> Optional[Decimal]:
    return Decimal(value) if value is not None else None


def _datetime(value: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(value) if value else None


def _run(fn):
    try:
        with get_session_factory()() as session:
            result = fn(session)
            session.commit()
    except APIError as exc:
        typer.echo(json.dumps(exc.to_payload(), indent=2, default=str), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, indent=2, default=str))


@app.command()
def seed() -> None:
    """Idempotently seed the verified initial catalog."""
    _run(lambda session: seed_catalog(session))


@provider_app.command("create")
def provider_create(
    name: str = typer.Option(...),
    description: Optional[str] = typer.Option(None),
    website_url: Optional[str] = typer.Option(None),
    documentation_url: Optional[str] = typer.Option(None),
    signup_url: Optional[str] = typer.Option(None),
    authentication_type: Optional[AuthenticationType] = typer.Option(None),
) -> None:
    data = ProviderCreate(
        name=name,
        description=description,
        website_url=website_url,
        documentation_url=documentation_url,
        signup_url=signup_url,
        authentication_type=authentication_type,
    )
    _run(lambda session: services.serialize_provider(services.create_provider(session, data)).model_dump())


@provider_app.command("update")
def provider_update(
    provider_id: int = typer.Argument(...),
    name: Optional[str] = typer.Option(None),
    description: Optional[str] = typer.Option(None),
    website_url: Optional[str] = typer.Option(None),
    documentation_url: Optional[str] = typer.Option(None),
    signup_url: Optional[str] = typer.Option(None),
    authentication_type: Optional[AuthenticationType] = typer.Option(None),
) -> None:
    data = ProviderUpdate(
        name=name,
        description=description,
        website_url=website_url,
        documentation_url=documentation_url,
        signup_url=signup_url,
        authentication_type=authentication_type,
    )
    _run(lambda session: services.serialize_provider(services.update_provider(session, provider_id, data)).model_dump())


@provider_app.command("delete")
def provider_delete(provider_id: int = typer.Argument(...), yes: bool = typer.Option(False, "--yes", help="Confirm deletion.")) -> None:
    if not yes:
        typer.echo("Refusing to delete without --yes confirmation.")
        raise typer.Exit(code=1)
    _run(lambda session: services.delete_provider(session, provider_id))


@model_app.command("create")
def model_create(
    name: str = typer.Option(...),
    model_family: Optional[str] = typer.Option(None),
    developer: Optional[str] = typer.Option(None),
    description: Optional[str] = typer.Option(None),
    modalities: Optional[str] = typer.Option(None, help="Comma-separated modalities."),
    capabilities: Optional[str] = typer.Option(None, help="Comma-separated capabilities."),
    categories: Optional[str] = typer.Option(None, help="Comma-separated category slugs."),
    license_name: Optional[str] = typer.Option(None, "--license"),
    open_weight: Optional[bool] = typer.Option(None, "--open-weight/--closed-weight"),
) -> None:
    data = ModelCreate(
        name=name,
        model_family=model_family,
        developer=developer,
        description=description,
        supported_modalities=_csv(modalities),
        capabilities=_csv(capabilities),
        category_slugs=_csv(categories),
        license=license_name,
        is_open_weight=open_weight,
    )
    _run(lambda session: services.serialize_model(services.create_model(session, data)).model_dump())


@model_app.command("update")
def model_update(
    model_id: int = typer.Argument(...),
    name: Optional[str] = typer.Option(None),
    model_family: Optional[str] = typer.Option(None),
    developer: Optional[str] = typer.Option(None),
    description: Optional[str] = typer.Option(None),
    modalities: Optional[str] = typer.Option(None),
    capabilities: Optional[str] = typer.Option(None),
    categories: Optional[str] = typer.Option(None),
    license_name: Optional[str] = typer.Option(None, "--license"),
    open_weight: Optional[bool] = typer.Option(None, "--open-weight/--closed-weight"),
) -> None:
    data = ModelUpdate(
        name=name,
        model_family=model_family,
        developer=developer,
        description=description,
        supported_modalities=_csv(modalities),
        capabilities=_csv(capabilities),
        category_slugs=_csv(categories),
        license=license_name,
        is_open_weight=open_weight,
    )
    _run(lambda session: services.serialize_model(services.update_model(session, model_id, data)).model_dump())


@model_app.command("delete")
def model_delete(model_id: int = typer.Argument(...), yes: bool = typer.Option(False, "--yes")) -> None:
    if not yes:
        typer.echo("Refusing to delete without --yes confirmation.")
        raise typer.Exit(code=1)
    _run(lambda session: services.delete_model(session, model_id))


@offering_app.command("create")
def offering_create(
    provider_id: int = typer.Option(...),
    model_id: int = typer.Option(...),
    model_version: Optional[str] = typer.Option(None),
    api_endpoint: Optional[str] = typer.Option(None),
    deployment_type: Optional[DeploymentType] = typer.Option(None),
    context_window: Optional[int] = typer.Option(None),
    languages: Optional[str] = typer.Option(None),
    input_price: Optional[str] = typer.Option(None),
    output_price: Optional[str] = typer.Option(None),
    pricing_unit: Optional[str] = typer.Option(None),
    currency: Optional[str] = typer.Option(None),
    free_tier: Optional[bool] = typer.Option(None, "--free-tier/--no-free-tier"),
    free_tier_type: Optional[FreeTierType] = typer.Option(None),
    free_tier_conditions: Optional[str] = typer.Option(None),
    requests_per_minute: Optional[int] = typer.Option(None),
    tokens_per_minute: Optional[int] = typer.Option(None),
    max_request_tokens: Optional[int] = typer.Option(None),
    max_output_tokens: Optional[int] = typer.Option(None),
    hardware_requirements: Optional[str] = typer.Option(None),
    regions: Optional[str] = typer.Option(None),
    tool_calling: Optional[bool] = typer.Option(None, "--tool-calling/--no-tool-calling"),
    structured_output: Optional[bool] = typer.Option(None, "--structured-output/--no-structured-output"),
    documentation_url: Optional[str] = typer.Option(None),
    availability_status: Optional[AvailabilityStatus] = typer.Option(None),
    last_verified_at: Optional[str] = typer.Option(None),
) -> None:
    data = OfferingCreate(
        provider_id=provider_id,
        model_id=model_id,
        model_version=model_version,
        api_endpoint=api_endpoint,
        deployment_type=deployment_type,
        context_window=context_window,
        supported_languages=_csv(languages),
        input_price=_decimal(input_price),
        output_price=_decimal(output_price),
        pricing_unit=pricing_unit,
        currency=currency,
        free_tier_available=free_tier,
        free_tier_type=free_tier_type,
        free_tier_conditions=free_tier_conditions,
        requests_per_minute=requests_per_minute,
        tokens_per_minute=tokens_per_minute,
        max_request_tokens=max_request_tokens,
        max_output_tokens=max_output_tokens,
        hardware_requirements=hardware_requirements,
        region_restrictions=_csv(regions),
        tool_calling=tool_calling,
        structured_output=structured_output,
        documentation_url=documentation_url,
        availability_status=availability_status,
        last_verified_at=_datetime(last_verified_at),
    )
    _run(lambda session: services.serialize_offering(services.create_offering(session, data)).model_dump())


@offering_app.command("update")
def offering_update(
    offering_id: int = typer.Argument(...),
    model_version: Optional[str] = typer.Option(None),
    api_endpoint: Optional[str] = typer.Option(None),
    deployment_type: Optional[DeploymentType] = typer.Option(None),
    context_window: Optional[int] = typer.Option(None),
    languages: Optional[str] = typer.Option(None),
    input_price: Optional[str] = typer.Option(None),
    output_price: Optional[str] = typer.Option(None),
    pricing_unit: Optional[str] = typer.Option(None),
    currency: Optional[str] = typer.Option(None),
    free_tier: Optional[bool] = typer.Option(None, "--free-tier/--no-free-tier"),
    free_tier_type: Optional[FreeTierType] = typer.Option(None),
    free_tier_conditions: Optional[str] = typer.Option(None),
    requests_per_minute: Optional[int] = typer.Option(None),
    tokens_per_minute: Optional[int] = typer.Option(None),
    max_request_tokens: Optional[int] = typer.Option(None),
    max_output_tokens: Optional[int] = typer.Option(None),
    hardware_requirements: Optional[str] = typer.Option(None),
    regions: Optional[str] = typer.Option(None),
    tool_calling: Optional[bool] = typer.Option(None, "--tool-calling/--no-tool-calling"),
    structured_output: Optional[bool] = typer.Option(None, "--structured-output/--no-structured-output"),
    documentation_url: Optional[str] = typer.Option(None),
    availability_status: Optional[AvailabilityStatus] = typer.Option(None),
    last_verified_at: Optional[str] = typer.Option(None),
) -> None:
    data = OfferingUpdate(
        model_version=model_version,
        api_endpoint=api_endpoint,
        deployment_type=deployment_type,
        context_window=context_window,
        supported_languages=_csv(languages),
        input_price=_decimal(input_price),
        output_price=_decimal(output_price),
        pricing_unit=pricing_unit,
        currency=currency,
        free_tier_available=free_tier,
        free_tier_type=free_tier_type,
        free_tier_conditions=free_tier_conditions,
        requests_per_minute=requests_per_minute,
        tokens_per_minute=tokens_per_minute,
        max_request_tokens=max_request_tokens,
        max_output_tokens=max_output_tokens,
        hardware_requirements=hardware_requirements,
        region_restrictions=_csv(regions),
        tool_calling=tool_calling,
        structured_output=structured_output,
        documentation_url=documentation_url,
        availability_status=availability_status,
        last_verified_at=_datetime(last_verified_at),
    )
    _run(lambda session: services.serialize_offering(services.update_offering(session, offering_id, data)).model_dump())


@offering_app.command("delete")
def offering_delete(offering_id: int = typer.Argument(...), yes: bool = typer.Option(False, "--yes")) -> None:
    if not yes:
        typer.echo("Refusing to delete without --yes confirmation.")
        raise typer.Exit(code=1)
    _run(lambda session: services.delete_offering(session, offering_id))


@provenance_app.command("source-create")
def source_create(
    name: str = typer.Option(...),
    url: str = typer.Option(...),
    source_type: Optional[SourceType] = typer.Option(None),
    description: Optional[str] = typer.Option(None),
    retrieved_at: Optional[str] = typer.Option(None),
    verification_status: Optional[VerificationStatus] = typer.Option(None),
) -> None:
    data = SourceCreate(
        name=name, url=url, source_type=source_type, description=description,
        retrieved_at=_datetime(retrieved_at), verification_status=verification_status,
    )
    _run(lambda session: {
        "id": services.create_source(session, data).id,
        "name": data.name,
        "url": data.url,
    })


@provenance_app.command("snapshot-create")
def snapshot_create(
    entity_type: SnapshotEntityType = typer.Option(...),
    entity_id: int = typer.Option(...),
    source_id: Optional[int] = typer.Option(None),
    observed_at: Optional[str] = typer.Option(None),
    verification_status: Optional[VerificationStatus] = typer.Option(None),
    payload: Optional[str] = typer.Option(None, help="JSON object string."),
    notes: Optional[str] = typer.Option(None),
) -> None:
    parsed_payload = json.loads(payload) if payload else None
    data = SnapshotCreate(
        entity_type=entity_type,
        entity_id=entity_id,
        source_id=source_id,
        observed_at=_datetime(observed_at),
        verification_status=verification_status,
        payload=parsed_payload,
        notes=notes,
    )
    _run(lambda session: services.serialize_snapshot(services.create_snapshot(session, data)).model_dump())


@provenance_app.command("list")
def provenance_list(entity_type: SnapshotEntityType = typer.Option(...), entity_id: int = typer.Option(...)) -> None:
    _run(lambda session: [
        services.serialize_snapshot(s).model_dump()
        for s in repo.snapshots_for_entity(session, entity_type, entity_id)
    ])


@user_app.command("create-admin")
def create_admin(
    email: str = typer.Option(...),
    password: str = typer.Option(..., prompt=True, hide_input=True, confirmation_prompt=True),
    display_name: Optional[str] = typer.Option(None),
) -> None:
    """Create an administrator account locally (password is never logged)."""
    normalized = email.strip().lower()
    def _create(session):
        existing = session.query(User).filter(User.email == normalized).first()
        if existing:
            raise typer.BadParameter("An account with this email already exists.")
        user = User(
            email=normalized,
            password_hash=hash_password(password),
            display_name=display_name,
            role="admin",
            is_active=True,
        )
        session.add(user)
        session.commit()
        return {"id": user.id, "email": user.email, "role": user.role.value if hasattr(user.role, "value") else user.role}
    _run(_create)


if __name__ == "__main__":
    app()
