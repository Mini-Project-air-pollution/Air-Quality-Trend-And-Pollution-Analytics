"""Air Quality Pollution Analytics MIS - back end (Flask + MySQL).
Pages: home, register, login, dashboard, add reading, result, help."""
import csv
import io
import os
import re
import secrets
import socket
import sys
from pathlib import Path
from datetime import date, datetime
from functools import wraps

from flask import Flask, Response, flash, g, redirect, render_template, request, session, url_for
from mysql.connector import Error as DatabaseError, IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

import aqi
from db import query, run_steps
from export_pdf import build_all_readings_pdf, build_reading_pdf

# The folders are side by side:  backend/ (this file)  and  frontend/ (pages, css, images)
FRONTEND = Path(__file__).resolve().parent.parent / 'frontend'
app = Flask(__name__, template_folder=str(FRONTEND / 'templates'), static_folder=str(FRONTEND / 'static'))
app.jinja_env.globals['sky'] = aqi.sky      # lets a page ask: what does the sky look like at this AQI?
app.secret_key = os.getenv('SECRET_KEY', 'change-this-secret-key')   # signs the login cookie
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024                   # photo limit: 2 MB
UPLOADS = os.path.join(app.static_folder, 'uploads')
os.makedirs(UPLOADS, exist_ok=True)


# ---------------------------------------------------------------- input rules
NAME = re.compile(r'^[A-Za-z][A-Za-z .]{1,49}$')       # letters, spaces and dots only: no numbers
EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$')
PHONE = re.compile(r'^[6-9]\d{9}$')                      # 10-digit Indian mobile number
VALUE = re.compile(r'^\d{1,3}(\.\d{1,2})?$')             # up to 3 digits and 2 decimals, e.g. 45.25


def clean_name(text, label):
    text = ' '.join((text or '').split())
    if not NAME.match(text):
        raise ValueError(f'{label} must have letters only. Numbers are not allowed.')
    return text


def clean_values(form):
    """Read the pollutant boxes. Empty boxes are skipped. Returns {'PM2.5': 45.5, ...}."""
    values = {}
    for field, name, unit in aqi.FIELDS:
        text = form.get(field, '').strip()
        if text:
            if not VALUE.match(text):
                info = aqi.POLLUTANT_INFO[name]
                raise ValueError(
                    f'{name} must be between 0 and {aqi.MAX_FORM_VALUE} with up to 2 decimals '
                    f'(CPCB range: {info["range_label"]}).'
                )
            values[name] = float(text)
    return values


def save_photo(file):
    """Save a JPG or PNG under a random name. Returns the file name, or None if no photo."""
    if not file or not file.filename:
        return None
    extension = file.filename.rsplit('.', 1)[-1].lower()
    if extension not in ('jpg', 'jpeg', 'png'):
        raise ValueError('The photo must be a JPG or PNG file.')
    name = secrets.token_hex(8) + '.' + extension
    file.save(os.path.join(UPLOADS, name))
    return name


def safe_filename(text):
    """Make a safe lowercase filename segment from a city name or label."""
    cleaned = re.sub(r'[^A-Za-z0-9]+', '_', str(text or 'reading')).strip('_').lower()
    return cleaned or 'reading'


def reading_to_csv(row, calc_result):
    """Build a UTF-8 CSV report for one manual reading with its sub-index breakdown."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(['Air Quality Pollution Analytics MIS - Reading Report'])
    writer.writerow(['Reading ID', row['id']])
    writer.writerow(['City', row['city']])
    writer.writerow(['Date', row['reading_date']])
    writer.writerow(['AQI', calc_result['aqi']])
    writer.writerow(['Category', calc_result['category']])
    writer.writerow(['Main Pollutant', calc_result['main']])
    writer.writerow(['Health Advice', calc_result['advice']])
    writer.writerow([])
    writer.writerow(['Pollutant', 'Entered Value', 'Unit', 'Cp (Rounded)', 'Band Low', 'Band High',
                     'I Low', 'I High', 'Raw Sub-Index', 'Sub-Index', 'Category', 'Main Pollutant?'])
    for item in calc_result['rows']:
        writer.writerow([
            item['pollutant'],
            item['value'],
            item['unit'],
            item['used'],
            item['b_low'],
            item['b_high'],
            item['i_low'],
            item['i_high'],
            item['raw_index'],
            item['index'],
            item['category'],
            'Yes' if item['pollutant'] == calc_result['main'] else 'No',
        ])
    return buf.getvalue()


def all_readings_to_csv(rows):
    """Build a UTF-8 CSV file containing all manual readings added by the user."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(['Reading ID', 'Date', 'City', 'PM2.5', 'PM10', 'NO2', 'SO2', 'CO', 'O3',
                     'AQI', 'Category', 'Main Pollutant'])
    for r in rows:
        writer.writerow([
            r['id'], r['reading_date'], r['city'],
            r['pm25'], r['pm10'], r['no2'], r['so2'], r['co'], r['o3'],
            r['aqi'], r['category'], r['main_pollutant'],
        ])
    return buf.getvalue()


# ---------------------------------------------------------------- shared guide data (all pages)
PAGE_HINTS = {
    'home': ('Home & Overview', 'Explore how air quality changes the sky, learn pollution sources, and start adding readings.'),
    'register': ('Account Registration', 'Creates a user in MySQL with a hashed password and optional profile photo.'),
    'login': ('User Login', 'Verifies credentials using Werkzeug password hashing and starts a signed session.'),
    'dashboard': ('Analytics Dashboard', 'Queries live MySQL tables for latest AQI, average AQI, recent readings, and top 5 polluted cities.'),
    'add': ('Manual Reading Entry', 'Enter 3+ pollutant values (including PM2.5 or PM10). Ranges sit beside each box and the live formula updates below.'),
    'result': ('Calculation Breakdown', 'Displays the exact CPCB sub-index math, constant values used, main pollutant, and health advice.'),
    'help_page': ('Help & Reference', 'User guide, AQI scale meanings, worked calculation example, and breakpoint reference table.'),
}


@app.context_processor
def inject_project_guide():
    """Makes pollutant info, ranges, constants and page hints available to every page & the right sidebar."""
    page_title, page_desc = PAGE_HINTS.get(
        request.endpoint,
        ('Air Quality MIS', 'Deterministic Flask + MySQL application built around the CPCB AQI formula.'),
    )
    return {
        'guide_fields': aqi.field_details(),
        'guide_categories': aqi.CATEGORIES,
        'guide_category_meanings': aqi.CATEGORY_MEANINGS,
        'guide_breakpoints': aqi.breakpoint_rows(),
        'guide_constants': aqi.CONSTANTS_SUMMARY,
        'guide_advice': aqi.ADVICE,
        'guide_max_form': aqi.MAX_FORM_VALUE,
        'page_title_hint': page_title,
        'page_desc_hint': page_desc,
    }


# ---------------------------------------------------------------- login handling
@app.before_request
def find_logged_in_user():
    """Runs before every page: g.user is the logged-in user, or None."""
    g.user = None
    if request.endpoint != 'static' and session.get('user_id'):
        g.user = query('SELECT id, name, photo FROM users WHERE id=%s', (session['user_id'],), one=True)


def login_required(page):
    @wraps(page)
    def wrapper(*args, **kwargs):
        if not g.user:
            flash('Please log in first.', 'warning')
            return redirect(url_for('login'))
        return page(*args, **kwargs)
    return wrapper


@app.errorhandler(DatabaseError)
def database_problem(error):
    g.user = None
    return render_template('error.html', message=error.msg), 500


# ---------------------------------------------------------------- pages
@app.route('/')
def home():
    return render_template('home.html')


@app.route('/help')
def help_page():
    return render_template('help.html', categories=aqi.CATEGORIES)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        form = request.form
        try:
            name = clean_name(form.get('name'), 'Name')
            email = form.get('email', '').strip().lower()
            phone = form.get('phone', '').strip()
            password = form.get('password', '')
            if not EMAIL.match(email):
                raise ValueError('Enter a valid email address.')
            if not PHONE.match(phone):
                raise ValueError('Mobile number must be 10 digits and start with 6, 7, 8 or 9.')
            if len(password) < 8 or not re.search('[A-Za-z]', password) or not re.search(r'\d', password):
                raise ValueError('Password needs 8 or more characters, with a letter and a number.')
            if password != form.get('confirm'):
                raise ValueError('The two passwords do not match.')
            photo = save_photo(request.files.get('photo'))
            run_steps([('INSERT INTO users (name, email, phone, password_hash, photo) VALUES (%s,%s,%s,%s,%s)',
                        (name, email, phone, generate_password_hash(password), photo))])
            flash('Account created. Please log in.', 'success')
            return redirect(url_for('login'))
        except ValueError as error:
            flash(str(error), 'danger')
        except IntegrityError:
            flash('This email is already registered.', 'danger')
    return render_template('register.html', form=request.form)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        user = query('SELECT id, password_hash FROM users WHERE email=%s', (email,), one=True)
        if user and check_password_hash(user['password_hash'], request.form.get('password', '')):
            session.clear()
            session['user_id'] = user['id']
            return redirect(url_for('dashboard'))
        flash('Wrong email or password.', 'danger')
    return render_template('login.html', form=request.form)


@app.route('/logout')
def logout():
    session.clear()
    flash('You are logged out.', 'success')
    return redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    problems = []

    def read(sql, default, params=(), one=False):
        """Run one query. If it fails, remember why and carry on, so the page still opens."""
        try:
            return query(sql, params, one=one)
        except DatabaseError as error:
            problems.append(error.msg)
            return default

    counts = {table: read(f'SELECT COUNT(*) AS n FROM {table}', {'n': 0}, one=True)['n']
              for table in ('aqi_daily_records', 'air_quality_records', 'aqi_hourly_records')}
    average = read('SELECT ROUND(AVG(index_value), 1) AS v FROM aqi_daily_records', {'v': None}, one=True)['v']
    worst_cities = read('SELECT city, ROUND(AVG(index_value), 1) AS average, COUNT(*) AS records '
                        'FROM aqi_daily_records WHERE city IS NOT NULL AND index_value IS NOT NULL '
                        'GROUP BY city ORDER BY average DESC LIMIT 5', [])
    mine = read('SELECT * FROM readings WHERE user_id=%s ORDER BY id DESC LIMIT 10', [], (g.user['id'],))
    my_readings = read(
        'SELECT id, city, reading_date, aqi, category, main_pollutant '
        'FROM readings WHERE user_id=%s ORDER BY reading_date ASC, id ASC',
        [], (g.user['id'],),
    )
    my_total = read('SELECT COUNT(*) AS n FROM readings WHERE user_id=%s', {'n': 0}, (g.user['id'],), one=True)['n']

    for row in mine:
        row['colour'] = aqi.category_of(row['aqi'])[1]
    chart_readings = [
        {
            'id': row['id'],
            'city': row['city'],
            'date': str(row['reading_date']),
            'aqi': int(row['aqi']),
            'category': row['category'],
            'main_pollutant': row['main_pollutant'],
            'colour': aqi.category_of(row['aqi'])[1],
            'view_url': url_for('result', reading_id=row['id']),
        }
        for row in my_readings
    ]
    for row in worst_cities:
        row['category'], row['colour'] = aqi.category_of(round(float(row['average'])))
    return render_template('dashboard.html', counts=counts, average=average, worst_cities=worst_cities,
                           mine=mine, chart_readings=chart_readings, my_total=my_total, problems=problems)


@app.route('/add', methods=['GET', 'POST'])
@login_required
def add():
    if request.method == 'POST':
        try:
            city = clean_name(request.form.get('city'), 'City')
            try:
                day = datetime.strptime(request.form.get('date', ''), '%Y-%m-%d').date()
            except ValueError:
                raise ValueError('Choose a valid date.')
            if day > date.today():
                raise ValueError('The date cannot be in the future.')
            values = clean_values(request.form)
            result = aqi.calculate(values)            # raises an error if fewer than 3 pollutants
            columns = [field for field, name, unit in aqi.FIELDS]
            steps = [
                # 1) the full reading goes into our own table
                ('INSERT INTO readings (user_id, city, reading_date, ' + ', '.join(columns) +
                 ', aqi, category, main_pollutant) VALUES (%s,%s,%s,' + ','.join(['%s'] * len(columns)) + ',%s,%s,%s)',
                 (g.user['id'], city, day, *[values.get(name) for field, name, unit in aqi.FIELDS],
                  result['aqi'], result['category'], result['main'])),
                # 2) the AQI also goes into the imported daily table, so it joins the other data
                ('INSERT INTO aqi_daily_records (record_date, city, no_stations, air_quality, index_value, '
                 'prominent_pollutant) VALUES (%s,%s,1,%s,%s,%s)',
                 (day, city, result['category'], result['aqi'], result['main'])),
            ]
            reading_id = run_steps(steps)[0]
            return redirect(url_for('result', reading_id=reading_id))
        except ValueError as error:
            flash(str(error), 'danger')
    return render_template('add.html', form=request.form, today=date.today().isoformat(), fields=aqi.FIELDS)


@app.route('/result/<int:reading_id>')
@login_required
def result(reading_id):
    row = query('SELECT * FROM readings WHERE id=%s AND user_id=%s', (reading_id, g.user['id']), one=True)
    if not row:
        flash('That reading was not found.', 'warning')
        return redirect(url_for('dashboard'))
    values = {name: float(row[field]) for field, name, unit in aqi.FIELDS if row[field] is not None}
    total = query('SELECT COUNT(*) AS n FROM aqi_daily_records', one=True)['n']
    return render_template('result.html', row=row, result=aqi.calculate(values), total=total)


@app.route('/download/<int:reading_id>/csv')
@login_required
def download_reading_csv(reading_id):
    row = query('SELECT * FROM readings WHERE id=%s AND user_id=%s', (reading_id, g.user['id']), one=True)
    if not row:
        flash('That reading was not found.', 'warning')
        return redirect(url_for('dashboard'))
    values = {name: float(row[field]) for field, name, unit in aqi.FIELDS if row[field] is not None}
    csv_data = reading_to_csv(row, aqi.calculate(values))
    filename = f"reading_{row['id']}_{safe_filename(row['city'])}_{row['reading_date']}.csv"
    return Response(
        csv_data,
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


@app.route('/download/<int:reading_id>/pdf')
@login_required
def download_reading_pdf(reading_id):
    row = query('SELECT * FROM readings WHERE id=%s AND user_id=%s', (reading_id, g.user['id']), one=True)
    if not row:
        flash('That reading was not found.', 'warning')
        return redirect(url_for('dashboard'))
    values = {name: float(row[field]) for field, name, unit in aqi.FIELDS if row[field] is not None}
    pdf_bytes = build_reading_pdf(row, aqi.calculate(values), user_name=g.user['name'])
    filename = f"reading_{row['id']}_{safe_filename(row['city'])}_{row['reading_date']}.pdf"
    return Response(
        pdf_bytes,
        mimetype='application/pdf',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


@app.route('/download/all/csv')
@login_required
def download_all_csv():
    rows = query('SELECT * FROM readings WHERE user_id=%s ORDER BY reading_date ASC, id ASC', (g.user['id'],))
    if not rows:
        flash('No manual readings available to export yet.', 'warning')
        return redirect(url_for('dashboard'))
    csv_data = all_readings_to_csv(rows)
    return Response(
        csv_data,
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': 'attachment; filename="my_manual_readings.csv"'},
    )


@app.route('/download/all/pdf')
@login_required
def download_all_pdf():
    rows = query('SELECT * FROM readings WHERE user_id=%s ORDER BY reading_date ASC, id ASC', (g.user['id'],))
    if not rows:
        flash('No manual readings available to export yet.', 'warning')
        return redirect(url_for('dashboard'))
    pdf_bytes = build_all_readings_pdf(g.user['name'], rows, aqi.category_of)
    return Response(
        pdf_bytes,
        mimetype='application/pdf',
        headers={'Content-Disposition': 'attachment; filename="my_manual_readings.pdf"'},
    )


if __name__ == '__main__':
    port = int(os.getenv('APP_PORT', '5100'))
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1', port)) == 0:
            sys.exit(f'Port {port} is busy. Close the other server window (or press Ctrl+C there) and try again.')
    print(f'\nOpen http://127.0.0.1:{port}\n')
    app.run(host='127.0.0.1', port=port)
