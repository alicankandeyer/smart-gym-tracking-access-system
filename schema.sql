PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS Gym (
    gymID INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    capacity INTEGER NOT NULL,
    currentHeadcount INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS Member (
    memberID INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    age INTEGER NOT NULL,
    height REAL NOT NULL,
    bodyWeight REAL NOT NULL,
    fitnessGoal TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS Membership (
    membershipID INTEGER PRIMARY KEY AUTOINCREMENT,
    memberID INTEGER NOT NULL,
    totalDuration INTEGER NOT NULL,
    startDate TEXT NOT NULL,
    remainingDays INTEGER NOT NULL,
    status TEXT NOT NULL,
    FOREIGN KEY (memberID) REFERENCES Member(memberID)
);

CREATE TABLE IF NOT EXISTS AccessCredential (
    credentialID TEXT PRIMARY KEY,
    memberID INTEGER NOT NULL UNIQUE,
    type TEXT NOT NULL DEFAULT 'QR',
    FOREIGN KEY (memberID) REFERENCES Member(memberID)
);

CREATE TABLE IF NOT EXISTS AccessRecord (
    recordID INTEGER PRIMARY KEY AUTOINCREMENT,
    credentialID TEXT NOT NULL,
    gymID INTEGER NOT NULL,
    entryTime TEXT NOT NULL,
    exitTime TEXT,
    FOREIGN KEY (credentialID) REFERENCES AccessCredential(credentialID),
    FOREIGN KEY (gymID) REFERENCES Gym(gymID)
);

-- Sprint 2: US-4 Biometric Body Measurements
CREATE TABLE IF NOT EXISTS BodyMeasurement (
    measurementID INTEGER PRIMARY KEY AUTOINCREMENT,
    memberID INTEGER NOT NULL,
    measurementDate TEXT NOT NULL,
    chestCircumference REAL NOT NULL,
    armCircumference REAL NOT NULL,
    waistCircumference REAL NOT NULL,
    quadCircumference REAL NOT NULL,
    calfCircumference REAL NOT NULL,
    wristCircumference REAL NOT NULL,
    shoulderCircumference REAL NOT NULL,
    FOREIGN KEY (memberID) REFERENCES Member(memberID)
);

-- Sprint 2: US-5 Autonomous AI Trainer & Workout Routines
CREATE TABLE IF NOT EXISTS AITrainer (
    trainerID INTEGER PRIMARY KEY AUTOINCREMENT,
    algorithmVersion TEXT NOT NULL,
    analysisFrequency INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS WorkoutRoutine (
    routineID INTEGER PRIMARY KEY AUTOINCREMENT,
    memberID INTEGER NOT NULL,
    trainerID INTEGER NOT NULL,
    splitType TEXT NOT NULL,
    daysPerWeek INTEGER NOT NULL,
    createdDate TEXT NOT NULL,
    nextAnalysisDate TEXT NOT NULL,
    FOREIGN KEY (memberID) REFERENCES Member(memberID),
    FOREIGN KEY (trainerID) REFERENCES AITrainer(trainerID)
);

-- Sprint 2: US-6 Equipment & Exercises
CREATE TABLE IF NOT EXISTS Equipment (
    equipmentID INTEGER PRIMARY KEY AUTOINCREMENT,
    gymID INTEGER NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Available',
    FOREIGN KEY (gymID) REFERENCES Gym(gymID)
);

CREATE TABLE IF NOT EXISTS Exercise (
    exerciseID INTEGER PRIMARY KEY AUTOINCREMENT,
    routineID INTEGER NOT NULL,
    equipmentID INTEGER NOT NULL,
    name TEXT NOT NULL,
    sets INTEGER NOT NULL,
    targetMuscle TEXT NOT NULL,
    FOREIGN KEY (routineID) REFERENCES WorkoutRoutine(routineID),
    FOREIGN KEY (equipmentID) REFERENCES Equipment(equipmentID)
);

-- Triggers from Sprint 1 (US-3)
CREATE TRIGGER IF NOT EXISTS trg_increment_headcount
AFTER INSERT ON AccessRecord
WHEN NEW.exitTime IS NULL
BEGIN
    UPDATE Gym
    SET currentHeadcount = currentHeadcount + 1
    WHERE gymID = NEW.gymID;
END;

CREATE TRIGGER IF NOT EXISTS trg_decrement_headcount
AFTER UPDATE OF exitTime ON AccessRecord
WHEN OLD.exitTime IS NULL AND NEW.exitTime IS NOT NULL
BEGIN
    UPDATE Gym
    SET currentHeadcount = CASE
        WHEN currentHeadcount > 0 THEN currentHeadcount - 1
        ELSE 0
    END
    WHERE gymID = NEW.gymID;
END;