from django.urls import path

from . import views

app_name = "estimate"

urlpatterns = [
    path("", views.estimate_list, name="list"),
    path("add/", views.estimate_add, name="add"),
    path("update/<int:item_id>/", views.estimate_update, name="update"),
    path("remove/<int:item_id>/", views.estimate_remove, name="remove"),
    path("clear/", views.estimate_clear, name="clear"),
    path("save/", views.estimate_save, name="save"),
    path("csv/", views.estimate_csv, name="csv"),
    path("csv/<int:pk>/", views.estimate_csv, name="csv_detail"),
    path("pdf/", views.estimate_pdf, name="pdf"),
    path("pdf/<int:pk>/", views.estimate_pdf, name="pdf_detail"),
    path("<int:pk>/", views.estimate_detail, name="detail"),
]
