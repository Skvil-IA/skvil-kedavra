#!/usr/bin/env bash
# Skvil SQLite Backup — run daily via cron
# crontab -e → 0 3 * * * /opt/skvil-kedavra/repo/deploy/backup.sh
set -euo pipefail

DATA_DIR="/opt/skvil-kedavra/data"
BACKUP_DIR="/opt/skvil-kedavra/backups"
DB_FILE="$DATA_DIR/skvil-kedavra.db"
KEEP_DAYS=30

if [ ! -f "$DB_FILE" ]; then
    echo "No database found at $DB_FILE"
    exit 0
fi

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="$BACKUP_DIR/skvil-kedavra_${TIMESTAMP}.db"

# Verify database integrity before backup
INTEGRITY=$(sqlite3 "$DB_FILE" "PRAGMA integrity_check;" 2>&1)
if [ "$INTEGRITY" != "ok" ]; then
    echo "ERROR: Database integrity check failed: $INTEGRITY" >&2
    exit 1
fi

# Use SQLite backup command (safe for WAL mode)
sqlite3 "$DB_FILE" ".backup '$BACKUP_FILE'"

# Compress
gzip "$BACKUP_FILE"

# Remove backups older than KEEP_DAYS
find "$BACKUP_DIR" -name "skvil-kedavra_*.db.gz" -mtime +$KEEP_DAYS -delete

echo "Backup complete: ${BACKUP_FILE}.gz"
