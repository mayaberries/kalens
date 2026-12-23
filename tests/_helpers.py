"""Small helpers shared by the appointment tests."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import FastAPI
from httpx import AsyncClient

from tests._fixtures.entities import auth


def tomorrow() -> datetime:
    """The start time a test gets when it doesn't care which. Only a
    *confirmed* appointment blocks a slot, so a test that confirms more than
    one for the same provider has to space them out itself."""
    return datetime.now(timezone.utc) + timedelta(days=1)


async def request_appointment(
    app: FastAPI, client: AsyncClient, *, service, booker, pet, start_time=None
) -> dict:
    """Create one appointment through the API and return its body.

    Goes through the route rather than the repository on purpose: a fixture
    that wrote straight to the table would skip the permission checks, and
    then a test asserting on a *later* transition would pass against a row the
    API would never have produced.
    """
    res = await client.post(
        app.url_path_for("appointments:create-appointment", service_id=service.id),
        json={
            "pet_id": pet.id,
            "start_time": (start_time or tomorrow()).isoformat(),
        },
        headers=auth(booker),
    )
    assert res.status_code == 201, res.text
    return res.json()


async def confirm_appointment(
    app: FastAPI, client: AsyncClient, *, service, staff, appointment_id: str
) -> dict:
    res = await client.put(
        app.url_path_for(
            "appointments:confirm-appointment",
            service_id=service.id,
            appointment_id=appointment_id,
        ),
        headers=auth(staff),
    )
    assert res.status_code == 200, res.text
    return res.json()


def cancel_url(app: FastAPI, *, service, appointment_id: str) -> str:
    return app.url_path_for(
        "appointments:cancel-appointment", service_id=service.id, appointment_id=appointment_id
    )


def withdraw_url(app: FastAPI, *, service, appointment_id: str) -> str:
    return app.url_path_for(
        "appointments:withdraw-appointment", service_id=service.id, appointment_id=appointment_id
    )


def get_url(app: FastAPI, *, service, appointment_id: str) -> str:
    return app.url_path_for(
        "appointments:get-appointment-by-id", service_id=service.id, appointment_id=appointment_id
    )


async def appointment_row(db, appointment_id: str) -> Optional[dict]:
    row = await db.fetch_one(
        query="SELECT id, status, cancellation_reason, cancelled_by FROM appointments WHERE id = :id",
        values={"id": appointment_id},
    )
    return dict(row) if row else None
