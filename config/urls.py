from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "MOODIFY Admin"
admin.site.site_title = "MOODIFY"
admin.site.index_title = "Manage music, moods and users"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("music.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
