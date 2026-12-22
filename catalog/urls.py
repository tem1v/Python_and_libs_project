from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.home, name="home"),
    path("products/", views.product_list, name="product_list"),
    path("products/<int:pk>/", views.product_detail, name="product_detail"),
    path("products/<int:pk>/merge/", views.product_merge, name="product_merge"),
    path("products/<int:pk>/history.csv", views.product_history_csv, name="product_history_csv"),
]
