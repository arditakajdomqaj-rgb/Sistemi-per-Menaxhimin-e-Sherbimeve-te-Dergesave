from datetime import timedelta

from django.conf import settings
from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect

from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from config.exceptions import ApiError

from .models import User
from .permissions import IsAdminRole
from .serializers import CourierCreateSerializer, LoginSerializer, UserSerializer


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    """Krijon nje sesion te sigurt per perdoruesin."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):

        serializer = LoginSerializer(data=request.data)

        if not serializer.is_valid():

            if "INVALID_CREDENTIALS" in str(serializer.errors):

                raise ApiError(
                    "INVALID_CREDENTIALS",
                    "Username ose password i gabuar.",
                    status.HTTP_401_UNAUTHORIZED,
                )

            raise ApiError(
                "VALIDATION_ERROR",
                "Username dhe password jane te detyrueshme."
            )

        user = serializer.validated_data["user"]

        django_login(request._request, user)

        expires_at = timezone.now() + timedelta(
            seconds=settings.SHIPQUICK_SESSION_SECONDS
        )

        request.session.set_expiry(expires_at)

        return Response({
            "user": UserSerializer(user).data,
            "expires_at": expires_at.isoformat(),
        })


class LogoutView(APIView):
    """Mbyll sesionin e perdoruesit."""

    permission_classes = [IsAuthenticated]

    def post(self, request):

        django_logout(request._request)

        return Response({
            "success": True,
            "message": "Dolet nga sistemi."
        })


class MeView(APIView):
    """Perdoruesi aktual."""

    def get(self, request):

        return Response(
            UserSerializer(request.user).data
        )


class CourierListCreateView(generics.ListCreateAPIView):
    """Lista dhe krijimi i korriereve."""

    permission_classes = [IsAdminRole]

    queryset = User.objects.filter(
        role=User.Role.COURIER
    ).order_by("first_name")

    def get_serializer_class(self):

        return (
            CourierCreateSerializer
            if self.request.method == "POST"
            else UserSerializer
        )


class CourierDetailView(generics.RetrieveUpdateAPIView):
    """Detajet dhe perditesimi i korrierit."""

    permission_classes = [IsAdminRole]
    serializer_class = UserSerializer

    queryset = User.objects.filter(
        role=User.Role.COURIER
    )

    @transaction.atomic
    def update(self, request, *args, **kwargs):

        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):

        # Bllokon korrierin gjate perditesimit
        courier = get_object_or_404(
            User.objects.select_for_update(),
            pk=serializer.instance.pk,
            role=User.Role.COURIER
        )

        new_active = serializer.validated_data.get(
            "is_active",
            courier.is_active
        )

        # KERKESA 6 - Ndalon caktivizimin me dergesa aktive
        if not new_active and courier.has_active_shipments():

            raise ApiError(
                "COURIER_HAS_ACTIVE_SHIPMENTS",
                "Korrieri ka dergesa aktive. "
                "Transferoni ose perfundoni dergesat paraprakisht.",
                status.HTTP_409_CONFLICT
            )

        serializer.instance = courier

        serializer.save()