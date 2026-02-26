from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from flask import Flask, flash, g, redirect, render_template, request, send_from_directory, url_for
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
DB_PATH = Path(os.getenv("DB_PATH", str(BASE_DIR / "documents.db")))

ALLOWED_EXTENSIONS = {
    "pdf", "doc", "docx", "xls", "xlsx", "txt", "png", "jpg", "jpeg", "zip"
}

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = str(UPLOAD_DIR)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024  # 30 MB
app.secret_key = os.getenv("SECRET_KEY", "change-me-in-production")


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_: object) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            department TEXT NOT NULL,
            category TEXT NOT NULL,
            tags TEXT,
            original_filename TEXT NOT NULL,
            stored_filename TEXT NOT NULL UNIQUE,
            file_size INTEGER NOT NULL,
            uploaded_at TEXT NOT NULL
        )
        """
    )
    db.commit()
    db.close()


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/")
def index() -> str:
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    department = request.args.get("department", "").strip()

    db = get_db()
    sql = "SELECT * FROM documents WHERE 1=1"
    params: list[str] = []

    if q:
        sql += " AND (title LIKE ? OR tags LIKE ? OR original_filename LIKE ?)"
        like = f"%{q}%"
        params.extend([like, like, like])

    if category:
        sql += " AND category = ?"
        params.append(category)

    if department:
        sql += " AND department = ?"
        params.append(department)

    sql += " ORDER BY uploaded_at DESC"

    docs = db.execute(sql, params).fetchall()
    categories = db.execute("SELECT DISTINCT category FROM documents ORDER BY category").fetchall()
    departments = db.execute("SELECT DISTINCT department FROM documents ORDER BY department").fetchall()

    return render_template(
        "index.html",
        docs=docs,
        q=q,
        category=category,
        department=department,
        categories=categories,
        departments=departments,
    )


@app.route("/upload", methods=["POST"])
def upload() -> str:
    title = request.form.get("title", "").strip()
    department = request.form.get("department", "").strip()
    category = request.form.get("category", "").strip()
    tags = request.form.get("tags", "").strip()
    file = request.files.get("file")

    if not title or not department or not category:
        flash("Заполните обязательные поля: название, отдел, категория.", "error")
        return redirect(url_for("index"))

    if file is None or file.filename == "":
        flash("Выберите файл для загрузки.", "error")
        return redirect(url_for("index"))

    if not allowed_file(file.filename):
        flash("Недопустимый тип файла.", "error")
        return redirect(url_for("index"))

    original_filename = secure_filename(file.filename)
    ext = original_filename.rsplit(".", 1)[1].lower()
    stored_filename = f"{uuid4().hex}.{ext}"
    save_path = UPLOAD_DIR / stored_filename
    file.save(save_path)

    file_size = save_path.stat().st_size
    uploaded_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"

    db = get_db()
    db.execute(
        """
        INSERT INTO documents (title, department, category, tags, original_filename, stored_filename, file_size, uploaded_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (title, department, category, tags, original_filename, stored_filename, file_size, uploaded_at),
    )
    db.commit()

    flash("Документ успешно сохранен.", "success")
    return redirect(url_for("index"))


@app.route("/download/<int:doc_id>")
def download(doc_id: int):
    db = get_db()
    doc = db.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()

    if doc is None:
        flash("Документ не найден.", "error")
        return redirect(url_for("index"))

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        doc["stored_filename"],
        as_attachment=True,
        download_name=doc["original_filename"],
    )


@app.route("/delete/<int:doc_id>", methods=["POST"])
def delete(doc_id: int):
    db = get_db()
    doc = db.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()

    if doc is None:
        flash("Документ уже удален.", "error")
        return redirect(url_for("index"))

    file_path = UPLOAD_DIR / doc["stored_filename"]
    if file_path.exists():
        file_path.unlink()

    db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    db.commit()

    flash("Документ удален.", "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    init_db()
    app.run(
        host=os.getenv("APP_HOST", "0.0.0.0"),
        port=int(os.getenv("APP_PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )
