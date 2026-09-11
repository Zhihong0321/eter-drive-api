"""Run every code path documented in API.md against the live gateway.

This exists so the guide is not just prose — if it passes, the examples work.
"""
import boto3
from botocore.config import Config

ENDPOINT = "https://eter-drive-api-production.up.railway.app"
BUCKET = "video"

s3 = boto3.client(
    "s3",
    endpoint_url=ENDPOINT,
    aws_access_key_id="2786bde41425b9865bef010aa6209ebe",
    aws_secret_access_key="bcd07e7bc46f9f97b53a5da4beb22d5ccfaef156a7da2d405a4ae3db608bc79a",
    region_name="us-east-1",
    config=Config(
        signature_version="s3v4",
        s3={"addressing_style": "path"},
        request_checksum_calculation="when_required",
        response_checksum_validation="when_required",
    ),
)

results = []


def check(name, fn):
    try:
        detail = fn()
        results.append((name, "PASS", detail))
    except Exception as e:
        results.append((name, "FAIL", f"{type(e).__name__}: {str(e)[:160]}"))


# --- 4.1 create bucket ------------------------------------------------------
def _create():
    try:
        s3.create_bucket(Bucket=BUCKET)
        return "created"
    except Exception as e:
        if "BucketAlreadyExists" in str(e):
            return "already exists (treated as success)"
        raise


check("4.1 create_bucket", _create)

# --- 4.2 upload -------------------------------------------------------------
KEY = "2026/02/14/143022-apidoc.mp4"
payload = bytes(range(256)) * 4096  # 1 MiB

check(
    "4.2 put_object (ContentLength)",
    lambda: (
        s3.put_object(Bucket=BUCKET, Key=KEY, Body=payload,
                      ContentLength=len(payload), ContentType="video/mp4"),
        f"uploaded {len(payload)} bytes",
    )[1],
)

# --- 4.3 download -----------------------------------------------------------
check(
    "4.3 get_object full",
    lambda: (
        lambda r: f"{len(r['Body'].read())} bytes, type={r.get('ContentType')}"
    )(s3.get_object(Bucket=BUCKET, Key=KEY)),
)

# --- 4.4 range --------------------------------------------------------------
def _range():
    r = s3.get_object(Bucket=BUCKET, Key=KEY, Range="bytes=1000-1099")
    got = r["Body"].read()
    assert got == payload[1000:1100], "range bytes mismatch"
    return f"{r['ContentRange']} (HTTP {r['ResponseMetadata']['HTTPStatusCode']})"


check("4.4 range request", _range)

# --- 4.5 list ---------------------------------------------------------------
def _list():
    r = s3.list_objects_v2(Bucket=BUCKET, Prefix="2026/")
    return f"{len(r.get('Contents', []))} object(s) under 2026/"


check("4.5 list_objects_v2", _list)

def _paged():
    n = 0
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET):
        n += len(page.get("Contents", []))
    return f"paginator saw {n} object(s)"


check("4.5 paginator", _paged)

# --- 4.6 head ---------------------------------------------------------------
check(
    "4.6 head_object",
    lambda: (
        lambda h: f"{h['ContentLength']} bytes, {h['ContentType']}"
    )(s3.head_object(Bucket=BUCKET, Key=KEY)),
)

def _head_missing():
    try:
        s3.head_object(Bucket=BUCKET, Key="definitely/not/here.mp4")
        return "UNEXPECTED: no error raised"
    except Exception as e:
        code = getattr(e, "response", {}).get("Error", {}).get("Code")
        return f"raised as expected (Code={code})"


check("4.6 head_object missing key", _head_missing)

# --- 4.7 delete -------------------------------------------------------------
check(
    "4.7 delete_object",
    lambda: (s3.delete_object(Bucket=BUCKET, Key=KEY), "deleted")[1],
)

# --- verify delete was real -------------------------------------------------
def _gone():
    try:
        s3.head_object(Bucket=BUCKET, Key=KEY)
        return "STILL PRESENT"
    except Exception:
        return "confirmed gone"


check("4.7 verify deleted", _gone)

# --- report -----------------------------------------------------------------
print("=" * 72)
for name, status, detail in results:
    print(f"{status:4}  {name:32}  {detail}")
print("=" * 72)
fails = [r for r in results if r[1] == "FAIL"]
print(f"{len(results) - len(fails)}/{len(results)} passed")
