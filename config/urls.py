from django.urls import path

from planner import views

urlpatterns = [
    path("", views.map_page, name="map"),
    path("api/route/", views.route, name="route"),
]
