import os
import tempfile
import unittest
import app as gym_app


class SmartGymTestCase(unittest.TestCase):
    def setUp(self):
        self.fd, self.temp_db = tempfile.mkstemp(suffix=".db")
        os.close(self.fd)
        gym_app.DB_PATH = self.temp_db
        gym_app.init_db()
        gym_app.app.config["TESTING"] = True
        self.client = gym_app.app.test_client()

    def tearDown(self):
        try:
            os.remove(self.temp_db)
        except OSError:
            pass

    def _create_member(self, name="Alican Kandeyer", goal="Hypertrophy", duration=30):
        res = self.client.post(
            "/api/members",
            json={
                "name": name,
                "age": 21,
                "height": 181,
                "bodyWeight": 80,
                "fitnessGoal": goal,
                "totalDuration": duration,
            },
        )
        return res

    def test_us1_member_registration_and_membership_status(self):
        active_res = self._create_member("Efe Dut", "Strength", 30)
        self.assertEqual(active_res.status_code, 201)
        data = active_res.get_json()
        self.assertEqual(data["status"], "Active")
        self.assertEqual(data["remainingDays"], 30)
        self.assertTrue(data["credentialID"].startswith("QR-"))

        expired_res = self._create_member("Enes Sunger", "Fat Loss", 0)
        self.assertEqual(expired_res.status_code, 201)
        self.assertEqual(expired_res.get_json()["status"], "Expired")

    def test_us2_qr_turnstile_entry_exit_and_rejection(self):
        active = self._create_member("Alican Kandeyer", "Hypertrophy", 60).get_json()
        expired = self._create_member("Expired User", "Fat Loss", 0).get_json()

        qr_res = self.client.get(f"/api/qr/{active['memberID']}")
        self.assertEqual(qr_res.status_code, 200)
        payload = qr_res.get_json()["qrPayload"]

        entry = self.client.post("/api/turnstile/scan", json={"qrPayload": payload})
        self.assertEqual(entry.status_code, 200)
        self.assertEqual(entry.get_json()["action"], "ENTRY")

        exit_scan = self.client.post("/api/turnstile/scan", json={"qrPayload": payload})
        self.assertEqual(exit_scan.status_code, 200)
        self.assertEqual(exit_scan.get_json()["action"], "EXIT")

        denied_expired = self.client.post(
            "/api/turnstile/scan", json={"qrPayload": expired["credentialID"]}
        )
        self.assertEqual(denied_expired.status_code, 403)

        denied_invalid = self.client.post(
            "/api/turnstile/scan", json={"qrPayload": "QR-INVALID99"}
        )
        self.assertEqual(denied_invalid.status_code, 404)

    def test_us3_capacity_triggers_and_full_limit(self):
        self.client.post("/api/gym/capacity", json={"capacity": 1})
        m1 = self._create_member("Member One", "Strength", 30).get_json()
        m2 = self._create_member("Member Two", "Strength", 30).get_json()

        r1 = self.client.post("/api/turnstile/scan", json={"qrPayload": m1["credentialID"]})
        self.assertEqual(r1.get_json()["currentHeadcount"], 1)

        r2 = self.client.post("/api/turnstile/scan", json={"qrPayload": m2["credentialID"]})
        self.assertEqual(r2.status_code, 403)

        r1_out = self.client.post("/api/turnstile/scan", json={"qrPayload": m1["credentialID"]})
        self.assertEqual(r1_out.get_json()["currentHeadcount"], 0)

    def test_us4_body_measurement_logging_and_history(self):
        member = self._create_member("Alican Kandeyer", "Hypertrophy", 90).get_json()
        mid = member["memberID"]

        res1 = self.client.post(
            f"/api/members/{mid}/measurements",
            json={
                "measurementDate": "2026-12-01",
                "chestCircumference": 100,
                "armCircumference": 36.5,
                "waistCircumference": 82,
                "quadCircumference": 57,
                "calfCircumference": 38,
                "wristCircumference": 17.5,
                "shoulderCircumference": 121,
            },
        )
        self.assertEqual(res1.status_code, 201)

        bad_res = self.client.post(
            f"/api/members/{mid}/measurements",
            json={
                "measurementDate": "2026-12-10",
                "chestCircumference": -5,
                "armCircumference": 37,
                "waistCircumference": 81,
                "quadCircumference": 58,
                "calfCircumference": 38,
                "wristCircumference": 17.5,
                "shoulderCircumference": 122,
            },
        )
        self.assertEqual(bad_res.status_code, 400)

        history = self.client.get(f"/api/members/{mid}/measurements").get_json()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["chestCircumference"], 100.0)

    def test_us5_ai_workout_generation_and_scheduler(self):
        member = self._create_member("Alican Kandeyer", "Hypertrophy", 90).get_json()
        mid = member["memberID"]

        no_meas = self.client.post(f"/api/ai-trainer/generate/{mid}")
        self.assertEqual(no_meas.status_code, 400)

        self.client.post(
            f"/api/members/{mid}/measurements",
            json={
                "measurementDate": "2026-12-20",
                "chestCircumference": 101,
                "armCircumference": 37,
                "waistCircumference": 81,
                "quadCircumference": 58,
                "calfCircumference": 38,
                "wristCircumference": 17.5,
                "shoulderCircumference": 122,
            },
        )

        gen = self.client.post(f"/api/ai-trainer/generate/{mid}")
        self.assertEqual(gen.status_code, 201)
        gen_data = gen.get_json()
        self.assertEqual(gen_data["splitType"], "PPL")
        self.assertEqual(gen_data["daysPerWeek"], 6)

        sched = self.client.post("/api/ai-trainer/scheduler", json={"analysisFrequency": 21})
        self.assertEqual(sched.status_code, 200)
        self.assertEqual(sched.get_json()["trainer"]["analysisFrequency"], 21)

    def test_us6_exercises_and_equipment_status_toggle(self):
        member = self._create_member("Efe Dut", "Strength", 60).get_json()
        mid = member["memberID"]
        self.client.post(
            f"/api/members/{mid}/measurements",
            json={
                "measurementDate": "2026-12-20",
                "chestCircumference": 104,
                "armCircumference": 39,
                "waistCircumference": 83,
                "quadCircumference": 60,
                "calfCircumference": 39,
                "wristCircumference": 18,
                "shoulderCircumference": 125,
            },
        )
        self.client.post(f"/api/ai-trainer/generate/{mid}")

        routine_before = self.client.get(f"/api/members/{mid}/routine").get_json()
        self.assertGreater(len(routine_before["exercises"]), 0)
        first_eq_id = routine_before["exercises"][0]["equipmentID"]
        self.assertEqual(routine_before["exercises"][0]["equipmentStatus"], "Available")

        toggle = self.client.post(f"/api/equipment/{first_eq_id}/toggle")
        self.assertEqual(toggle.status_code, 200)
        self.assertEqual(toggle.get_json()["status"], "Maintenance")

        routine_after = self.client.get(f"/api/members/{mid}/routine").get_json()
        self.assertEqual(routine_after["exercises"][0]["equipmentStatus"], "Maintenance")


if __name__ == "__main__":
    unittest.main()