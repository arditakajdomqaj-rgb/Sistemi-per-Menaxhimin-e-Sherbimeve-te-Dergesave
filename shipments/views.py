from datetime import date

from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404

from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsAdminRole
from config.exceptions import ApiError

from . import services
from .models import Shipment, ShipmentStatus
from .permissions import IsAdminOrAssignedCourier

from .serializers import (
    AssignSerializer,
    PublicTrackingSerializer,
    ShipmentListSerializer,
    ShipmentSerializer,
    StatusChangeSerializer,
)


def parse_date(value, name):
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ApiError(
            "INVALID_FILTER",
            f"Parametri '{name}' duhet te jete ne formatin YYYY-MM-DD."
        )


class ShipmentListCreateView(generics.ListCreateAPIView):
    """Lista dhe krijimi i dergesave."""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAdminRole()]

        return super().get_permissions()

    def get_serializer_class(self):
        return (
            ShipmentSerializer
            if self.request.method == "POST"
            else ShipmentListSerializer
        )

    def get_queryset(self):
        qs = Shipment.objects.select_related("courier")
        user = self.request.user

        if user.role == User.Role.COURIER:
            qs = qs.filter(courier=user)

        p = self.request.query_params

        if p.get("status"):
            if p["status"].upper() not in ShipmentStatus.values:
                raise ApiError(
                    "INVALID_FILTER",
                    f"Statusi '{p['status']}' nuk ekziston."
                )

            qs = qs.filter(status=p["status"].upper())

        if p.get("city"):
            qs = qs.filter(city__iexact=p["city"])

        if p.get("courier"):
            if not p["courier"].isdigit():
                raise ApiError(
                    "INVALID_FILTER",
                    "Parametri 'courier' duhet te jete numer (ID)."
                )

            qs = qs.filter(courier_id=p["courier"])

        if p.get("search"):
            qs = qs.filter(
                Q(tracking_code__icontains=p["search"]) |
                Q(receiver_name__icontains=p["search"])
            )

        if p.get("date_from"):
            qs = qs.filter(
                created_at__date__gte=parse_date(
                    p["date_from"], "date_from"
                )
            )

        if p.get("date_to"):
            qs = qs.filter(
                created_at__date__lte=parse_date(
                    p["date_to"], "date_to"
                )
            )

        return qs

    def create(self, request, *args, **kwargs):

        serializer = ShipmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        shipment = services.create_shipment(
            serializer.validated_data,
            request.user
        )

        return Response(
            ShipmentSerializer(shipment).data,
            status=status.HTTP_201_CREATED
        )


class ShipmentDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Detajet, perditesimi dhe anulimi i dergeses."""

    serializer_class = ShipmentSerializer
    permission_classes = [IsAdminOrAssignedCourier]

    queryset = Shipment.objects.select_related(
        "courier"
    ).prefetch_related(
        "history__changed_by"
    )

    http_method_names = ["get", "patch", "delete"]

    def get_permissions(self):

        if self.request.method in ("PATCH", "DELETE"):
            return [IsAdminRole()]

        return [perm() for perm in self.permission_classes]

    @transaction.atomic
    def update(self, request, *args, **kwargs):

        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):

        # Bllokon dergesen para perditesimit
        shipment = get_object_or_404(
            Shipment.objects.select_for_update(),
            pk=serializer.instance.pk
        )

        # Kontrollon statusin aktual pas bllokimit
        if shipment.status not in (
            ShipmentStatus.CREATED,
            ShipmentStatus.ASSIGNED
        ):
            raise ApiError(
                "SHIPMENT_LOCKED",
                "Dergesa nuk mund te ndryshohet pasi korrieri e ka marre.",
                status.HTTP_409_CONFLICT,
            )

        serializer.instance = shipment
        serializer.save()

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):

        shipment = self.get_object()

        shipment = services.cancel_shipment(
            shipment,
            request.user,
            request.data.get("note", "")
        )

        return Response(ShipmentSerializer(shipment).data)


class ShipmentAssignView(APIView):
    """Caktimi i korrierit per dergesen."""

    permission_classes = [IsAdminRole]

    @transaction.atomic
    def patch(self, request, pk):

        shipment = get_object_or_404(
            Shipment, pk=pk
        )

        serializer = AssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        shipment = services.assign_courier(
            shipment,
            serializer.validated_data["courier_id"],
            request.user
        )

        return Response(ShipmentSerializer(shipment).data)


class ShipmentStatusView(APIView):
    """Ndryshimi i sigurt i statusit te dergeses."""

    permission_classes = [IsAdminOrAssignedCourier]

    @transaction.atomic
    def patch(self, request, pk):

        shipment = get_object_or_404(
            Shipment, pk=pk
        )

        self.check_object_permissions(request, shipment)

        serializer = StatusChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        shipment = services.change_status(
            shipment,
            serializer.validated_data["status"].upper(),
            request.user,
            serializer.validated_data["note"],
        )

        return Response(ShipmentSerializer(shipment).data)


class TrackingView(APIView):
    """Gjurmimi publik i dergesave pa login."""

    permission_classes = [AllowAny]
    authentication_classes = []

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "tracking"

    def get(self, request, code):

        shipment = Shipment.objects.prefetch_related(
            "history"
        ).filter(
            tracking_code=code.upper()
        ).first()

        if shipment is None:

            raise ApiError(
                "SHIPMENT_NOT_FOUND",
                "Dergesa nuk u gjet.",
                status.HTTP_404_NOT_FOUND
            )

        return Response(
            PublicTrackingSerializer(shipment).data
        )


class StatsView(APIView):
    """Statistikat per dashboard-in e adminit."""

    permission_classes = [IsAdminRole]

    def get(self, request):

        by_status = dict(
            Shipment.objects.values_list("status")
            .annotate(n=Count("id"))
            .values_list("status", "n")
        )

        couriers = (
            User.objects.filter(role=User.Role.COURIER)
            .annotate(
                total=Count("assigned_shipments"),

                delivered=Count(
                    "assigned_shipments",
                    filter=Q(
                        assigned_shipments__status=ShipmentStatus.DELIVERED
                    ),
                ),
            )
            .order_by("-delivered")
        )

        return Response({

            "total": Shipment.objects.count(),

            "by_status": {
                s: by_status.get(s, 0)
                for s in ShipmentStatus.values
            },

            "by_courier": [
                {
                    "id": c.id,
                    "name": c.get_full_name(),
                    "total": c.total,
                    "delivered": c.delivered
                }
                for c in couriers
            ],
        })