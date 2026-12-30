"""Faqet e frontend-it dhe kontrolli i sesionit."""

from django.conf import settings
from django.shortcuts import redirect
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.cache import never_cache
from django.views.generic import RedirectView, TemplateView

from accounts.serializers import UserSerializer


@method_decorator(ensure_csrf_cookie, name="dispatch")
@method_decorator(never_cache, name="dispatch")
class PageView(TemplateView):
    page = ""
    protected = False

    def dispatch(self, request, *args, **kwargs):
        # Kontrollon sesionin para hapjes se faqes
        if self.protected and not request.user.is_authenticated:
            return redirect("/login?expired=1")

        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page"] = self.page
        context["show_demo_accounts"] = settings.DEBUG

        if self.protected:
            context["shipquick_session"] = {
                "user": UserSerializer(self.request.user).data,
                "expires_at": self.request.session.get_expiry_date().isoformat(),
            }

        return context


home = RedirectView.as_view(url="/login", permanent=False)

login = PageView.as_view(
    template_name="pages/login.html",
    page="login"
)

dashboard = PageView.as_view(
    template_name="pages/dashboard.html",
    page="dashboard",
    protected=True
)

shipments = PageView.as_view(
    template_name="pages/shipments.html",
    page="shipments",
    protected=True
)

shipment_detail = PageView.as_view(
    template_name="pages/shipment_detail.html",
    page="shipments",
    protected=True
)

courier = PageView.as_view(
    template_name="pages/courier.html",
    page="courier",
    protected=True
)

couriers = PageView.as_view(
    template_name="pages/couriers.html",
    page="couriers",
    protected=True
)

track = PageView.as_view(
    template_name="pages/track.html",
    page="track"
)