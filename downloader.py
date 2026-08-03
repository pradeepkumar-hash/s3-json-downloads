#!/usr/bin/env python3
"""
S3 Today's Files Downloader — auctionwire-brightdata-ingestion
----------------------------------------------------------------
Lists the full folder structure of the auctionwire-brightdata-ingestion S3 bucket
and downloads only the JSON files whose LastModified timestamp is today (UTC).

Folder structure is preserved under ./downloads/brightdata/.

For the auctionwire-soax-ingestion bucket, use downloader_soax.py instead —
same credentials/region/prefix, different bucket and output folder.

Usage:
    python3 downloader.py                    # downloads today's files
    python3 downloader.py --date 2026-06-10   # downloads files from a specific date
    python3 downloader.py --list-only         # print structure without downloading
"""

import os
from pathlib import Path

import s3_downloader_lib as lib

BUCKET_NAME        = os.getenv('S3_BUCKET_NAME', 'auctionwire-brightdata-ingestion')
DEFAULT_OUTPUT_DIR = Path(__file__).parent / 'downloads' / 'brightdata'


def main():
    lib.run(BUCKET_NAME, DEFAULT_OUTPUT_DIR)


if __name__ == '__main__':
    main()
