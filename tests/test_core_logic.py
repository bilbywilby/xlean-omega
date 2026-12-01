from src.core_logic import process_request
from src.types_defs import RequestDTO


def test_process_success():
    req: RequestDTO = {"user_id": "u1", "payload": {"msg": "hi"}}
    resp = process_request(req)
    assert resp.status == "ok"
    assert resp.data == {"echo": {"msg": "hi"}}


def test_process_error_empty():
    req: RequestDTO = {"user_id": "u1", "payload": {}}
    resp = process_request(req)
    assert resp.status == "error"
    assert resp.error_msg == "empty payload"
