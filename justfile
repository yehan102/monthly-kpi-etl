download:
    deno run --allow-all download.ts

prepare:
    uv run python main.py prepare

transform:
    uv run python main.py transform

load:
    uv run python main.py load

etl:
    uv run python main.py etl
