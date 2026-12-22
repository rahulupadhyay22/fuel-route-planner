from urllib.parse import urlencode

from django import forms
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from .errors import PlannerError
from .services import plan_trip


class TripForm(forms.Form):
    start = forms.CharField(max_length=200)
    finish = forms.CharField(max_length=200)


@require_GET
def route(request):
    """GET /api/route/?start=New York, NY&finish=Los Angeles, CA"""
    form = TripForm(request.GET)
    if not form.is_valid():
        return JsonResponse({"error": "Invalid input.", "fields": form.errors}, status=400)
    trip = form.cleaned_data
    try:
        plan = plan_trip(trip["start"], trip["finish"])
    except PlannerError as exc:
        return JsonResponse({"error": str(exc)}, status=exc.status)
    map_url = request.build_absolute_uri(f"{reverse('map')}?{urlencode(trip)}")
    return JsonResponse({"map_url": map_url, **plan})


@require_GET
def map_page(request):
    """Interactive map. It reads the trip from its own URL and calls the API above."""
    return render(request, "planner/map.html")
