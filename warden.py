# warden.py
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from extensions import db
from models import Complaint, ComplaintHistory
import os, uuid

warden = Blueprint('warden', __name__, template_folder='templates/warden')


# =============================================================
# WARDEN DASHBOARD
# =============================================================
@warden.route('/dashboard')
@login_required
def warden_dashboard():

    if current_user.role != 'warden':
        flash("Access denied", "danger")
        return redirect('/')

    complaints = Complaint.query.filter_by(
        assigned_to='warden'
    ).order_by(Complaint.created_at.desc()).all()

    return render_template("warden/dashboard.html", complaints=complaints)



# =============================================================
# RESPOND (Stage 1 — Auto resolves if AFTER_ files are added)
# =============================================================
@warden.route('/respond/<int:complaint_id>', methods=['GET', 'POST'])
@login_required
def respond(complaint_id):

    if current_user.role != 'warden':
        flash("Access denied", "danger")
        return redirect('/')

    c = Complaint.query.get_or_404(complaint_id)

    # ❌ Already resolved
    if c.status == "Resolved":
        flash("This complaint is already resolved.", "info")
        return redirect(url_for("warden.warden_dashboard"))

    # Already responded → jump to resolve stage
    if c.status == "In Progress":
        return redirect(url_for('warden.resolve_complaint', complaint_id=c.id))

    if request.method == "POST":

        response_text = request.form.get("response")
        uploaded_files = request.files.getlist("attachments")

        if not response_text:
            flash("Response cannot be empty!", "danger")
            return redirect(url_for('warden.respond', complaint_id=c.id))

        upload_dir = current_app.config.get("UPLOAD_FOLDER", "uploads")
        os.makedirs(upload_dir, exist_ok=True)

        saved_files = []

        # Save BEFORE_/AFTER_ files
        for f in uploaded_files:
            if f and f.filename:
                ext = os.path.splitext(f.filename)[1]
                new_name = f"{uuid.uuid4().hex}{ext}"
                f.save(os.path.join(upload_dir, new_name))
                saved_files.append(new_name)

        # Merge attachments
        if saved_files:
            existing = c.attachment.split(",") if c.attachment else []
            c.attachment = ",".join(existing + saved_files)

        # AUTO RESOLVE if AFTER_ prefix found
        if any("AFTER_" in name for name in saved_files):
            c.status = "Resolved"
        else:
            c.status = "In Progress"

        c.response = response_text
        c.response_by = current_user.name

        db.session.add(c)

        # History record
        h = ComplaintHistory(
            complaint_id=c.id,
            action="Responded by Warden",
            message=response_text,
            performed_by=current_user.name
        )
        db.session.add(h)

        db.session.commit()

        flash("Response submitted successfully!", "success")
        return redirect(url_for("warden.warden_dashboard"))

    return render_template("warden/respond.html", complaint=c)



# =============================================================
# RESOLVE (Stage 2 — Manual final proof)
# =============================================================
@warden.route('/resolve/<int:complaint_id>', methods=['GET', 'POST'])
@login_required
def resolve_complaint(complaint_id):

    if current_user.role != 'warden':
        flash("Access denied", "danger")
        return redirect('/')

    c = Complaint.query.get_or_404(complaint_id)

    # ❌ Already resolved
    if c.status == "Resolved":
        flash("Already resolved!", "info")
        return redirect(url_for("warden.warden_dashboard"))

    if request.method == "POST":

        upload_dir = current_app.config.get("UPLOAD_FOLDER", "uploads")
        os.makedirs(upload_dir, exist_ok=True)

        uploaded_files = request.files.getlist("final_files")
        saved_files = []

        # Save only FINAL files (AFTER_ prefix added)
        for f in uploaded_files:
            if f and f.filename:
                ext = os.path.splitext(f.filename)[1]
                fname = f"AFTER_{uuid.uuid4().hex}{ext}"
                f.save(os.path.join(upload_dir, fname))
                saved_files.append(fname)

        # Merge into attachments
        if saved_files:
            existing = c.attachment.split(",") if c.attachment else []
            c.attachment = ",".join(existing + saved_files)

        # Set final status
        c.status = "Resolved"
        db.session.add(c)

        # History
        h = ComplaintHistory(
            complaint_id=c.id,
            action="Resolved by Warden",
            message="Final proof submitted",
            performed_by=current_user.name
        )
        db.session.add(h)

        db.session.commit()

        flash("Complaint marked as RESOLVED!", "success")
        return redirect(url_for("warden.warden_dashboard"))

    return render_template("warden/resolve.html", complaint=c)
