"""backend(Spring Security SCryptPasswordEncoder, v5.8 기본값 N=2^16·r=8·p=1·키 32바이트·솔트 16바이트)가 검증하는 비밀번호 해시를 출력한다.

시드 운영자 계정의 비밀번호 해시를 만드는 데 쓴다. 비밀번호는 인자가 아니라 환경변수 PASSWORD로 받는다(프로세스 목록에 남지 않게).
형식: $<params 16진수>$<솔트 base64>$<키 base64>, params = (log2 N << 16) | (r << 8) | p
"""
import base64
import hashlib
import os

LOG2_N, R, P, KEY_LENGTH, SALT_LENGTH = 16, 8, 1, 32, 16

salt = os.urandom(SALT_LENGTH)
key = hashlib.scrypt(
    os.environ["PASSWORD"].encode(), salt=salt, n=1 << LOG2_N, r=R, p=P, dklen=KEY_LENGTH, maxmem=1 << 27
)
params = format((LOG2_N << 16) | (R << 8) | P, "x")
print(f"${params}${base64.b64encode(salt).decode()}${base64.b64encode(key).decode()}")
