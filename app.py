import os
import sqlite3
import secrets
import string
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, request, jsonify, send_from_directory

app = Flask(__name__)
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "zorvanyx.db"

ADMIN_KEY = os.environ.get("ADMIN_KEY", "").strip()
CHAVE_PIX = os.environ.get("CHAVE_PIX", "").strip()
NOME_RECEBEDOR = os.environ.get("NOME_RECEBEDOR", "ZORVANYX").strip()
DISCORD_LINK = os.environ.get("DISCORD_LINK", "").strip()

PRODUCTS = [
    {"id": "vip_normal", "name": "VIP Normal", "category": "VIPs", "price": 8.00, "description": "VIP por 30 dias, baú de pet raro e acesso ao /vipkit1."},
    {"id": "vip_premium", "name": "VIP Premium", "category": "VIPs", "price": 29.90, "description": "VIP por 30 dias, baú de pet raro e acesso aos kits VIP."},
    {"id": "caixa_comum", "name": "Caixa Comum", "category": "Caixas!", "price": 3.00, "description": "Caixa com recompensas comuns."},
    {"id": "caixa_rara", "name": "Caixa Rara", "category": "Caixas!", "price": 6.00, "description": "Caixa com recompensas raras."},
    {"id": "caixa_epica", "name": "Caixa Épica", "category": "Caixas!", "price": 10.00, "description": "Caixa com recompensas épicas."},
    {"id": "caixa_lendaria", "name": "Caixa Lendária", "category": "Caixas!", "price": 20.00, "description": "Caixa com garantia de receber um item OP."},
    {"id": "bau_pet_raro", "name": "Baú de Pet Raro", "category": "Baús de pet!", "price": 8.00, "description": "Baú especial de pet raro."},
    {"id": "kit_1", "name": "Kit 1", "category": "Kits!", "price": 5.00, "description": "Kit especial para sua aventura."},
    {"id": "kit_2", "name": "Kit 2", "category": "Kits!", "price": 8.00, "description": "Kit especial para sua aventura."},
    {"id": "kit_3", "name": "Kit 3", "category": "Kits!", "price": 12.00, "description": "Kit especial para sua aventura."},
    {"id": "kit_4", "name": "Kit 4", "category": "Kits!", "price": 16.00, "description": "Kit especial para sua aventura."},
    {"id": "kit_5", "name": "Kit 5", "category": "Kits!", "price": 20.00, "description": "Kit especial para sua aventura."},
]


def now_text():
    return datetime.now(timezone.utc).isoformat()


def db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            access_token TEXT NOT NULL,
            nickname TEXT NOT NULL,
            account_type TEXT NOT NULL,
            product_id TEXT NOT NULL,
            product_name TEXT NOT NULL,
            price REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'AGUARDANDO PIX',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_code TEXT NOT NULL,
            sender TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nickname TEXT NOT NULL,
            subject TEXT NOT NULL,
            description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDENTE',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nickname TEXT NOT NULL,
            rating INTEGER NOT NULL,
            comment TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS updates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)


def make_code(length=8):
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def admin_required():
    supplied = request.headers.get("X-Admin-Key", "")
    return bool(ADMIN_KEY) and secrets.compare_digest(supplied, ADMIN_KEY)


def error(message, status=400):
    return jsonify({"ok": False, "error": message}), status


@app.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/api/config")
def public_config():
    return jsonify({
        "pix_key": CHAVE_PIX,
        "pix_receiver": NOME_RECEBEDOR,
        "discord_link": DISCORD_LINK
    })


@app.get("/api/products")
def get_products():
    return jsonify({"products": PRODUCTS})


@app.post("/api/orders")
def create_order():
    data = request.get_json(silent=True) or {}

    nickname = str(data.get("nickname", "")).strip()
    account_type = str(data.get("account_type", "")).strip().lower()
    product_id = str(data.get("product_id", "")).strip()

    if not 3 <= len(nickname) <= 16:
        return error("Digite um nick válido do Minecraft.")
    if account_type not in ("original", "pirata"):
        return error("Escolha Original ou TLauncher.")
    product = next((p for p in PRODUCTS if p["id"] == product_id), None)
    if not product:
        return error("Produto não encontrado.")

    code = make_code()
    token = secrets.token_urlsafe(24)

    with db() as con:
        con.execute("""
            INSERT INTO orders
            (code, access_token, nickname, account_type, product_id,
             product_name, price, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'AGUARDANDO PIX', ?)
        """, (
            code, token, nickname, account_type, product["id"],
            product["name"], product["price"], now_text()
        ))

    return jsonify({
        "ok": True,
        "code": code,
        "access_token": token,
        "nickname": nickname,
        "product": product["name"],
        "price": product["price"],
        "status": "AGUARDANDO PIX",
        "pix_key": CHAVE_PIX,
        "pix_receiver": NOME_RECEBEDOR
    }), 201


def find_order_access(con, code, token):
    return con.execute(
        "SELECT * FROM orders WHERE code = ? AND access_token = ?",
        (code, token)
    ).fetchone()


@app.get("/api/orders/<code>")
def get_order(code):
    token = request.args.get("token", "")
    with db() as con:
        order = find_order_access(con, code, token)
        if not order:
            return error("Pedido não encontrado ou código de acesso inválido.", 404)
        return jsonify({
            "code": order["code"],
            "nickname": order["nickname"],
            "product": order["product_name"],
            "price": order["price"],
            "status": order["status"],
            "created_at": order["created_at"]
        })


@app.get("/api/orders/<code>/messages")
def get_messages(code):
    token = request.args.get("token", "")
    with db() as con:
        if not find_order_access(con, code, token):
            return error("Acesso ao pedido inválido.", 403)
        rows = con.execute(
            "SELECT sender, message, created_at FROM messages WHERE order_code = ? ORDER BY id",
            (code,)
        ).fetchall()
    return jsonify({"messages": [dict(row) for row in rows]})


@app.post("/api/orders/<code>/messages")
def send_message(code):
    data = request.get_json(silent=True) or {}
    token = str(data.get("token", ""))
    message = str(data.get("message", "")).strip()

    if not message or len(message) > 1000:
        return error("A mensagem deve ter entre 1 e 1000 caracteres.")

    with db() as con:
        if not find_order_access(con, code, token):
            return error("Acesso ao pedido inválido.", 403)
        con.execute(
            "INSERT INTO messages (order_code, sender, message, created_at) VALUES (?, 'CLIENTE', ?, ?)",
            (code, message, now_text())
        )
    return jsonify({"ok": True})


@app.post("/api/reports")
def create_report():
    data = request.get_json(silent=True) or {}
    nickname = str(data.get("nickname", "")).strip()
    subject = str(data.get("subject", "")).strip()
    description = str(data.get("description", "")).strip()

    if not nickname or not subject or not description:
        return error("Preencha nick, assunto e descrição.")
    if len(description) > 2000:
        return error("A denúncia é muito longa.")

    with db() as con:
        con.execute(
            "INSERT INTO reports (nickname, subject, description, created_at) VALUES (?, ?, ?, ?)",
            (nickname, subject, description, now_text())
        )
    return jsonify({"ok": True, "message": "Denúncia enviada para análise."}), 201


@app.get("/api/reviews")
def get_reviews():
    with db() as con:
        rows = con.execute(
            "SELECT nickname, rating, comment, created_at FROM reviews ORDER BY id DESC LIMIT 50"
        ).fetchall()
    return jsonify({"reviews": [dict(row) for row in rows]})


@app.post("/api/reviews")
def create_review():
    data = request.get_json(silent=True) or {}
    nickname = str(data.get("nickname", "")).strip()
    comment = str(data.get("comment", "")).strip()
    try:
        rating = int(data.get("rating", 0))
    except (ValueError, TypeError):
        rating = 0

    if not nickname or not comment:
        return error("Preencha seu nick e sua avaliação.")
    if rating < 1 or rating > 5:
        return error("A nota deve ser de 1 a 5.")
    if len(comment) > 1000:
        return error("A avaliação é muito longa.")

    with db() as con:
        con.execute(
            "INSERT INTO reviews (nickname, rating, comment, created_at) VALUES (?, ?, ?, ?)",
            (nickname, rating, comment, now_text())
        )
    return jsonify({"ok": True, "message": "Avaliação enviada!"}), 201


@app.get("/api/updates")
def get_updates():
    with db() as con:
        rows = con.execute(
            "SELECT title, content, created_at FROM updates ORDER BY id DESC LIMIT 30"
        ).fetchall()
    return jsonify({"updates": [dict(row) for row in rows]})


# ---------------- ADMINISTRAÇÃO ----------------

@app.get("/api/admin/orders")
def admin_orders():
    if not admin_required():
        return error("Acesso administrativo negado.", 401)
    with db() as con:
        rows = con.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    return jsonify({"orders": [dict(row) for row in rows]})


@app.post("/api/admin/orders/<code>/confirm")
def admin_confirm_order(code):
    if not admin_required():
        return error("Acesso administrativo negado.", 401)
    with db() as con:
        result = con.execute(
            "UPDATE orders SET status = 'PAGAMENTO CONFIRMADO' WHERE code = ?",
            (code,)
        )
        if result.rowcount == 0:
            return error("Pedido não encontrado.", 404)
    return jsonify({"ok": True})


@app.post("/api/admin/orders/<code>/delivered")
def admin_deliver_order(code):
    if not admin_required():
        return error("Acesso administrativo negado.", 401)
    with db() as con:
        result = con.execute(
            "UPDATE orders SET status = 'ENTREGUE' WHERE code = ?",
            (code,)
        )
        if result.rowcount == 0:
            return error("Pedido não encontrado.", 404)
    return jsonify({"ok": True})


@app.get("/api/admin/reports")
def admin_reports():
    if not admin_required():
        return error("Acesso administrativo negado.", 401)
    with db() as con:
        rows = con.execute("SELECT * FROM reports ORDER BY id DESC").fetchall()
    return jsonify({"reports": [dict(row) for row in rows]})


@app.get("/api/admin/messages")
def admin_messages():
    if not admin_required():
        return error("Acesso administrativo negado.", 401)
    with db() as con:
        rows = con.execute("""
            SELECT messages.*, orders.nickname
            FROM messages
            LEFT JOIN orders ON orders.code = messages.order_code
            ORDER BY messages.id DESC
        """).fetchall()
    return jsonify({"messages": [dict(row) for row in rows]})


@app.post("/api/admin/messages/<code>")
def admin_reply(code):
    if not admin_required():
        return error("Acesso administrativo negado.", 401)
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    if not message or len(message) > 1000:
        return error("Mensagem inválida.")

    with db() as con:
        exists = con.execute("SELECT id FROM orders WHERE code = ?", (code,)).fetchone()
        if not exists:
            return error("Pedido não encontrado.", 404)
        con.execute(
            "INSERT INTO messages (order_code, sender, message, created_at) VALUES (?, 'VENDEDOR', ?, ?)",
            (code, message, now_text())
        )
    return jsonify({"ok": True})


@app.post("/api/admin/updates")
def admin_create_update():
    if not admin_required():
        return error("Acesso administrativo negado.", 401)
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    content = str(data.get("content", "")).strip()
    if not title or not content:
        return error("Preencha título e conteúdo.")
    with db() as con:
        con.execute(
            "INSERT INTO updates (title, content, created_at) VALUES (?, ?, ?)",
            (title, content, now_text())
        )
    return jsonify({"ok": True}), 201


@app.get("/api/admin/reviews")
def admin_reviews():
    if not admin_required():
        return error("Acesso administrativo negado.", 401)
    with db() as con:
        rows = con.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall()
    return jsonify({"reviews": [dict(row) for row in rows]})


@app.get("/health")
def health():
    return jsonify({"ok": True, "service": "ZORVANYX"})


initialize_database()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port)
