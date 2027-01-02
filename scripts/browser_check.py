"""Local demo only. Exercise a real owner account, then inspect the staff views."""
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import expect, sync_playwright

BASE = 'http://127.0.0.1:8069'
OUT = Path(os.environ.get('CLINIC_EVIDENCE', '/tmp/pashumitra-evidence'))
OUT.mkdir(exist_ok=True)
errors = []


def query(sql):
    return subprocess.check_output(['docker', 'compose', 'exec', '-T', 'db', 'psql', '-U', 'odoo',
                                    '-d', 'clinic_final', '-Atc', sql], text=True).strip()


def login(browser, user, password, width, height):
    page = browser.new_page(viewport={'width': width, 'height': height}, timezone_id='Asia/Kolkata')
    page.set_default_timeout(30000)
    page.on('pageerror', lambda exc: errors.append(str(exc)[:200]))
    page.on('response', lambda response: errors.append((response.status, response.url.split('?')[0]))
            if response.status >= 500 else None)
    page.on('console', lambda msg: errors.append(msg.text[:150]) if msg.type == 'error' else None)
    page.goto(BASE + '/web/login?db=clinic_final')
    page.locator('input[name=login]').fill(user)
    page.locator('input[name=password]').fill(password)
    page.locator('input[name=password]').press('Enter')
    page.wait_for_url(lambda url: '/web/login' not in url)
    return page


def snapshot(page, name):
    page.wait_for_timeout(700)
    assert not page.locator('.o_error_dialog').count(), name
    width = page.evaluate('document.documentElement.scrollWidth - window.innerWidth')
    page.screenshot(path=OUT / (name + '.png'), full_page=True)
    print(name, 'overflow', width, flush=True)
    assert width <= 1, name


def owner_flow(browser):
    page = login(browser, os.environ['CLINIC_LOGIN'], os.environ['CLINIC_PASSWORD'], 390, 844)
    day = (datetime.now(ZoneInfo('Asia/Kolkata')) + timedelta(days=int(os.getenv('CLINIC_OFFSET', '12')))).date()
    for _ in range(14):
        page.goto(f'{BASE}/my/clinic?day={day}')
        if all(page.locator(f'button[value="{hour}"]').count() for hour in ('09:00', '09:20')):
            break
        day += timedelta(days=1)
    else:
        raise AssertionError('No free pair of morning slots')
    card = page.locator('summary').filter(has_text='Health card').first
    card.focus()
    card.press('Enter')
    expect(page.get_by_text('Rabies', exact=True)).to_be_visible()
    pet_select = page.locator('select[name=pet]')
    pet_select.focus()
    page.keyboard.press('Tab')
    expect(page.locator('select[name=service]')).to_be_focused()
    page.keyboard.press('Tab')
    expect(page.locator('input[type=date][name=day]')).to_be_focused()
    page.locator('button[value="09:00"]').focus()
    snapshot(page, 'owner-mobile')
    page.keyboard.press('Enter')
    text = day.strftime('%d %b %Y')
    row = page.locator('p').filter(has_text=text + ' 09:00')
    expect(row).to_be_visible(timeout=15000)
    row.get_by_role('link', name='Reschedule').press('Enter')
    page.locator('input[type=date][name=day]').fill(day.isoformat())
    page.get_by_role('button', name='Find times').press('Enter')
    page.locator('button[value="09:20"]').press('Enter')
    expect(page.get_by_text(text + ' 09:20', exact=True)).to_be_visible(timeout=15000)
    expect(row).to_have_count(0)
    page.goto(f'{BASE}/my/clinic?day={day}')
    expect(page.locator('button[value="09:20"]')).to_have_count(0)
    expect(page.locator('button[value="09:00"]')).to_have_count(1)
    print('Owner booking and rescheduling passed', day, flush=True)
    page.context.close()


def staff_flow(browser):
    company = query("SELECT id FROM res_company WHERE name='PashuMitra Ahmedabad Demo'")
    assert company.isdigit()
    page = login(browser, os.environ['CLINIC_MANAGER'], os.environ['CLINIC_MANAGER_PASSWORD'], 1440, 920)
    page.context.add_cookies([dict(name='cids', value=company, url=BASE)])
    for key, selector in [('dashboard_action', '.o_field_widget[name=report]'), ('stays', '.o_list_view'),
                          ('bills', '.o_list_view'), ('usage_action', '.o_list_view'), ('care', '.o_list_view')]:
        action = query("SELECT res_id FROM ir_model_data WHERE module='pashumitra_clinic' AND name='" + key + "'")
        page.goto(f'{BASE}/odoo/action-{action}')
        page.locator(selector).first.wait_for()
        if key == 'dashboard_action':
            for label, unit in [('Today', 'day'), ('Week to date', 'week'), ('Month to date', 'month')]:
                # Compare to posted accounting totals independently of the dashboard's line aggregation.
                total = query(f"""SELECT COALESCE(sum(CASE WHEN move_type = 'out_refund'
                    THEN -amount_untaxed ELSE amount_untaxed END), 0)
                    FROM account_move WHERE state = 'posted' AND company_id = {company}
                    AND clinic_pet_id IS NOT NULL AND move_type IN ('out_invoice','out_refund')
                    AND invoice_date BETWEEN date_trunc('{unit}', now() AT TIME ZONE 'Asia/Kolkata')::date
                    AND (now() AT TIME ZONE 'Asia/Kolkata')::date""")
                page.get_by_text(label, exact=True).first.click()
                expect(page.locator('.o_field_widget[name=revenue]')).to_contain_text(f'{float(total):,.2f}')
            snapshot(page, 'dashboard')
            page.set_viewport_size(dict(width=390, height=844))
            snapshot(page, 'dashboard-mobile')
            page.set_viewport_size(dict(width=1440, height=920))
        else:
            page.locator('.o_data_row').first.wait_for()
            snapshot(page, key)
            if key in ('stays', 'bills'):
                page.locator('.o_data_row .o_data_cell').first.click()
                page.locator('.o_form_view').first.wait_for()
                if key == 'bills':
                    page.locator('.o_field_widget[name=clinic_pet_id]').first.wait_for()
                snapshot(page, key + '-form')
    pet = query(f"SELECT id FROM pashumitra_pet WHERE company_id={company} AND name='Chiku'")
    action = query("SELECT res_id FROM ir_model_data WHERE module='pashumitra_clinic' AND name='action_pashumitra_pets'")
    page.goto(f'{BASE}/odoo/action-{action}/{pet}')
    page.get_by_text('Visit history', exact=True).first.click()
    expect(page.locator('.o_field_widget[name=visit_ids]')).to_contain_text('Healthy')
    snapshot(page, 'clinical')
    invoice = query(f"SELECT id FROM account_move WHERE company_id={company} AND clinic_stay_id IS NOT NULL "
                    "AND move_type='out_invoice' AND amount_residual>0 AND state='posted' LIMIT 1")
    action = query("SELECT res_id FROM ir_model_data WHERE module='pashumitra_clinic' AND name='bills'")
    page.goto(f'{BASE}/odoo/action-{action}/{invoice}')
    page.locator('button[name=action_register_payment]:visible').first.click()
    expect(page.locator('.modal .o_field_widget[name=clinic_channel]')).to_be_visible(timeout=12000)
    snapshot(page, 'payment')
    page.keyboard.press('Escape')
    page.context.close()


if __name__ == '__main__':
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path='/usr/bin/chromium')
        if os.getenv('CLINIC_MODE') != 'staff':
            owner_flow(browser)
        if os.getenv('CLINIC_MODE') != 'owner':
            staff_flow(browser)
        browser.close()
    assert not errors, errors
    print('PASS · no browser exceptions, console errors or HTTP 5xx')
