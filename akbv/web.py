"""AKBV in the browser: a small local web app around the build.

Run it with:  py -m akbv   (opens http://127.0.0.1:8765 in your browser)
It only listens on this computer (127.0.0.1).
"""

import argparse
import re
import shutil
import threading
import time
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, send_from_directory, url_for
from werkzeug.utils import secure_filename

from . import db as dbmod, exports, fund_list, fund_sheets, paths, project_pdfs
from .builder import Builder

app = Flask(__name__)
app.secret_key = uuid.uuid4().hex
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024

JOBS = {}
JOB_LOCK = threading.Lock()   # one import or build at a time: they share the database


def now_uid():
    return datetime.now().strftime("%Y%m%d%H%M%S")


def pretty_time(uid):
    try:
        return datetime.strptime(uid, "%Y%m%d%H%M%S").strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return uid


app.jinja_env.filters["when"] = pretty_time


# ----------------------------------------------------------------------- jobs

class Job:
    def __init__(self, title):
        self.id = uuid.uuid4().hex[:12]
        self.title = title
        self.lines = []
        self.status = "running"
        self.links = []
        self.notes = []
        self.started = time.time()

    def log(self, line):
        self.lines.append(f"{time.time() - self.started:5.0f}s  {line}")

    def as_dict(self):
        return {"id": self.id, "title": self.title, "lines": self.lines[-400:], "status": self.status,
                "links": self.links, "notes": self.notes, "busy": JOB_LOCK.locked()}


def start_job(title, work):
    if not JOB_LOCK.acquire(blocking=False):
        return None
    job = Job(title)
    JOBS[job.id] = job

    def run():
        try:
            work(job)
            job.status = "done"
            job.log("Finished.")
        except Exception as error:  # shown on the job page
            job.status = "failed"
            job.log(f"FAILED: {error}")
        finally:
            JOB_LOCK.release()

    threading.Thread(target=run, daemon=True).start()
    return job


def busy_redirect():
    flash("Something else is still running. Wait for it to finish, then try again.")
    return redirect(url_for("home"))


# ----------------------------------------------------------------------- pages

def list_builds():
    builds = []
    if paths.BUILDS.is_dir():
        for folder in sorted(paths.BUILDS.iterdir(), reverse=True):
            if folder.is_dir() and (folder / "index.html").exists():
                title = ""
                match = re.search(r"<title>(.*?)</title>", (folder / "index.html").read_text(encoding="utf-8", errors="replace"))
                info = folder / "akbv-build.txt"
                if info.exists():
                    title = info.read_text(encoding="utf-8").strip()
                elif match:
                    title = match.group(1)
                builds.append({"uid": folder.name, "title": title,
                               "capital": (folder / "index-capital.html").exists()})
    return builds


@app.route("/")
def home():
    database = dbmod.Database()
    try:
        scenarios = database.scenarios()
    finally:
        database.close()
    for s in scenarios:
        s["project_pdfs"] = project_pdfs.count(s["date_created"])
    saved, newest = fund_sheets.cache_info(paths.LEGFIN_CACHE)
    running = [j for j in JOBS.values() if j.status == "running"]
    fund_count, fund_list_saved = fund_list.info()
    return render_template("home.html", scenarios=scenarios, builds=list_builds()[:30],
                           fund_count=fund_count,
                           fund_list_saved=fund_list_saved.strftime("%Y-%m-%d") if fund_list_saved else None,
                           saved_sheets=saved,
                           newest_sheets=datetime.fromtimestamp(newest).strftime("%Y-%m-%d") if newest else None,
                           running=running)


@app.route("/jobs/<job_id>")
def job_page(job_id):
    job = JOBS.get(job_id) or abort(404)
    return render_template("job.html", job=job)


@app.route("/jobs/<job_id>.json")
def job_json(job_id):
    job = JOBS.get(job_id) or abort(404)
    return jsonify(job.as_dict())


@app.route("/builds/<path:subpath>")
def build_file(subpath):
    return send_from_directory(paths.BUILDS, subpath)


# ---------------------------------------------------------------------- build

@app.post("/scenarios/<date_created>/build")
def build(date_created):
    refresh = request.form.get("refresh_fund_sheets") == "on"
    database = dbmod.Database()
    try:
        scenario = database.scenario(date_created)
        if not scenario:
            abort(404)
        name = f"{scenario['operating']['alias']} / {scenario['capital']['alias']} (FY{scenario['fiscal_year']})"
        error = None
        upload = request.files.get("fund_list")
        if upload and upload.filename:
            try:
                fund_list.save(upload.read())
            except ValueError as problem:
                error = str(problem)
        unknown = [] if request.form.get("build_anyway") else fund_list.unknown_funds(database, date_created)
        if unknown and upload and upload.filename and not error:
            error = "That fund list doesn't have these funds either. Export a newer one from ABS."
    finally:
        database.close()
    if unknown:
        # Ask for a newer ABS fund list before building, so no page says "(e:Unknown)".
        return render_template("fund_list_needed.html", date_created=date_created, name=name, funds=unknown,
                               refresh=refresh, error=error)

    def work(job):
        uid = now_uid()
        job.log(f"Build {uid} for {name}")
        job.log("Fund sheets: " + ("downloading the latest" if refresh else "using saved copies"))
        builder = Builder(date_created, uid, refresh_fund_sheets=refresh, progress=job.log)
        try:
            folder = builder.run()
        finally:
            builder.db.close()
        (folder / "akbv-build.txt").write_text(name, encoding="utf-8")
        job.notes = builder.messages
        job.links = [{"href": url_for_build(uid, "index.html"), "text": "Operating budget"},
                     {"href": url_for_build(uid, "index-capital.html"), "text": "Capital budget"}]

    job = start_job(f"Build: {name}", work)
    return redirect(url_for("job_page", job_id=job.id)) if job else busy_redirect()


@app.post("/fund-list")
def upload_fund_list():
    upload = request.files.get("fund_list")
    if not upload or not upload.filename:
        flash("Choose the fund list export first.")
        return redirect(url_for("home"))
    try:
        count = fund_list.save(upload.read())
    except ValueError as error:
        flash(str(error))
    else:
        flash(f"Fund list saved: {count} funds. The next build uses it.")
    return redirect(url_for("home"))


def url_for_build(uid, page):
    return f"/builds/{uid}/{page}"


# --------------------------------------------------------------------- import

def save_upload(storage, folder, required_suffix):
    if not storage or not storage.filename:
        return None
    name = secure_filename(storage.filename) or f"upload{required_suffix}"
    if not name.lower().endswith(required_suffix):
        raise ValueError(f"{storage.filename} is not a {required_suffix} file.")
    target = folder / name
    storage.save(target)
    return target


@app.post("/import")
def import_upload():
    token = now_uid()
    folder = paths.UPLOADS / token
    folder.mkdir(parents=True, exist_ok=True)
    try:
        file_1512 = save_upload(request.files.get("file_1512"), folder, ".txt")
        file_272 = save_upload(request.files.get("file_272"), folder, ".txt")
        pdf = save_upload(request.files.get("import_project_pdf"), folder, ".pdf")
        fund_upload = request.files.get("import_fund_list")
        if fund_upload and fund_upload.filename:
            flash(f"Fund list saved: {fund_list.save(fund_upload.read())} funds.")
        if not file_1512 or not file_272:
            raise ValueError("Choose both the 1512 (operating) and 272 (capital) export files.")
        exports.check(file_1512, "1512")
        exports.check(file_272, "272")
        if pdf:
            exports.check(pdf, "pdf")
        info = dbmod.read_scenario_info(file_1512, file_272)
    except Exception as error:
        shutil.rmtree(folder, ignore_errors=True)
        flash(f"Could not read those files: {error}")
        return redirect(url_for("home"))
    year = re.search(r"FY\s*(\d{4})", info["op_name"] + " " + info["cap_name"], re.I)
    return render_template("confirm_import.html", token=token, info=info, pdf=pdf.name if pdf else None,
                           file_1512=file_1512.name, file_272=file_272.name,
                           fiscal_year=year.group(1) if year else "")


@app.post("/import/<token>")
def import_confirm(token):
    folder = paths.UPLOADS / secure_filename(token)
    if not folder.is_dir():
        abort(404)
    file_1512 = folder / secure_filename(request.form["file_1512"])
    file_272 = folder / secure_filename(request.form["file_272"])
    pdf = folder / secure_filename(request.form["pdf"]) if request.form.get("pdf") else None
    op_name, cap_name = request.form["op_name"].strip(), request.form["cap_name"].strip()
    fiscal_year = request.form["fiscal_year"].strip()
    if request.form.get("action") == "cancel":
        shutil.rmtree(folder, ignore_errors=True)
        flash("Import cancelled.")
        return redirect(url_for("home"))

    def work(job):
        date_created = now_uid()
        job.log(f"Importing into the database as {date_created}...")
        info = dbmod.import_scenario(date_created, file_1512, file_272, op_name, cap_name, fiscal_year)
        job.log(f"Imported operating scenario {info['op_scenario']} and capital scenario {info['cap_scenario']}.")
        if pdf:
            job.log("Splitting the capital project summaries PDF...")
            summary = project_pdfs.split(pdf, date_created, check_272=file_272)
            for line in summary["log"].splitlines():
                job.log(line)
        shutil.rmtree(folder, ignore_errors=True)
        job.notes = ["The new scenario is on the home page, ready to build."]
        job.links = [{"href": "/", "text": "Back to scenarios"}]

    job = start_job(f"Import: {op_name} / {cap_name}", work)
    return redirect(url_for("job_page", job_id=job.id)) if job else busy_redirect()


@app.post("/scenarios/<date_created>/project-pdf")
def attach_project_pdf(date_created):
    folder = paths.UPLOADS / now_uid()
    folder.mkdir(parents=True, exist_ok=True)
    try:
        pdf = save_upload(request.files.get("project_pdf"), folder, ".pdf")
        if not pdf:
            raise ValueError("Choose the Capital Project Summaries PDF.")
        exports.check(pdf, "pdf")
    except Exception as error:
        shutil.rmtree(folder, ignore_errors=True)
        flash(str(error))
        return redirect(url_for("home"))

    def work(job):
        job.log("Splitting the capital project summaries PDF...")
        summary = project_pdfs.split(pdf, date_created)
        for line in summary["log"].splitlines():
            job.log(line)
        shutil.rmtree(folder, ignore_errors=True)
        job.notes = ["Build the scenario again to include the project PDFs."]
        job.links = [{"href": "/", "text": "Back to scenarios"}]

    job = start_job("Project PDFs", work)
    return redirect(url_for("job_page", job_id=job.id)) if job else busy_redirect()


# ------------------------------------------------------------------------ main

def main(argv=None):
    parser = argparse.ArgumentParser(prog="akbv", description="Alaska Budget Visualizer in your browser.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser window")
    args = parser.parse_args(argv)
    url = f"http://127.0.0.1:{args.port}/"
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    print(f"AKBV is running at {url}  (close this window to stop it)")
    app.run(host="127.0.0.1", port=args.port, debug=False, threaded=True)
