"""Isolate the SSL/EOF failure on the range request."""
import boto3
from botocore.config import Config
import hashlib, sys

ENDPOINT = "https://eter-drive-api-production.up.railway.app"
KEY = "2786bde41425b9865bef010aa6209ebe"
SECRET = "bcd07e7bc46f9f97b53a5da4beb22d5ccfaef156a7da2d405a4ae3db608bc79a"

cfg = Config(
    signature_version="s3v4",
    s3={"addressing_style": "path"},
    connect_timeout=15,
    read_timeout=120,
    retries={"max_attempts": 1},
    request_checksum_calculation="when_required",
    response_checksum_validation="when_required",
)

s3 = boto3.client(
    "s3", endpoint_url=ENDPOINT,
    aws_access_key_id=KEY, aws_secret_access_key=SECRET,
    region_name="us-east-1", config=cfg,
)

# ---- 1. small put WITH explicit ContentLength -------------------------------
print("=== A. small put with explicit ContentLength ===")
body = b"hello small object"
try:
    s3.put_object(Bucket="video", Key="small.txt", Body=body,
                  ContentLength=len(body))
    print("PUT OK")
except Exception as e:
    print("FAIL:", type(e).__name__, str(e)[:300])

# ---- 2. read it back -------------------------------------------------------
print()
print("=== B. get small object ===")
try:
    r = s3.get_object(Bucket="video", Key="small.txt")
    print("GOT:", r["Body"].read())
except Exception as e:
    print("FAIL:", type(e).__name__, str(e)[:300])

# ---- 3. medium object, 5 MiB ----------------------------------------------
print()
print("=== C. 5 MiB put (upload path) ===")
big = bytes(range(256)) * (5 * 1024 * 4)   # 5 MiB
print("size:", len(big))
try:
    s3.put_object(Bucket="video", Key="medium.bin", Body=big,
                  ContentLength=len(big))
    print("PUT OK")
except Exception as e:
    print("FAIL:", type(e).__name__, str(e)[:400])

# ---- 4. list to confirm it landed -----------------------------------------
print()
print("=== D. list objects ===")
try:
    r = s3.list_objects_v2(Bucket="video")
    for o in r.get("Contents", []):
        print(f"  {o['Key']}  {o['Size']} bytes")
except Exception as e:
    print("FAIL:", type(e).__name__, str(e)[:300])

# ---- 5. range on the medium object ----------------------------------------
print()
print("=== E. RANGE bytes=1000-1099 on medium.bin ===")
try:
    r = s3.get_object(Bucket="video", Key="medium.bin", Range="bytes=1000-1099")
    got = r["Body"].read()
    print("HTTP:", r["ResponseMetadata"]["HTTPStatusCode"])
    print("ContentRange:", r.get("ContentRange"))
    print("len:", len(got), "match:", got == big[1000:1100])
except Exception as e:
    print("FAIL:", type(e).__name__, str(e)[:400])
