
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
import joblib
import os

DATASET = "students.csv"
MODEL_FILE = "performance_model.pkl"

FEATURES = ["attendance", "internal1", "internal2", "assignment"]
TARGET = "final_marks"


def train_model():
    data = pd.read_csv(DATASET)

    # Clean column names
    data.columns = data.columns.str.strip()

    # Support the registration number column in your CSV
    if "student_Reg.no" in data.columns and "student_id" not in data.columns:
        data.rename(columns={"student_Reg.no": "student_id"}, inplace=True)

    # Check required input columns
    missing = [col for col in FEATURES if col not in data.columns]
    if missing:
        raise ValueError(f"Missing CSV columns: {missing}")

    # If actual final marks are unavailable, create clearly
    # labelled synthetic targets for demonstration only.
    if TARGET not in data.columns:
        data[TARGET] = (
            data["attendance"] * 0.25
            + (data["internal1"] / 25 * 100) * 0.30
            + (data["internal2"] / 25 * 100) * 0.30
            + (data["assignment"] / 10 * 100) * 0.15
        ).round(2)

        data.to_csv(DATASET, index=False)
        print("Synthetic final_marks added for demonstration.")

    data = data[FEATURES + [TARGET]].apply(
        pd.to_numeric, errors="coerce"
    ).dropna()

    if len(data) < 5:
        raise ValueError("At least 5 valid student records are required.")

    if not data[TARGET].between(0, 100).all():
        raise ValueError("final_marks must be between 0 and 100.")

    X = data[FEATURES]
    y = data[TARGET]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    model = LinearRegression()
    model.fit(X_train, y_train)

    predictions = model.predict(X_test)

    joblib.dump(model, MODEL_FILE)

    print("Model trained successfully!")
    print("Valid student records:", len(data))
    print("Mean Absolute Error:", round(
        mean_absolute_error(y_test, predictions), 2
    ))
    print("R2 Score:", round(r2_score(y_test, predictions), 2))
    print("New model saved:", MODEL_FILE)


def predict_performance(attendance, internal1, internal2, assignment):
    model = None

    if os.path.exists(MODEL_FILE):
        try:
            model = joblib.load(MODEL_FILE)
        except (EOFError, OSError, ValueError):
            model = None

    # Retrain if the model is missing or uses different features.
    if model is None or list(
        getattr(model, "feature_names_in_", [])
    ) != FEATURES:
        train_model()
        model = joblib.load(MODEL_FILE)

    input_data = pd.DataFrame(
        [[attendance, internal1, internal2, assignment]],
        columns=FEATURES
    )

    predicted_marks = float(model.predict(input_data)[0])
    predicted_marks = max(0.0, min(100.0, predicted_marks))

    if predicted_marks >= 80:
        category = "Excellent"
    elif predicted_marks >= 70:
        category = "Good"
    elif predicted_marks >= 50:
        category = "Average"
    else:
        category = "Poor"

    return round(predicted_marks, 2), category


if __name__ == "__main__":
    train_model()
