from django.contrib import admin
from django.contrib.auth.models import Group, User
from django.urls import path

site = admin.AdminSite(name='admin')
site.register(Group)
site.register(User)

urlpatterns = [path('admin/', site.urls)]
