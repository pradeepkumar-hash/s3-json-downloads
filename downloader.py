#!/usr/bin/env python3
"""
S3 Today's Files Downloader
----------------------------
Lists the full folder structure of the auctionwire-brightdata-ingestion S3 bucket
and downloads only the JSON files whose LastModified timestamp is today (UTC).

Folder structure is preserved under ./downloads/.

Usage:
    python3 downloader.py                  # downloads today's files
    python3 downloader.py --date 2026-06-10  # downloads files from a specific date
    python3 downloader.py --list-only       # print structure without downloading
"""

import os
import sys
import argparse
import logging
from datetime import datetime, timezone, date
from pathlib import Path
from collections import defaultdict

try:
    import boto3
    from botocore.exceptions import ClientError, NoCredentialsError
except ImportError:
    print("ERROR: boto3 not installed. Run:  pip install boto3 python-dotenv")
    sys.exit(1)

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(path=None):
        """Minimal fallback: load KEY=VALUE lines from a file."""
        p = Path(path) if path else Path('.env')
        if not p.exists():
            return
        for line in p.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, _, value = line.partition('=')
            os.environ.setdefault(key.strip(), value.strip())

# ---------------------------------------------------------------------------
# Config — load from local .env first, fall back to the s3-sync-service .env
# ---------------------------------------------------------------------------
_LOCAL_ENV = Path(__file__).parent / '.env'
_SHARED_ENV = Path(__file__).parent.parent / 'auctionwire-s3-sync-service' / '.env'

if _LOCAL_ENV.exists():
    load_dotenv(_LOCAL_ENV)
else:
    load_dotenv(_SHARED_ENV)

AWS_REGION            = os.getenv('AWS_REGION', 'us-east-1')
AWS_ACCESS_KEY_ID     = os.getenv('AWS_ACCESS_KEY_ID')
AWS_SECRET_ACCESS_KEY = os.getenv('AWS_SECRET_ACCESS_KEY')
BUCKET_NAME           = os.getenv('S3_BUCKET_NAME', 'auctionwire-brightdata-ingestion')
S3_PREFIX             = 'uploads/'
DOWNLOADS_DIR         = Path(__file__).parent / 'downloads'

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.StreamHandler(sys.stdout),
    ]
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# S3 helpers
# ---------------------------------------------------------------------------

def build_s3_client():
    if not AWS_ACCESS_KEY_ID or not AWS_SECRET_ACCESS_KEY:
        logger.error("AWS credentials missing. Set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY in .env")
        sys.exit(1)
    return boto3.client(
        's3',
        region_name=AWS_REGION,
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    )


def list_files_for_date(s3_client, target_date: date) -> list[dict]:
    """
    Paginate through all objects under uploads/ and return those whose
    LastModified date (UTC) matches target_date and whose key ends in .json.
    """
    paginator = s3_client.get_paginator('list_objects_v2')

    logger.info(
        f"Scanning s3://{BUCKET_NAME}/{S3_PREFIX}  |  filter date = {target_date}"
    )

    found = []
    total_scanned = 0

    for page in paginator.paginate(Bucket=BUCKET_NAME, Prefix=S3_PREFIX):
        for obj in page.get('Contents', []):
            total_scanned += 1
            key = obj['Key']
            last_modified: datetime = obj['LastModified']  # always UTC-aware from boto3

            if not key.endswith('.json'):
                continue
            if last_modified.date() == target_date:
                found.append({
                    'key':           key,
                    'last_modified': last_modified,
                    'size':          obj['Size'],
                })

    logger.info(
        f"Scanned {total_scanned:,} objects  |  "
        f"JSON files matching {target_date}: {len(found)}"
    )
    return found


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

def print_folder_tree(files: list[dict]):
    """
    Print a compact tree of source → date → file-count so the user can see
    what is about to be downloaded before it starts.

    Expected key format:  uploads/{source}/{yyyy}/{mm}/{dd}/{filename}.json
    """
    tree: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for f in files:
        parts = f['key'].split('/')
        source = parts[1] if len(parts) > 1 else '(root)'
        day    = '/'.join(parts[2:5]) if len(parts) >= 5 else '(unknown date)'
        tree[source][day] += 1

    logger.info("── S3 folder structure (files matching today) ──────────────────")
    for source in sorted(tree):
        logger.info(f"  uploads/{source}/")
        for day in sorted(tree[source]):
            logger.info(f"    {day}/  ({tree[source][day]} file(s))")
    logger.info("────────────────────────────────────────────────────────────────")


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def download_file(s3_client, key: str, output_dir: Path) -> Path:
    local_path = output_dir / key
    local_path.parent.mkdir(parents=True, exist_ok=True)
    s3_client.download_file(BUCKET_NAME, key, str(local_path))
    return local_path


def run_downloads(s3_client, files: list[dict], output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)

    success     = 0
    failed      = 0
    total_bytes = 0

    for i, info in enumerate(files, 1):
        key  = info['key']
        size = info['size']
        ts   = info['last_modified'].strftime('%H:%M:%S UTC')

        logger.info(f"[{i:>4}/{len(files)}]  {key}  ({size:,} B  uploaded {ts})")

        try:
            local_path = download_file(s3_client, key, output_dir)
            success    += 1
            total_bytes += size
            logger.info(f"           → {local_path}")
        except ClientError as exc:
            failed += 1
            logger.error(f"           ✗ download failed: {exc}")

    logger.info(
        f"\nFinished: {success} downloaded, {failed} failed  |  "
        f"{total_bytes:,} bytes total"
    )
    if success:
        logger.info(f"Saved under: {output_dir.resolve()}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="Download today's (or a specific date's) JSON files from the S3 bucket"
    )
    parser.add_argument(
        '--date',
        metavar='YYYY-MM-DD',
        default=None,
        help='Date to filter by (UTC). Defaults to today.',
    )
    parser.add_argument(
        '--list-only',
        action='store_true',
        help='Print the folder tree and file list without downloading anything.',
    )
    parser.add_argument(
        '--output-dir',
        metavar='DIR',
        default=str(DOWNLOADS_DIR),
        help=f'Where to save files (default: {DOWNLOADS_DIR})',
    )
    return parser.parse_args()


def main():
    args = parse_args()

    # Resolve target date
    if args.date:
        try:
            target_date = date.fromisoformat(args.date)
        except ValueError:
            logger.error(f"Invalid date format '{args.date}'. Use YYYY-MM-DD.")
            sys.exit(1)
    else:
        target_date = datetime.now(timezone.utc).date()

    output_dir = Path(args.output_dir)

    logger.info(
        f"S3 Downloader  |  bucket={BUCKET_NAME}  |  date={target_date}  |  "
        f"{'LIST ONLY' if args.list_only else f'output={output_dir}'}"
    )

    s3_client = build_s3_client()

    files = list_files_for_date(s3_client, target_date)

    if not files:
        logger.info(f"No JSON files found for {target_date}. Nothing to do.")
        return

    print_folder_tree(files)

    if args.list_only:
        logger.info(f"--list-only mode: skipping download ({len(files)} files found)")
        return

    run_downloads(s3_client, files, output_dir)


if __name__ == '__main__':
    main()
