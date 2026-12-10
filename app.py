import os
from flask import Flask
from werkzeug.security import generate_password_hash
from extensions import init_db
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.employee import employee_bp
from services.leave_calculator import format_tr_date


def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = os.getenv("SECRET_KEY", "dev-secret-key-change-me")

    app.config["ADMIN_USERNAME"] = os.getenv("ADMIN_USERNAME", "admin")
    app.config["ADMIN_PASSWORD_HASH"] = generate_password_hash(
        os.getenv("ADMIN_PASSWORD", "admin123")
    )

    app.add_template_filter(format_tr_date, name="tr_date")

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(employee_bp)

    with app.app_context():
        try:
            init_db()
        except Exception:
            pass

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
