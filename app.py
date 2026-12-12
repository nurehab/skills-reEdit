from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
from urllib.parse import urlparse, parse_qs
import sqlite3
import secrets
import hmac
import uuid
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)

# The secret key signs the session cookie, so it must come from the environment.
# Running `python app.py` (local development only) falls back to a dev key.
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    if __name__ == '__main__':
        SECRET_KEY = 'dev-only-secret-key'
        print('WARNING: SECRET_KEY is not set. Using a development key; do not use this in production.')
    else:
        raise RuntimeError('SECRET_KEY environment variable is not set. Set it before starting the app.')
app.secret_key = SECRET_KEY

# Browsers do not send the session cookie with cross-site form posts.
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

# DATABASE_PATH lets tests point the app at a copy of the database.
DATABASE = os.environ.get('DATABASE_PATH', os.path.join(BASE_DIR, 'database.db'))
# Course image paths are stored in the database as "static/uploads/<filename>".
UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = os.path.join(BASE_DIR, UPLOAD_FOLDER)

# تحديد بيانات الأدمن
ADMIN_EMAIL = 'admin@gmail.com'
ADMIN_PASSWORD = '123456'

PASSWORD_HASH_PREFIXES = ('scrypt:', 'pbkdf2:')

# User submissions (skills and courses waiting for admin review)
SUBMISSION_TYPES = {'skill': 'مهارة', 'course': 'كورس'}
SUBMISSION_STATUSES = ('pending', 'approved', 'rejected')
MAX_TITLE_LENGTH = 120
MAX_DESCRIPTION_LENGTH = 2000
MAX_REJECTION_REASON_LENGTH = 500
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
MAX_VIDEO_BYTES = 50 * 1024 * 1024  # 50 MB
ALLOWED_VIDEO_EXTENSIONS = {'mp4', 'm4v', 'mov', 'webm', 'ogg', 'ogv'}
MAX_VIDEO_LINK_LENGTH = 500
# The whole form (picture + video + text) may not be bigger than this.
app.config['MAX_CONTENT_LENGTH'] = MAX_VIDEO_BYTES + MAX_IMAGE_BYTES + 1024 * 1024

# Member profile limits
MAX_NAME_LENGTH = 80
MAX_CITY_LENGTH = 60
MAX_PROFILE_BIO_LENGTH = 600
MAX_SKILLS_LENGTH = 400


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

def get_db():
    """Open a database connection with foreign-key enforcement turned on."""
    conn = sqlite3.connect(DATABASE)
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def column_names(conn, table):
    return {row[1] for row in conn.execute(f'PRAGMA table_info({table})')}


# إنشاء الاتصال بقاعدة البيانات
# Every step checks the current schema first, so running this again changes nothing.
def init_db():
    with get_db() as conn:
        # إنشاء جدول المستخدمين إذا لم يكن موجودًا
        conn.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL,
            password TEXT NOT NULL
        )''')

        # إنشاء جدول الدورات إذا لم يكن موجودًا
        conn.execute('''CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            image_path TEXT NOT NULL,
            video_link TEXT  -- حقل رابط الفيديو
        )''')

        # إضافة عمود video_link إذا لم يكن موجودًا بالفعل
        if 'video_link' not in column_names(conn, 'courses'):
            conn.execute("ALTER TABLE courses ADD COLUMN video_link TEXT")

        # طلبات إضافة المهارات والكورسات من المستخدمين
        # user_id becomes NULL if the account is deleted; submitter_name/email keep who sent it.
        conn.execute('''CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            submitter_name TEXT NOT NULL,
            submitter_email TEXT NOT NULL,
            submission_type TEXT NOT NULL CHECK (submission_type IN ('skill', 'course')),
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            image_path TEXT,
            video_link TEXT,
            status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
            rejection_reason TEXT,
            created_at TEXT NOT NULL,
            reviewed_at TEXT,
            reviewed_by TEXT
        )''')
        conn.execute("CREATE INDEX IF NOT EXISTS idx_submissions_user ON submissions(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_submissions_status ON submissions(status)")

        # Published content: approved submissions are copied into courses.
        course_columns = column_names(conn, 'courses')
        if 'content_type' not in course_columns:
            conn.execute("ALTER TABLE courses ADD COLUMN content_type TEXT NOT NULL DEFAULT 'course' "
                         "CHECK (content_type IN ('course', 'skill'))")
        if 'submission_id' not in course_columns:
            conn.execute("ALTER TABLE courses ADD COLUMN submission_id INTEGER "
                         "REFERENCES submissions(id) ON DELETE SET NULL")
        # One submission can be published at most once.
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_courses_submission ON courses(submission_id)")

        # وقت حذف الأدمن للمحتوى: الطلب بيختفي من عند الأدمن ويظهر لصاحبه إنه اتحذف.
        if 'deleted_at' not in column_names(conn, 'submissions'):
            conn.execute("ALTER TABLE submissions ADD COLUMN deleted_at TEXT")

        # الملف الشخصي للعضو (المستخدمين بيشوفوا ملفات بعض علشان يتواصلوا ويتبادلوا المهارات)
        add_missing_columns(conn, 'users', {
            'city': 'TEXT', 'bio': 'TEXT', 'skills_offered': 'TEXT', 'skills_wanted': 'TEXT',
            'avatar_path': 'TEXT', 'video_url': 'TEXT', 'video_path': 'TEXT',
            'show_phone': 'INTEGER NOT NULL DEFAULT 1', 'created_at': 'TEXT',
        })
        # الفيديو بقى يا رابط (video_link) يا ملف مرفوع من الجهاز (video_path)
        add_missing_columns(conn, 'submissions', {'video_path': 'TEXT'})
        add_missing_columns(conn, 'courses', {'video_path': 'TEXT'})

    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)


def add_missing_columns(conn, table, columns):
    """Add the columns an older database does not have yet (data already there is kept)."""
    existing = column_names(conn, table)
    for name, definition in columns.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")


def now_text():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------

def is_password_hash(value):
    return value.startswith(PASSWORD_HASH_PREFIXES)


def password_matches(stored_password, password):
    """Check a password against a stored hash, or against an old plain-text password."""
    if is_password_hash(stored_password):
        return check_password_hash(stored_password, password)
    return stored_password == password


# ---------------------------------------------------------------------------
# CSRF protection: every POST form carries a token that must match the session.
# ---------------------------------------------------------------------------

def get_csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(32)
    return session['csrf_token']


app.jinja_env.globals['csrf_token'] = get_csrf_token


@app.before_request
def check_csrf_token():
    if request.method == 'POST':
        sent_token = request.form.get('csrf_token', '')
        expected_token = session.get('csrf_token', '')
        if not expected_token or not hmac.compare_digest(sent_token, expected_token):
            abort(400, description='انتهت صلاحية النموذج أو أنه غير صالح. أعد تحميل الصفحة وحاول مرة أخرى.')


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------

def detect_image_type(data):
    """Return the real image type from the file's first bytes, or None."""
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if data.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return 'gif'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    return None


def save_submission_image(file, required=True, prefix='submission'):
    """Validate an uploaded image and save it under a new unique name.

    Returns the stored path ("static/uploads/<name>"). Raises ValueError with a
    message for the user when the file is missing, too large or not a real image.
    """
    if not file or not file.filename:
        if not required:
            return None
        raise ValueError('يرجى اختيار صورة.')

    extension = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError('نوع الصورة غير مدعوم. الأنواع المسموح بها: PNG, JPG, GIF, WEBP.')

    data = file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError('حجم الصورة يجب ألا يتجاوز 5 ميجابايت.')

    real_type = detect_image_type(data)
    if real_type is None or real_type != ('jpg' if extension == 'jpeg' else extension):
        raise ValueError('الملف المرفوع ليس صورة صالحة أو أن امتداده لا يطابق محتواه.')

    # A random name, opened in "x" mode, can never overwrite an existing file.
    filename = f'{prefix}_{uuid.uuid4().hex}.{real_type}'
    with open(os.path.join(app.config['UPLOAD_FOLDER'], filename), 'xb') as output:
        output.write(data)
    return f'{UPLOAD_FOLDER}/{filename}'


def delete_uploaded_file(image_path):
    if not image_path:
        return
    try:
        os.remove(os.path.join(app.config['UPLOAD_FOLDER'], os.path.basename(image_path)))
    except OSError:
        pass


@app.template_filter('image_url')
def image_url(image_path):
    """Turn a stored path like "static/uploads/a.jpg" into a URL served by Flask."""
    if not image_path:
        return url_for('static', filename='img/logo-mark.png')
    if image_path.startswith('static/'):
        image_path = image_path[len('static/'):]
    return url_for('static', filename=image_path)


# ---------------------------------------------------------------------------
# Videos: a link (YouTube, Vimeo or any page) or a file uploaded from the device
# ---------------------------------------------------------------------------

def detect_video_type(head):
    """Check the first bytes of a video file: MP4/MOV, WebM or Ogg."""
    if head[4:8] == b'ftyp':
        return 'mp4'
    if head.startswith(b'\x1a\x45\xdf\xa3'):
        return 'webm'
    if head.startswith(b'OggS'):
        return 'ogg'
    return None


def save_video(file, prefix):
    """Validate an uploaded video and save it in chunks. Returns the stored path. Raises ValueError."""
    extension = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
    if extension not in ALLOWED_VIDEO_EXTENSIONS:
        raise ValueError('نوع الفيديو غير مدعوم. الأنواع المسموح بها: MP4, MOV, WEBM, OGG.')
    head = file.stream.read(16)
    if detect_video_type(head) is None:
        raise ValueError('الملف المرفوع ليس فيديو صالحًا.')

    filename = f'{prefix}_video_{uuid.uuid4().hex}.{extension}'
    path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    size = len(head)
    with open(path, 'xb') as output:
        output.write(head)
        while True:
            chunk = file.stream.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_VIDEO_BYTES:
                break
            output.write(chunk)
    if size > MAX_VIDEO_BYTES:
        os.remove(path)
        raise ValueError('حجم الفيديو يجب ألا يتجاوز 50 ميجابايت.')
    return f'{UPLOAD_FOLDER}/{filename}'


def read_video_input(prefix, current_url=None, current_path=None):
    """Read the video part of a form («video_mode»: keep / none / link / file).

    Returns (video_link, video_path, new_file_path, old_file_to_delete). Raises ValueError.
    The caller deletes old_file_to_delete only after the database was saved.
    """
    mode = request.form.get('video_mode', 'keep' if (current_url or current_path) else 'none')
    if mode == 'keep':
        return current_url, current_path, None, None
    if mode == 'link':
        link = request.form.get('video_link', '').strip()
        if not link.startswith(('http://', 'https://')) or len(link) > MAX_VIDEO_LINK_LENGTH:
            raise ValueError('رابط الفيديو لازم يبدأ بـ https:// (مثلاً رابط يوتيوب).')
        return link, None, None, current_path
    if mode == 'file':
        file = request.files.get('video_file')
        if not file or not file.filename:
            if current_path:      # nothing new chosen: keep the uploaded video
                return None, current_path, None, None
            raise ValueError('اختار ملف الفيديو من جهازك.')
        new_path = save_video(file, prefix)
        return None, new_path, new_path, current_path
    return None, None, None, current_path      # 'none': no video


@app.template_filter('video_embed')
def video_embed(url):
    """YouTube / Vimeo link → embeddable player URL, or None for other links."""
    try:
        parts = urlparse(url or '')
    except ValueError:
        return None
    host = parts.netloc.lower().removeprefix('www.').removeprefix('m.')
    video_id = None
    if host == 'youtu.be':
        video_id = parts.path.strip('/').split('/')[0]
    elif host in ('youtube.com', 'youtube-nocookie.com'):
        if parts.path == '/watch':
            video_id = parse_qs(parts.query).get('v', [''])[0]
        elif parts.path.startswith(('/shorts/', '/embed/', '/live/')):
            video_id = parts.path.split('/')[2]
    elif host in ('vimeo.com', 'player.vimeo.com'):
        number = parts.path.strip('/').split('/')[-1]
        if number.isdigit():
            return f'https://player.vimeo.com/video/{number}'
    if video_id and re.fullmatch(r'[A-Za-z0-9_-]{6,20}', video_id):
        return f'https://www.youtube-nocookie.com/embed/{video_id}'
    return None


@app.template_filter('initials')
def initials(name):
    """First letters of the first two words, for avatar placeholders."""
    parts = (name or '').split()
    return ''.join(part[0] for part in parts[:2]) or '؟'


@app.template_filter('skill_list')
def skill_list(text):
    """Skills are stored one per line (commas are accepted too)."""
    return [t.strip() for t in (text or '').replace('،', '\n').replace(',', '\n').splitlines() if t.strip()]


@app.context_processor
def inject_template_values():
    values = {'submission_types': SUBMISSION_TYPES}
    if session.get('is_admin'):
        with get_db() as conn:
            values['pending_submissions_count'] = conn.execute(
                "SELECT COUNT(*) FROM submissions WHERE status = 'pending'").fetchone()[0]
    return values


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

# عرض الصفحة الرئيسية
@app.route('/')
def home():
    return redirect(url_for('login'))


# تسجيل المستخدم
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        phone = request.form['phone']
        password = generate_password_hash(request.form['password'])

        with get_db() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "INSERT INTO users (name, email, phone, password, created_at) VALUES (?, ?, ?, ?, ?)",
                    (name, email, phone, password, now_text())
                )
                conn.commit()
                flash('Registration successful! Please log in.', 'success')
                return redirect(url_for('login'))
            except sqlite3.IntegrityError:
                flash('Email already exists. Please try a different email.', 'error')

    return render_template('register/register.html')


# تسجيل الدخول
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        # تحقق إذا كان المستخدم هو الأدمن
        if email == ADMIN_EMAIL and password == ADMIN_PASSWORD:
            session['user_id'] = 1  # يمكن استخدام 1 كمؤشر للأدمن
            session['user_name'] = 'Admin'
            session['is_admin'] = True
            flash('Login successful!', 'success')
            return redirect(url_for('admin_dashboard'))

        # تحقق من المستخدم العادي في قاعدة البيانات
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, password FROM users WHERE email = ?", (email,))
            user = cursor.fetchone()

            if user and password_matches(user[2], password):
                # Upgrade an old plain-text password to a hash after a successful login.
                if not is_password_hash(user[2]):
                    cursor.execute(
                        "UPDATE users SET password = ? WHERE id = ?",
                        (generate_password_hash(password), user[0])
                    )
                    conn.commit()

                session['user_id'] = user[0]
                session['user_name'] = user[1]
                session['is_admin'] = False
                flash('Login successful!', 'success')
                return redirect(url_for('index'))
            else:
                flash('Invalid email or password.', 'error')

    return render_template('login/login.html')


# عرض لوحة التحكم للمستخدم العادي
@app.route('/index')
def index():
    if 'user_id' in session:
        return render_template('index/index.html', name=session.get('user_name', 'Guest'))
    return redirect(url_for('login'))


# عرض لوحة تحكم الأدمن
@app.route('/admin_dashboard')
def admin_dashboard():
    if 'user_id' in session and session.get('is_admin'):
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, email, phone, avatar_path FROM users")
            users = cursor.fetchall()

            cursor.execute('''
                SELECT courses.id, courses.name, courses.description, courses.image_path, courses.video_link,
                       courses.content_type, submissions.submitter_name, courses.video_path
                FROM courses
                LEFT JOIN submissions ON submissions.id = courses.submission_id
            ''')
            courses = cursor.fetchall()

            conn.row_factory = sqlite3.Row
            submissions = conn.execute('''
                SELECT id, user_id, submitter_name, submitter_email, submission_type, title, description,
                       image_path, video_link, video_path, status, rejection_reason, created_at, reviewed_at
                FROM submissions
                WHERE deleted_at IS NULL
                ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, created_at DESC, id DESC
            ''').fetchall()

        status_counts = {status: 0 for status in SUBMISSION_STATUSES}
        for submission in submissions:
            status_counts[submission['status']] += 1

        return render_template('admin_dashboard/admin_dashboard.html', users=users, courses=courses,
                               submissions=submissions, status_counts=status_counts,
                               name=session.get('user_name', 'Admin'))

    return redirect(url_for('login'))


# إضافة مستخدم جديد من قبل الأدمن
# Note: the add_user.html template does not exist in the original project.
@app.route('/add_user', methods=['GET', 'POST'])
def add_user():
    if 'user_id' in session and session.get('is_admin'):
        if request.method == 'POST':
            name = request.form['name']
            email = request.form['email']
            phone = request.form['phone']
            password = generate_password_hash(request.form['password'])

            with get_db() as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute(
                        "INSERT INTO users (name, email, phone, password) VALUES (?, ?, ?, ?)",
                        (name, email, phone, password)
                    )
                    conn.commit()
                    flash('User added successfully!', 'success')
                    return redirect(url_for('admin_dashboard'))
                except sqlite3.IntegrityError:
                    flash('Email already exists. Please try a different email.', 'error')

        return render_template('add_user.html')
    return redirect(url_for('login'))


# إضافة دورة جديدة
@app.route('/add_course', methods=['GET', 'POST'])
def add_course():
    if 'user_id' in session and session.get('is_admin'):
        if request.method == 'POST':
            name = request.form['course_name']
            description = request.form['course_description']
            image = request.files['course_image']
            try:
                video_link, video_path, _, _ = read_video_input('course')
            except ValueError as error:
                flash(str(error), 'error')
                return render_template('add_course/add_course.html')

            if image:
                filename = secure_filename(image.filename)
                image.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                image_path = f'{UPLOAD_FOLDER}/{filename}'

                # إضافة الدورة إلى قاعدة البيانات
                with get_db() as conn:
                    cursor = conn.cursor()
                    cursor.execute(
                        "INSERT INTO courses (name, description, image_path, video_link, video_path) VALUES (?, ?, ?, ?, ?)",
                        (name, description, image_path, video_link, video_path)
                    )
                    conn.commit()

                flash('Course added successfully!', 'success')
                return redirect(url_for('admin_dashboard'))
            delete_uploaded_file(video_path)

        return render_template('add_course/add_course.html')
    return redirect(url_for('login'))


# حذف مستخدم
# Their submissions stay: the database sets submissions.user_id to NULL.
@app.route('/delete_user/<int:user_id>', methods=['POST'])
def delete_user(user_id):
    if 'user_id' in session and session.get('is_admin'):
        with get_db() as conn:
            files = conn.execute("SELECT avatar_path, video_path FROM users WHERE id = ?", (user_id,)).fetchone()
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            flash('User deleted successfully!', 'success')
        for path in files or ():      # the profile picture and uploaded video go with the account
            delete_uploaded_file(path)
        return redirect(url_for('admin_dashboard'))
    return redirect(url_for('login'))


# حذف دورة
# لو الدورة جاية من طلب إضافة، الطلب بيتعلّم إنه محذوف (فيختفي من طلبات الإضافة
# ويظهر لصاحبه في «طلباتي» إنه اتحذف)، وصورته والفيديو المرفوع بيتمسحوا.
@app.route('/delete_course/<int:course_id>', methods=['POST'])
def delete_course(course_id):
    if 'user_id' in session and session.get('is_admin'):
        with get_db() as conn:
            row = conn.execute("SELECT submission_id, image_path, video_path FROM courses WHERE id = ?",
                               (course_id,)).fetchone()
            conn.execute("DELETE FROM courses WHERE id = ?", (course_id,))
            if row and row[0]:
                conn.execute("UPDATE submissions SET deleted_at = ?, image_path = NULL, video_path = NULL WHERE id = ?",
                             (now_text(), row[0]))
        if row and row[0]:
            delete_uploaded_file(row[1])
        if row:
            delete_uploaded_file(row[2])      # an uploaded video is removed with the course
        flash('Course deleted successfully!', 'success')
        return redirect(url_for('admin_dashboard'))
    return redirect(url_for('login'))


# تسجيل الخروج
@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'success')
    return redirect(url_for('login'))


@app.route('/about')
def about():
    return render_template('about/about.html')


@app.route('/project', methods=['GET', 'POST'])
def project():
    if 'user_id' in session:
        try:
            # Only published content lives in courses; pending/rejected submissions never do.
            with get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, name, description, image_path, video_link, content_type, video_path FROM courses")
                courses = cursor.fetchall()

            if not courses:
                flash("No courses found!", "info")

            return render_template('project/project.html', courses=courses)

        except Exception as e:
            print("Error fetching courses:", e)
            flash("An error occurred while fetching courses.", "error")
            return redirect(url_for('index'))  # إعادة التوجيه إلى الصفحة الرئيسية للمستخدم

    flash("You need to log in first.", "error")
    return redirect(url_for('login'))


# ---------------------------------------------------------------------------
# User submissions
# ---------------------------------------------------------------------------

# إرسال طلب إضافة مهارة أو كورس (للمستخدمين فقط، ويبدأ دائمًا بحالة pending)
@app.route('/submit', methods=['GET', 'POST'])
def submit():
    if 'user_id' not in session:
        flash('يجب تسجيل الدخول أولاً.', 'error')
        return redirect(url_for('login'))
    if session.get('is_admin'):
        # The admin is not a row in users, so a submission could not belong to them.
        flash('حساب المشرف لا يرسل طلبات إضافة، بل يراجعها.', 'error')
        return redirect(url_for('admin_dashboard'))

    form = {'submission_type': '', 'title': '', 'description': '', 'video_link': ''}
    video_path = None

    if request.method == 'POST':
        form = {
            'submission_type': request.form.get('submission_type', ''),
            'title': request.form.get('title', '').strip(),
            'description': request.form.get('description', '').strip(),
            'video_link': request.form.get('video_link', '').strip(),
        }

        errors = []
        if form['submission_type'] not in SUBMISSION_TYPES:
            errors.append('اختر نوع الطلب: مهارة أو كورس.')
        if not form['title'] or len(form['title']) > MAX_TITLE_LENGTH:
            errors.append(f'العنوان مطلوب، وبحد أقصى {MAX_TITLE_LENGTH} حرفًا.')
        if not form['description'] or len(form['description']) > MAX_DESCRIPTION_LENGTH:
            errors.append(f'الوصف مطلوب، وبحد أقصى {MAX_DESCRIPTION_LENGTH} حرف.')

        with get_db() as conn:
            user = conn.execute("SELECT id, name, email FROM users WHERE id = ?", (session['user_id'],)).fetchone()
        if user is None:
            # The account was deleted while this session was still open.
            session.clear()
            flash('لم يعد هذا الحساب موجودًا. يرجى تسجيل الدخول مرة أخرى.', 'error')
            return redirect(url_for('login'))

        image_path = None
        if not errors:
            try:
                image_path = save_submission_image(request.files.get('image'))
                form['video_link'], video_path, _, _ = read_video_input('submission')
            except ValueError as error:
                errors.append(str(error))
                delete_uploaded_file(image_path)
                image_path = None

        if not errors:
            try:
                with get_db() as conn:
                    conn.execute('''
                        INSERT INTO submissions (user_id, submitter_name, submitter_email, submission_type,
                                                 title, description, image_path, video_link, video_path,
                                                 status, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                    ''', (user[0], user[1], user[2], form['submission_type'], form['title'],
                          form['description'], image_path, form['video_link'] or None, video_path, now_text()))
            except sqlite3.Error as error:
                print('Error saving submission:', error)
                delete_uploaded_file(image_path)
                delete_uploaded_file(video_path)
                errors.append('حدث خطأ أثناء حفظ الطلب. حاول مرة أخرى.')

        if errors:
            for message in errors:
                flash(message, 'error')
            form['video_link'] = request.form.get('video_link', '').strip()
            return render_template('submit/submit.html', form=form)

        flash('تم إرسال طلبك بنجاح، وهو الآن قيد مراجعة المشرف.', 'success')
        return redirect(url_for('my_submissions'))

    return render_template('submit/submit.html', form=form)


# طلباتي: كل مستخدم يرى طلباته فقط
@app.route('/my_submissions')
def my_submissions():
    if 'user_id' not in session:
        flash('يجب تسجيل الدخول أولاً.', 'error')
        return redirect(url_for('login'))
    if session.get('is_admin'):
        return redirect(url_for('admin_dashboard') + '#submissions')

    with get_db() as conn:
        conn.row_factory = sqlite3.Row
        submissions = conn.execute('''
            SELECT id, submission_type, title, description, image_path, video_link,
                   CASE WHEN deleted_at IS NULL THEN status ELSE 'deleted' END AS status,
                   rejection_reason, created_at, reviewed_at, deleted_at
            FROM submissions
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
        ''', (session['user_id'],)).fetchall()

    return render_template('my_submissions/my_submissions.html', submissions=submissions)


# ---------------------------------------------------------------------------
# Member profiles (every member sees the others to connect and swap skills)
# ---------------------------------------------------------------------------

def normalize_skill(text):
    """Lower-case and ignore Arabic letter variants so «برمجه» matches «برمجة»."""
    text = (text or '').strip().lower()
    for variants, letter in (('أإآ', 'ا'), ('ة', 'ه'), ('ى', 'ي')):
        for variant in variants:
            text = text.replace(variant, letter)
    return text


def skill_matches(wanted, offered):
    """Skills from `offered` that answer something in `wanted` (same word, or one inside the other)."""
    wanted_keys = [normalize_skill(skill) for skill in skill_list(wanted)]
    matches = []
    for skill in skill_list(offered):
        key = normalize_skill(skill)
        if any(key == w or (len(w) > 2 and w in key) or (len(key) > 2 and key in w) for w in wanted_keys):
            matches.append(skill)
    return matches


@app.template_filter('whatsapp')
def whatsapp_number(phone):
    """A phone number for wa.me links: digits only, Egyptian «01…» numbers get the 20 country code."""
    digits = re.sub(r'\D', '', phone or '')
    if digits.startswith('00'):
        digits = digits[2:]
    elif digits.startswith('0'):
        digits = '20' + digits[1:]
    return digits


def login_redirect(message):
    flash(message, 'error')
    return redirect(url_for('login'))


def current_member(conn):
    """The logged-in member's row (sqlite3.Row), or None for the admin and visitors."""
    if 'user_id' not in session or session.get('is_admin'):
        return None
    conn.row_factory = sqlite3.Row
    return conn.execute("SELECT * FROM users WHERE id = ?", (session['user_id'],)).fetchone()


@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return login_redirect('سجّل دخولك أولاً.')
    if session.get('is_admin'):
        flash('حساب المشرف ملوش ملف شخصي. تقدر تشوف ملفات الأعضاء من صفحة الأعضاء.', 'error')
        return redirect(url_for('members'))

    with get_db() as conn:
        me = current_member(conn)
    if me is None:
        session.clear()
        return login_redirect('لم يعد هذا الحساب موجودًا. سجّل دخولك مرة أخرى.')

    form = {key: (me[key] or '') for key in ('name', 'phone', 'city', 'bio', 'skills_offered', 'skills_wanted')}
    form['video_link'] = me['video_url'] or ''
    form['show_phone'] = me['show_phone']

    if request.method == 'POST':
        form = {key: request.form.get(key, '').strip()
                for key in ('name', 'phone', 'city', 'bio', 'skills_offered', 'skills_wanted', 'video_link')}
        form['show_phone'] = 1 if request.form.get('show_phone') else 0
        errors = []
        if not form['name'] or len(form['name']) > MAX_NAME_LENGTH:
            errors.append(f'الاسم مطلوب، وبحد أقصى {MAX_NAME_LENGTH} حرفًا.')
        if not re.fullmatch(r'\+?[0-9][0-9 ]{6,19}', form['phone']):
            errors.append('رقم التليفون غير صحيح (أرقام فقط، مثال: 01012345678).')
        if len(form['city']) > MAX_CITY_LENGTH:
            errors.append(f'المدينة بحد أقصى {MAX_CITY_LENGTH} حرفًا.')
        if len(form['bio']) > MAX_PROFILE_BIO_LENGTH:
            errors.append(f'النبذة بحد أقصى {MAX_PROFILE_BIO_LENGTH} حرف.')
        if len(form['skills_offered']) > MAX_SKILLS_LENGTH or len(form['skills_wanted']) > MAX_SKILLS_LENGTH:
            errors.append(f'المهارات بحد أقصى {MAX_SKILLS_LENGTH} حرف لكل خانة.')

        avatar_path, new_avatar, new_video, old_files = me['avatar_path'], None, None, []
        video_url, video_path = me['video_url'], me['video_path']
        if not errors:
            try:
                new_avatar = save_submission_image(request.files.get('avatar'), required=False, prefix='member')
                if new_avatar:
                    old_files.append(me['avatar_path'])
                    avatar_path = new_avatar
                elif request.form.get('remove_avatar'):
                    old_files.append(me['avatar_path'])
                    avatar_path = None
                video_url, video_path, new_video, old_video = read_video_input('member', me['video_url'], me['video_path'])
                old_files.append(old_video)
            except ValueError as error:
                errors.append(str(error))
                delete_uploaded_file(new_avatar)

        if errors:
            for message in errors:
                flash(message, 'error')
            return render_template('profile/profile.html', me=me, form=form)

        with get_db() as conn:
            conn.execute('''
                UPDATE users SET name = ?, phone = ?, city = ?, bio = ?, skills_offered = ?, skills_wanted = ?,
                                 show_phone = ?, avatar_path = ?, video_url = ?, video_path = ?
                WHERE id = ?
            ''', (form['name'], form['phone'], form['city'] or None, form['bio'] or None, form['skills_offered'] or None,
                  form['skills_wanted'] or None, form['show_phone'], avatar_path, video_url, video_path, me['id']))
        for path in old_files:
            if path and path not in (avatar_path, video_path):
                delete_uploaded_file(path)
        session['user_name'] = form['name']
        flash('اتحفظ ملفك. كده الأعضاء يقدروا يشوفوه ويتواصلوا معاك.', 'success')
        return redirect(url_for('member', user_id=me['id']))

    return render_template('profile/profile.html', me=me, form=form)


@app.route('/members')
def members():
    if 'user_id' not in session:
        return login_redirect('سجّل دخولك علشان تشوف الأعضاء.')

    with get_db() as conn:
        me = current_member(conn)
        conn.row_factory = sqlite3.Row
        rows = conn.execute('''
            SELECT id, name, city, bio, skills_offered, skills_wanted, avatar_path,
                   video_url IS NOT NULL OR video_path IS NOT NULL AS has_video
            FROM users WHERE id != ? ORDER BY id DESC
        ''', (me['id'] if me else 0,)).fetchall()

    people = []
    for row in rows:
        teaches_me = skill_matches(me['skills_wanted'], row['skills_offered']) if me else []
        learns_from_me = skill_matches(row['skills_wanted'], me['skills_offered']) if me else []
        people.append({'row': row, 'teaches_me': teaches_me, 'learns_from_me': learns_from_me,
                       'swap': bool(teaches_me and learns_from_me)})
    # best matches first: a full swap, then people who can teach me
    people.sort(key=lambda p: (not p['swap'], not p['teaches_me'], not p['learns_from_me']))
    profile_missing = me is not None and not (me['skills_offered'] or me['skills_wanted'])
    return render_template('members/members.html', people=people, me=me, profile_missing=profile_missing)


@app.route('/members/<int:user_id>')
def member(user_id):
    if 'user_id' not in session:
        return login_redirect('سجّل دخولك علشان تشوف ملفات الأعضاء.')

    with get_db() as conn:
        me = current_member(conn)
        conn.row_factory = sqlite3.Row
        person = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if person is None:
            abort(404)
        # what this member shared that the admin published (skills and courses)
        published = conn.execute('''
            SELECT courses.id, courses.name, courses.content_type, courses.image_path
            FROM courses JOIN submissions ON submissions.id = courses.submission_id
            WHERE submissions.user_id = ? ORDER BY courses.id DESC
        ''', (user_id,)).fetchall()

    is_me = me is not None and me['id'] == person['id']
    teaches_me = skill_matches(me['skills_wanted'], person['skills_offered']) if me and not is_me else []
    learns_from_me = skill_matches(person['skills_wanted'], me['skills_offered']) if me and not is_me else []
    return render_template('member/member.html', person=person, is_me=is_me, teaches_me=teaches_me,
                           learns_from_me=learns_from_me, published=published)


@app.errorhandler(413)
def too_large(error):
    flash('الملفات المرفوعة أكبر من المسموح: الفيديو حتى 50 ميجابايت والصورة حتى 5 ميجابايت.', 'error')
    back = request.referrer or ''
    return redirect(back if back.startswith(request.host_url) else url_for('index'))


def admin_required_redirect():
    """Return a redirect for non-admins, or None when the admin is logged in."""
    if 'user_id' in session and session.get('is_admin'):
        return None
    flash('You are not authorized to view this page.', 'error')
    return redirect(url_for('login'))


# قبول طلب: التحقق من الحالة، تغييرها، ونشر المحتوى في معاملة واحدة
@app.route('/admin/submissions/<int:submission_id>/approve', methods=['POST'])
def approve_submission(submission_id):
    denied = admin_required_redirect()
    if denied:
        return denied

    conn = get_db()
    conn.isolation_level = None  # manage the transaction explicitly
    try:
        # BEGIN IMMEDIATE takes the write lock first, so two approvals cannot run at once.
        conn.execute('BEGIN IMMEDIATE')
        submission = conn.execute('''
            SELECT submission_type, title, description, image_path, video_link, status, video_path
            FROM submissions WHERE id = ?
        ''', (submission_id,)).fetchone()

        if submission is None:
            conn.execute('ROLLBACK')
            flash('الطلب غير موجود.', 'error')
        elif submission[5] != 'pending':
            conn.execute('ROLLBACK')
            flash('تمت مراجعة هذا الطلب مسبقًا، ولا يمكن قبوله مرة أخرى.', 'info')
        else:
            conn.execute('''
                UPDATE submissions SET status = 'approved', reviewed_at = ?, reviewed_by = ?
                WHERE id = ? AND status = 'pending'
            ''', (now_text(), ADMIN_EMAIL, submission_id))
            conn.execute('''
                INSERT INTO courses (name, description, image_path, video_link, video_path, content_type, submission_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (submission[1], submission[2], submission[3], submission[4], submission[6], submission[0],
                  submission_id))
            conn.execute('COMMIT')
            flash('تم قبول الطلب ونشره بنجاح.', 'success')
    except sqlite3.Error as error:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        print('Error approving submission:', error)
        flash('حدث خطأ أثناء قبول الطلب، ولم يتم حفظ أي تغيير.', 'error')
    finally:
        conn.close()

    return redirect(url_for('admin_dashboard') + '#submissions')


# رفض طلب: يبقى السجل في قاعدة البيانات ولا يُنشر المحتوى
@app.route('/admin/submissions/<int:submission_id>/reject', methods=['POST'])
def reject_submission(submission_id):
    denied = admin_required_redirect()
    if denied:
        return denied

    reason = request.form.get('rejection_reason', '').strip()[:MAX_REJECTION_REASON_LENGTH] or None
    removed_image = removed_video = None

    conn = get_db()
    conn.isolation_level = None
    try:
        conn.execute('BEGIN IMMEDIATE')
        submission = conn.execute("SELECT status, image_path, video_path FROM submissions WHERE id = ?",
                                  (submission_id,)).fetchone()

        if submission is None:
            conn.execute('ROLLBACK')
            flash('الطلب غير موجود.', 'error')
        elif submission[0] != 'pending':
            conn.execute('ROLLBACK')
            flash('تمت مراجعة هذا الطلب مسبقًا، ولا يمكن رفضه الآن.', 'info')
        else:
            # The image and uploaded video of rejected content are removed so they are no longer reachable.
            conn.execute('''
                UPDATE submissions
                SET status = 'rejected', rejection_reason = ?, reviewed_at = ?, reviewed_by = ?,
                    image_path = NULL, video_path = NULL
                WHERE id = ? AND status = 'pending'
            ''', (reason, now_text(), ADMIN_EMAIL, submission_id))
            conn.execute('COMMIT')
            removed_image, removed_video = submission[1], submission[2]
            flash('تم رفض الطلب.', 'success')
    except sqlite3.Error as error:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        print('Error rejecting submission:', error)
        flash('حدث خطأ أثناء رفض الطلب، ولم يتم حفظ أي تغيير.', 'error')
    finally:
        conn.close()

    # Delete the files only after the database change is saved.
    delete_uploaded_file(removed_image)
    delete_uploaded_file(removed_video)
    return redirect(url_for('admin_dashboard') + '#submissions')


# Note: the food_menu.html template does not exist in the original project.
@app.route('/food_menu')
def food_menu():
    with get_db() as conn:
        conn.row_factory = sqlite3.Row  # يجعل الصفوف تُرجع كقواميس
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, description, image_path, video_link FROM courses")
        courses = cursor.fetchall()

    return render_template('food_menu.html', courses=courses)


# Note: the courses.html template does not exist in the original project.
@app.route('/courses', methods=['GET'])
def courses():
    if 'user_id' in session and session.get('is_admin'):
        try:
            with get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, name, description, image_path, video_link FROM courses")
                courses = cursor.fetchall()

            if not courses:
                flash("No courses found!", "info")  # عرض رسالة إذا لم توجد دورات

            return render_template('courses.html', courses=courses)

        except Exception as e:
            print("Error fetching courses:", e)
            flash("An error occurred while fetching courses.", "error")
            return redirect(url_for('admin_dashboard'))

    flash("You are not authorized to view this page.", "error")
    return redirect(url_for('login'))


# Create or update the database schema whenever the app is loaded
# (works for both `python app.py` and `flask run`).
init_db()

if __name__ == '__main__':
    app.run(debug=True)
