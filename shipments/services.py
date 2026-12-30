"""Logjika e biznesit dhe menaxhimi i sigurt i dergesave."""

from django.db import transaction
from django.shortcuts import get_object_or_404

from rest_framework import status as http

from accounts.models import User
from config.exceptions import ApiError

from .models import Shipment, ShipmentStatus, StatusHistory


def _lock_shipment(shipment):
    """Bllokon rekordin gjate transaksionit dhe lexon statusin aktual."""

    return get_object_or_404(
        Shipment.objects.select_for_update(),
        pk=shipment.pk
    )


def _set_status(shipment, new_status, user, note=""):

    if not shipment.can_change_to(new_status):
        raise ApiError(
            "INVALID_STATUS_TRANSITION",
            f"Statusi nuk mund te ndryshoje nga {shipment.status} ne {new_status}.",
        )

    shipment.status = new_status

    shipment.save(
        update_fields=["status", "courier", "updated_at"]
    )

    # Regjistron ndryshimin ne historik
    StatusHistory.objects.create(
        shipment=shipment,
        status=new_status,
        note=note,
        changed_by=user
    )

    return shipment


@transaction.atomic
def create_shipment(data, user):
    """Krijon dergesen dhe historikun fillestar."""

    shipment = Shipment.objects.create(
        **data,
        created_by=user
    )

    StatusHistory.objects.create(
        shipment=shipment,
        status=ShipmentStatus.CREATED,
        note="Shipment registered",
        changed_by=user
    )

    return shipment


@transaction.atomic
def assign_courier(shipment, courier_id, user):
    """Cakton dergesen duke bllokuar rekordin."""

    shipment = _lock_shipment(shipment)

    courier = User.objects.filter(
        id=courier_id,
        role=User.Role.COURIER,
        is_active=True
    ).first()

    if courier is None:
        raise ApiError(
            "INVALID_COURIER",
            "Korrieri nuk ekziston ose nuk eshte aktiv."
        )

    shipment.courier = courier

    return _set_status(
        shipment,
        ShipmentStatus.ASSIGNED,
        user,
        note=f"Assigned to {courier.get_full_name()}"
    )


@transaction.atomic
def change_status(shipment, new_status, user, note=""):
    """Ndryshon statusin pas bllokimit te rekordit."""

    shipment = _lock_shipment(shipment)

    # Rikontrollon lejen pas bllokimit te rekordit
    if user.role != User.Role.ADMIN:

        if (
            user.role != User.Role.COURIER
            or shipment.courier_id != user.id
        ):
            raise ApiError(
                "PERMISSION_DENIED",
                "Nuk keni te drejte ta ndryshoni kete dergese.",
                http.HTTP_403_FORBIDDEN
            )

    if new_status not in ShipmentStatus.values:
        raise ApiError(
            "INVALID_STATUS",
            f"Statusi '{new_status}' nuk ekziston."
        )

    if new_status in (
        ShipmentStatus.ASSIGNED,
        ShipmentStatus.CANCELLED,
        ShipmentStatus.CREATED
    ):
        raise ApiError(
            "INVALID_STATUS",
            "Per caktim perdorni /assign, per anulim DELETE /api/shipments/<id>."
        )

    if new_status == ShipmentStatus.FAILED and not note:
        raise ApiError(
            "NOTE_REQUIRED",
            "Per statusin FAILED duhet te shenohet arsyeja (note)."
        )

    return _set_status(
        shipment,
        new_status,
        user,
        note
    )


@transaction.atomic
def cancel_shipment(shipment, user, note=""):
    """Anulon dergesen duke ruajtur historikun."""

    shipment = _lock_shipment(shipment)

    if shipment.status in (
        ShipmentStatus.DELIVERED,
        ShipmentStatus.CANCELLED
    ):
        raise ApiError(
            "CANNOT_CANCEL",
            "Nje dergese e dorezuar ose e anuluar nuk mund te anulohet.",
            http.HTTP_409_CONFLICT,
        )

    return _set_status(
        shipment,
        ShipmentStatus.CANCELLED,
        user,
        note or "Shipment cancelled"
    )