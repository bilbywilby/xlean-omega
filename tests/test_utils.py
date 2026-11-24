from src.utils import sha256_hex, gen_secret

def test_sha256():
    assert sha256_hex(b"duck") == "54750e2bfa1170e1b5b732876e5500ed590a448c9a7e2ae7c78dd4b6c506b239"

def test_gen_secret():
    secret = gen_secret(16)
    assert isinstance(secret, str)
    assert len(secret) == 32
