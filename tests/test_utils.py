from src.utils import sha256_hex, gen_secret

def test_sha256():
    assert sha256_hex(b"duck") == "2d2370db2447ff8cf4f3accd68c85aa119a9c893effd200a9b69176e9fc5eb98"

def test_gen_secret():
    secret = gen_secret(16)
    assert isinstance(secret, str)
    assert len(secret) == 32
