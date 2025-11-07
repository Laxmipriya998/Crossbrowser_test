from django.contrib import admin
from .models import TestJob, TestResult

@admin.register(TestJob)
class TestJobAdmin(admin.ModelAdmin):
    list_display = ('id', 'url', 'browsers', 'tests', 'status', 'created_at', 'finished_at')

@admin.register(TestResult)
class TestResultAdmin(admin.ModelAdmin):
    list_display = ('id', 'job', 'browser', 'passed', 'load_time_ms')
