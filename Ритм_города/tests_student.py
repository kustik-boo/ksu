"""Student contract tests for the Festival Schedule API.
Run with the server running; select candidate through BUILD=A or BUILD=B.
"""
import json, unittest, urllib.request, urllib.error, os

BUILD = os.environ.get("BUILD", "A")

def request(method, path, body=None, version=None, key=None):
    headers = {"Content-Type": "application/json", "X-Build": BUILD}
    if version is not None:
        headers["If-Match"] = str(version)
    if key is not None:
        headers["Idempotency-Key"] = key
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:8766" + path, data=data, headers=headers, method=method
    )
    try:
        response = urllib.request.urlopen(req, timeout=3)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response)

class ContractTests(unittest.TestCase):
    def setUp(self):
        request("POST", "/api/reset", {})

    def test_initial_fixture(self):
        status, rows = request("GET", "/api/shows")
        self.assertEqual(status, 200)
        self.assertEqual(len(rows), 3)
        self.assertEqual(request("GET", "/api/shows/101")[1]["version"], 1)

    def test_unknown(self):
        self.assertEqual(request("GET", "/api/shows/999"), (404, {"code": "NOT_FOUND"}))

    def test_idempotent_exact_retry(self):
        first = request("PATCH", "/api/shows/101", {"start": 1070}, 1, "AUTO-RETRY")
        self.assertEqual(first[0], 200)
        retry = request("PATCH", "/api/shows/101", {"start": 1070}, 1, "AUTO-RETRY")
        self.assertEqual(retry, first, "R7: exact retry must return original receipt")
        current = request("GET", "/api/shows/101")[1]
        audit = request("GET", "/api/audit")[1]
        self.assertEqual(current["version"], 2, "retry must not increment version")
        self.assertEqual(current["start"], 1070)
        self.assertEqual(len(audit), 1, "retry must not append another audit record")
        self.assertEqual(audit[0], {"seq": 1, "show": 101, "version": 2, "key": "AUTO-RETRY"})

    def test_rejection_preserves_all_state_and_key_is_available(self):
        before_rows = request("GET", "/api/shows")[1]
        before_audit = request("GET", "/api/audit")[1]
        rejected = request("PATCH", "/api/shows/101", {"start": 1091}, 1, "AUTO-OVERLAP")
        self.assertEqual(rejected, (409, {"code": "OVERLAP"}))
        self.assertEqual(request("GET", "/api/shows")[1], before_rows,
                         "R6: rejection must preserve every show and version")
        self.assertEqual(request("GET", "/api/audit")[1], before_audit,
                         "R6: rejection must preserve audit")
        # Same key is reusable because a rejected request does not reserve it.
        accepted = request("PATCH", "/api/shows/101", {"start": 1200, "stage": "park"},
                           1, "AUTO-OVERLAP")
        self.assertEqual(accepted[0], 200)
        self.assertEqual(accepted[1]["version"], 2)
        self.assertEqual(len(request("GET", "/api/audit")[1]), 1)

    def test_stale_version_rejected(self):
        editor_one_version = request("GET", "/api/shows/101")[1]["version"]
        editor_two_version = request("GET", "/api/shows/101")[1]["version"]
        first = request("PATCH", "/api/shows/101", {"start": 1070},
                        editor_one_version, "AUTO-EDITOR-1")
        self.assertEqual(first[0], 200)
        before_rows = request("GET", "/api/shows")[1]
        before_audit = request("GET", "/api/audit")[1]
        stale = request("PATCH", "/api/shows/101", {"status": "published"},
                        editor_two_version, "AUTO-EDITOR-2")
        self.assertEqual(stale, (412, {"code": "STALE_VERSION"}))
        self.assertEqual(request("GET", "/api/shows")[1], before_rows)
        self.assertEqual(request("GET", "/api/audit")[1], before_audit)

    def test_touching_intervals_is_allowed(self):
        # Show 102 starts at 1130; show 101 lasts 40 minutes: 1130 - 40 = 1090.
        status, changed = request("PATCH", "/api/shows/101", {"start": 1090},
                                  1, "AUTO-TOUCH")
        self.assertEqual(status, 200)
        self.assertEqual(changed["start"], 1090)
        self.assertEqual(changed["start"] + changed["duration"], 1130)
        self.assertEqual(changed["version"], 2)
        self.assertEqual(request("GET", "/api/audit")[1],
                         [{"seq": 1, "show": 101, "version": 2, "key": "AUTO-TOUCH"}])

    def test_original_receipt_after_later_operation(self):
        k1 = request("PATCH", "/api/shows/101", {"start": 1070}, 1, "AUTO-K1")
        self.assertEqual(k1[0], 200)
        k2 = request("PATCH", "/api/shows/101", {"duration": 45}, 2, "AUTO-K2")
        self.assertEqual(k2[0], 200)
        state_after_k2 = request("GET", "/api/shows/101")[1]
        audit_after_k2 = request("GET", "/api/audit")[1]
        retry_k1 = request("PATCH", "/api/shows/101", {"start": 1070}, 1, "AUTO-K1")
        self.assertEqual(retry_k1, k1, "R7: K1 retry returns its original receipt")
        self.assertEqual(request("GET", "/api/shows/101")[1], state_after_k2,
                         "GET must show the latest state after K2")
        self.assertEqual(request("GET", "/api/audit")[1], audit_after_k2,
                         "K1 retry must not change audit after K2")

if __name__ == "__main__":
    unittest.main(verbosity=2)
