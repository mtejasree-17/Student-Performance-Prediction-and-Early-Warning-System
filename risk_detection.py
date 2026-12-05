# ==========================================
# RISK DETECTION AND NOTIFICATION SERVICE
# ==========================================

def detect_risk(predicted_marks, attendance):

    if predicted_marks < 50 or attendance < 60:
        risk_status = "High Risk"

    elif predicted_marks < 70 or attendance < 75:
        risk_status = "Medium Risk"

    else:
        risk_status = "Low Risk"

    return risk_status


def generate_notification(student_id, risk_status):

    if risk_status == "High Risk":

        return (
            "HIGH RISK ALERT: Student "
            + student_id
            + " requires immediate academic attention."
        )

    elif risk_status == "Medium Risk":

        return (
            "MEDIUM RISK ALERT: Student "
            + student_id
            + " requires academic monitoring."
        )

    else:

        return (
            "Student "
            + student_id
            + " is performing normally. "
            + "No alert required."
        )