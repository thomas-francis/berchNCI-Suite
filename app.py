import os
from flask import Flask, flash, redirect, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

from modules.cvb import run_cvb_logic


class HostAwareSubpathMiddleware:
    """Serve at '/' on berchnci.thertlab.org and '/ctcc' on portal.sdck.ac.in."""

    def __init__(self, wsgi_app, subpath_host="portal.sdck.ac.in", prefix="/ctcc"):
        self.wsgi_app = wsgi_app
        self.subpath_host = subpath_host.lower()
        self.prefix = prefix.rstrip("/")

    def __call__(self, environ, start_response):
        host = environ.get("HTTP_HOST", "").split(":")[0].lower()
        if host == self.subpath_host:
            environ["SCRIPT_NAME"] = self.prefix
            path_info = environ.get("PATH_INFO", "")
            if path_info.startswith(self.prefix):
                environ["PATH_INFO"] = path_info[len(self.prefix):] or "/"
        return self.wsgi_app(environ, start_response)


app = Flask(__name__)
app.wsgi_app = HostAwareSubpathMiddleware(app.wsgi_app)

# Environment-based secret key (set SECRET_KEY in your systemd service file)
app.secret_key = os.environ.get("SECRET_KEY", "dev-fallback-change-in-production")

# Cap uploads at 50 MB so oversized .wfn/.wfx files cannot exhaust 1 GB RAM
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(_error):
    flash("Uploaded file exceeds the 50 MB server limit.", "error")
    return redirect(request.referrer or "/cvb"), 413


# --- LANDING & DASHBOARD ---
@app.route("/")
def home():
    return render_template("launch.html")


@app.route("/suite")
def suite():
    return render_template("index.html")


# --- 100% CLIENT-SIDE MODULES (ZERO SERVER PARSING LOAD) ---
@app.route("/interaction")
def interaction():
    return render_template("interaction.html")


@app.route("/led")
def led():
    return render_template("led.html")


@app.route("/nbo")
def nbo():
    return render_template("nbo.html")


@app.route("/qtaim")
def qtaim():
    return render_template("qtaim.html")


@app.route("/structural")
def structural():
    return render_template("structural.html")


@app.route("/visualizer")
def visualizer():
    return render_template("visualizer.html")


# --- SERVER-SIDE MODULE: MULTIWFN CVB INDEX ---
@app.route("/cvb", methods=["GET", "POST"])
def cvb():
    if request.method == "POST":
        result = run_cvb_logic(request)
        return render_template("cvb.html", result=result)
    return render_template("cvb.html", result=None)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)