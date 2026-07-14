import secrets
import string
from urllib.parse import urlparse

import validators
from dotenv import load_dotenv
from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
from flask_sqlalchemy import SQLAlchemy

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = "dev-secret-key"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///urls.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

ALPHABET = string.ascii_letters + string.digits


class URL(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    original_url = db.Column(db.String(2048), nullable=False)
    short_code = db.Column(db.String(12), unique=True, nullable=False, index=True)
    clicks = db.Column(db.Integer, default=0, nullable=False)


with app.app_context():
    db.create_all()


def is_valid_url(url: str) -> bool:
    if not url:
        return False
    if not validators.url(url):
        return False
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def generate_short_code(length: int = 6) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def create_unique_short_code(length: int = 6, max_attempts: int = 20) -> str:
    for _ in range(max_attempts):
        code = generate_short_code(length)
        exists = URL.query.filter_by(short_code=code).first()
        if not exists:
            return code
    raise RuntimeError("Could not generate a unique short code")


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


@app.route("/shorten", methods=["POST"])
def shorten_url():
    if request.is_json:
        data = request.get_json(silent=True) or {}
        original_url = data.get("url")
    else:
        original_url = request.form.get("url")

    if not original_url:
        return jsonify({"error": "URL is required"}), 400

    if not is_valid_url(original_url):
        return jsonify({"error": "Invalid URL. Use a valid http or https URL."}), 400

    existing = URL.query.filter_by(original_url=original_url).first()
    if existing:
        short_url = url_for("redirect_short_url", short_code=existing.short_code, _external=True)
        return jsonify({
            "original_url": existing.original_url,
            "short_code": existing.short_code,
            "short_url": short_url,
            "clicks": existing.clicks
        }), 200

    short_code = create_unique_short_code()

    new_url = URL(original_url=original_url, short_code=short_code)
    db.session.add(new_url)
    db.session.commit()

    short_url = url_for("redirect_short_url", short_code=short_code, _external=True)

    if request.is_json:
        return jsonify({
            "original_url": original_url,
            "short_code": short_code,
            "short_url": short_url,
            "clicks": 0
        }), 201

    return render_template(
        "result.html",
        original_url=original_url,
        short_url=short_url,
        short_code=short_code
    )


@app.route("/<short_code>")
def redirect_short_url(short_code):
    url_entry = URL.query.filter_by(short_code=short_code).first()

    if not url_entry:
        abort(404, description="Short URL not found")

    url_entry.clicks += 1
    db.session.commit()

    return redirect(url_entry.original_url)


@app.route("/api/<short_code>", methods=["GET"])
def api_get_url(short_code):
    url_entry = URL.query.filter_by(short_code=short_code).first()

    if not url_entry:
        return jsonify({"error": "Short URL not found"}), 404

    return jsonify({
        "original_url": url_entry.original_url,
        "short_code": url_entry.short_code,
        "short_url": url_for("redirect_short_url", short_code=url_entry.short_code, _external=True),
        "clicks": url_entry.clicks
    })


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


if __name__ == "__main__":
    app.run(debug=True)