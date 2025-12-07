# hod.py
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from extensions import db
from models import User, Complaint, ComplaintHistory
import os, uuid

hod = Blueprint('hod', __name__, template_folder='templates/hod')


# ---------------------------------------------------------
# DECLINE STUDENT
# ---------------------------------------------------------
@hod.route('/decline_student/<int:student_id>')
@login_required
def decline_student(student_id):
    if current_user.role != 'hod':
        flash("Access denied", "danger")
        return redirect('/')

    student = User.query.get_or_404(student_id)

    if student.role != 'student':
        flash("Invalid action.", "warning")
        return redirect(url_for('hod.hod_dashboard'))

    db.session.delete(student)
    db.session.commit()
    flash(f"Student '{student.name}' declined and removed.", "success")
    return redirect(url_for('hod.hod_dashboard'))


# ---------------------------------------------------------
# HOD DASHBOARD
# ---------------------------------------------------------
@hod.route('/dashboard')
@login_required
def hod_dashboard():

    if current_user.role != "hod":
        flash("Access denied", "danger")
        return redirect('/')

    complaints = Complaint.query.filter_by(
        assigned_to='hod',
        department=current_user.department
    ).order_by(Complaint.created_at.desc()).all()

    pending_students = User.query.filter_by(
        role='student',
        department=current_user.department,
        approved=False
    ).order_by(User.created_at.desc()).all()

    approved_students = User.query.filter_by(
        role='student',
        department=current_user.department,
        approved=True
    ).order_by(User.created_at.desc()).all()

    return render_template(
        'hod/dashboard.html',
        complaints=complaints,
        pending_students=pending_students,
        approved_students=approved_students
    )


# ---------------------------------------------------------
# APPROVE STUDENT
# ---------------------------------------------------------
@hod.route('/approve_student/<int:student_id>')
@login_required
def approve_student(student_id):

    if current_user.role != "hod":
        flash("Access denied", "danger")
        return redirect('/')

    student = User.query.get_or_404(student_id)
    student.approved = True
    db.session.commit()

    flash(f"Student '{student.name}' approved!", "success")
    return redirect(url_for('hod.hod_dashboard'))


# ---------------------------------------------------------
# RESPOND (AUTO-RESOLVE LOGIC APPLIED)
# ---------------------------------------------------------
@hod.route('/respond/<int:complaint_id>', methods=['GET', 'POST'])
@login_required
def respond(complaint_id):

    if current_user.role != 'hod':
        flash("Access denied", "danger")
        return redirect('/')

    complaint = Complaint.query.get_or_404(complaint_id)

    # 🚫 Already resolved → cannot respond again
    if complaint.status == "Resolved":
        flash("This complaint is already resolved.", "info")
        return redirect(url_for('hod.hod_dashboard'))

    if request.method == "POST":

        response_text = request.form.get("response")
        uploaded_files = request.files.getlist("attachments")

        if not response_text:
            flash("Response cannot be empty!", "danger")
            return redirect(url_for('hod.respond', complaint_id=complaint_id))

        upload_dir = current_app.config.get("UPLOAD_FOLDER", "uploads")
        os.makedirs(upload_dir, exist_ok=True)

        saved_files = []

        for f in uploaded_files:
            if f and f.filename:
                ext = os.path.splitext(f.filename)[1]
                new_name = f"{uuid.uuid4().hex}{ext}"
                f.save(os.path.join(upload_dir, new_name))
                saved_files.append(new_name)

        if saved_files:
            existing = complaint.attachment.split(",") if complaint.attachment else []
            complaint.attachment = ",".join(existing + saved_files)

        # -------------------------------
        # AUTO RESOLVE CHECK
        # If AFTER_ file found → mark resolved
        # -------------------------------
        if any("AFTER_" in fname for fname in saved_files):
            complaint.status = "Resolved"
        else:
            complaint.status = "In Progress"

        complaint.response = response_text
        complaint.response_by = current_user.name

        # History
        history = ComplaintHistory(
            complaint_id=complaint.id,
            action="Responded by HOD",
            message=response_text,
            performed_by=current_user.name
        )
        db.session.add(history)

        db.session.commit()

        flash("Response submitted successfully!", "success")
        return redirect(url_for('hod.hod_dashboard'))

    return render_template("hod/respond.html", complaint=complaint)


# ---------------------------------------------------------
# RESOLVE PAGE (ONLY IF NOT ALREADY RESOLVED)
# ---------------------------------------------------------
@hod.route('/resolve/<int:complaint_id>', methods=['GET', 'POST'])
@login_required
def resolve_complaint(complaint_id):

    if current_user.role != 'hod':
        flash("Access denied", "danger")
        return redirect('/')

    complaint = Complaint.query.get_or_404(complaint_id)

    # 🚫 If already resolved → block page
    if complaint.status == "Resolved":
        flash("Complaint already resolved.", "info")
        return redirect(url_for('hod.hod_dashboard'))

    if request.method == "POST":

        uploaded_files = request.files.getlist("final_files")
        upload_dir = current_app.config.get("UPLOAD_FOLDER", "uploads")
        os.makedirs(upload_dir, exist_ok=True)

        saved_files = []

        for f in uploaded_files:
            if f and f.filename:
                ext = os.path.splitext(f.filename)[1]
                fname = f"RESOLVED_{uuid.uuid4().hex}{ext}"
                f.save(os.path.join(upload_dir, fname))
                saved_files.append(fname)

        if saved_files:
            existing = complaint.attachment.split(",") if complaint.attachment else []
            complaint.attachment = ",".join(existing + saved_files)

        complaint.status = "Resolved"

        # History
        history = ComplaintHistory(
            complaint_id=complaint.id,
            action="Marked Resolved by HOD",
            message="Final proof uploaded",
            performed_by=current_user.name
        )

        db.session.add(history)
        db.session.commit()

        flash("Complaint marked as Resolved!", "success")
        return redirect(url_for('hod.hod_dashboard'))

    return render_template("hod/resolve.html", complaint=complaint)
