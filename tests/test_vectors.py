"""Conformance vectors: every implementation of payterms must produce
exactly these results. The vectors file is shared with the TypeScript
implementation and is append-only.
"""

import json
import unittest
from pathlib import Path

from payterms import PaytermsError, due_date

VECTORS_PATH = Path(__file__).resolve().parent.parent / "vectors" / "vectors.json"

_OPTION_MAP = {
    "calendar": "calendar",
    "roll": "roll",
    "rollDue": "roll_due",
    "rollDiscount": "roll_discount",
    "amount": "amount",
    "extraHolidays": "extra_holidays",
}


def _load_vectors():
    with VECTORS_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)["vectors"]


class TestConformanceVectors(unittest.TestCase):
    def test_all_vectors(self):
        vectors = _load_vectors()
        self.assertEqual(len(vectors), 126)
        for vector in vectors:
            with self.subTest(vector=vector["id"], note=vector.get("note", "")):
                options = {
                    _OPTION_MAP[key]: value
                    for key, value in vector.get("options", {}).items()
                }
                expected_error = vector.get("expectedError")
                if expected_error is not None:
                    with self.assertRaises(PaytermsError) as caught:
                        due_date(
                            vector["terms"], vector["invoiceDate"], **options
                        )
                    self.assertEqual(caught.exception.code, expected_error["code"])
                    if "token" in expected_error:
                        self.assertEqual(
                            getattr(caught.exception, "token", None),
                            expected_error["token"],
                        )
                else:
                    result = due_date(
                        vector["terms"], vector["invoiceDate"], **options
                    ).to_dict()
                    for key, expected in vector["expected"].items():
                        self.assertEqual(result[key], expected, f"{vector['id']}.{key}")


if __name__ == "__main__":
    unittest.main()
