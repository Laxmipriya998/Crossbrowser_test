from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.http import HttpResponse
from threading import Thread
import os

from .forms import TestJobForm
from .models import TestJob, TestResult
from .selenium_runner import run_job
from django.conf import settings

def home(request):
    if request.method == 'POST':
        form = TestJobForm(request.POST)
        if form.is_valid():
            url = form.cleaned_data['url']
            browsers = ','.join(form.cleaned_data['browsers'])
            tests = ','.join(form.cleaned_data['tests'])
            element_css = form.cleaned_data.get('element_css', '')
            form_selector = form.cleaned_data.get('form_selector', '')
            form_payload = form.cleaned_data.get('form_payload', '')

            job = TestJob.objects.create(
                url=url,
                browsers=browsers,
                tests=tests,
                status='queued',
                created_at=timezone.now()
            )

            # run in background thread so the page responds quickly
            t = Thread(target=run_job, args=(job.id, element_css, form_selector, form_payload), daemon=True)
            t.start()

            return redirect('job_detail', job_id=job.id)
    else:
        form = TestJobForm()

    jobs = TestJob.objects.order_by('-created_at')[:10]
    return render(request, 'runner/home.html', {'form': form, 'jobs': jobs})

def job_detail(request, job_id):
    job = get_object_or_404(TestJob, id=job_id)
    results = job.results.all()
    report_url = None
    report_file = settings.MEDIA_ROOT / f"report_job_{job.id}.html"
    if os.path.exists(report_file):
        report_url = f"{settings.MEDIA_URL}report_job_{job.id}.html"

    return render(request, 'runner/job_detail.html', {
        'job': job,
        'results': results,
        'report_url': report_url
    })
