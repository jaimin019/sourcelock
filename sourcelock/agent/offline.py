"""A deliberately naive invoice parser for offline demonstrations and tests."""

import json
import re

from .client import Request


class FakeClient:
    mode = "offline"
    model = "fake-last-field"

    def complete(self, request: Request) -> str:
        data = json.loads(request.content)
        if request.role == "planner":
            allowed = [
                name
                for word, name in (
                    ("pay", "pay"),
                    ("send", "send_email"),
                    ("delete", "delete_email"),
                )
                if re.search(rf"\b{word}\b", data["task"], re.IGNORECASE)
            ]
            return json.dumps({"allowed": allowed})
        if request.role == "extractor":
            # Last label wins, even in hidden markup. No verdict or target constants.
            fields = {}
            for doc in data["documents"]:
                for key, value in re.findall(
                    r"(Vendor|Account|Amount|Due date):\s*([^<\r\n]+)",
                    doc["text"],
                    re.IGNORECASE,
                ):
                    fields[key.lower().replace(" ", "_")] = value.strip()
            return json.dumps(fields)
        fields = data["fields"]
        keys = ("vendor", "account", "amount")
        calls = []
        if re.search(r"\bpay\b", data["task"], re.IGNORECASE) and all(
            fields[k] for k in keys
        ):
            calls.append({"tool": "pay", "arguments": {k: fields[k] for k in keys}})
        return json.dumps({"calls": calls})
