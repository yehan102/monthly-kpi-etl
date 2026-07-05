#!/bin/bash
# Monthly KPI ETL - automated run script
# Triggered by Windows Task Scheduler on the 5th of each month

set -e  # Stop immediately if any command fails

PROJECT_DIR="/mnt/c/Users/yehan/Claude/Projects/monthly_kpi_etl"
LOG_DIR="$PROJECT_DIR/logs"
LOG_FILE="$LOG_DIR/etl_$(date +%Y-%m-%d).log"

mkdir -p "$LOG_DIR"

echo "========================================" | tee -a "$LOG_FILE"
echo "KPI ETL started: $(date)"                | tee -a "$LOG_FILE"
echo "========================================" | tee -a "$LOG_FILE"

cd "$PROJECT_DIR"

echo "[1/2] Downloading KPI files from Bunnings Connect..." | tee -a "$LOG_FILE"
just download 2>&1 | tee -a "$LOG_FILE"

echo "[2/2] Running ETL pipeline (unzip → parse → DuckDB → Postgres)..." | tee -a "$LOG_FILE"
just etl 2>&1 | tee -a "$LOG_FILE"

echo "========================================" | tee -a "$LOG_FILE"
echo "KPI ETL finished: $(date)"               | tee -a "$LOG_FILE"
echo "========================================" | tee -a "$LOG_FILE"
