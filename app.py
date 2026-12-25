import os
import sqlite3
import time
import uuid
from datetime import date, datetime, timedelta
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "gym.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    conn = get_db()
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        conn.executescript(f.read())

    gym = conn.execute("SELECT * FROM Gym LIMIT 1").fetchone()
    if gym is None:
        conn.execute(
            "INSERT INTO Gym (name, capacity, currentHeadcount) VALUES (?, ?, ?)",
            ("ADU Smart Gym", 50, 0),
        )

    trainer = conn.execute("SELECT * FROM AITrainer LIMIT 1").fetchone()
    if trainer is None:
        conn.execute(
            "INSERT INTO AITrainer (algorithmVersion, analysisFrequency) VALUES (?, ?)",
            ("v1.2-rule-engine", 14),
        )

    eq_count = conn.execute("SELECT COUNT(*) AS cnt FROM Equipment").fetchone()["cnt"]
    if eq_count == 0:
        default_equipment = [
            (1, "Bench Press Rack", "Available"),
            (1, "Squat Rack", "Available"),
            (1, "Pull-Up Bar", "Available"),
            (1, "Cable Machine", "Available"),
            (1, "Dumbbell Set", "Available"),
            (1, "Leg Press Machine", "Available"),
            (1, "Treadmill", "Available"),
        ]
        conn.executemany(
            "INSERT INTO Equipment (gymID, name, status) VALUES (?, ?, ?)",
            default_equipment,
        )

    conn.commit()
    conn.close()


def calculate_membership_state(start_date_str, total_duration):
    start = date.fromisoformat(start_date_str)
    elapsed_days = (date.today() - start).days
    remaining = max(0, total_duration - elapsed_days)
    status = "Active" if remaining > 0 else "Expired"
    return remaining, status


def evaluate_ai_routine(fitness_goal, measurement):
    """
    Agentic rule engine mapping fitnessGoal and latest BodyMeasurement
    to a personalized splitType, daysPerWeek, and exercise list.
    """
    shoulder = float(measurement["shoulderCircumference"])
    waist = float(measurement["waistCircumference"])
    chest = float(measurement["chestCircumference"])
    arm = float(measurement["armCircumference"])
    ratio = shoulder / waist if waist > 0 else 1.3

    if fitness_goal == "Hypertrophy":
        if ratio < 1.35 or chest < 102 or arm < 38:
            split_type = "PPL"
            days_per_week = 6
            exercises = [
                ("Flat Barbell Bench Press", 4, "Chest", "Bench Press Rack"),
                ("Weighted Pull-Up", 4, "Back", "Pull-Up Bar"),
                ("Barbell Back Squat", 4, "Quads", "Squat Rack"),
                ("Lateral Raise", 4, "Shoulders", "Dumbbell Set"),
                ("Cable Tricep Pushdown", 3, "Triceps", "Cable Machine"),
            ]
        else:
            split_type = "Torso-Limbs"
            days_per_week = 4
            exercises = [
                ("Incline Dumbbell Press", 4, "Chest", "Dumbbell Set"),
                ("Pull-Up", 4, "Back", "Pull-Up Bar"),
                ("Leg Press", 4, "Quads", "Leg Press Machine"),
                ("Cable Curl", 3, "Biceps", "Cable Machine"),
            ]
    elif fitness_goal == "Strength":
        split_type = "Upper-Lower"
        days_per_week = 4
        exercises = [
            ("Barbell Bench Press", 5, "Chest", "Bench Press Rack"),
            ("Barbell Squat", 5, "Quads", "Squat Rack"),
            ("Weighted Pull-Up", 4, "Back", "Pull-Up Bar"),
            ("Overhead Dumbbell Press", 4, "Shoulders", "Dumbbell Set"),
        ]
    elif fitness_goal == "Fat Loss":
        split_type = "Upper-Lower + Cardio"
        days_per_week = 5
        exercises = [
            ("Incline Treadmill Walk", 1, "Cardio", "Treadmill"),
            ("Dumbbell Goblet Squat", 3, "Legs", "Dumbbell Set"),
            ("Cable Row", 3, "Back", "Cable Machine"),
            ("Push-Up / Bench Press", 3, "Chest", "Bench Press Rack"),
        ]
    else:
        split_type = "Full Body"
        days_per_week = 3
        exercises = [
            ("Barbell Bench Press", 3, "Chest", "Bench Press Rack"),
            ("Leg Press", 3, "Quads", "Leg Press Machine"),
            ("Cable Pulldown", 3, "Back", "Cable Machine"),
            ("Dumbbell Shoulder Press", 3, "Shoulders", "Dumbbell Set"),
        ]

    return split_type, days_per_week, exercises


@app.route("/")
def index():
    return render_template("index.html")


# ---------------- SPRINT 1 ENDPOINTS (US-1, US-2, US-3) ----------------

@app.route("/api/gym", methods=["GET"])
def get_gym():
    conn = get_db()
    gym = conn.execute("SELECT * FROM Gym LIMIT 1").fetchone()
    conn.close()
    return jsonify(dict(gym))


@app.route("/api/gym/capacity", methods=["POST"])
def update_capacity():
    data = request.get_json() or {}
    try:
        new_cap = int(data.get("capacity", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid capacity value."}), 400

    if new_cap < 1:
        return jsonify({"error": "Capacity must be at least 1."}), 400

    conn = get_db()
    conn.execute("UPDATE Gym SET capacity = ? WHERE gymID = 1", (new_cap,))
    conn.commit()
    gym = conn.execute("SELECT * FROM Gym WHERE gymID = 1").fetchone()
    conn.close()
    return jsonify(dict(gym))


@app.route("/api/members", methods=["GET"])
def list_members():
    conn = get_db()
    rows = conn.execute(
        """
        SELECT m.memberID, m.name, m.age, m.height, m.bodyWeight, m.fitnessGoal,
               ms.membershipID, ms.totalDuration, ms.startDate, ms.remainingDays, ms.status,
               ac.credentialID, ac.type AS credentialType
        FROM Member m
        JOIN Membership ms ON ms.memberID = m.memberID
        JOIN AccessCredential ac ON ac.memberID = m.memberID
        ORDER BY m.memberID DESC
        """
    ).fetchall()

    result = []
    for row in rows:
        item = dict(row)
        remaining, status = calculate_membership_state(
            item["startDate"], item["totalDuration"]
        )
        if remaining != item["remainingDays"] or status != item["status"]:
            conn.execute(
                "UPDATE Membership SET remainingDays = ?, status = ? WHERE membershipID = ?",
                (remaining, status, item["membershipID"]),
            )
            item["remainingDays"] = remaining
            item["status"] = status

        open_record = conn.execute(
            "SELECT recordID FROM AccessRecord WHERE credentialID = ? AND exitTime IS NULL",
            (item["credentialID"],),
        ).fetchone()
        item["isInside"] = open_record is not None
        result.append(item)

    conn.commit()
    conn.close()
    return jsonify(result)


@app.route("/api/members", methods=["POST"])
def register_member():
    data = request.get_json() or {}
    name = str(data.get("name", "")).strip()
    fitness_goal = str(data.get("fitnessGoal", "")).strip()

    try:
        age = int(data.get("age", 0))
        height = float(data.get("height", 0))
        body_weight = float(data.get("bodyWeight", 0))
        total_duration = int(data.get("totalDuration", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Numeric fields must be valid numbers."}), 400

    if not name or not fitness_goal or age <= 0 or height <= 0 or body_weight <= 0 or total_duration < 0:
        return jsonify({"error": "Please fill in all fields with valid values."}), 400

    today_str = date.today().isoformat()
    remaining, status = calculate_membership_state(today_str, total_duration)
    credential_id = f"QR-{uuid.uuid4().hex[:8].upper()}"

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO Member (name, age, height, bodyWeight, fitnessGoal) VALUES (?, ?, ?, ?, ?)",
        (name, age, height, body_weight, fitness_goal),
    )
    member_id = cur.lastrowid

    cur.execute(
        """
        INSERT INTO Membership (memberID, totalDuration, startDate, remainingDays, status)
        VALUES (?, ?, ?, ?, ?)
        """,
        (member_id, total_duration, today_str, remaining, status),
    )

    cur.execute(
        "INSERT INTO AccessCredential (credentialID, memberID, type) VALUES (?, ?, 'QR')",
        (credential_id, member_id),
    )

    conn.commit()
    conn.close()

    return jsonify(
        {
            "message": "Member registered successfully.",
            "memberID": member_id,
            "credentialID": credential_id,
            "remainingDays": remaining,
            "status": status,
        }
    ), 201


@app.route("/api/qr/<int:member_id>", methods=["GET"])
def generate_qr(member_id):
    conn = get_db()
    row = conn.execute(
        """
        SELECT m.name, ac.credentialID, ms.startDate, ms.totalDuration
        FROM Member m
        JOIN AccessCredential ac ON ac.memberID = m.memberID
        JOIN Membership ms ON ms.memberID = m.memberID
        WHERE m.memberID = ?
        """,
        (member_id,),
    ).fetchone()
    conn.close()

    if row is None:
        return jsonify({"error": "Member not found."}), 404

    remaining, status = calculate_membership_state(row["startDate"], row["totalDuration"])
    dynamic_payload = f"{row['credentialID']}|{int(time.time())}"

    return jsonify(
        {
            "memberName": row["name"],
            "credentialID": row["credentialID"],
            "qrPayload": dynamic_payload,
            "remainingDays": remaining,
            "status": status,
        }
    )


@app.route("/api/turnstile/scan", methods=["POST"])
def scan_turnstile():
    data = request.get_json() or {}
    raw_input = str(data.get("qrPayload", "")).strip()
    if not raw_input:
        return jsonify({"error": "QR code input is empty."}), 400

    credential_id = raw_input.split("|")[0].strip()

    conn = get_db()
    member_row = conn.execute(
        """
        SELECT m.memberID, m.name, ms.membershipID, ms.startDate, ms.totalDuration
        FROM AccessCredential ac
        JOIN Member m ON m.memberID = ac.memberID
        JOIN Membership ms ON ms.memberID = m.memberID
        WHERE ac.credentialID = ?
        """,
        (credential_id,),
    ).fetchone()

    if member_row is None:
        conn.close()
        return jsonify({"error": "Invalid QR credential. Access denied."}), 404

    remaining, status = calculate_membership_state(
        member_row["startDate"], member_row["totalDuration"]
    )
    conn.execute(
        "UPDATE Membership SET remainingDays = ?, status = ? WHERE membershipID = ?",
        (remaining, status, member_row["membershipID"]),
    )

    open_record = conn.execute(
        "SELECT recordID FROM AccessRecord WHERE credentialID = ? AND exitTime IS NULL",
        (credential_id,),
    ).fetchone()

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if open_record is not None:
        conn.execute(
            "UPDATE AccessRecord SET exitTime = ? WHERE recordID = ?",
            (now_str, open_record["recordID"]),
        )
        conn.commit()
        gym = conn.execute("SELECT currentHeadcount, capacity FROM Gym WHERE gymID = 1").fetchone()
        conn.close()
        return jsonify(
            {
                "action": "EXIT",
                "message": f"Exit logged for {member_row['name']} at {now_str}.",
                "currentHeadcount": gym["currentHeadcount"],
                "capacity": gym["capacity"],
            }
        )

    if status != "Active" or remaining <= 0:
        conn.commit()
        conn.close()
        return jsonify({"error": f"Membership expired for {member_row['name']}. Entry denied."}), 403

    gym = conn.execute("SELECT gymID, currentHeadcount, capacity FROM Gym WHERE gymID = 1").fetchone()
    if gym["currentHeadcount"] >= gym["capacity"]:
        conn.commit()
        conn.close()
        return jsonify({"error": "Gym is at full capacity. Entry denied."}), 403

    conn.execute(
        "INSERT INTO AccessRecord (credentialID, gymID, entryTime, exitTime) VALUES (?, ?, ?, NULL)",
        (credential_id, gym["gymID"], now_str),
    )
    conn.commit()

    updated_gym = conn.execute("SELECT currentHeadcount, capacity FROM Gym WHERE gymID = 1").fetchone()
    conn.close()

    return jsonify(
        {
            "action": "ENTRY",
            "message": f"Entry granted for {member_row['name']} at {now_str}.",
            "currentHeadcount": updated_gym["currentHeadcount"],
            "capacity": updated_gym["capacity"],
        }
    )


@app.route("/api/access-records", methods=["GET"])
def list_access_records():
    conn = get_db()
    rows = conn.execute(
        """
        SELECT ar.recordID, m.name AS memberName, ar.credentialID, ar.entryTime, ar.exitTime
        FROM AccessRecord ar
        JOIN AccessCredential ac ON ac.credentialID = ar.credentialID
        JOIN Member m ON m.memberID = ac.memberID
        ORDER BY ar.recordID DESC
        LIMIT 20
        """
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ---------------- SPRINT 2 ENDPOINTS (US-4, US-5, US-6) ----------------

@app.route("/api/members/<int:member_id>/measurements", methods=["GET"])
def get_measurements(member_id):
    conn = get_db()
    member = conn.execute("SELECT memberID, name FROM Member WHERE memberID = ?", (member_id,)).fetchone()
    if member is None:
        conn.close()
        return jsonify({"error": "Member not found."}), 404

    rows = conn.execute(
        """
        SELECT * FROM BodyMeasurement
        WHERE memberID = ?
        ORDER BY measurementDate ASC, measurementID ASC
        """,
        (member_id,),
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/members/<int:member_id>/measurements", methods=["POST"])
def add_measurement(member_id):
    data = request.get_json() or {}
    measurement_date = str(data.get("measurementDate") or date.today().isoformat()).strip()

    fields = [
        "chestCircumference",
        "armCircumference",
        "waistCircumference",
        "quadCircumference",
        "calfCircumference",
        "wristCircumference",
        "shoulderCircumference",
    ]
    values = {}
    try:
        date.fromisoformat(measurement_date)
        for field in fields:
            val = float(data.get(field, 0))
            if val <= 0:
                return jsonify({"error": f"{field} must be a positive number."}), 400
            values[field] = val
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid date or measurement value."}), 400

    conn = get_db()
    member = conn.execute("SELECT memberID FROM Member WHERE memberID = ?", (member_id,)).fetchone()
    if member is None:
        conn.close()
        return jsonify({"error": "Member not found."}), 404

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO BodyMeasurement (
            memberID, measurementDate, chestCircumference, armCircumference,
            waistCircumference, quadCircumference, calfCircumference,
            wristCircumference, shoulderCircumference
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            member_id,
            measurement_date,
            values["chestCircumference"],
            values["armCircumference"],
            values["waistCircumference"],
            values["quadCircumference"],
            values["calfCircumference"],
            values["wristCircumference"],
            values["shoulderCircumference"],
        ),
    )
    measurement_id = cur.lastrowid
    conn.commit()
    conn.close()

    return jsonify(
        {
            "message": "Body measurements logged successfully.",
            "measurementID": measurement_id,
            "measurementDate": measurement_date,
        }
    ), 201


@app.route("/api/ai-trainer/generate/<int:member_id>", methods=["POST"])
def generate_workout_routine(member_id):
    conn = get_db()
    member = conn.execute("SELECT * FROM Member WHERE memberID = ?", (member_id,)).fetchone()
    if member is None:
        conn.close()
        return jsonify({"error": "Member not found."}), 404

    latest_measurement = conn.execute(
        """
        SELECT * FROM BodyMeasurement
        WHERE memberID = ?
        ORDER BY measurementDate DESC, measurementID DESC
        LIMIT 1
        """,
        (member_id,),
    ).fetchone()

    if latest_measurement is None:
        conn.close()
        return jsonify({"error": "Log at least one body measurement before generating a routine."}), 400

    trainer = conn.execute("SELECT * FROM AITrainer LIMIT 1").fetchone()
    split_type, days_per_week, exercises = evaluate_ai_routine(
        member["fitnessGoal"], latest_measurement
    )

    today = date.today()
    next_date = today + timedelta(days=int(trainer["analysisFrequency"]))

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO WorkoutRoutine (
            memberID, trainerID, splitType, daysPerWeek, createdDate, nextAnalysisDate
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            member_id,
            trainer["trainerID"],
            split_type,
            days_per_week,
            today.isoformat(),
            next_date.isoformat(),
        ),
    )
    routine_id = cur.lastrowid

    eq_rows = conn.execute("SELECT equipmentID, name FROM Equipment").fetchall()
    eq_map = {r["name"]: r["equipmentID"] for r in eq_rows}
    fallback_eq_id = eq_rows[0]["equipmentID"]

    for ex_name, sets, muscle, eq_name in exercises:
        eq_id = eq_map.get(eq_name, fallback_eq_id)
        cur.execute(
            """
            INSERT INTO Exercise (routineID, equipmentID, name, sets, targetMuscle)
            VALUES (?, ?, ?, ?, ?)
            """,
            (routine_id, eq_id, ex_name, sets, muscle),
        )

    conn.commit()
    conn.close()

    return jsonify(
        {
            "message": f"AI Trainer ({trainer['algorithmVersion']}) generated a {split_type} routine.",
            "routineID": routine_id,
            "splitType": split_type,
            "daysPerWeek": days_per_week,
            "createdDate": today.isoformat(),
            "nextAnalysisDate": next_date.isoformat(),
            "algorithmVersion": trainer["algorithmVersion"],
            "analysisFrequency": trainer["analysisFrequency"],
        }
    ), 201


@app.route("/api/members/<int:member_id>/routine", methods=["GET"])
def get_latest_routine(member_id):
    conn = get_db()
    routine = conn.execute(
        """
        SELECT wr.*, ai.algorithmVersion, ai.analysisFrequency, m.name AS memberName, m.fitnessGoal
        FROM WorkoutRoutine wr
        JOIN AITrainer ai ON ai.trainerID = wr.trainerID
        JOIN Member m ON m.memberID = wr.memberID
        WHERE wr.memberID = ?
        ORDER BY wr.routineID DESC
        LIMIT 1
        """,
        (member_id,),
    ).fetchone()

    if routine is None:
        conn.close()
        return jsonify({"routine": None, "exercises": []})

    exercises = conn.execute(
        """
        SELECT e.exerciseID, e.name, e.sets, e.targetMuscle,
               eq.equipmentID, eq.name AS equipmentName, eq.status AS equipmentStatus
        FROM Exercise e
        JOIN Equipment eq ON eq.equipmentID = e.equipmentID
        WHERE e.routineID = ?
        ORDER BY e.exerciseID ASC
        """,
        (routine["routineID"],),
    ).fetchall()
    conn.close()

    return jsonify(
        {
            "routine": dict(routine),
            "exercises": [dict(e) for e in exercises],
        }
    )


@app.route("/api/ai-trainer/scheduler", methods=["GET", "POST"])
def scheduler_config():
    conn = get_db()
    if request.method == "POST":
        data = request.get_json() or {}
        try:
            freq = int(data.get("analysisFrequency", 14))
        except (TypeError, ValueError):
            conn.close()
            return jsonify({"error": "Invalid frequency value."}), 400
        if freq < 1:
            conn.close()
            return jsonify({"error": "Frequency must be at least 1 day."}), 400
        conn.execute("UPDATE AITrainer SET analysisFrequency = ? WHERE trainerID = 1", (freq,))
        conn.commit()

    trainer = conn.execute("SELECT * FROM AITrainer LIMIT 1").fetchone()
    today_str = date.today().isoformat()
    due_rows = conn.execute(
        """
        SELECT m.memberID, m.name, MAX(wr.nextAnalysisDate) AS nextAnalysisDate
        FROM Member m
        JOIN WorkoutRoutine wr ON wr.memberID = m.memberID
        GROUP BY m.memberID
        HAVING nextAnalysisDate <= ?
        """,
        (today_str,),
    ).fetchall()
    conn.close()

    return jsonify(
        {
            "trainer": dict(trainer),
            "dueMembers": [dict(r) for r in due_rows],
        }
    )


@app.route("/api/equipment", methods=["GET"])
def list_equipment():
    conn = get_db()
    rows = conn.execute("SELECT * FROM Equipment ORDER BY equipmentID ASC").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/equipment/<int:equipment_id>/toggle", methods=["POST"])
def toggle_equipment_status(equipment_id):
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM Equipment WHERE equipmentID = ?", (equipment_id,)
    ).fetchone()
    if row is None:
        conn.close()
        return jsonify({"error": "Equipment not found."}), 404

    new_status = "Maintenance" if row["status"] == "Available" else "Available"
    conn.execute(
        "UPDATE Equipment SET status = ? WHERE equipmentID = ?",
        (new_status, equipment_id),
    )
    conn.commit()
    updated = conn.execute(
        "SELECT * FROM Equipment WHERE equipmentID = ?", (equipment_id,)
    ).fetchone()
    conn.close()
    return jsonify(dict(updated))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)