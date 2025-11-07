import time
import io
from datetime import datetime
from PIL import Image, ImageChops
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.firefox import GeckoDriverManager
from webdriver_manager.microsoft import EdgeChromiumDriverManager

from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.edge.service import Service as EdgeService

from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.edge.options import Options as EdgeOptions

from django.core.files.base import ContentFile
from django.utils import timezone
from django.conf import settings

from .models import TestJob, TestResult

def _build_driver(browser: str):
    if browser == 'chrome':
        opts = ChromeOptions()
        opts.add_argument('--headless=new')
        opts.add_argument('--no-sandbox')
        opts.add_argument('--disable-gpu')
        opts.add_argument('--window-size=1366,768')
        service = ChromeService(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=opts)
        # capture browser logs if available
        try:
            driver.set_window_size(1366, 768)
        except Exception:
            pass
        return driver

    if browser == 'firefox':
        opts = FirefoxOptions()
        opts.add_argument('-headless')
        service = FirefoxService(GeckoDriverManager().install())
        driver = webdriver.Firefox(service=service, options=opts)
        driver.set_window_size(1366, 768)
        return driver

    if browser == 'edge':
        opts = EdgeOptions()
        opts.add_argument('--headless=new')
        opts.add_argument('--no-sandbox')
        opts.add_argument('--disable-gpu')
        opts.add_argument('--window-size=1366,768')
        service = EdgeService(EdgeChromiumDriverManager().install())
        driver = webdriver.Edge(service=service, options=opts)
        return driver

    raise ValueError(f"Unknown browser: {browser}")


def _take_png(driver):
    # returns PIL.Image from raw PNG
    png_bytes = driver.get_screenshot_as_png()
    return Image.open(io.BytesIO(png_bytes))


def _save_imagefield(img: Image.Image, prefix='img'):
    bio = io.BytesIO()
    img.save(bio, format='PNG')
    bio.seek(0)
    fname = f"{prefix}_{int(time.time()*1000)}.png"
    return ContentFile(bio.read(), name=fname)


def _compute_diff(base_img: Image.Image, other_img: Image.Image):
    # same size is ideal; if not, fit to min size
    w = min(base_img.width, other_img.width)
    h = min(base_img.height, other_img.height)
    base_c = base_img.crop((0, 0, w, h)).convert('RGB')
    other_c = other_img.crop((0, 0, w, h)).convert('RGB')
    diff = ImageChops.difference(base_c, other_c)
    if diff.getbbox() is None:
        # identical
        return None
    return diff


def run_job(job_id: int, element_css: str = '', form_selector: str = '', form_payload: str = ''):
    job = TestJob.objects.get(id=job_id)
    job.status = 'running'
    job.started_at = timezone.now()
    job.save(update_fields=['status', 'started_at'])

    first_browser_image = None

    try:
        for browser in job.browser_list():
            result = TestResult.objects.create(job=job, browser=browser)

            try:
                driver = _build_driver(browser)
                t0 = time.time()
                driver.get(job.url)

                # crude wait for main content
                time.sleep(2.0)
                load_ms = int((time.time() - t0) * 1000)
                result.load_time_ms = load_ms

                # log
                try:
                    if browser == 'chrome':
                        logs = driver.get_log('browser')
                        result.console_log = '\n'.join([f"{x.get('level')} {x.get('message')}" for x in logs])
                except Exception:
                    pass

                tests = job.test_list()

                # element presence check
                if 'element_check' in tests and element_css.strip():
                    try:
                        driver.find_element(By.CSS_SELECTOR, element_css.strip())
                    except Exception as e:
                        result.error_message += f"[{browser}] Element not found: {element_css}\n"
                        result.passed = False

                # click test (click first matching element)
                if 'click_test' in tests and element_css.strip():
                    try:
                        el = driver.find_element(By.CSS_SELECTOR, element_css.strip())
                        el.click()
                        time.sleep(1.0)
                    except Exception as e:
                        result.error_message += f"[{browser}] Click failed on: {element_css}\n"

                # simple form submit
                if 'form_submit' in tests and form_selector.strip():
                    try:
                        form_el = driver.find_element(By.CSS_SELECTOR, form_selector.strip())
                        # parse form fields
                        payload = {}
                        for line in (form_payload or '').splitlines():
                            line = line.strip()
                            if not line or '=' not in line:
                                continue
                            k, v = line.split('=', 1)
                            payload[k.strip()] = v.strip()

                        # fill inputs by CSS 'name' rule (input[name=...])
                        for name, val in payload.items():
                            try:
                                input_el = form_el.find_element(By.CSS_SELECTOR, f'[name="{name}"]')
                                tag = input_el.tag_name.lower()
                                if tag in ('input', 'textarea'):
                                    input_el.clear()
                                    input_el.send_keys(val)
                            except Exception:
                                pass

                        # try submit
                        try:
                            form_el.submit()
                        except Exception:
                            # fallback: press enter on first input
                            try:
                                any_input = form_el.find_element(By.CSS_SELECTOR, 'input,textarea,button')
                                any_input.send_keys(Keys.ENTER)
                            except Exception:
                                pass

                        time.sleep(2.0)
                    except Exception as e:
                        result.error_message += f"[{browser}] Form submit failed: {str(e)}\n"

                # screenshot
                img = _take_png(driver)
                result.screenshot = _save_imagefield(img, prefix=f"{browser}_shot")

                # base image for diff = first browser
                if first_browser_image is None:
                    first_browser_image = img.copy()
                else:
                    diff = _compute_diff(first_browser_image, img)
                    if diff:
                        result.diff_image = _save_imagefield(diff, prefix=f"{browser}_diff")

                # decide pass/fail (simple rule)
                if 'page_load' in tests and result.load_time_ms and result.load_time_ms > 15000:
                    result.error_message += f"[{browser}] Page load slow: {result.load_time_ms}ms\n"

                if result.error_message.strip():
                    result.passed = False
                else:
                    result.passed = True

                driver.quit()

            except Exception as e:
                result.passed = False
                result.error_message += f"[{browser}] Fatal error: {str(e)}\n"
                try:
                    driver.quit()
                except Exception:
                    pass

            result.save()

        job.status = 'done'
        job.finished_at = timezone.now()
        job.save(update_fields=['status', 'finished_at'])

        # build a tiny HTML report file
        _build_html_report(job.id)

    except Exception as e:
        job.status = 'failed'
        job.finished_at = timezone.now()
        job.notes = f"Runner crashed: {str(e)}"
        job.save(update_fields=['status', 'finished_at', 'notes'])


def _build_html_report(job_id: int):
    from django.urls import reverse
    from .models import TestJob
    job = TestJob.objects.get(id=job_id)
    lines = []
    lines.append(f"<h2>Cross-Browser Report — Job #{job.id}</h2>")
    lines.append(f"<p>URL: <a href='{job.url}'>{job.url}</a></p>")
    lines.append(f"<p>Browsers: {', '.join(job.browser_list())}</p>")
    lines.append(f"<p>Tests: {', '.join(job.test_list())}</p>")
    lines.append("<hr>")
    for r in job.results.all():
        lines.append(f"<h3>{r.browser.title()}</h3>")
        lines.append(f"<p>Status: {'PASS' if r.passed else 'FAIL'} | Load: {r.load_time_ms or '-'} ms</p>")
        if r.error_message:
            lines.append(f"<pre>{r.error_message}</pre>")
        if r.console_log:
            lines.append("<details><summary>Console Log</summary><pre>")
            lines.append(r.console_log)
            lines.append("</pre></details>")
        if r.screenshot:
            lines.append(f"<img src='{settings.MEDIA_URL}{r.screenshot.name}' style='max-width:600px;border:1px solid #ccc;'>")
        if r.diff_image:
            lines.append("<p>Visual diff vs first browser:</p>")
            lines.append(f"<img src='{settings.MEDIA_URL}{r.diff_image.name}' style='max-width:600px;border:1px solid #f66;'>")
        lines.append("<hr>")

    html = "\n".join(lines)
    report_path = settings.MEDIA_ROOT / f"report_job_{job.id}.html"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
