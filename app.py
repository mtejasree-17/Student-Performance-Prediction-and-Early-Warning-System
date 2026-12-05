
from flask import Flask, request, session, render_template, redirect, url_for
import sqlite3
import csv
import re
from html import escape
from werkzeug.security import generate_password_hash, check_password_hash

from prediction import predict_performance
from risk_detection import detect_risk, generate_notification

app = Flask(__name__)
app.secret_key = "student_performance_secret_key"
DATABASE = "student_performance.db"


# ---------------- DATABASE ----------------

def get_db():
    connection = sqlite3.connect(DATABASE, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 15000")
    return connection


def create_database():
    connection = get_db()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                risk_status TEXT NOT NULL,
                predicted_marks REAL NOT NULL,
                attendance REAL NOT NULL,
                message TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS student_risk (
                student_id TEXT PRIMARY KEY,
                risk_status TEXT NOT NULL,
                predicted_marks REAL NOT NULL,
                attendance REAL NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.commit()

    finally:
        connection.close()


# ---------------- ACCESS CONTROL ----------------

def check_login():
    if "user_id" not in session:
        return redirect(url_for("login_page"))

    return None


def check_mentor_faculty():
    if "user_id" not in session:
        return redirect(url_for("login_page"))

    if session.get("role") not in ("mentor", "faculty"):
        return (
            "<h2>Access Denied</h2>"
            "<p>Only mentors and faculty can predict student performance.</p>"
            "<a href='/dashboard'>Back to Dashboard</a>"
        ), 403

    return None


# ---------------- REGISTRATION ----------------

@app.route("/")
def home():
    return render_template("register.html")


@app.route("/register", methods=["POST"])
def register():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "").strip().lower()

    if not username or not password:
        return "Username and password are required.", 400

    if role not in ("student", "mentor", "faculty"):
        return "Please select a valid role.", 400

    connection = get_db()

    try:
        connection.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            (username, generate_password_hash(password), role)
        )

        connection.commit()

    except sqlite3.IntegrityError:
        return render_template(
            "registration_result.html",
            status="error"
        ), 409

    finally:
        connection.close()

    return render_template(
        "registration_result.html",
        status="success"
    )


# ---------------- LOGIN ----------------

@app.route("/login", methods=["GET", "POST"])
def login_page():

    if request.method == "GET":
        return render_template("login.html")

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    connection = get_db()

    try:
        user = connection.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()

    finally:
        connection.close()

    if user and check_password_hash(user["password"], password):

        session.clear()

        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["role"] = user["role"]

        return redirect(url_for("dashboard"))

    # Display the designed login failure page
    return render_template("login_failed.html"), 401

# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
def dashboard():

    login_error = check_login()

    if login_error:
        return login_error

    username = escape(session.get("username", ""))
    role = session.get("role", "")

    # Student dashboard: only internal marks and attendance
    if role == "student":

        student = None

        try:
            with open(
                "students.csv",
                "r",
                newline="",
                encoding="utf-8-sig"
            ) as file:

                reader = csv.DictReader(file)

                for row in reader:

                    row = {
                        str(key).strip(): str(value or "").strip()
                        for key, value in row.items()
                        if key is not None
                    }

                    student_id = (
                        row.get("student_Reg.no")
                        or row.get("student_id")
                        or ""
                    )

                    if student_id == session.get("username"):
                        student = row
                        break

        except FileNotFoundError:
            return "Error: students.csv was not found.", 500

        if student is None:
            return "Your student details were not found in the dataset.", 404

        try:
            internal1 = float(student["internal1"])
            internal2 = float(student["internal2"])
            attendance = float(student["attendance"])

        except (KeyError, ValueError):
            return "Your academic details contain invalid values.", 400

        return render_template(
            "student_dashboard.html",
            username=username,
            student_id=session.get("username"),
            internal1=internal1,
            internal2=internal2,
            attendance=attendance
        )

    # Mentor and faculty dashboard
    elif role in ["mentor", "faculty"]:

        return render_template(
            "mentor_dashboard.html",
            username=username,
            role=role
        )

    else:
        return "Unauthorized Access", 403
# ---------------- HOME PAGE ----------------

@app.route("/home")
def portal_home():

    login_error = check_login()

    if login_error:
        return login_error

    return render_template(
        "home.html",
        username=escape(session.get("username", "")),
        role=session.get("role", "")
    )

# ---------------- FETCH STUDENT DETAILS ----------------

@app.route("/student-details")
def student_details():

    access_error = check_mentor_faculty()

    if access_error:
        return access_error

    reg_no = request.args.get("reg_no", "").strip()

    if not reg_no:
        return {"error": "Enter a registration number."}, 400

    try:
        with open(
            "students.csv",
            "r",
            newline="",
            encoding="utf-8-sig"
        ) as file:

            reader = csv.DictReader(file)

            for row in reader:

                row = {
                    str(key).strip(): str(value or "").strip()
                    for key, value in row.items()
                    if key is not None
                }

                student_id = (
                    row.get("student_Reg.no")
                    or row.get("student_id")
                    or ""
                )

                if student_id == reg_no:

                    try:
                        attendance = float(row["attendance"])
                        internal1 = float(row["internal1"])
                        internal2 = float(row["internal2"])
                        assignment = float(row["assignment"])

                    except (KeyError, ValueError):
                        return {
                            "error": "This student's marks are invalid."
                        }, 400

                    if not (
                        0 <= attendance <= 100
                        and 0 <= internal1 <= 25
                        and 0 <= internal2 <= 25
                        and 0 <= assignment <= 10
                    ):
                        return {
                            "error": "This student's marks are outside the valid range."
                        }, 400

                    return {
                        "student_id": student_id,
                        "attendance": attendance,
                        "internal1": internal1,
                        "internal2": internal2,
                        "assignment": assignment
                    }

    except FileNotFoundError:
        return {"error": "students.csv was not found."}, 500

    return {"error": "Registration number not found."}, 404


# ---------------- PREDICTION PAGE ----------------

@app.route("/prediction")
def prediction_page():

    access_error = check_mentor_faculty()

    if access_error:
        return access_error

    students = []

    try:
        with open(
            "students.csv",
            "r",
            newline="",
            encoding="utf-8-sig"
        ) as file:

            reader = csv.DictReader(file)

            for row in reader:

                row = {
                    str(key).strip(): str(value or "").strip()
                    for key, value in row.items()
                    if key is not None
                }

                student_id = (
                    row.get("student_Reg.no")
                    or row.get("student_id")
                    or ""
                )

                if not student_id:
                    continue

                try:
                    attendance = float(row["attendance"])
                    internal1 = float(row["internal1"])
                    internal2 = float(row["internal2"])
                    assignment = float(row["assignment"])

                except (KeyError, ValueError):
                    continue

                if not (
                    0 <= attendance <= 100
                    and 0 <= internal1 <= 25
                    and 0 <= internal2 <= 25
                    and 0 <= assignment <= 10
                ):
                    continue

                students.append({
                    "student_id": student_id,
                    "attendance": attendance,
                    "internal1": internal1,
                    "internal2": internal2,
                    "assignment": assignment
                })

    except FileNotFoundError:
        return "Error: students.csv was not found in your project folder.", 500

    return render_template(
        "prediction.html",
        students=students
    )


# ---------------- PREDICT PERFORMANCE ----------------

@app.route("/predict", methods=["POST"])
def predict():

    access_error = check_mentor_faculty()

    if access_error:
        return access_error

    student_id = request.form.get("student_id", "").strip()

    if not student_id:
        return "Please enter a student registration number.", 400

    student = None

    try:
        with open(
            "students.csv",
            "r",
            newline="",
            encoding="utf-8-sig"
        ) as file:

            reader = csv.DictReader(file)

            for row in reader:

                row = {
                    str(key).strip(): str(value or "").strip()
                    for key, value in row.items()
                    if key is not None
                }

                csv_id = (
                    row.get("student_Reg.no")
                    or row.get("student_id")
                    or ""
                )

                if csv_id == student_id:
                    student = row
                    break

    except FileNotFoundError:
        return "Error: students.csv was not found.", 500

    if student is None:
        return "Registration number not found in students.csv.", 404

    try:
        attendance = float(student["attendance"])
        internal1 = float(student["internal1"])
        internal2 = float(student["internal2"])
        assignment = float(student["assignment"])

    except (KeyError, ValueError):
        return "The selected student's marks are invalid.", 400

    if not (
        0 <= attendance <= 100
        and 0 <= internal1 <= 25
        and 0 <= internal2 <= 25
        and 0 <= assignment <= 10
    ):
        return "The student's marks are outside the valid ranges.", 400

    # Predict student performance
    try:
        predicted_marks, performance_category = predict_performance(
            attendance,
            internal1,
            internal2,
            assignment
        )

        predicted_marks = max(
            0.0,
            min(100.0, float(predicted_marks))
        )

    except Exception:
        app.logger.exception("Prediction failed")

        return (
            "Prediction failed. Check prediction.py and the trained model.",
            500
        )

    # Detect risk and generate notification
    risk_status = detect_risk(predicted_marks, attendance)

    notification = generate_notification(
        student_id,
        risk_status
    )

    # Save or update latest risk status
    connection = get_db()

    try:
        connection.execute("""
            INSERT INTO student_risk (
                student_id,
                risk_status,
                predicted_marks,
                attendance,
                updated_at
            )
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)

            ON CONFLICT(student_id) DO UPDATE SET
                risk_status = excluded.risk_status,
                predicted_marks = excluded.predicted_marks,
                attendance = excluded.attendance,
                updated_at = CURRENT_TIMESTAMP
        """, (
            student_id,
            risk_status,
            predicted_marks,
            attendance
        ))

        connection.commit()

    finally:
        connection.close()

    # Save alerts for medium-risk and high-risk students
    connection = get_db()

    try:
        if risk_status in ("Medium Risk", "High Risk"):

            connection.execute("""
                INSERT INTO alerts (
                    student_id,
                    risk_status,
                    predicted_marks,
                    attendance,
                    message
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                student_id,
                risk_status,
                predicted_marks,
                attendance,
                notification
            ))

            connection.commit()

            alert_message = "Alert saved for mentor/faculty review."

        else:
            alert_message = "No risk alert is required."

    finally:
        connection.close()

    # Display prediction results
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Prediction Result</title>

        <meta name="viewport" content="width=device-width, initial-scale=1">

        <style>
            body {{
                font-family: Arial, sans-serif;
                text-align: center;
                background: #f5f3ff;
                padding: 25px;
            }}

            .result {{
                max-width: 550px;
                margin: 20px auto;
                padding: 25px;
                background: white;
                border: 2px solid #7c3aed;
                border-radius: 12px;
            }}

            h1, .percentage {{
                color: #5b21b6;
            }}

            .percentage {{
                font-size: 32px;
                font-weight: bold;
            }}

            .risk {{
                font-size: 23px;
                font-weight: bold;
            }}

            a {{
                color: #6d28d9;
            }}
        </style>
    </head>

    <body>

        <div class="result">

            <h1>Student Performance Prediction</h1>

            <p><b>Registration Number:</b> {escape(student_id)}</p>
            <p><b>Attendance:</b> {attendance:.1f}%</p>
            <p><b>Internal 1:</b> {internal1:.1f}/25</p>
            <p><b>Internal 2:</b> {internal2:.1f}/25</p>
            <p><b>Assignment:</b> {assignment:.1f}/10</p>

            <p>Predicted Performance</p>

            <p class="percentage">
                {predicted_marks:.2f}%
            </p>

            <p>
                <b>Performance Category:</b>
                {escape(str(performance_category))}
            </p>

            <p><b>Risk Status:</b></p>

            <p class="risk">
                {escape(risk_status)}
            </p>

            <p>
                <b>Notification:</b>
                {escape(notification)}
            </p>

            <p>
                <b>Alert Status:</b>
                {escape(alert_message)}
            </p>

            <br>

            <a href="/prediction">Predict Another Student</a><br><br>
            
        </div>

    </body>
    </html>
    """


# ---------------- ANALYTICS DASHBOARD ----------------

@app.route("/analytics")
def analytics():

    access_error = check_mentor_faculty()

    if access_error:
        return access_error

    connection = get_db()

    try:
        # Count latest risk status of each student
        risk_rows = connection.execute("""
            SELECT risk_status, COUNT(*) AS total
            FROM student_risk
            GROUP BY risk_status
        """).fetchall()

        # Get latest saved alert for each student
        alerts = connection.execute("""
            SELECT student_id, risk_status, predicted_marks,
                   attendance, message
            FROM alerts AS a
            WHERE id = (
                SELECT MAX(id)
                FROM alerts
                WHERE student_id = a.student_id
            )
            ORDER BY id DESC
        """).fetchall()

    finally:
        connection.close()

    high_risk = 0
    medium_risk = 0
    low_risk = 0

    for row in risk_rows:

        if row["risk_status"] == "High Risk":
            high_risk = row["total"]

        elif row["risk_status"] == "Medium Risk":
            medium_risk = row["total"]

        elif row["risk_status"] == "Low Risk":
            low_risk = row["total"]

    # Read student count and average marks
    total_students = 0
    average_marks = None

    try:
        import pandas as pd

        data = pd.read_csv("students.csv")
        data.columns = data.columns.str.strip()

        id_column = (
            "student_Reg.no"
            if "student_Reg.no" in data.columns
            else "student_id"
        )

        if id_column in data.columns:
            total_students = data[id_column].dropna().nunique()

        if "final_marks" in data.columns:

            marks = pd.to_numeric(
                data["final_marks"],
                errors="coerce"
            ).dropna()

            if not marks.empty:
                average_marks = round(
                    float(marks.mean()),
                    2
                )

    except (FileNotFoundError, ValueError, KeyError):
        app.logger.exception(
            "Unable to read student statistics."
        )

    return render_template(
        "analytics.html",
        total_students=total_students,
        average_marks=average_marks,
        high_risk=high_risk,
        medium_risk=medium_risk,
        low_risk=low_risk,
        alerts=alerts
    )


# ---------------- VIEW STUDENTS BY RISK STATUS ----------------

@app.route("/risk-students/<risk_status>")
def risk_students(risk_status):

    access_error = check_mentor_faculty()

    if access_error:
        return access_error

    allowed_statuses = [
        "Low Risk",
        "Medium Risk",
        "High Risk"
    ]

    if risk_status not in allowed_statuses:
        return "Invalid risk status.", 400

    connection = get_db()

    try:
        students = connection.execute("""
            SELECT student_id, risk_status,
                   predicted_marks, attendance, updated_at
            FROM student_risk
            WHERE risk_status = ?
            ORDER BY student_id
        """, (risk_status,)).fetchall()

    finally:
        connection.close()

    return render_template(
        "risk_students.html",
        students=students,
        risk_status=risk_status
    )


# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login_page"))

#----------------Forgot password---------------
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not username or not new_password or not confirm_password:
            return render_template(
                "forgot_password.html",
                message="Please fill all the fields."
            )

        if new_password != confirm_password:
            return render_template(
                "forgot_password.html",
                message="Passwords do not match."
            )

        if not re.fullmatch(
            r'(?=.*[A-Za-z])(?=.*[0-9])[A-Za-z0-9]{8,}',
            new_password
        ):
            return render_template(
                "forgot_password.html",
                message="Password must contain at least 8 characters with alphabets and numbers."
            )

        connection = sqlite3.connect("student_performance.db")

        try:
            cursor = connection.cursor()

            cursor.execute(
                "SELECT id FROM users WHERE username = ?",
                (username,)
            )

            user = cursor.fetchone()

            if user is None:
                return render_template(
                    "forgot_password.html",
                    message="Username not found."
                )

            hashed_password = generate_password_hash(new_password)

            cursor.execute(
                "UPDATE users SET password = ? WHERE username = ?",
                (hashed_password, username)
            )

            connection.commit()

            return render_template(
                "forgot_password.html",
                message="Password reset successful! Please login with your new password.",
                success=True
            )

        finally:
            connection.close()

    return render_template("forgot_password.html")


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":
    create_database()
    app.run(debug=True)
