# ao.py
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from extensions import db
from models import Complaint, ComplaintHistory
import os, uuid

ao = Blueprint('ao', __name__, template_folder='templates/ao')


# ========================================================
# AO DASHBOARD
# ========================================================
@ao.route('/dashboard')
@login_required
def ao_dashboard():

    if current_user.role != 'ao':
        flash('Access denied', 'danger')
        return redirect('/')

    complaints = Complaint.query.filter_by(
        assigned_to='ao'
    ).order_by(Complaint.created_at.desc()).all()

    return render_template('ao/dashboard.html', complaints=complaints)


# ========================================================
# RESPOND (Auto-Resolve if AFTER_ files detected)
# ========================================================
@ao.route('/respond/<int:complaint_id>', methods=['GET', 'POST'])
@login_required
def respond(complaint_id):

    if current_user.role != 'ao':
        flash("Access denied", "danger")
        return redirect('/')

    c = Complaint.query.get_or_404(complaint_id)

    # 🚫 Already resolved
    if c.status == "Resolved":
        flash("This complaint is already resolved.", "info")
        return redirect(url_for('ao.ao_dashboard'))

    if request.method == "POST":

        response_text = request.form.get("response")
        uploaded_files = request.files.getlist("attachments")

        if not response_text:
            flash("Response cannot be empty.", "danger")
            return redirect(url_for('ao.respond', complaint_id=c.id))

        # Save files
        upload_dir = current_app.config.get("UPLOAD_FOLDER", "uploads")
        os.makedirs(upload_dir, exist_ok=True)

        saved_files = []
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

        # AUTO RESOLVE CHECK → if any AFTER_ file exists
        if any("AFTER_" in n for n in saved_files):
            c.status = "Resolved"
        else:
            c.status = "In Progress"

        c.response = response_text
        c.response_by = current_user.name

        # History
        history = ComplaintHistory(
            complaint_id=c.id,
            action="Responded by AO",
            message=response_text,
            performed_by=current_user.name
        )
        db.session.add(history)
        db.session.add(c)
        db.session.commit()

        flash("Response submitted successfully!", "success")
        return redirect(url_for('ao.ao_dashboard'))

    return render_template("ao/respond.html", complaint=c)


# ========================================================
# FINAL RESOLVE (manual button)
# ========================================================
@ao.route('/resolve/<int:complaint_id>', methods=['GET', 'POST'])
@login_required
def resolve_complaint(complaint_id):

    if current_user.role != 'ao':
        flash("Access denied", "danger")
        return redirect('/')

    c = Complaint.query.get_or_404(complaint_id)

    # 🚫 Block if already resolved
    if c.status == "Resolved":
        flash("Already resolved!", "info")
        return redirect(url_for('ao.ao_dashboard'))

    if request.method == "POST":

        upload_dir = current_app.config.get("UPLOAD_FOLDER", "uploads")
        os.makedirs(upload_dir, exist_ok=True)

        uploaded_files = request.files.getlist("attachments")
        saved_files = []

        # Save AFTER_ proof files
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

        # History
        history = ComplaintHistory(
            complaint_id=c.id,
            action="Resolved by AO",
            message="Final resolution proof uploaded",
            performed_by=current_user.name
        )
        db.session.add(history)
        db.session.add(c)
        db.session.commit()

        flash("Complaint marked as Resolved!", "success")
        return redirect(url_for('ao.ao_dashboard'))

    return render_template("ao/resolve.html", complaint=c)
