from flask import Flask, render_template, request, redirect, session, send_from_directory, jsonify, flash, url_for
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import date
from uuid import uuid4
from pathlib import Path
import os
import calendar
import secrets
import hmac
import hashlib
import sqlite3
import time
from services.invoice_extractor import extract_invoice_text
from services.field_extractor import extract_invoice_fields
from services.brands_links import get_brand_link

app = Flask(__name__)

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("CLAIMORA_DATABASE_URL", "sqlite:///claimora.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("CLAIMORA_SECRET_KEY") or os.urandom(32)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # Maximum uploaded invoice size: 8 MB
app.config["UPLOAD_FOLDER"] = os.environ.get("CLAIMORA_UPLOAD_DIR") or str(Path(app.root_path) / "uploads")
# For HTTPS deployments, set CLAIMORA_HTTPS=1 and configure a persistent secret key.
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("CLAIMORA_HTTPS") == "1",
    PERMANENT_SESSION_LIFETIME=3600 * 8,
)


db = SQLAlchemy(app)

# CSRF: require a random per-session token for every form POST.
@app.context_processor
def csrf_context():
    def token():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)
        return session["_csrf_token"]
    return {"csrf_token": token}

@app.before_request
def validate_csrf():
    if request.method == "POST":
        expected = session.get("_csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not supplied or not hmac.compare_digest(expected, supplied):
            if request.endpoint in ("login", "signup"):
                page = "login.html" if request.endpoint == "login" else "signup.html"
                return render_template(page, error="Your form session expired. Refresh the page and try again."), 400
            flash("Your form session expired. Please try again.", "error")
            return redirect(url_for("upload" if request.endpoint == "upload" else "review"))

# Local rate limiter: persists failed-login counters in a separate SQLite file.
# The IP key is derived from request.remote_addr, not an untrusted forwarded header.
LOGIN_WINDOW = 15 * 60
LOGIN_MAX_ACCOUNT = 5
LOGIN_MAX_IP = 20

def _throttle_key(kind, value):
    return hmac.new(app.secret_key.encode() if isinstance(app.secret_key, str) else app.secret_key,
                    (kind + ":" + value).encode(), hashlib.sha256).hexdigest()

def _login_throttle(keys, increment=False, clear=False):
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    path = Path(app.instance_path) / "login_attempts.sqlite3"
    now = int(time.time())
    with sqlite3.connect(path, timeout=5) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS attempts (key TEXT PRIMARY KEY, count INTEGER NOT NULL, expires INTEGER NOT NULL)")
        connection.execute("DELETE FROM attempts WHERE expires <= ?", (now,))
        counts = {}
        for key in keys:
            if clear:
                connection.execute("DELETE FROM attempts WHERE key=?", (key,))
                continue
            row = connection.execute("SELECT count FROM attempts WHERE key=?", (key,)).fetchone()
            counts[key] = row[0] if row else 0
            if increment:
                connection.execute("INSERT INTO attempts(key,count,expires) VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET count=count+1", (key, now + LOGIN_WINDOW))
    return counts


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(20), nullable=True)

class Warranty(db.Model):
    __tablename__ = "warranties"

    id = db.Column(db.Integer, primary_key=True)
    manufacturer = db.Column(db.String(100), nullable=True)
    product_name = db.Column(db.String(150), nullable=False)
    model_number = db.Column(db.String(100), nullable=True)
    seller = db.Column(db.String(150), nullable=True)
    marketplace = db.Column(db.String(100), nullable=True)
    invoice_number = db.Column(db.String(100), nullable=True)
    order_number = db.Column(db.String(100), nullable=True)
    purchase_date = db.Column(db.Date, nullable=False)
    warranty_months = db.Column(db.Integer, nullable=False)
    expiry_date = db.Column(db.Date, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    invoice_filename = db.Column(db.String(255), nullable=True)

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        ip_key = _throttle_key("ip", request.remote_addr or "unknown")
        account_key = _throttle_key("account", email)
        counts = _login_throttle([ip_key, account_key])
        if counts.get(ip_key, 0) >= LOGIN_MAX_IP or counts.get(account_key, 0) >= LOGIN_MAX_ACCOUNT:
            return render_template("login.html", error="Too many unsuccessful attempts. Try again in 15 minutes.", email=email), 429

        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            _login_throttle([account_key], clear=True)
            session.clear()  # Rotate session state on login.
            session["user_id"] = user.id
            return redirect("/dashboard")

        _login_throttle([ip_key, account_key], increment=True)
        return render_template("login.html", error="Invalid email or password.", email=email), 401

    return render_template("login.html")

@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")

    user = db.session.get(User, session["user_id"])

    if user is None:
        session.clear()
        return redirect("/login")

    warranties = Warranty.query.filter_by(
        user_id=user.id
    ).order_by(Warranty.expiry_date.asc()).all()

    today = date.today()

    warranty_data = []

    for warranty in warranties:
        days_left = (warranty.expiry_date - today).days

        if days_left < 0:
            status = "Expired"
            days_left = 0
        elif days_left <= 30:
            status = "Expiring Soon"
        else:
            status = "Active"

        brand_link = get_brand_link(warranty.manufacturer)

        warranty_data.append({
            "id": warranty.id,
            "product_name": warranty.product_name,
            "manufacturer": warranty.manufacturer or "",
            "model_number": warranty.model_number or "",
            "purchase_date": warranty.purchase_date.isoformat(),
            "invoice_number": warranty.invoice_number or "",
            "order_number": warranty.order_number or "",
            "status": status,
            "days_left": days_left,
            "registration_url": brand_link["registration_url"] if brand_link else None,
            "claim_url": brand_link["claim_url"] if brand_link else None,
            "brand_name": brand_link["name"] if brand_link else None,
            "has_invoice": bool(warranty.invoice_filename)
        })

    return render_template(
        "dashboard.html",
        user_name=user.name,
        warranties=warranty_data
    )

@app.route("/upload", methods=["GET", "POST"])
def upload():
    if "user_id" not in session:
        return redirect("/login")

    if request.method == "POST":
        if "invoice" not in request.files:
            flash("Please select an invoice file.", "error")
            return redirect("/upload")

        file = request.files["invoice"]

        if not file.filename:
            flash("No file selected.", "error")
            return redirect("/upload")

        filename = secure_filename(file.filename)
        extension = Path(filename).suffix.lower()
        allowed_extensions = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}

        if not filename or extension not in allowed_extensions:
            flash("Upload a PDF or supported image file.", "error")
            return redirect("/upload")

        upload_folder = Path(app.config["UPLOAD_FOLDER"])
        upload_folder.mkdir(exist_ok=True)

        # Never overwrite invoices from another upload with the same file name.
        stored_filename = f"{uuid4().hex}{extension}"
        file_path = upload_folder / stored_filename
        file.save(file_path)
        with file_path.open("rb") as uploaded:
            signature = uploaded.read(16)
        valid_signature = (
            (extension == ".pdf" and signature.startswith(b"%PDF-")) or
            (extension == ".png" and signature.startswith(b"\x89PNG\r\n\x1a\n")) or
            (extension in (".jpg", ".jpeg") and signature.startswith(b"\xff\xd8\xff")) or
            (extension == ".webp" and signature.startswith(b"RIFF") and signature[8:12] == b"WEBP")
        )
        if not valid_signature:
            file_path.unlink(missing_ok=True)
            flash("The selected file is not a valid PDF or image.", "error")
            return redirect("/upload")

        invoice_data = {
            "manufacturer": "",
            "product_name": "",
            "model_number": "",
            "seller": "",
            "marketplace": "",
            "invoice_number": "",
            "order_number": "",
            "purchase_date": "",
            "warranty_months": ""
        }

        try:
            extracted_text = extract_invoice_text(file_path)
            invoice_data.update(extract_invoice_fields(extracted_text))
            session["extraction_note"] = (
                "We found available invoice details. Please check and complete the fields below."
            )
        except (ValueError, RuntimeError, OSError) as error:
            session["extraction_note"] = (
                f"Automatic extraction was unavailable ({error}). "
                "Please enter or correct the details manually."
            )

        session["invoice_filename"] = stored_filename
        session["invoice_original_filename"] = filename
        session["invoice_data"] = invoice_data

        return redirect("/review")

    return render_template("upload.html")

@app.route("/invoice-preview")
def invoice_preview():
    if "user_id" not in session:
        return redirect("/login")

    filename = session.get("invoice_filename")

    if not filename:
        return "No invoice available for preview.", 404

    upload_folder = app.config["UPLOAD_FOLDER"]

    return send_from_directory(
        upload_folder,
        filename,
        as_attachment=False
    )

@app.route("/review", methods=["GET", "POST"])
def review():
    if "user_id" not in session:
        return redirect("/login")

    if request.method == "POST":
        manufacturer = request.form.get("manufacturer", "").strip()
        product_name = request.form.get("product_name", "").strip()
        model_number = request.form.get("model_number", "").strip()
        seller = request.form.get("seller", "").strip()
        marketplace = request.form.get("marketplace", "").strip()
        invoice_number = request.form.get("invoice_number", "").strip()
        order_number = request.form.get("order_number", "").strip()
        purchase_date_text = request.form.get("purchase_date", "")
        warranty_months_text = request.form.get("warranty_months", "")
        phone = request.form.get("phone", "").strip()

        if not product_name or not purchase_date_text or not warranty_months_text:
            flash("Product name, purchase date, and warranty duration are required.", "error")
            return redirect("/review")

        try:
            purchase_date = date.fromisoformat(purchase_date_text)
            warranty_months = int(warranty_months_text)

            if warranty_months < 1 or warranty_months > 120:
                flash("Warranty duration must be between 1 and 120 months.", "error")
                return redirect("/review")

            expiry_year = purchase_date.year + (purchase_date.month - 1 + warranty_months) // 12
            expiry_month = (purchase_date.month - 1 + warranty_months) % 12 + 1

            expiry_day = min(
                purchase_date.day,
                calendar.monthrange(expiry_year, expiry_month)[1]
            )

            expiry_date = date(expiry_year, expiry_month, expiry_day)

        except (ValueError, OverflowError):
            flash("Please enter a valid purchase date and warranty duration.", "error")
            return redirect("/review")

        user = db.session.get(User, session["user_id"])
        if user is None:
            session.clear()
            return redirect("/login")
        if phone:
            digits = "".join(char for char in phone if char.isdigit())
            if len(digits) < 7 or len(digits) > 15:
                flash("Please enter a valid phone number.", "error")
                return redirect("/review")
            user.phone = phone[:20]

        warranty = Warranty(
            manufacturer=manufacturer or None,
            product_name=product_name,
            model_number=model_number or None,
            seller=seller or None,
            marketplace=marketplace or None,
            invoice_number=invoice_number or None,
            order_number=order_number or None,
            purchase_date=purchase_date,
            warranty_months=warranty_months,
            expiry_date=expiry_date,
            user_id=session["user_id"],
            invoice_filename=session.get("invoice_filename")
        )

        db.session.add(warranty)
        db.session.commit()
        for key in ("invoice_filename", "invoice_original_filename", "invoice_data", "extraction_note"):
            session.pop(key, None)
        return redirect("/dashboard")

    user = db.session.get(User, session["user_id"])

    if user is None:
        session.clear()
        return redirect("/login")

    invoice_data = session.get("invoice_data", {})

    return render_template(
        "review.html",
        invoice_data=invoice_data,
        invoice_filename=session.get("invoice_filename", ""),
        invoice_display_name=session.get("invoice_original_filename", ""),
        extraction_note=session.get("extraction_note", ""),
        user_name=user.name,
        user_email=user.email,
        user_phone=user.phone or ""
    )

@app.route("/warranty/<int:warranty_id>/invoice")
def warranty_invoice(warranty_id):
    if "user_id" not in session:
        return redirect("/login")
    warranty = Warranty.query.filter_by(id=warranty_id, user_id=session["user_id"]).first()
    if warranty is None or not warranty.invoice_filename:
        return "Invoice not available.", 404
    return send_from_directory(app.config["UPLOAD_FOLDER"], warranty.invoice_filename)


@app.route("/autofill-demo")
def autofill_demo():
    if "user_id" not in session:
        return redirect("/login")
    return render_template("autofill_demo.html")


@app.route("/style.css")
def stylesheet():
    return app.send_static_file("style.css")

@app.route("/script.js")
def javascript():
    return app.send_static_file("script.js")

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            return render_template("signup.html", error="Please fill in all fields.", name=name, email=email), 400

        if len(email) > 120 or "@" not in email or len(name) > 100:
            return render_template("signup.html", error="Please enter a valid name and email address.", name=name, email=email), 400

        if len(password) < 8 or len(password) > 128:
            return render_template("signup.html", error="Password must contain between 8 and 128 characters.", name=name, email=email), 400

        existing_user = User.query.filter_by(email=email).first()

        if existing_user:
            return render_template("signup.html", error="An account with this email already exists.", name=name, email=email), 409

        hashed_password = generate_password_hash(password)

        user = User(
            name=name,
            email=email,
            password_hash=hashed_password
        )

        db.session.add(user)
        db.session.commit()

        return redirect("/login")

    return render_template("signup.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

@app.route("/api/warranty/<int:warranty_id>")
def get_warranty_data(warranty_id):
    if "user_id" not in session:
        return jsonify({"error": "Login required"}), 401

    warranty = Warranty.query.filter_by(
        id=warranty_id,
        user_id=session["user_id"]
    ).first()

    if warranty is None:
        return jsonify({"error": "Warranty not found"}), 404

    user = db.session.get(User, session["user_id"])

    return jsonify({
        "manufacturer": warranty.manufacturer or "",
        "product_name": warranty.product_name or "",
        "model_number": warranty.model_number or "",
        "seller": warranty.seller or "",
        "marketplace": warranty.marketplace or "",
        "invoice_number": warranty.invoice_number or "",
        "order_number": warranty.order_number or "",
        "purchase_date": warranty.purchase_date.isoformat(),
        "warranty_months": warranty.warranty_months,
        "customer_name": user.name if user else "",
        "customer_email": user.email if user else "",
        "customer_phone": user.phone or "" if user else ""
    }), 200, {"Cache-Control": "no-store"}

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        from sqlalchemy import inspect, text
        inspector = inspect(db.engine)
        if "users" in inspector.get_table_names():
            user_columns = {column["name"] for column in inspector.get_columns("users")}
            if "phone" not in user_columns:
                with db.engine.begin() as connection:
                    connection.execute(text("ALTER TABLE users ADD COLUMN phone VARCHAR(20)"))
        if "warranties" in inspector.get_table_names():
            columns = [column["name"] for column in inspector.get_columns("warranties")]
            with db.engine.begin() as connection:
                if "order_number" not in columns:
                    connection.execute(text("ALTER TABLE warranties ADD COLUMN order_number VARCHAR(100)"))
                if "invoice_filename" not in columns:
                    connection.execute(text("ALTER TABLE warranties ADD COLUMN invoice_filename VARCHAR(255)"))

    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
