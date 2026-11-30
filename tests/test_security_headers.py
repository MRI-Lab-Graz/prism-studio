from flask import Flask

from src.web.request_guard import install_security_headers


def _headers():
    app = Flask(__name__)
    install_security_headers(app)

    @app.route("/")
    def index():
        return "x"

    return app.test_client().get("/").headers


def test_blocks_framing_and_mime_sniffing():
    h = _headers()
    assert h["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"]
    assert h["X-Frame-Options"] == "DENY"
    assert h["Referrer-Policy"] == "same-origin"


def test_referrer_policy_keeps_origin_on_own_form_posts():
    # Under "no-referrer" a browser sends `Origin: null` with a plain HTML form
    # POST, which the cross-site guard rejects: {"error": "Forbidden"}.
    assert _headers()["Referrer-Policy"] == "same-origin"
