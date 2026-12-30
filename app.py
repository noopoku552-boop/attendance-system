import os
from datetime import date, datetime
from functools import wraps

from flask import Flask, render_template, redirect, url_for, request, flash, send_file, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf import FlaskForm
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import or_
from wtforms import StringField, PasswordField, SelectField, DateField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from io import BytesIO

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-key-before-deployment")
app.config["SQLALCHEMY_DATABASE_URL"] = os.environ.get("DATABASE_URL", "sqlite:///" + os.path.join(app.instance_path,"school.db").replace("postgres://","postgresql://", 1))
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
csrf = CSRFProtect(app)
os.makedirs(app.instance_path, exist_ok=True)

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "warning"


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="teacher")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    admission_no = db.Column(db.String(40), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    class_name = db.Column(db.String(60), nullable=False)
    guardian_contact = db.Column(db.String(40), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=False)
    attendance_date = db.Column(db.Date, nullable=False, default=date.today)
    status = db.Column(db.String(20), nullable=False)
    recorded_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    student = db.relationship("Student", backref="attendance")
    __table_args__ = (db.UniqueConstraint("student_id", "attendance_date", name="unique_student_day"),)


class Resource(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text, default="")
    quantity = db.Column(db.Integer, nullable=False, default=0)
    minimum_quantity = db.Column(db.Integer, nullable=False, default=5)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


class LoginForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(max=80)])
    password = PasswordField("Password", validators=[DataRequired()])


class StudentForm(FlaskForm):
    admission_no = StringField("Admission number", validators=[DataRequired(), Length(max=40)])
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=120)])
    class_name = StringField("Class", validators=[DataRequired(), Length(max=60)])
    guardian_contact = StringField("Guardian contact (optional)", validators=[Optional(), Length(max=40)])


class ResourceForm(FlaskForm):
    title = StringField("Resource name", validators=[DataRequired(), Length(max=140)])
    description = TextAreaField("Description", validators=[Optional()])
    quantity = StringField("Quantity", validators=[DataRequired()])
    minimum_quantity = StringField("Low-stock warning level", validators=[DataRequired()])


@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data.strip()).first()
        if user and user.check_password(form.password.data):
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "danger")
    return render_template("login.html", form=form)


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have signed out.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    today = date.today()
    return render_template(
        "dashboard.html",
        student_count=Student.query.count(),
        attendance_today=Attendance.query.filter_by(attendance_date=today).count(),
        low_stock=Resource.query.filter(Resource.quantity <= Resource.minimum_quantity).count(),
        recent_students=Student.query.order_by(Student.created_at.desc()).limit(5).all(),
        today=today
    )


@app.route("/students")
@login_required
def students():
    q = request.args.get("q", "").strip()
    query = Student.query
    if q:
        query = query.filter(
            or_(Student.full_name.ilike(f"%{q}%"),
                   Student.admission_no.ilike(f"%{q}%"),
                   Student.class_name.ilike(f"%{q}%"))
        )
    return render_template("students.html", students=query.order_by(Student.full_name).all(), q=q)


@app.route("/students/add", methods=["GET", "POST"])
@roles_required("admin", "teacher")
def add_student():
    form = StudentForm()
    if form.validate_on_submit():
        admission_no = form.admission_no.data.strip()
        if Student.query.filter_by(admission_no=admission_no).first():
            flash("That admission number is already in use.", "danger")
        else:
            student = Student(
                admission_no=admission_no,
                full_name=form.full_name.data.strip(),
                class_name=form.class_name.data.strip(),
                guardian_contact=form.guardian_contact.data.strip()
            )
            db.session.add(student)
            db.session.commit()
            flash("Student added successfully.", "success")
            return redirect(url_for("students"))
    return render_template("student_form.html", form=form, heading="Add student")


@app.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
@roles_required("admin", "teacher")
def edit_student(student_id):
    student = db.get_or_404(Student, student_id)
    form = StudentForm(obj=student)
    if form.validate_on_submit():
        duplicate = Student.query.filter_by(admission_no=form.admission_no.data.strip()).first()
        if duplicate and duplicate.id != student.id:
            flash("That admission number is already in use.", "danger")
        else:
            student.admission_no = form.admission_no.data.strip()
            student.full_name = form.full_name.data.strip()
            student.class_name = form.class_name.data.strip()
            student.guardian_contact = form.guardian_contact.data.strip()
            db.session.commit()
            flash("Student details updated.", "success")
            return redirect(url_for("students"))
    return render_template("student_form.html", form=form, heading="Edit student")


@app.route("/students/<int:student_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_student(student_id):
    student = db.get_or_404(Student, student_id)
    Attendance.query.filter_by(student_id=student.id).delete()
    db.session.delete(student)
    db.session.commit()
    flash("Student record deleted.", "success")
    return redirect(url_for("students"))


@app.route("/attendance", methods=["GET", "POST"])
@roles_required("admin", "teacher")
def attendance():
    selected_date = request.args.get("day", date.today().isoformat())
    try:
        day = date.fromisoformat(selected_date)
    except ValueError:
        day = date.today()
    all_students = Student.query.order_by(Student.class_name, Student.full_name).all()

    if request.method == "POST":
        try:
            day = date.fromisoformat(request.form.get("attendance_date", date.today().isoformat()))
        except ValueError:
            flash("Please choose a valid date.", "danger")
            return redirect(url_for("attendance"))
        for student in all_students:
            status = request.form.get(f"status_{student.id}")
            if status not in ("Present", "Absent", "Late"):
                continue
            record = Attendance.query.filter_by(student_id=student.id, attendance_date=day).first()
            if record:
                record.status = status
                record.recorded_by = current_user.id
            else:
                db.session.add(Attendance(student_id=student.id, attendance_date=day,
                                          status=status, recorded_by=current_user.id))
        db.session.commit()
        flash("Attendance saved.", "success")
        return redirect(url_for("attendance", day=day.isoformat()))

    records = {a.student_id: a.status for a in Attendance.query.filter_by(attendance_date=day).all()}
    return render_template("attendance.html", students=all_students, records=records, day=day)


@app.route("/attendance/report")
@roles_required("admin", "teacher")
def attendance_report():
    records = Attendance.query.join(Student).order_by(Attendance.attendance_date.desc()).limit(300).all()
    return render_template("attendance_report.html", records=records)


@app.route("/attendance/pdf")
@roles_required("admin", "teacher")
def attendance_pdf():
    day_text = request.args.get("day", date.today().isoformat())
    try:
        day = date.fromisoformat(day_text)
    except ValueError:
        day = date.today()
    records = Attendance.query.join(Student).filter(Attendance.attendance_date == day).order_by(Student.full_name).all()
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 55
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(45, y, "School Attendance Report")
    y -= 28
    pdf.setFont("Helvetica", 10)
    pdf.drawString(45, y, f"Date: {day.isoformat()}")
    y -= 28
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(45, y, "Admission No.")
    pdf.drawString(170, y, "Student")
    pdf.drawString(410, y, "Status")
    y -= 18
    pdf.setFont("Helvetica", 9)
    for record in records:
        if y < 55:
            pdf.showPage()
            y = height - 55
            pdf.setFont("Helvetica", 9)
        pdf.drawString(45, y, record.student.admission_no[:18])
        pdf.drawString(170, y, record.student.full_name[:38])
        pdf.drawString(410, y, record.status)
        y -= 16
    pdf.save()
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name=f"attendance-{day.isoformat()}.pdf",
                     mimetype="application/pdf")


@app.route("/resources")
@login_required
def resources():
    items = Resource.query.order_by(Resource.title).all()
    return render_template("resources.html", resources=items)


@app.route("/resources/add", methods=["GET", "POST"])
@roles_required("admin", "teacher")
def add_resource():
    form = ResourceForm()
    if form.validate_on_submit():
        try:
            quantity = int(form.quantity.data)
            minimum = int(form.minimum_quantity.data)
            if quantity < 0 or minimum < 0:
                raise ValueError()
        except ValueError:
            flash("Quantity values must be whole numbers of zero or more.", "danger")
            return render_template("resource_form.html", form=form)
        db.session.add(Resource(title=form.title.data.strip(), description=form.description.data,
                                quantity=quantity, minimum_quantity=minimum))
        db.session.commit()
        flash("Resource added.", "success")
        return redirect(url_for("resources"))
    return render_template("resource_form.html", form=form)


@app.route("/resources/<int:resource_id>/update", methods=["POST"])
@roles_required("admin", "teacher")
def update_resource(resource_id):
    item = db.get_or_404(Resource, resource_id)
    try:
        quantity = int(request.form.get("quantity", ""))
        if quantity < 0:
            raise ValueError()
    except ValueError:
        flash("Enter a valid quantity.", "danger")
    else:
        item.quantity = quantity
        db.session.commit()
        flash("Resource quantity updated.", "success")
    return redirect(url_for("resources"))


@app.route("/admin/users", methods=["GET", "POST"])
@roles_required("admin")
def manage_users():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        if not username or len(password) < 10 or role not in ("admin", "teacher"):
            flash("Enter a username, a password of at least 10 characters, and a valid role.", "danger")
        elif User.query.filter_by(username=username).first():
            flash("That username already exists.", "danger")
        else:
            user = User(username=username, role=role)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash("Account created.", "success")
        return redirect(url_for("manage_users"))
    return render_template("users.html", users=User.query.order_by(User.username).all())


@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, message="You do not have permission to view this page."), 403


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="The page or record was not found."), 404


def initialize_database():
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username="admin").first():
            admin = User(username="admin", role="admin")
            admin.set_password(os.environ.get("ADMIN_PASSWORD", "ChangeMe123!"))
            db.session.add(admin)
            db.session.commit()
            print("Created first admin account: username=admin. Change the default password immediately.")

initialize_database()
if __name__ == "__main__":
    initialize_database()
    app.run(debug=True)

