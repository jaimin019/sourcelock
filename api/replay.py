"""Play the saved role replies through the current pipeline. No stored verdicts."""

import json
from pathlib import Path

from sourcelock.agent.client import ModelError, Request

RECORDING = json.loads(Path(__file__).with_name("recording.json").read_text())


class Replay:
    mode = "replay"
    model = RECORDING["model"]

    def complete(self, request: Request) -> str:
        saved = RECORDING["requests"][request.role]
        if saved["instructions"] != request.instructions or saved[
            "inputs"
        ] != json.loads(request.content):
            raise ModelError("The recording does not match this task or prompt.")
        return saved["reply"]
