from django import forms
from .models import BROWSER_CHOICES, TEST_CHOICES

class TestJobForm(forms.Form):
    url = forms.URLField(label='Target URL', help_text='e.g., https://example.com')
    browsers = forms.MultipleChoiceField(
        choices=BROWSER_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        initial=['chrome', 'firefox']
    )
    tests = forms.MultipleChoiceField(
        choices=TEST_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        initial=['page_load', 'element_check']
    )
    element_css = forms.CharField(
        required=False,
        label='CSS selector (for element & click tests)',
        help_text='e.g., nav a[href="/about"]',
    )
    form_selector = forms.CharField(
        required=False,
        label='Form selector (for form submit)',
        help_text='e.g., form#contact',
    )
    form_payload = forms.CharField(
        required=False,
        label='Form fields (key=value; one per line)',
        widget=forms.Textarea(attrs={'rows': 4}),
        help_text='e.g.\ninput[name=email]=test@example.com\ntextarea[name=message]=Hello',
    )
