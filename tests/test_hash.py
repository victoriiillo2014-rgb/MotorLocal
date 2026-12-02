import hashlib
from motorlocal.core.image_hash import sha256_file
def test_hash(tmp_path):
 p=tmp_path/"a"; p.write_bytes(b"abc"); assert sha256_file(p)==hashlib.sha256(b"abc").hexdigest()
