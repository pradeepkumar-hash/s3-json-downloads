#!/usr/bin/env python3
"""
S3 Today's Files Downloader — auctionwire-soax-ingestion
------------------------------------------------------------
Same AWS credentials/region and 'uploads/' key prefix as
auctionwire-brightdata-ingestion — just a different bucket.

Lists the full folder structure of the auctionwire-soax-ingestion S3 bucket
and downloads only the JSON files whose LastModified timestamp is today (UTC).

Folder structure is preserved under ./downloads/soax/.

Usage:
    python3 downloader_soax.py                    # downloads today's files
    python3 downloader_soax.py --date 2026-06-10   # downloads files from a specific date
    python3 downloader_soax.py --list-only         # print structure without downloading
"""

import os
from pathlib import Path

import s3_downloader_lib as lib

BUCKET_NAME        = os.getenv('SOAX_S3_BUCKET_NAME', 'auctionwire-soax-ingestion')
DEFAULT_OUTPUT_DIR = Path(__file__).parent / 'downloads' / 'soax'


def main():
    lib.run(BUCKET_NAME, DEFAULT_OUTPUT_DIR)


if __name__ == '__main__':
    main()
