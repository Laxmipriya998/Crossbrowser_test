from django.db import models

BROWSER_CHOICES = [
    ('chrome', 'Chrome'),
    ('firefox', 'Firefox'),
    ('edge', 'Edge'),
]

TEST_CHOICES = [
    ('page_load', 'Page Load'),
    ('element_check', 'Element Presence'),
    ('click_test', 'Click a Link'),
    ('form_submit', 'Submit a Simple Form'),
]

class TestJob(models.Model):
    url = models.URLField()
    browsers = models.CharField(max_length=100)  # store CSV "chrome,firefox"
    tests = models.CharField(max_length=200)     # store CSV "page_load,element_check"
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, default='queued')  # queued, running, done, failed
    notes = models.TextField(blank=True, default='')

    def browser_list(self):
        return [b.strip() for b in self.browsers.split(',') if b.strip()]

    def test_list(self):
        return [t.strip() for t in self.tests.split(',') if t.strip()]

    def __str__(self):
        return f"Job #{self.id} - {self.url}"


class TestResult(models.Model):
    job = models.ForeignKey(TestJob, on_delete=models.CASCADE, related_name='results')
    browser = models.CharField(max_length=20, choices=BROWSER_CHOICES)
    passed = models.BooleanField(default=False)
    load_time_ms = models.IntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True, default='')
    console_log = models.TextField(blank=True, default='')
    screenshot = models.ImageField(upload_to='screenshots/', null=True, blank=True)
    diff_image = models.ImageField(upload_to='diffs/', null=True, blank=True)  # diff vs first browser

    def __str__(self):
        return f"Result #{self.id} - {self.browser} - {'PASS' if self.passed else 'FAIL'}"
